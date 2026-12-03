from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_optional_user, require_roles
from app.database import get_db
from app.models import (
    AccessType,
    AccreditationStatus,
    Bid,
    BidStatus,
    CommissionMember,
    Criterion,
    CriterionKind,
    Invitation,
    Organization,
    ProcedureType,
    Role,
    Tender,
    TenderStatus,
    User,
)
from app.schemas import (
    CriterionIn,
    CriterionOut,
    OrgShort,
    PersonShort,
    StatusReason,
    TenderIn,
    TenderOut,
    TenderPage,
    TenderShort,
)
from app.services.audit import log_action
from app.services.lifecycle import (
    can_manage,
    ensure_status,
    get_tender_or_404,
    is_member,
    is_staff,
    now,
    refresh_expired,
    tender_query,
)

router = APIRouter(prefix="/api/tenders", tags=["Тендеры"])
staff = require_roles(Role.ADMIN, Role.ORGANIZER)

SORTS = {
    "deadline": Tender.bids_deadline.asc(),
    "-created": Tender.created_at.desc(),
    "-price": Tender.start_price.desc(),
    "price": Tender.start_price.asc(),
}


async def build_tender_out(db: AsyncSession, t: Tender, user: User | None) -> TenderOut:
    """Формирует карточку тендера с учётом прав текущего пользователя."""
    out = TenderOut(
        **TenderShort.model_validate(t).model_dump(),
        description=t.description, delivery_place=t.delivery_place, delivery_terms=t.delivery_terms,
        status_reason=t.status_reason, created_at=t.created_at, completed_at=t.completed_at,
        winner_bid_id=t.winner_bid_id,
        organizer=PersonShort.model_validate(t.organizer),
        criteria=[CriterionOut.model_validate(c) for c in t.criteria],
        commission=[PersonShort.model_validate(m.user) for m in t.commission],
        invited=[OrgShort.model_validate(i.organization) for i in t.invitations]
        if is_staff(user) or is_member(t, user) else [],
        is_commission=is_member(t, user),
    )
    if is_staff(user) or is_member(t, user):
        out.bids_count = (await db.execute(
            select(func.count()).select_from(Bid)
            .where(Bid.tender_id == t.id, Bid.status != BidStatus.WITHDRAWN)
        )).scalar_one()
    if user is not None:
        out.can_edit = can_manage(t, user) and user.role != Role.SUPPLIER
        org = user.organization
        if org is not None:
            out.my_bid_id = await db.scalar(
                select(Bid.id).where(Bid.tender_id == t.id, Bid.organization_id == org.id)
            )
            out.can_bid = (
                t.status == TenderStatus.PUBLISHED and t.bids_deadline > now()
                and org.status == AccreditationStatus.APPROVED
            )
    return out


