"""Оценка заявок по методике ПП РФ № 2604, пункты 9 и 20.

При отрицательном ценовом балле пересчитывается весь набор заявок.
Баллы по критериям и итог округляются до сотых ROUND_HALF_UP.
При равенстве итогов выше ставится раньше поданная заявка.
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

HUNDRED = Decimal(100)


@dataclass
class CriterionInput:
    id: int
    kind: str      # price | min_best | max_best | quality
    weight: Decimal


@dataclass
class BidInput:
    id: int
    price: Decimal
    submitted_at: datetime
    values: dict[int, Decimal] = field(default_factory=dict)        # criterion_id -> значение
    quality: dict[int, list[Decimal]] = field(default_factory=dict)  # criterion_id -> баллы членов


@dataclass
class BidResult:
    bid_id: int
    scores: dict[int, Decimal]  # criterion_id -> балл 0..100
    total: Decimal
    rank: int = 0


def _q(x: Decimal) -> Decimal:
    """Округление до сотых с ROUND_HALF_UP."""
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def price_scores(prices: dict[int, Decimal], start_price: Decimal) -> dict[int, Decimal]:
    """Баллы по критерию «цена» (п. 9 а) и 9 б) Положения № 2604)."""
    best = min(prices.values())
    scores = {bid: HUNDRED - (p - best) / best * HUNDRED for bid, p in prices.items()}
    if any(s < 0 for s in scores.values()):
        if start_price == best:
            return {bid: HUNDRED for bid in prices}
        scores = {bid: (start_price - p) * HUNDRED / (start_price - best) for bid, p in prices.items()}
    return scores


def quantity_scores(values: dict[int, Decimal], lower_is_better: bool) -> dict[int, Decimal]:
    """Баллы по количественному показателю (п. 20 а) и 20 б) Положения № 2604).

    Если все заявки предложили одинаковое значение, знаменатель равен нулю;
    в этом случае все заявки получают 100 баллов (правило данного сервиса).
    """
    x_max, x_min = max(values.values()), min(values.values())
    if x_max == x_min:
        return {bid: HUNDRED for bid in values}
    if lower_is_better:
        return {bid: (x_max - x) * HUNDRED / (x_max - x_min) for bid, x in values.items()}
    return {bid: (x - x_min) * HUNDRED / (x_max - x_min) for bid, x in values.items()}


def quality_score(member_scores: list[Decimal]) -> Decimal:
    """Среднее арифметическое баллов членов комиссии (0, если оценок нет)."""
    if not member_scores:
        return Decimal(0)
    return sum(member_scores) / len(member_scores)


def rank_bids(
    criteria: list[CriterionInput], bids: list[BidInput], start_price: Decimal
) -> list[BidResult]:
    """Рассчитывает баллы и итоговые рейтинги допущенных заявок."""
    if not bids:
        return []

    per_bid: dict[int, dict[int, Decimal]] = {b.id: {} for b in bids}
    for c in criteria:
        if c.kind == "price":
            part = price_scores({b.id: b.price for b in bids}, start_price)
        elif c.kind in ("min_best", "max_best"):
            part = quantity_scores(
                {b.id: b.values.get(c.id, Decimal(0)) for b in bids},
                lower_is_better=(c.kind == "min_best"),
            )
        else:
            part = {b.id: quality_score(b.quality.get(c.id, [])) for b in bids}
        for bid_id, score in part.items():
            per_bid[bid_id][c.id] = _q(score)

    results = []
    for b in bids:
        total = sum(
            (per_bid[b.id][c.id] * c.weight / HUNDRED for c in criteria), Decimal(0)
        )
        results.append(BidResult(bid_id=b.id, scores=per_bid[b.id], total=_q(total)))

    submitted = {b.id: b.submitted_at for b in bids}
    results.sort(key=lambda r: (-r.total, submitted[r.bid_id]))
    for i, r in enumerate(results, start=1):
        r.rank = i
    return results
