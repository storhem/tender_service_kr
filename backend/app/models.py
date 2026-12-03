import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _enum(cls: type[enum.Enum]) -> Enum:
    """Перечисление хранится в БД как строка (VARCHAR), а не как тип PostgreSQL."""
    return Enum(cls, native_enum=False, length=20, values_callable=lambda e: [x.value for x in e])


# Перечисления
class Role(str, enum.Enum):
    ADMIN = "admin"
    ORGANIZER = "organizer"
    COMMISSION = "commission"
    SUPPLIER = "supplier"


class AccreditationStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ProcedureType(str, enum.Enum):
    QUOTATION = "quotation"  # запрос котировок: победитель — наименьшая цена
    PROPOSAL = "proposal"    # запрос предложений: оценка по нескольким критериям


class AccessType(str, enum.Enum):
    OPEN = "open"      # может участвовать любой аккредитованный поставщик
    CLOSED = "closed"  # участвуют только приглашённые поставщики


class TenderStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    EVALUATION = "evaluation"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CriterionKind(str, enum.Enum):
    PRICE = "price"        # цена договора (лучшее — наименьшее значение)
    MIN_BEST = "min_best"  # количественный, лучшее — наименьшее (например, срок поставки)
    MAX_BEST = "max_best"  # количественный, лучшее — наибольшее (например, гарантия)
    QUALITY = "quality"    # качественный, оценивается членами комиссии в баллах


class BidStatus(str, enum.Enum):
    SUBMITTED = "submitted"
    WITHDRAWN = "withdrawn"
    ADMITTED = "admitted"
    REJECTED = "rejected"


# Пользователи и организации
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    organization: Mapped["Organization | None"] = relationship(back_populates="owner", uselist=False)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    inn: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    address: Mapped[str] = mapped_column(String(500), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    status: Mapped[AccreditationStatus] = mapped_column(
        _enum(AccreditationStatus), default=AccreditationStatus.PENDING
    )
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    owner: Mapped[User] = relationship(back_populates="organization")


# Тендеры
class Tender(Base):
    __tablename__ = "tenders"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Регистрационный номер присваивается сразу после вставки (по id), до этого NULL
    number: Mapped[str | None] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100), default="")
    procedure_type: Mapped[ProcedureType] = mapped_column(_enum(ProcedureType))
    access_type: Mapped[AccessType] = mapped_column(_enum(AccessType), default=AccessType.OPEN)
    start_price: Mapped[Decimal] = mapped_column(Numeric(15, 2))  # начальная (максимальная) цена
    delivery_place: Mapped[str] = mapped_column(String(300), default="")
    delivery_terms: Mapped[str] = mapped_column(Text, default="")
    bids_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[TenderStatus] = mapped_column(_enum(TenderStatus), default=TenderStatus.DRAFT, index=True)
    organizer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    winner_bid_id: Mapped[int | None] = mapped_column(
        ForeignKey("bids.id", use_alter=True, name="fk_tenders_winner_bid")
    )
    status_reason: Mapped[str | None] = mapped_column(String(500))  # причина отмены/несостоявшихся
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organizer: Mapped[User] = relationship(foreign_keys=[organizer_id])
    criteria: Mapped[list["Criterion"]] = relationship(
        back_populates="tender", cascade="all, delete-orphan", order_by="Criterion.id"
    )
    commission: Mapped[list["CommissionMember"]] = relationship(cascade="all, delete-orphan")
    invitations: Mapped[list["Invitation"]] = relationship(cascade="all, delete-orphan")
    bids: Mapped[list["Bid"]] = relationship(
        back_populates="tender", foreign_keys="Bid.tender_id", cascade="all, delete-orphan"
    )


class Criterion(Base):
    __tablename__ = "tender_criteria"

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[CriterionKind] = mapped_column(_enum(CriterionKind))
    weight: Mapped[Decimal] = mapped_column(Numeric(5, 2))  # значимость критерия, %
    unit: Mapped[str] = mapped_column(String(50), default="")

    tender: Mapped[Tender] = relationship(back_populates="criteria")


class CommissionMember(Base):
    __tablename__ = "commission_members"
    __table_args__ = (UniqueConstraint("tender_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    user: Mapped[User] = relationship()


class Invitation(Base):
    __tablename__ = "tender_invitations"
    __table_args__ = (UniqueConstraint("tender_id", "organization_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))

    organization: Mapped[Organization] = relationship()


# Заявки и оценка
class Bid(Base):
    __tablename__ = "bids"
    __table_args__ = (UniqueConstraint("tender_id", "organization_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    price: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    comment: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[BidStatus] = mapped_column(_enum(BidStatus), default=BidStatus.SUBMITTED)
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    rank: Mapped[int | None] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tender: Mapped[Tender] = relationship(back_populates="bids", foreign_keys=[tender_id])
    organization: Mapped[Organization] = relationship()
    values: Mapped[list["BidValue"]] = relationship(cascade="all, delete-orphan")


class BidValue(Base):
    """Значение заявки по количественному критерию (срок, гарантия и т.п.)."""

    __tablename__ = "bid_values"
    __table_args__ = (UniqueConstraint("bid_id", "criterion_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bid_id: Mapped[int] = mapped_column(ForeignKey("bids.id", ondelete="CASCADE"))
    criterion_id: Mapped[int] = mapped_column(ForeignKey("tender_criteria.id", ondelete="CASCADE"))
    value: Mapped[Decimal] = mapped_column(Numeric(15, 2))


class Evaluation(Base):
    """Балл члена комиссии по качественному критерию для конкретной заявки."""

    __tablename__ = "evaluations"
    __table_args__ = (UniqueConstraint("bid_id", "criterion_id", "member_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bid_id: Mapped[int] = mapped_column(ForeignKey("bids.id", ondelete="CASCADE"))
    criterion_id: Mapped[int] = mapped_column(ForeignKey("tender_criteria.id", ondelete="CASCADE"))
    member_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    comment: Mapped[str] = mapped_column(String(500), default="")


# Разъяснения, файлы, журнал
class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int | None] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    bid_id: Mapped[int | None] = mapped_column(ForeignKey("bids.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50), index=True)
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User | None] = relationship()
