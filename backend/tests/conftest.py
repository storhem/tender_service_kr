"""
Общие фикстуры тестов.

Тесты работают с отдельной БД tenders_test: перед запуском схема создаётся
заново, перед каждым тестом все таблицы очищаются. HTTP-запросы выполняются
к приложению напрямую через ASGI-транспорт httpx (без запуска сервера).
"""
import os
import tempfile
from datetime import UTC, datetime, timedelta

os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5434/tenders_test")
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="tender_uploads_")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text, update  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

import app.database as database  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AccreditationStatus, Organization, Role, Tender, User  # noqa: E402
from app.seed import make_inn  # noqa: E402

engine = create_async_engine(os.environ["DATABASE_URL"], poolclass=NullPool)
database.SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

PASSWORD = "Password123"


@pytest.fixture(scope="session", autouse=True)
async def schema():
    async with engine.begin() as conn:
        await conn.run_sync(database.Base.metadata.drop_all)
        await conn.run_sync(database.Base.metadata.create_all)
    yield


@pytest.fixture(autouse=True)
async def clean_tables():
    tables = ", ".join(t.name for t in database.Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


class Factory:
    """Создание пользователей и вспомогательные действия для тестов."""

    def __init__(self, client: AsyncClient):
        self.client = client
        self.counter = 0

    async def _login(self, email: str) -> dict:
        r = await self.client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    async def staff(self, role: Role) -> tuple[int, dict]:
        self.counter += 1
        email = f"{role.value}{self.counter}@test.ru"
        async with database.SessionLocal() as db:
            u = User(email=email, full_name=f"{role.value} {self.counter}", role=role,
                     password_hash=hash_password(PASSWORD))
            db.add(u)
            await db.commit()
            uid = u.id
        return uid, await self._login(email)

    async def supplier(self, approved: bool = True) -> tuple[int, dict]:
        """Поставщик с организацией; возвращает (id организации, заголовки)."""
        self.counter += 1
        email = f"supplier{self.counter}@test.ru"
        async with database.SessionLocal() as db:
            u = User(email=email, full_name=f"Поставщик {self.counter}", role=Role.SUPPLIER,
                     password_hash=hash_password(PASSWORD))
            u.organization = Organization(
                name=f"ООО «Поставщик {self.counter}»", inn=make_inn(f"{500000000 + self.counter}"),
                status=AccreditationStatus.APPROVED if approved else AccreditationStatus.PENDING)
            db.add(u)
            await db.commit()
            oid = u.organization.id
        return oid, await self._login(email)

    @staticmethod
    async def expire_deadline(tender_id: int) -> None:
        """Переносит срок приёма заявок в прошлое (имитация истечения времени)."""
        async with database.SessionLocal() as db:
            await db.execute(update(Tender).where(Tender.id == tender_id)
                             .values(bids_deadline=datetime.now(UTC) - timedelta(seconds=1)))
            await db.commit()


@pytest.fixture
def factory(client) -> Factory:
    return Factory(client)


def deadline(days: int = 5) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def multi_criteria_tender(commission_ids: list[int], **over) -> dict:
    """Тендер «запрос предложений» с четырьмя видами критериев."""
    data = {
        "title": "Поставка ноутбуков", "procedure_type": "proposal", "start_price": "1000000",
        "bids_deadline": deadline(), "category": "Техника",
        "criteria": [
            {"name": "Цена", "kind": "price", "weight": 60},
            {"name": "Срок поставки", "kind": "min_best", "weight": 20, "unit": "дн."},
            {"name": "Гарантия", "kind": "max_best", "weight": 10, "unit": "мес."},
            {"name": "Квалификация", "kind": "quality", "weight": 10},
        ],
        "commission_ids": commission_ids,
    }
    data.update(over)
    return data


def quotation_tender(**over) -> dict:
    data = {"title": "Поставка бумаги А4", "procedure_type": "quotation", "start_price": "100000",
            "bids_deadline": deadline(), "category": "Канцтовары"}
    data.update(over)
    return data
