"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips.models import Odds, SvenskaFolket
from stryktips.system_selection import select_system
from tests.builders import make_draw, make_match
from tests.unit.qualification_examples import (
    close_profits_draw,
    exact_minimum_draw,
    zero_profit_draw,
)


def symmetric_five_match_draw():
    shares = SvenskaFolket(Decimal(1), Decimal(1), Decimal(98))
    odds = Odds(Decimal(3), Decimal(3), Decimal(3))
    return replace(
        make_draw(
            matches=[
                make_match(event_number=number, odds=odds, svenska_folket=shares)
                for number in range(1, 6)
            ]
        ),
        sales=Decimal("1000000000"),
    )


def symmetric_thirteen_match_draw():
    shares = SvenskaFolket(Decimal(25), Decimal(25), Decimal(50))
    odds = Odds(Decimal(3), Decimal(3), Decimal(3))
    return replace(
        make_draw(
            matches=[
                make_match(event_number=number, odds=odds, svenska_folket=shares)
                for number in range(1, 14)
            ]
        ),
        sales=Decimal(10**9),
    )


@pytest.mark.parametrize(
    ("draw_factory", "minimum", "settings", "expected", "qualifying_count"),
    [
        (
            symmetric_five_match_draw,
            "40000",
            {},
            ["11111", "11XXX", "XX11X", "XXXX1"],
            32,
        ),
        (
            symmetric_five_match_draw,
            "40000",
            {"min_row_difference": 5},
            ["11111", "XXXXX"],
            32,
        ),
        (
            symmetric_five_match_draw,
            "40000",
            {"min_row_difference": 1, "max_rows": 3},
            ["11111", "1111X", "111X1"],
            32,
        ),
        (
            symmetric_five_match_draw,
            "40000",
            {"min_row_difference": 13, "max_rows": 3},
            ["11111"],
            32,
        ),
        (
            symmetric_thirteen_match_draw,
            "2.99",
            {"min_row_difference": 13},
            ["1" * 13, "X" * 13],
            8192,
        ),
        (
            symmetric_five_match_draw,
            "40000",
            {"max_rows": 2},
            ["11111", "11XXX"],
            32,
        ),
        (
            symmetric_five_match_draw,
            "40000",
            {"min_row_difference": 5, "max_rows": 1},
            ["11111"],
            32,
        ),
        (
            exact_minimum_draw,
            "0.50",
            {"min_row_difference": 1},
            ["XX", "X2", "2X", "22"],
            4,
        ),
    ],
    ids=[
        "default-three",
        "exact-boundary",
        "one-capped",
        "thirteen-exhausted",
        "uncapped",
        "default-capped",
        "five-capped",
        "exact-minimum",
    ],
)
def test_select_system_returns_ranked_rows_with_pairwise_difference(
    draw_factory, minimum, settings, expected, qualifying_count
):
    # Equal odds and equal public shares make all 1/X Rows tie for the top
    # profit; 40000 excludes Rows containing 2. In 1/X lexicographic order,
    # greedy distance 3 accepts 11111, 11XXX, XX11X, XXXX1. In particular,
    # XXXXX is distance 5 from the first but only 2 from the second.
    draw = draw_factory()

    selection = select_system(draw, Decimal(minimum), **settings)

    assert selection is not None
    assert [row.picks for row in selection.rows] == expected
    assert selection.qualifying_count == qualifying_count


@pytest.mark.parametrize(
    ("draw_factory", "minimum", "expected"),
    [
        (exact_minimum_draw, "0.50", ["XX", "X2", "2X", "22"]),
        (zero_profit_draw, "0", []),
        (close_profits_draw, "0", ["XX", "X2", "2X", "22", "1X", "12", "X1", "21"]),
    ],
)
def test_select_system_returns_all_qualifying_rows_in_profit_order(
    draw_factory, minimum, expected
):
    selection = select_system(draw_factory(), Decimal(minimum), min_row_difference=1)

    assert selection is not None
    assert [row.picks for row in selection.rows] == expected
    assert selection.qualifying_count == len(expected)


def test_select_system_keeps_profit_order_near_qualification_cutoff():
    odds = Odds(Decimal(2), Decimal(4), Decimal(4))
    shares = SvenskaFolket(Decimal("99.8"), Decimal("0.1"), Decimal("0.1"))
    draw = replace(
        make_draw(
            matches=[
                make_match(event_number=number, odds=odds, svenska_folket=shares)
                for number in range(1, 4)
            ]
        ),
        sales=Decimal("1000000000"),
    )

    baseline = select_system(draw, Decimal(0), min_row_difference=1, max_rows=21)
    near_cutoff = select_system(
        draw, Decimal("23.8459694924142"), min_row_difference=1, max_rows=21
    )

    assert baseline is not None
    assert near_cutoff is not None
    assert baseline.qualifying_count == near_cutoff.qualifying_count == 26
    assert [row.picks for row in baseline.rows] == [
        row.picks for row in near_cutoff.rows
    ]


def test_select_system_preserves_exact_profit_at_minimum():
    selection = select_system(
        exact_minimum_draw(), Decimal("0.50"), min_row_difference=1
    )

    assert selection is not None
    assert all(row.profit == Fraction(1, 2) for row in selection.rows)
    assert all(isinstance(row.profit, Fraction) for row in selection.rows)


def test_select_system_returns_unrounded_positive_profit_near_zero():
    home_odds = Decimal("14.99999999999999999999")
    draw = zero_profit_draw(home_odds)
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
    ("setting", "value"),
    [
        ("max_rows", -1),
        ("max_rows", 0),
        ("max_rows", 1.5),
        ("min_row_difference", 0),
        ("min_row_difference", 14),
        ("min_row_difference", 5.5),
        ("minimum", Decimal("-0.01")),
        ("minimum", Decimal("NaN")),
        ("minimum", Decimal("sNaN")),
        ("minimum", Decimal("Infinity")),
        ("minimum", Decimal("-Infinity")),
    ],
)
def test_select_system_rejects_invalid_settings(setting, value):
    draw = exact_minimum_draw()
    settings = {"minimum": Decimal(0), setting: value}

    with pytest.raises(ValueError, match=setting):
        select_system(draw, **settings)


@pytest.mark.parametrize(
    "draw",
    [
        replace(
            make_draw(matches=[make_match(odds=None)]), sales=Decimal("1000000000")
        ),
        make_draw(matches=[make_match()]),
        replace(
            make_draw(matches=[make_match(svenska_folket=None)]),
            sales=Decimal("1000000000"),
        ),
    ],
    ids=["missing-odds", "missing-sales", "missing-public-shares"],
)
def test_select_system_is_unavailable_with_missing_inputs(draw):
    selection = select_system(draw, Decimal(0), min_row_difference=1)

    assert selection is None