# каталог
@router.get("", response_model=TenderPage)
async def list_tenders(
    q: str | None = Query(None, max_length=200, description="Поиск по номеру, названию, описанию"),
    status_: TenderStatus | None = Query(None, alias="status"),
    procedure_type: ProcedureType | None = None,
    category: str | None = None,
    price_min: Decimal | None = Query(None, ge=0),
    price_max: Decimal | None = Query(None, ge=0),
    mine: bool = False,
    sort: str = Query("-created", pattern="^(deadline|-created|-price|price)$"),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    await refresh_expired(db)
    cond = []
    if not is_staff(user):
        # Посторонним не видны черновики и закрытые процедуры, куда они не приглашены
        visible = [Tender.access_type == AccessType.OPEN]
        if user is not None and user.organization is not None:
            visible.append(Tender.id.in_(select(Invitation.tender_id)
                                         .where(Invitation.organization_id == user.organization.id)))
        if user is not None:
            visible.append(Tender.id.in_(select(CommissionMember.tender_id)
                                         .where(CommissionMember.user_id == user.id)))
        cond += [Tender.status != TenderStatus.DRAFT, or_(*visible)]
    if mine and user is not None:
        if user.role == Role.SUPPLIER and user.organization is not None:
            cond.append(Tender.id.in_(select(Bid.tender_id).where(Bid.organization_id == user.organization.id)))
        elif user.role == Role.COMMISSION:
            cond.append(Tender.id.in_(select(CommissionMember.tender_id).where(CommissionMember.user_id == user.id)))
        else:
            cond.append(Tender.organizer_id == user.id)
    if q:
        like = f"%{q.strip()}%"
        cond.append(or_(Tender.title.ilike(like), Tender.description.ilike(like), Tender.number.ilike(like)))
    if status_:
        cond.append(Tender.status == status_)
    if procedure_type:
        cond.append(Tender.procedure_type == procedure_type)
    if category:
        cond.append(Tender.category == category)
    if price_min is not None:
        cond.append(Tender.start_price >= price_min)
    if price_max is not None:
        cond.append(Tender.start_price <= price_max)

    total = (await db.execute(select(func.count()).select_from(Tender).where(*cond))).scalar_one()
    bids_cnt = (select(func.count()).select_from(Bid)
                .where(Bid.tender_id == Tender.id, Bid.status != BidStatus.WITHDRAWN)
                .correlate(Tender).scalar_subquery())
    rows = (await db.execute(
        select(Tender, bids_cnt).where(*cond).order_by(SORTS[sort], Tender.id.desc())
        .offset((page - 1) * size).limit(size)
    )).all()
    items = []
    for t, cnt in rows:
        item = TenderShort.model_validate(t)
        item.bids_count = cnt if is_staff(user) else None
        items.append(item)
    return TenderPage(items=items, total=total, page=page, size=size)


@router.get("/categories", response_model=list[str])
async def categories(db: AsyncSession = Depends(get_db)):
    q = select(Tender.category).where(Tender.category != "").distinct().order_by(Tender.category)
    return (await db.execute(q)).scalars().all()


@router.get("/{tender_id}", response_model=TenderOut)
async def get_tender(tender_id: int, db: AsyncSession = Depends(get_db),
                     user: User | None = Depends(get_optional_user)):
    t = await get_tender_or_404(db, tender_id, user)
    return await build_tender_out(db, t, user)


# создание и изменение
async def _apply(db: AsyncSession, t: Tender, data: TenderIn) -> None:
    """Переносит данные формы в тендер, заменяя критерии, комиссию и приглашения."""
    for field in ("title", "description", "category", "procedure_type", "access_type",
                  "start_price", "delivery_place", "delivery_terms", "bids_deadline"):
        setattr(t, field, getattr(data, field))

    if t.id is not None:
        # Старые критерии, комиссию и приглашения удаляем до вставки новых,
        # чтобы не нарушить ограничения уникальности
        t.criteria.clear()
        t.commission.clear()
        t.invitations.clear()
        await db.flush()

    criteria = data.criteria
    if data.procedure_type == ProcedureType.QUOTATION:
        # Запрос котировок: единственный критерий — цена договора
        criteria = [CriterionIn(name="Цена договора", kind=CriterionKind.PRICE, weight=Decimal(100), unit="руб.")]
    t.criteria = [Criterion(**c.model_dump()) for c in criteria]

    if data.commission_ids:
        found = (await db.execute(select(User.id).where(
            User.id.in_(data.commission_ids), User.role == Role.COMMISSION))).scalars().all()
        if len(set(found)) != len(set(data.commission_ids)):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "В комиссию можно включить только членов комиссии")
    t.commission = [CommissionMember(user_id=uid) for uid in dict.fromkeys(data.commission_ids)]

    invited = data.invited_org_ids if data.access_type == AccessType.CLOSED else []
    if invited:
        found = (await db.execute(select(Organization.id).where(
            Organization.id.in_(invited), Organization.status == AccreditationStatus.APPROVED))).scalars().all()
        if len(set(found)) != len(set(invited)):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Приглашать можно только аккредитованных поставщиков")
    t.invitations = [Invitation(organization_id=oid) for oid in dict.fromkeys(invited)]


async def _reload(db: AsyncSession, tender_id: int) -> Tender:
    db.expunge_all()
    return (await db.execute(tender_query().where(Tender.id == tender_id))).scalar_one()


