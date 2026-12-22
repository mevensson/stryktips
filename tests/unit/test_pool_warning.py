"""Sales cap tier payments and flags identify reductions."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips.models import Draw, DrawResult, Odds, SvenskaFolket
from stryktips.prize_comparison import compare_prizes
from stryktips.system_selection import select_rows
from tests.builders import make_draw, make_match


def test_payout_of_exactly_the_available_pool_does_not_trigger_a_warning():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.9936"), Decimal("0.0064"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(15625))

    selection = select_rows(draw, Decimal(0), 1)

    # 1 / .000064 = 15625, so the 12-correct payout is the entire pool.
    assert selection is not None
    assert not selection.rows[0].above_pool


@pytest.mark.parametrize(
    ("sales", "affected", "profit", "valuation", "prize"),
    [
        (199, True, 0.94025, 43.33225, Fraction(7761, 400)),
        (200, False, 0.95, 43.55, Fraction(39, 2)),
        (201, False, 0.95, 43.55, Fraction(39, 2)),
    ],
)
def test_qualification_warning_compares_payout_to_known_pool(  # noqa: PLR0915
    sales, affected, profit, valuation, prize
):
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.5"), Decimal("0.5"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(sales))

    selection = select_rows(draw, Decimal("0.50"), 1)
    comparison = compare_prizes(_comparison_draw(draw), DrawResult(prizes={}))

    # The 12-correct payout is .0975 / .005 = 19.50, the pool at sales of 200.
    assert selection is not None
    row = selection.rows[0]
    assert (row.picks, row.above_pool) == ("X", affected)
    assert row.profit == pytest.approx(profit)
    assert row.valuation == pytest.approx(valuation)
    tier = next(tier for tier in comparison.tiers if tier.correct == 12)
    assert (tier.estimate, tier.above_pool) == (prize, affected)


@pytest.mark.parametrize(
    ("share", "prize", "qualifies"),
    [("0.65", Fraction(15), True), ("0.6501", Fraction(0), False)],
)
def test_prize_floor_agrees_for_selection_and_comparison(share, prize, qualifies):  # noqa: PLR0915
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(
            Decimal(100) - Decimal(share), Decimal(share), Decimal(0)
        ),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(10000))

    selection = select_rows(draw, Decimal(0), 1)
    comparison = compare_prizes(_comparison_draw(draw), DrawResult(prizes={}))

    # .0975 / .0065 = 15; a larger hit fraction falls below the floor.
    assert selection is not None
    assert bool(selection.rows) is qualifies
    if qualifies:
        row = selection.rows[0]
        assert (row.picks, row.above_pool) == ("X", False)
        assert row.profit == pytest.approx(0.5)
        assert row.valuation == pytest.approx(33.5)
    tier = next(tier for tier in comparison.tiers if tier.correct == 12)
    assert (tier.estimate, tier.above_pool) == (prize, False)


def _comparison_draw(draw: Draw) -> Draw:
    return replace(
        draw,
        matches=[
            *draw.matches,
            *[
                make_match(
                    event_number=n,
                    svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
                )
                for n in range(2, 14)
            ],
        ],
    )


@pytest.mark.parametrize(
    ("minimum", "qualifies"),
    [(Decimal("0.94025"), True), (Decimal("0.94025000000000001"), False)],
)
def test_capped_profit_compares_precisely_to_minimum(minimum, qualifies):
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.5"), Decimal("0.5"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(199))

    selection = select_rows(draw, minimum, 1)

    # X receives .1 * (199 * .0975) - 1 = .94025.
    assert selection is not None
    assert any(row.picks == "X" for row in selection.rows) is qualifies
