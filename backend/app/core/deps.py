from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import decode_access_token
from app.database import get_db
from app.models import Role, User

bearer = HTTPBearer(auto_error=False)


async def _load_user(db: AsyncSession, token: str) -> User | None:
    """Загружает активного пользователя по токену (вместе с его организацией)."""
    user_id = decode_access_token(token)
    if user_id is None:
        return None
    q = select(User).options(selectinload(User.organization)).where(User.id == user_id)
    user = (await db.execute(q)).scalar_one_or_none()
    return user if user is not None and user.is_active else None


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Извлекает пользователя из заголовка Authorization: Bearer <token>."""
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется авторизация")
    user = await _load_user(db, creds.credentials)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный токен")
    return user


async def get_optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Для общедоступных страниц: пользователь, если он вошёл, иначе None."""
    if creds is None:
        return None
    return await _load_user(db, creds.credentials)


def require_roles(*roles: Role):
    """Фабрика зависимостей: пропускает только пользователей с указанными ролями."""

    async def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав")
        return user

    return checker
