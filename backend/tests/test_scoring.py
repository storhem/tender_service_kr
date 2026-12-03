from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

from app.services.inn import is_valid_inn
from app.services.scoring import (
    BidInput,
    CriterionInput,
    price_scores,
    quality_score,
    quantity_scores,
    rank_bids,
)

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def test_price_formula_basic():
    # БЦi = 100 − (Цi − Цл)/Цл × 100: лучшая цена 1600, оцениваемая 1900
    s = price_scores({1: D(1600), 2: D(1900)}, start_price=D(2000))
    assert s[1] == D(100)
    assert s[2] == D("81.25")


def test_price_formula_negative_switches_to_start_price():
    # Цена второй заявки больше удвоенного минимума: пересчитываем весь набор.
    s = price_scores({1: D(1000), 2: D(2500)}, start_price=D(3000))
    assert s[1] == D(100)
    assert s[2] == D(25)  # (3000 − 2500) × 100 / (3000 − 1000)


def test_quantity_min_and_max_best():
    lower = quantity_scores({1: D(10), 2: D(20), 3: D(30)}, lower_is_better=True)
    assert (lower[1], lower[2], lower[3]) == (D(100), D(50), D(0))
    higher = quantity_scores({1: D(12), 2: D(24), 3: D(36)}, lower_is_better=False)
    assert (higher[1], higher[2], higher[3]) == (D(0), D(50), D(100))


def test_quantity_all_equal_gives_100():
    assert quantity_scores({1: D(5), 2: D(5)}, lower_is_better=True) == {1: D(100), 2: D(100)}


def test_quality_average():
    assert quality_score([D(80), D(90), D(100)]) == D(90)
    assert quality_score([]) == D(0)


def test_rank_bids_weighted_total_and_order():
    criteria = [CriterionInput(1, "price", D(60)), CriterionInput(2, "min_best", D(20)),
                CriterionInput(3, "max_best", D(10)), CriterionInput(4, "quality", D(10))]
    bids = [
        BidInput(10, D(900000), T0, {2: D(30), 3: D(12)}, {4: [D(70), D(80)]}),
        BidInput(20, D(950000), T0, {2: D(10), 3: D(36)}, {4: [D(90), D(90)]}),
    ]
    res = rank_bids(criteria, bids, start_price=D(1000000))
    # Заявка 20: цена 100−(950−900)/900×100=94.44; срок 100; гарантия 100; качество 90
    # итог = 94.44×0.6 + 100×0.2 + 100×0.1 + 90×0.1 = 95.66
    assert res[0].bid_id == 20 and res[0].total == D("95.66") and res[0].rank == 1
    # Заявка 10: 100×0.6 + 0 + 0 + 75×0.1 = 67.50
    assert res[1].bid_id == 10 and res[1].total == D("67.50") and res[1].rank == 2


def test_rank_tie_earlier_submission_wins():
    criteria = [CriterionInput(1, "price", D(100))]
    bids = [BidInput(1, D(500), T0 + timedelta(hours=1)), BidInput(2, D(500), T0)]
    res = rank_bids(criteria, bids, D(1000))
    assert [r.bid_id for r in res] == [2, 1]


def test_rank_empty():
    assert rank_bids([CriterionInput(1, "price", D(100))], [], D(1)) == []


def test_inn_validation():
    assert is_valid_inn("7707083893")        # корректный ИНН организации
    assert not is_valid_inn("7707083894")    # неверная контрольная цифра
    assert not is_valid_inn("12345")         # неверная длина
    assert not is_valid_inn("77070838AB")    # недопустимые символы
    assert is_valid_inn("500100732259")      # корректный 12-значный ИНН
    assert not is_valid_inn("500100732258")
