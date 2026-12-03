from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import Organization, Role, User
from app.schemas import LoginIn, SupplierRegister, TokenOut, UserOut
from app.services.audit import log_action

router = APIRouter(prefix="/api/auth", tags=["Аутентификация"])


@router.post("/register", response_model=UserOut, status_code=201)
async def register_supplier(data: SupplierRegister, db: AsyncSession = Depends(get_db)):
    """Самостоятельная регистрация поставщика; организация ожидает аккредитации."""
    if await db.scalar(select(User.id).where(User.email == data.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Пользователь с таким e-mail уже существует")
    if await db.scalar(select(Organization.id).where(Organization.inn == data.organization.inn)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Организация с таким ИНН уже зарегистрирована")

    user = User(
        email=data.email.lower(), password_hash=hash_password(data.password),
        full_name=data.full_name, role=Role.SUPPLIER,
    )
    user.organization = Organization(**data.organization.model_dump())
    db.add(user)
    await db.flush()
    log_action(db, user.id, "register", "organization", user.organization.id, data.organization.name)
    await db.commit()
    return user


@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.email == data.email.lower()))).scalar_one_or_none()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный e-mail или пароль")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Учётная запись заблокирована")
    return TokenOut(access_token=create_access_token(user.id, user.role.value))


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user
