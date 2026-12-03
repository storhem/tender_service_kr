from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.deps import get_current_user, get_optional_user, require_roles
from app.database import get_db
from app.models import Bid, BidStatus, CriterionKind, Evaluation, Role, Tender, TenderStatus, User
from app.routers.bids import bid_out, bid_query
from app.routers.tenders import build_tender_out
from app.schemas import AdmissionIn, BidOut, ProtocolOut, ResultRow, ScoreIn, ScoreOut
from app.services.audit import log_action
from app.services.lifecycle import can_manage, ensure_status, get_tender_or_404, is_member, now
from app.services.scoring import BidInput, CriterionInput, rank_bids

router = APIRouter(prefix="/api", tags=["Оценка заявок"])
staff = require_roles(Role.ADMIN, Role.ORGANIZER)


def _reviewer(tender: Tender, user: User) -> None:
    if not ((can_manage(tender, user) and user.role != Role.SUPPLIER) or is_member(tender, user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Действие доступно организатору и членам комиссии")


def _build_inputs(admitted: list[Bid], evals: list[Evaluation]) -> list[BidInput]:
    """Преобразует заявки и оценки комиссии во входные данные алгоритма ранжирования."""
    inputs = []
    for b in admitted:
        q_scores: dict[int, list[Decimal]] = {}
        for e in evals:
            if e.bid_id == b.id:
                q_scores.setdefault(e.criterion_id, []).append(e.score)
        inputs.append(BidInput(id=b.id, price=b.price, submitted_at=b.submitted_at,
                               values={v.criterion_id: v.value for v in b.values}, quality=q_scores))
    return inputs


def _criteria(tender: Tender) -> list[CriterionInput]:
    return [CriterionInput(id=c.id, kind=c.kind.value, weight=c.weight) for c in tender.criteria]


@router.post("/bids/{bid_id}/admission", response_model=BidOut)
async def decide_admission(bid_id: int, data: AdmissionIn, db: AsyncSession = Depends(get_db),
                           user: User = Depends(get_current_user)):
    """Допуск заявки к оценке или её отклонение с указанием причины."""
    bid = (await db.execute(bid_query().where(Bid.id == bid_id))).scalar_one_or_none()
    if bid is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Заявка не найдена")
    tender = await get_tender_or_404(db, bid.tender_id, user)
    _reviewer(tender, user)
    ensure_status(tender, TenderStatus.EVALUATION)
    if bid.status == BidStatus.WITHDRAWN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Заявка отозвана")
    if not data.admit and not data.reason:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Укажите причину отклонения")
    bid.status = BidStatus.ADMITTED if data.admit else BidStatus.REJECTED
    bid.reject_reason = None if data.admit else data.reason
    log_action(db, user.id, "admit" if data.admit else "reject", "bid", bid.id, data.reason or "")
    await db.commit()
    return await bid_out(db, bid)


@router.get("/tenders/{tender_id}/scores", response_model=list[ScoreOut])
async def get_scores(tender_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Член комиссии видит свои баллы, организатор — баллы всех членов."""
    tender = await get_tender_or_404(db, tender_id, user)
    _reviewer(tender, user)
    q = select(Evaluation).join(Bid, Bid.id == Evaluation.bid_id).where(Bid.tender_id == tender.id)
    if not can_manage(tender, user):
        q = q.where(Evaluation.member_id == user.id)
    return (await db.execute(q)).scalars().all()


@router.put("/tenders/{tender_id}/scores", response_model=list[ScoreOut])
async def put_scores(tender_id: int, data: list[ScoreIn], db: AsyncSession = Depends(get_db),
                     user: User = Depends(get_current_user)):
    """Сохранение баллов члена комиссии по качественным критериям (0–100)."""
    tender = await get_tender_or_404(db, tender_id, user)
    if not is_member(tender, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Баллы выставляют только члены комиссии")
    ensure_status(tender, TenderStatus.EVALUATION)
    quality = {c.id for c in tender.criteria if c.kind == CriterionKind.QUALITY}
    admitted = set((await db.execute(select(Bid.id).where(
        Bid.tender_id == tender.id, Bid.status == BidStatus.ADMITTED))).scalars().all())

    for s in data:
        if s.criterion_id not in quality:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Баллы выставляются только по качественным критериям")
        if s.bid_id not in admitted:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Оценивать можно только допущенные заявки")
        ev = (await db.execute(select(Evaluation).where(
            Evaluation.bid_id == s.bid_id, Evaluation.criterion_id == s.criterion_id,
            Evaluation.member_id == user.id))).scalar_one_or_none()
        if ev is None:
            db.add(Evaluation(bid_id=s.bid_id, criterion_id=s.criterion_id, member_id=user.id,
                              score=s.score, comment=s.comment))
        else:
            ev.score, ev.comment = s.score, s.comment
    log_action(db, user.id, "score", "tender", tender.id, f"Оценок: {len(data)}")
    await db.commit()
    q = select(Evaluation).join(Bid, Bid.id == Evaluation.bid_id).where(
        Bid.tender_id == tender.id, Evaluation.member_id == user.id)
    return (await db.execute(q)).scalars().all()


@router.post("/tenders/{tender_id}/finalize")
async def finalize(tender_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(staff)):
    """Подведение итогов: расчёт рейтинга, определение победителя."""
    tender = await get_tender_or_404(db, tender_id, user)
    if not can_manage(tender, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Подводить итоги может только организатор")
    ensure_status(tender, TenderStatus.EVALUATION)

    bids = (await db.execute(select(Bid).options(selectinload(Bid.values))
                             .where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN))).scalars().all()
    undecided = [b.id for b in bids if b.status == BidStatus.SUBMITTED]
    if undecided:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Не рассмотрены заявки: {len(undecided)}")
    admitted = [b for b in bids if b.status == BidStatus.ADMITTED]

    if not admitted:
        tender.status = TenderStatus.FAILED
        tender.status_reason = "Все заявки отклонены. Процедура признана несостоявшейся"
        tender.completed_at = now()
        log_action(db, user.id, "finalize", "tender", tender.id, "Несостоявшаяся")
        await db.commit()
        return {"status": tender.status, "winner_bid_id": None}

    # Каждый член комиссии должен оценить каждую допущенную заявку по каждому качественному критерию
    quality = [c for c in tender.criteria if c.kind == CriterionKind.QUALITY]
    evals = (await db.execute(select(Evaluation).where(
        Evaluation.bid_id.in_([b.id for b in admitted])))).scalars().all()
    if quality:
        expected = len(quality) * len(admitted) * len(tender.commission)
        if len(evals) < expected:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"Комиссия выставила {len(evals)} из {expected} оценок")

    results = rank_bids(_criteria(tender), _build_inputs(admitted, evals), tender.start_price)

    by_id = {b.id: b for b in admitted}
    for r in results:
        by_id[r.bid_id].total_score, by_id[r.bid_id].rank = r.total, r.rank
    tender.winner_bid_id = results[0].bid_id
    tender.status, tender.completed_at = TenderStatus.COMPLETED, now()
    log_action(db, user.id, "finalize", "tender", tender.id, f"Победитель: заявка {results[0].bid_id}")
    await db.commit()
    return {"status": tender.status, "winner_bid_id": tender.winner_bid_id}


@router.get("/tenders/{tender_id}/protocol", response_model=ProtocolOut)
async def protocol(tender_id: int, db: AsyncSession = Depends(get_db),
                   user: User | None = Depends(get_optional_user)):
    """Протокол подведения итогов (доступен после завершения процедуры)."""
    tender = await get_tender_or_404(db, tender_id, user)
    ensure_status(tender, TenderStatus.COMPLETED, TenderStatus.FAILED)
    bids = (await db.execute(bid_query().where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
                             .order_by(Bid.rank.asc().nulls_last()))).scalars().all()
    evals = (await db.execute(select(Evaluation).where(
        Evaluation.bid_id.in_([b.id for b in bids])))).scalars().all() if bids else []

    # Баллы по критериям пересчитываются из сохранённых данных тем же алгоритмом
    admitted = [b for b in bids if b.status == BidStatus.ADMITTED]
    rows: list[ResultRow] = []
    if admitted and tender.status == TenderStatus.COMPLETED:
        by_id = {b.id: b for b in admitted}
        for r in rank_bids(_criteria(tender), _build_inputs(admitted, evals), tender.start_price):
            b = by_id[r.bid_id]
            rows.append(ResultRow(rank=r.rank, bid_id=b.id, organization=b.organization.name,
                                  inn=b.organization.inn, price=b.price, scores=r.scores, total=r.total))
    rejected = [{"bid_id": b.id, "organization": b.organization.name, "inn": b.organization.inn,
                 "reason": b.reject_reason} for b in bids if b.status == BidStatus.REJECTED]

    economy = economy_pct = None
    if rows:
        economy = tender.start_price - rows[0].price
        economy_pct = (economy / tender.start_price * 100).quantize(Decimal("0.01"))
    return ProtocolOut(tender=await build_tender_out(db, tender, user), rows=rows, rejected=rejected,
                       economy=economy, economy_percent=economy_pct)
