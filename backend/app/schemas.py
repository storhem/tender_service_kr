from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import (
    AccessType,
    AccreditationStatus,
    BidStatus,
    CriterionKind,
    ProcedureType,
    Role,
    TenderStatus,
)
from app.services.inn import is_valid_inn


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Аутентификация
class OrganizationIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    inn: str
    address: str = Field(default="", max_length=500)
    phone: str = Field(default="", max_length=50)

    @field_validator("inn")
    @classmethod
    def check_inn(cls, v: str) -> str:
        v = v.strip()
        if not is_valid_inn(v):
            raise ValueError("Некорректный ИНН: неверная длина или контрольная цифра")
        return v


class SupplierRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=255)
    organization: OrganizationIn


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class OrganizationOut(ORM):
    id: int
    name: str
    inn: str
    address: str
    phone: str
    status: AccreditationStatus
    reject_reason: str | None
    created_at: datetime


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime
    organization: OrganizationOut | None = None


class StaffCreate(BaseModel):
    """Создание сотрудника компании администратором."""
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=255)
    role: Role

    @field_validator("role")
    @classmethod
    def staff_only(cls, v: Role) -> Role:
        if v == Role.SUPPLIER:
            raise ValueError("Поставщики регистрируются самостоятельно")
        return v


class UserUpdate(BaseModel):
    is_active: bool


class AccreditationDecision(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=500)


# Тендеры
class CriterionIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    kind: CriterionKind
    weight: Decimal = Field(gt=0, le=100)
    unit: str = Field(default="", max_length=50)


class CriterionOut(ORM):
    id: int
    name: str
    kind: CriterionKind
    weight: Decimal
    unit: str


class TenderIn(BaseModel):
    title: str = Field(min_length=5, max_length=300)
    description: str = Field(default="", max_length=20000)
    category: str = Field(default="", max_length=100)
    procedure_type: ProcedureType
    access_type: AccessType = AccessType.OPEN
    start_price: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    delivery_place: str = Field(default="", max_length=300)
    delivery_terms: str = Field(default="", max_length=5000)
    bids_deadline: datetime
    criteria: list[CriterionIn] = Field(default_factory=list)
    commission_ids: list[int] = Field(default_factory=list)
    invited_org_ids: list[int] = Field(default_factory=list)

    @field_validator("bids_deadline")
    @classmethod
    def tz_required(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("Укажите дату со смещением часового пояса")
        return v


class StatusReason(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class PersonShort(ORM):
    id: int
    full_name: str


class OrgShort(ORM):
    id: int
    name: str
    inn: str


class TenderShort(ORM):
    id: int
    number: str | None
    title: str
    category: str
    procedure_type: ProcedureType
    access_type: AccessType
    start_price: Decimal
    bids_deadline: datetime
    status: TenderStatus
    published_at: datetime | None
    bids_count: int | None = None


class TenderOut(TenderShort):
    description: str
    delivery_place: str
    delivery_terms: str
    status_reason: str | None
    created_at: datetime
    completed_at: datetime | None
    organizer: PersonShort
    criteria: list[CriterionOut]
    commission: list[PersonShort] = []
    invited: list[OrgShort] = []
    winner_bid_id: int | None
    can_edit: bool = False
    can_bid: bool = False
    is_commission: bool = False
    my_bid_id: int | None = None


class TenderPage(BaseModel):
    items: list[TenderShort]
    total: int
    page: int
    size: int


# Заявки
class BidValueIn(BaseModel):
    criterion_id: int
    value: Decimal = Field(ge=0, max_digits=15, decimal_places=2)


class BidIn(BaseModel):
    price: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    comment: str = Field(default="", max_length=5000)
    values: list[BidValueIn] = Field(default_factory=list)


class BidValueOut(ORM):
    criterion_id: int
    value: Decimal


class AttachmentOut(ORM):
    id: int
    filename: str
    size: int
    uploaded_at: datetime


class BidOut(ORM):
    id: int
    tender_id: int
    organization: OrgShort
    price: Decimal
    comment: str
    status: BidStatus
    reject_reason: str | None
    total_score: Decimal | None
    rank: int | None
    submitted_at: datetime
    updated_at: datetime
    values: list[BidValueOut]
    attachments: list[AttachmentOut] = []


class MyBidOut(BidOut):
    tender_number: str | None
    tender_title: str
    tender_status: TenderStatus


class AdmissionIn(BaseModel):
    admit: bool
    reason: str | None = Field(default=None, max_length=500)


class ScoreIn(BaseModel):
    bid_id: int
    criterion_id: int
    score: Decimal = Field(ge=0, le=100)
    comment: str = Field(default="", max_length=500)


class ScoreOut(ORM):
    bid_id: int
    criterion_id: int
    member_id: int
    score: Decimal
    comment: str


# Итоги
class ResultRow(BaseModel):
    rank: int
    bid_id: int
    organization: str
    inn: str
    price: Decimal
    scores: dict[int, Decimal]
    total: Decimal


class ProtocolOut(BaseModel):
    tender: TenderOut
    rows: list[ResultRow]
    rejected: list[dict]
    economy: Decimal | None
    economy_percent: Decimal | None


# Разъяснения, журнал
class QuestionIn(BaseModel):
    text: str = Field(min_length=5, max_length=3000)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=2, max_length=5000)


class QuestionOut(ORM):
    id: int
    text: str
    answer: str | None
    created_at: datetime
    answered_at: datetime | None
    is_mine: bool = False


class AuditOut(ORM):
    id: int
    user_id: int | None
    user_name: str | None = None
    action: str
    entity: str
    entity_id: int | None
    details: str
    created_at: datetime


class StatsOut(BaseModel):
    by_status: dict[str, int]
    tenders_total: int
    bids_total: int
    avg_bids_per_tender: Decimal
    suppliers_approved: int
    suppliers_pending: int
    completed_start_sum: Decimal
    completed_contract_sum: Decimal
    economy: Decimal
    economy_percent: Decimal
