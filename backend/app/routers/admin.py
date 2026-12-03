from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.deps import require_roles
from app.core.security import hash_password
from app.database import get_db
from app.models import AccreditationStatus, AuditLog, Organization, Role, User
from app.schemas import (
    AccreditationDecision,
    AuditOut,
    OrganizationOut,
    PersonShort,
    StaffCreate,
    UserOut,
    UserUpdate,
)
from app.services.audit import log_action

router = APIRouter(prefix="/api", tags=["Администрирование"])
admin_only = require_roles(Role.ADMIN)
staff = require_roles(Role.ADMIN, Role.ORGANIZER)


@router.get("/users", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_db), _: User = Depends(admin_only)):
    q = select(User).options(selectinload(User.organization)).order_by(User.id)
    return (await db.execute(q)).scalars().all()


@router.post("/users", response_model=UserOut, status_code=201)
async def create_staff(data: StaffCreate, db: AsyncSession = Depends(get_db), admin: User = Depends(admin_only)):
    if await db.scalar(select(User.id).where(User.email == data.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Пользователь с таким e-mail уже существует")
    user = User(email=data.email.lower(), password_hash=hash_password(data.password),
                full_name=data.full_name, role=data.role)
    db.add(user)
    await db.flush()
    log_action(db, admin.id, "create_user", "user", user.id, f"{data.full_name} ({data.role.value})")
    await db.commit()
    return (await db.execute(select(User).options(selectinload(User.organization))
                             .where(User.id == user.id))).scalar_one()


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(user_id: int, data: UserUpdate, db: AsyncSession = Depends(get_db),
                      admin: User = Depends(admin_only)):
    q = select(User).options(selectinload(User.organization)).where(User.id == user_id)
    user = (await db.execute(q)).scalar_one_or_none()
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя заблокировать самого себя")
    user.is_active = data.is_active
    log_action(db, admin.id, "block_user" if not data.is_active else "unblock_user", "user", user.id)
    await db.commit()
    return user


@router.get("/staff/commission", response_model=list[PersonShort])
async def commission_candidates(db: AsyncSession = Depends(get_db), _: User = Depends(staff)):
    """Список сотрудников, которых можно включить в состав комиссии."""
    q = select(User).where(User.role == Role.COMMISSION, User.is_active.is_(True)).order_by(User.full_name)
    return (await db.execute(q)).scalars().all()


@router.get("/organizations", response_model=list[OrganizationOut])
async def list_organizations(
    status_: AccreditationStatus | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db), _: User = Depends(staff),
):
    q = select(Organization).order_by(Organization.created_at.desc())
    if status_:
        q = q.where(Organization.status == status_)
    return (await db.execute(q)).scalars().all()


@router.post("/organizations/{org_id}/accreditation", response_model=OrganizationOut)
async def decide_accreditation(org_id: int, data: AccreditationDecision,
                               db: AsyncSession = Depends(get_db), admin: User = Depends(admin_only)):
    """Аккредитация поставщика: только аккредитованные организации могут подавать заявки."""
    org = await db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Организация не найдена")
    if not data.approve and not data.reason:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Укажите причину отказа")
    org.status = AccreditationStatus.APPROVED if data.approve else AccreditationStatus.REJECTED
    org.reject_reason = None if data.approve else data.reason
    log_action(db, admin.id, "accredit" if data.approve else "reject_accreditation",
               "organization", org.id, data.reason or "")
    await db.commit()
    return org


@router.get("/audit", response_model=list[AuditOut])
async def audit_log(
    entity: str | None = None, entity_id: int | None = None,
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db), _: User = Depends(staff),
):
    q = select(AuditLog).options(selectinload(AuditLog.user)).order_by(AuditLog.id.desc()).limit(limit)
    if entity:
        q = q.where(AuditLog.entity == entity)
    if entity_id is not None:
        q = q.where(AuditLog.entity_id == entity_id)
    rows = (await db.execute(q)).scalars().all()
    return [AuditOut.model_validate(r).model_copy(update={"user_name": r.user.full_name if r.user else "Система"})
            for r in rows]
