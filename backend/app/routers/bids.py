from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models import (
    AccessType,
    AccreditationStatus,
    Attachment,
    Bid,
    BidStatus,
    BidValue,
    CriterionKind,
    Role,
    Tender,
    TenderStatus,
    User,
)
from app.schemas import AttachmentOut, BidIn, BidOut, MyBidOut
from app.services.audit import log_action
from app.services.lifecycle import (
    bids_opened,
    can_manage,
    ensure_status,
    get_tender_or_404,
    is_member,
    now,
    refresh_status,
)

router = APIRouter(prefix="/api", tags=["Заявки"])
supplier_only = require_roles(Role.SUPPLIER)


def bid_query():
    return select(Bid).options(selectinload(Bid.organization), selectinload(Bid.values))


async def bid_out(db: AsyncSession, bid: Bid, cls=BidOut, **extra) -> BidOut:
    files = (await db.execute(select(Attachment).where(Attachment.bid_id == bid.id)
                              .order_by(Attachment.id))).scalars().all()
    base = BidOut.model_validate(bid).model_dump(exclude={"attachments"})
    return cls(**base, attachments=[AttachmentOut.model_validate(f) for f in files], **extra)


def _check_values(tender: Tender, data: BidIn) -> list[BidValue]:
    """Для каждого количественного критерия заявка должна содержать значение."""
    need = {c.id for c in tender.criteria if c.kind in (CriterionKind.MIN_BEST, CriterionKind.MAX_BEST)}
    given = {v.criterion_id: v.value for v in data.values}
    if set(given) - need:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Указаны значения по неизвестным критериям")
    missing = [c.name for c in tender.criteria if c.id in need and c.id not in given]
    if missing:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Не указаны значения: " + ", ".join(missing))
    if data.price > tender.start_price:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Цена заявки не может превышать начальную (максимальную) цену")
    return [BidValue(criterion_id=cid, value=val) for cid, val in given.items()]


def _ensure_accepting(tender: Tender) -> None:
    ensure_status(tender, TenderStatus.PUBLISHED)
    if tender.bids_deadline <= now():
        raise HTTPException(status.HTTP_409_CONFLICT, "Срок приёма заявок истёк")


@router.post("/tenders/{tender_id}/bids", response_model=BidOut, status_code=201)
async def submit_bid(tender_id: int, data: BidIn, db: AsyncSession = Depends(get_db),
                     user: User = Depends(supplier_only)):
    tender = await get_tender_or_404(db, tender_id, user)
    _ensure_accepting(tender)
    org = user.organization
    if org is None or org.status != AccreditationStatus.APPROVED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Подавать заявки могут только аккредитованные поставщики")
    if tender.access_type == AccessType.CLOSED and not any(i.organization_id == org.id for i in tender.invitations):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Организация не приглашена к участию")
    values = _check_values(tender, data)

    bid = (await db.execute(bid_query().where(Bid.tender_id == tender.id,
                                              Bid.organization_id == org.id))).scalar_one_or_none()
    if bid is not None and bid.status != BidStatus.WITHDRAWN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Заявка уже подана — её можно изменить")
    if bid is None:  # первая подача
        bid = Bid(tender_id=tender.id, organization_id=org.id, price=data.price, comment=data.comment)
        db.add(bid)
    else:            # повторная подача после отзыва
        bid.values.clear()
        await db.flush()
        bid.price, bid.comment, bid.status = data.price, data.comment, BidStatus.SUBMITTED
    bid.values = values
    await db.flush()
    log_action(db, user.id, "submit", "bid", bid.id, f"Тендер {tender.number}")
    await db.commit()
    bid = (await db.execute(bid_query().where(Bid.id == bid.id).execution_options(populate_existing=True))).scalar_one()
    return await bid_out(db, bid)


async def _own_bid(db: AsyncSession, bid_id: int, user: User) -> tuple[Bid, Tender]:
    bid = (await db.execute(bid_query().where(Bid.id == bid_id))).scalar_one_or_none()
    if bid is None or user.organization is None or bid.organization_id != user.organization.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Заявка не найдена")
    tender = await get_tender_or_404(db, bid.tender_id, user)
    return bid, tender


@router.put("/bids/{bid_id}", response_model=BidOut)
async def update_bid(bid_id: int, data: BidIn, db: AsyncSession = Depends(get_db),
                     user: User = Depends(supplier_only)):
    bid, tender = await _own_bid(db, bid_id, user)
    _ensure_accepting(tender)
    if bid.status != BidStatus.SUBMITTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Изменять можно только поданную заявку")
    values = _check_values(tender, data)
    bid.values.clear()
    await db.flush()
    bid.price, bid.comment, bid.values = data.price, data.comment, values
    log_action(db, user.id, "update", "bid", bid.id, f"Тендер {tender.number}")
    await db.commit()
    bid = (await db.execute(bid_query().where(Bid.id == bid.id).execution_options(populate_existing=True))).scalar_one()
    return await bid_out(db, bid)


@router.post("/bids/{bid_id}/withdraw", response_model=BidOut)
async def withdraw_bid(bid_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(supplier_only)):
    bid, tender = await _own_bid(db, bid_id, user)
    _ensure_accepting(tender)
    if bid.status != BidStatus.SUBMITTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Заявка уже отозвана")
    bid.status = BidStatus.WITHDRAWN
    log_action(db, user.id, "withdraw", "bid", bid.id, f"Тендер {tender.number}")
    await db.commit()
    return await bid_out(db, bid)


@router.get("/bids/my", response_model=list[MyBidOut])
async def my_bids(db: AsyncSession = Depends(get_db), user: User = Depends(supplier_only)):
    if user.organization is None:
        return []
    rows = (await db.execute(bid_query().options(selectinload(Bid.tender))
                             .where(Bid.organization_id == user.organization.id)
                             .order_by(Bid.submitted_at.desc()))).scalars().all()
    result = []
    for b in rows:
        await refresh_status(db, b.tender)
        result.append(await bid_out(db, b, MyBidOut, tender_number=b.tender.number,
                                    tender_title=b.tender.title, tender_status=b.tender.status))
    return result


@router.get("/bids/{bid_id}", response_model=BidOut)
async def get_bid(bid_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    bid = (await db.execute(bid_query().where(Bid.id == bid_id))).scalar_one_or_none()
    if bid is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Заявка не найдена")
    tender = await get_tender_or_404(db, bid.tender_id, user)
    own = user.organization is not None and bid.organization_id == user.organization.id
    reviewer = (can_manage(tender, user) and user.role != Role.SUPPLIER) or is_member(tender, user)
    if not own and not (reviewer and bids_opened(tender)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Заявки раскрываются после окончания срока приёма")
    return await bid_out(db, bid)


@router.get("/tenders/{tender_id}/bids", response_model=list[BidOut])
async def tender_bids(tender_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Список заявок для организатора и комиссии — только после окончания приёма."""
    tender = await get_tender_or_404(db, tender_id, user)
    if not ((can_manage(tender, user) and user.role != Role.SUPPLIER) or is_member(tender, user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав")
    if not bids_opened(tender):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Заявки раскрываются после окончания срока приёма")
    rows = (await db.execute(bid_query().where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
                             .order_by(Bid.rank.asc().nulls_last(), Bid.submitted_at))).scalars().all()
    return [await bid_out(db, b) for b in rows]
