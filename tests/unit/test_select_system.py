"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips.models import Odds
from stryktips.system_selection import select_system
from tests.builders import make_draw, make_match
from tests.unit.qualification_examples import (
    close_profits_draw,
    exact_minimum_draw,
    zero_profit_draw,
)


@pytest.mark.parametrize(
    ("draw_factory", "minimum", "expected"),
    [
        (exact_minimum_draw, "0.50", ["XX", "X2", "2X", "22"]),
        (zero_profit_draw, "0", []),
        (close_profits_draw, "0", ["22", "X2", "2X", "XX", "1X", "X1", "12", "21"]),
    ],
)
def test_select_system_returns_all_qualifying_rows_in_profit_order(
    draw_factory, minimum, expected
):
    selection = select_system(draw_factory(), Decimal(minimum), min_row_difference=1)

    assert selection is not None
    assert [row.picks for row in selection.rows] == expected
    assert selection.qualifying_count == len(expected)


def test_select_system_preserves_exact_profit_at_minimum():
    selection = select_system(
        exact_minimum_draw(), Decimal("0.50"), min_row_difference=1
    )

    assert selection is not None
    assert all(row.profit == Fraction(1, 2) for row in selection.rows)
    assert all(isinstance(row.profit, Fraction) for row in selection.rows)


def test_select_system_returns_unrounded_positive_profit_near_zero():
    draw = zero_profit_draw()
    home_odds = Decimal("14.99999999999999999999")
    match = draw.matches[0]
    draw.matches[0] = make_match(
        odds=Odds(home_odds, Decimal("1.25"), Decimal("7.5")),
        svenska_folket=match.svenska_folket,
    )
    home_weight = 1 / Fraction(home_odds)
    home_probability = home_weight / (
        home_weight + 1 / Fraction("1.25") + 1 / Fraction("7.5")
    )
    expected_profit = Fraction(15) * home_probability - 1

    selection = select_system(draw, Decimal(0), min_row_difference=1)

    assert selection is not None
    assert [(row.picks, row.profit) for row in selection.rows] == [
        ("X", expected_profit),
        ("2", expected_profit),
    ]


@pytest.mark.parametrize(
    "draw",
    [
        replace(
            make_draw(matches=[make_match(odds=None)]), sales=Decimal("1000000000")
        ),
        make_draw(matches=[make_match()]),
    ],
    ids=["missing-odds", "missing-sales"],
)
def test_select_system_is_unavailable_with_missing_inputs(draw):
    selection = select_system(draw, Decimal(0), min_row_difference=1)

    assert selection is None
