"""Начальное заполнение: python -m app.seed [--demo].
Организации и пользователи демонстрационного набора вымышлены.
"""
import asyncio
import os
import sys
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import (
    AccreditationStatus,
    CommissionMember,
    Criterion,
    CriterionKind,
    Organization,
    ProcedureType,
    Role,
    Tender,
    TenderStatus,
    User,
)
from app.services.inn import _W10, _control_digit
from app.services.lifecycle import now

DEMO_PASSWORD = "Demo12345"


def make_inn(prefix9: str) -> str:
    """Дополняет 9 цифр контрольной цифрой — получается корректный 10-значный ИНН."""
    digits = [int(c) for c in prefix9]
    return prefix9 + str(_control_digit(digits, _W10))


async def get_or_create_user(db, email: str, full_name: str, role: Role, password: str) -> User:
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(email=email, full_name=full_name, role=role, password_hash=hash_password(password))
        db.add(user)
        await db.flush()
    return user


async def seed_admin(db) -> None:
    email = os.getenv("ADMIN_EMAIL", "admin@example.com")
    await get_or_create_user(db, email, "Администратор системы", Role.ADMIN,
                             os.getenv("ADMIN_PASSWORD", "Admin12345"))


async def seed_demo(db) -> None:
    if await db.scalar(select(Tender.id).limit(1)):
        print("Демонстрационные данные уже загружены")
        return
    org_user = await get_or_create_user(db, "zakupki@example.com", "Иванова Анна Сергеевна",
                                        Role.ORGANIZER, DEMO_PASSWORD)
    members = [
        await get_or_create_user(db, f"commission{i}@example.com", name, Role.COMMISSION, DEMO_PASSWORD)
        for i, name in enumerate(["Петров Игорь Владимирович", "Смирнова Ольга Николаевна",
                                  "Кузнецов Дмитрий Андреевич"], start=1)
    ]
    suppliers = [
        ("supplier1@example.com", "Соколов Максим Петрович", "ООО «Альфа-Снаб»", "710400001"),
        ("supplier2@example.com", "Морозова Елена Игоревна", "ООО «ТехноКомплект»", "710400002"),
        ("supplier3@example.com", "Волков Сергей Алексеевич", "АО «Промресурс»", "710400003"),
        ("supplier4@example.com", "Лебедева Мария Олеговна", "ООО «Офис-Сервис»", "710400004"),
    ]
    for i, (email, name, org_name, inn9) in enumerate(suppliers):
        u = await get_or_create_user(db, email, name, Role.SUPPLIER, DEMO_PASSWORD)
        # Последний поставщик оставлен на аккредитации — для демонстрации этой функции
        status = AccreditationStatus.PENDING if i == 3 else AccreditationStatus.APPROVED
        db.add(Organization(owner_id=u.id, name=org_name, inn=make_inn(inn9),
                            address="г. Тула", phone="+7 (4872) 00-00-0" + str(i + 1), status=status))

    def tender(title, category, ptype, price, days, criteria, status=TenderStatus.PUBLISHED):
        t = Tender(title=title, category=category, procedure_type=ptype,
                   start_price=Decimal(price), bids_deadline=now() + timedelta(days=days),
                   description=f"Закупка: {title.lower()}. Требования к предмету закупки "
                               f"приведены в прилагаемой документации.",
                   delivery_place="г. Тула", delivery_terms="Оплата в течение 30 дней после поставки",
                   status=status, organizer_id=org_user.id,
                   published_at=now() if status != TenderStatus.DRAFT else None,
                   criteria=[Criterion(name=n, kind=k, weight=Decimal(w), unit=u) for n, k, w, u in criteria],
                   commission=[CommissionMember(user_id=m.id) for m in members])
        db.add(t)
        return t

    price_only = [("Цена договора", CriterionKind.PRICE, 100, "руб.")]
    multi = [("Цена договора", CriterionKind.PRICE, 60, "руб."),
             ("Срок поставки", CriterionKind.MIN_BEST, 20, "дн."),
             ("Гарантийный срок", CriterionKind.MAX_BEST, 10, "мес."),
             ("Квалификация участника", CriterionKind.QUALITY, 10, "балл")]
    created = [
        tender("Поставка офисной бумаги А4", "Канцелярские товары", ProcedureType.QUOTATION, "180000", 7, price_only),
        tender("Поставка ноутбуков для отдела продаж", "Компьютерная техника", ProcedureType.PROPOSAL,
               "1250000", 10, multi),
        tender("Техническое обслуживание систем кондиционирования", "Услуги", ProcedureType.PROPOSAL,
               "640000", 14, multi),
        tender("Поставка картриджей для принтеров", "Расходные материалы", ProcedureType.QUOTATION,
               "95000", 5, price_only, status=TenderStatus.DRAFT),
    ]
    await db.flush()
    for t in created:
        t.number = f"T-{now().year}-{t.id:05d}"
    print("Демонстрационные данные загружены. Пароль пользователей:", DEMO_PASSWORD)


async def main() -> None:
    async with SessionLocal() as db:
        await seed_admin(db)
        if "--demo" in sys.argv:
            await seed_demo(db)
        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
