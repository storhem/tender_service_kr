"""Статус просроченного тендера обновляется при обращении к API.
Допустимость подачи заявки дополнительно проверяется по сроку на сервере.
"""
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    AccessType,
    Bid,
    BidStatus,
    CommissionMember,
    Invitation,
    Role,
    Tender,
    TenderStatus,
    User,
)
from app.services.audit import log_action

MIN_BIDS = 2  # Минимум неотозванных заявок для перехода к рассмотрению.


def now() -> datetime:
    return datetime.now(UTC)


def tender_query():
    """Запрос тендера со всеми связанными сущностями, нужными для ответа API."""
    return select(Tender).options(
        selectinload(Tender.organizer),
        selectinload(Tender.criteria),
        selectinload(Tender.commission).selectinload(CommissionMember.user),
        selectinload(Tender.invitations).selectinload(Invitation.organization),
    )


async def count_active_bids(db: AsyncSession, tender_id: int) -> int:
    q = select(func.count()).select_from(Bid).where(
        Bid.tender_id == tender_id, Bid.status != BidStatus.WITHDRAWN
    )
    return (await db.execute(q)).scalar_one()


async def refresh_status(db: AsyncSession, tender: Tender) -> None:
    """Закрывает приём заявок, если срок истёк (published → evaluation/failed)."""
    if tender.status != TenderStatus.PUBLISHED or tender.bids_deadline > now():
        return
    n = await count_active_bids(db, tender.id)
    if n < MIN_BIDS:
        tender.status = TenderStatus.FAILED
        tender.status_reason = f"Подано заявок: {n}. Процедура признана несостоявшейся"
        tender.completed_at = now()
    else:
        tender.status = TenderStatus.EVALUATION
    log_action(db, None, "deadline_reached", "tender", tender.id, f"Заявок: {n}")
    await db.commit()


async def refresh_expired(db: AsyncSession) -> None:
    """Пакетно закрывает приём заявок у всех просроченных опубликованных тендеров."""
    q = select(Tender).where(Tender.status == TenderStatus.PUBLISHED, Tender.bids_deadline <= now())
    for t in (await db.execute(q)).scalars().all():
        await refresh_status(db, t)


def is_staff(user: User | None) -> bool:
    return user is not None and user.role in (Role.ADMIN, Role.ORGANIZER)


def is_member(tender: Tender, user: User | None) -> bool:
    return user is not None and any(m.user_id == user.id for m in tender.commission)


def can_view(tender: Tender, user: User | None) -> bool:
    """Черновик видят только сотрудники; закрытый тендер — ещё комиссия и приглашённые."""
    if is_staff(user):
        return True
    if tender.status == TenderStatus.DRAFT:
        return False
    if is_member(tender, user):
        return True
    if tender.access_type == AccessType.CLOSED:
        org = user.organization if user is not None else None
        return org is not None and any(i.organization_id == org.id for i in tender.invitations)
    return True


def can_manage(tender: Tender, user: User) -> bool:
    """Управлять тендером может его организатор или администратор."""
    return user.role == Role.ADMIN or tender.organizer_id == user.id


def bids_opened(tender: Tender) -> bool:
    """Содержимое заявок раскрывается только после окончания срока их приёма."""
    return tender.status in (TenderStatus.EVALUATION, TenderStatus.COMPLETED, TenderStatus.FAILED)


async def get_tender_or_404(db: AsyncSession, tender_id: int, user: User | None) -> Tender:
    tender = (await db.execute(tender_query().where(Tender.id == tender_id))).scalar_one_or_none()
    if tender is None or not can_view(tender, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Тендер не найден")
    await refresh_status(db, tender)
    return tender


def ensure_status(tender: Tender, *allowed: TenderStatus) -> None:
    if tender.status not in allowed:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Операция недоступна в статусе «{tender.status.value}»"
        )
