"""Sales cap tier payments at available tier pools."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips.models import Draw, DrawResult, Odds, SvenskaFolket
from stryktips.prize_comparison import compare_prizes, resolved_prizes
from stryktips.prize_model import apply_prize_floor, tier_pool
from stryktips.system_selection import select_system
from tests.builders import make_draw, make_match


def test_exact_pool_at_prize_floor_is_payable():
    pool = tier_pool(13, Fraction(750, 13))

    payout = apply_prize_floor(pool)

    assert payout == Fraction(15)


def test_resolved_prizes_preserves_outcome_and_published_prizes_without_estimates():
    draw = _comparison_draw(
        make_draw(
            matches=[
                make_match(
                    svenska_folket=SvenskaFolket(Decimal(50), Decimal(25), Decimal(25))
                )
            ]
        )
    )
    result = DrawResult(prizes={})

    resolved = resolved_prizes(draw, result)
    comparison = compare_prizes(draw, result)

    assert (
        resolved.outcome,
        tuple((t.correct, t.published) for t in resolved.tiers),
    ) == (
        comparison.outcome,
        tuple((t.correct, t.published) for t in comparison.tiers),
    )
    assert all(t.estimate is None for t in resolved.tiers)


def test_payout_of_exactly_the_available_pool():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.9936"), Decimal("0.0064"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(15625))

    selection = select_system(draw, Decimal(0), max_rows=1, min_row_difference=1)

    # 1 / .000064 = 15625, so the 12-correct payout is the entire pool.
    assert selection is not None
    assert selection.rows[0].profit == pytest.approx(151.34375)


@pytest.mark.parametrize(
    ("sales", "profit", "valuation", "prize"),
    [
        (199, 0.94025, 43.33225, Fraction(7761, 400)),
        (200, 0.95, 43.55, Fraction(39, 2)),
        (201, 0.95, 43.55, Fraction(39, 2)),
    ],
)
def test_qualification_compares_payout_to_known_pool(  # noqa: PLR0915
    sales, profit, valuation, prize
):
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.5"), Decimal("0.5"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(sales))

    selection = select_system(draw, Decimal("0.50"), max_rows=1, min_row_difference=1)
    comparison = compare_prizes(_comparison_draw(draw), DrawResult(prizes={}))

    # The 12-correct payout is .0975 / .005 = 19.50, the pool at sales of 200.
    assert selection is not None
    row = selection.rows[0]
    assert row.picks == "X"
    assert row.profit == pytest.approx(profit)
    assert row.valuation == pytest.approx(valuation)
    tier = next(tier for tier in comparison.tiers if tier.correct == 12)
    assert tier.estimate == prize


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

    selection = select_system(draw, Decimal(0), max_rows=1, min_row_difference=1)
    comparison = compare_prizes(_comparison_draw(draw), DrawResult(prizes={}))

    # .0975 / .0065 = 15; a larger hit fraction falls below the floor.
    assert selection is not None
    assert bool(selection.rows) is qualifies
    if qualifies:
        row = selection.rows[0]
        assert row.picks == "X"
        assert row.profit == pytest.approx(0.5)
        assert row.valuation == pytest.approx(33.5)
    tier = next(tier for tier in comparison.tiers if tier.correct == 12)
    assert tier.estimate == prize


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

    selection = select_system(draw, minimum, max_rows=1, min_row_difference=1)

    # X receives .1 * (199 * .0975) - 1 = .94025.
    assert selection is not None
    assert any(row.picks == "X" for row in selection.rows) is qualifies
