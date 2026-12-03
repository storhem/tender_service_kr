from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def log_action(
    db: AsyncSession, user_id: int | None, action: str, entity: str,
    entity_id: int | None = None, details: str = "",
) -> None:
    """Добавляет запись в текущую транзакцию; фиксируется вместе с основным действием."""
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id, details=details))
