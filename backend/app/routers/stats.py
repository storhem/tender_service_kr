from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.database import get_db
from app.models import AccreditationStatus, Bid, BidStatus, Organization, Role, Tender, TenderStatus, User
from app.schemas import StatsOut
from app.services.lifecycle import refresh_expired

router = APIRouter(prefix="/api/stats", tags=["Статистика"])


@router.get("", response_model=StatsOut)
async def stats(db: AsyncSession = Depends(get_db), _: User = Depends(require_roles(Role.ADMIN, Role.ORGANIZER))):
    await refresh_expired(db)
    by_status = dict((await db.execute(select(Tender.status, func.count()).group_by(Tender.status))).all())
    published = sum(v for k, v in by_status.items() if k != TenderStatus.DRAFT)
    bids_total = (await db.execute(select(func.count()).select_from(Bid)
                                   .where(Bid.status != BidStatus.WITHDRAWN))).scalar_one()
    orgs = dict((await db.execute(select(Organization.status, func.count())
                                  .group_by(Organization.status))).all())

    # Экономия = НМЦ − цена договора (цена заявки победителя) по завершённым процедурам
    start_sum, contract_sum = (await db.execute(
        select(func.coalesce(func.sum(Tender.start_price), 0), func.coalesce(func.sum(Bid.price), 0))
        .join(Bid, Bid.id == Tender.winner_bid_id)
        .where(Tender.status == TenderStatus.COMPLETED)
    )).one()
    start_sum, contract_sum = Decimal(start_sum), Decimal(contract_sum)
    economy = start_sum - contract_sum
    return StatsOut(
        by_status={s.value: by_status.get(s, 0) for s in TenderStatus},
        tenders_total=sum(by_status.values()),
        bids_total=bids_total,
        avg_bids_per_tender=(Decimal(bids_total) / published).quantize(Decimal("0.01")) if published else Decimal(0),
        suppliers_approved=orgs.get(AccreditationStatus.APPROVED, 0),
        suppliers_pending=orgs.get(AccreditationStatus.PENDING, 0),
        completed_start_sum=start_sum,
        completed_contract_sum=contract_sum,
        economy=economy,
        economy_percent=(economy / start_sum * 100).quantize(Decimal("0.01")) if start_sum else Decimal(0),
    )