@router.post("", response_model=TenderOut, status_code=201)
async def create_tender(data: TenderIn, db: AsyncSession = Depends(get_db), user: User = Depends(staff)):
    t = Tender(organizer_id=user.id, status=TenderStatus.DRAFT,
               criteria=[], commission=[], invitations=[])
    await _apply(db, t, data)
    db.add(t)
    await db.flush()
    t.number = f"T-{now().year}-{t.id:05d}"  # регистрационный номер процедуры
    log_action(db, user.id, "create", "tender", t.id, t.title)
    await db.commit()
    t = await _reload(db, t.id)
    return await build_tender_out(db, t, user)


@router.put("/{tender_id}", response_model=TenderOut)
async def update_tender(tender_id: int, data: TenderIn, db: AsyncSession = Depends(get_db),
                        user: User = Depends(staff)):
    t = await get_tender_or_404(db, tender_id, user)
    if not can_manage(t, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Изменять тендер может только его организатор")
    ensure_status(t, TenderStatus.DRAFT)
    await _apply(db, t, data)
    log_action(db, user.id, "update", "tender", t.id)
    await db.commit()
    t = await _reload(db, t.id)
    return await build_tender_out(db, t, user)


def validate_for_publish(t: Tender) -> list[str]:
    """Проверки полноты тендера перед публикацией. Возвращает список ошибок."""
    errors = []
    if t.bids_deadline <= now():
        errors.append("Срок окончания приёма заявок должен быть в будущем")
    if not t.criteria:
        errors.append("Не заданы критерии оценки")
    if sum((c.weight for c in t.criteria), Decimal(0)) != Decimal(100):
        errors.append("Сумма значимостей критериев должна быть равна 100 %")
    if sum(1 for c in t.criteria if c.kind == CriterionKind.PRICE) != 1:
        errors.append("Должен быть ровно один критерий «Цена»")
    if any(c.kind == CriterionKind.QUALITY for c in t.criteria) and not t.commission:
        errors.append("Для качественных критериев необходимо назначить комиссию")
    if t.procedure_type == ProcedureType.PROPOSAL and not t.commission:
        errors.append("Для запроса предложений необходимо назначить комиссию")
    if t.access_type == AccessType.CLOSED and len(t.invitations) < 2:
        errors.append("В закрытую процедуру нужно пригласить не менее двух поставщиков")
    return errors


@router.post("/{tender_id}/publish", response_model=TenderOut)
async def publish_tender(tender_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(staff)):
    t = await get_tender_or_404(db, tender_id, user)
    if not can_manage(t, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Публиковать тендер может только его организатор")
    ensure_status(t, TenderStatus.DRAFT)
    errors = validate_for_publish(t)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, errors)
    t.status, t.published_at = TenderStatus.PUBLISHED, now()
    log_action(db, user.id, "publish", "tender", t.id)
    await db.commit()
    return await build_tender_out(db, t, user)


@router.post("/{tender_id}/cancel", response_model=TenderOut)
async def cancel_tender(tender_id: int, data: StatusReason, db: AsyncSession = Depends(get_db),
                        user: User = Depends(staff)):
    t = await get_tender_or_404(db, tender_id, user)
    if not can_manage(t, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Отменить тендер может только его организатор")
    ensure_status(t, TenderStatus.DRAFT, TenderStatus.PUBLISHED)
    t.status, t.status_reason, t.completed_at = TenderStatus.CANCELLED, data.reason, now()
    log_action(db, user.id, "cancel", "tender", t.id, data.reason)
    await db.commit()
    return await build_tender_out(db, t, user)


@router.delete("/{tender_id}", status_code=204)
async def delete_draft(tender_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(staff)):
    t = await get_tender_or_404(db, tender_id, user)
    if not can_manage(t, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Удалить черновик может только его организатор")
    ensure_status(t, TenderStatus.DRAFT)
    log_action(db, user.id, "delete", "tender", t.id, t.title)
    await db.delete(t)
    await db.commit()
