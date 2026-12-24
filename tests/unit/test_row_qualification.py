"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Draw, Odds, SvenskaFolket
from stryktips.system_selection import select_system
from tests.builders import make_draw, make_match
from tests.unit.qualification_examples import (
    close_profits_draw,
    exact_minimum_draw,
    zero_profit_draw,
)


@pytest.mark.parametrize(
    ("draw_factory", "minimum", "expected_count"),
    [
        (exact_minimum_draw, "0.50", 4),
        (exact_minimum_draw, "0.50000000000000000001", 0),
        (zero_profit_draw, "0", 0),
    ],
)
def test_qualification_requires_positive_profit_at_least_minimum(
    draw_factory, minimum, expected_count
):
    draw = draw_factory()

    selection = select_system(draw, Decimal(minimum), max_rows=1, min_row_difference=1)

    assert selection is not None
    assert selection.qualifying_count == expected_count


def test_distinct_exact_profits_with_identical_float_values_rank_by_profit():
    draw = close_profits_draw()

    selection = select_system(draw, Decimal(0), max_rows=1, min_row_difference=1)

    # X is slightly more likely than 2. Both have the same public share.
    # For 22, the paying 11-correct results include 1X and X1 instead of 12
    # and 21. The paying 12-correct results X2 and 2X have the same weights.
    assert selection is not None
    assert selection.rows[0].picks == "22"


def test_full_valuation_rounds_the_exact_half_cent_including_13():
    # Probabilities 800/8000, 6403/8000 and 797/8000.
    odds = Odds(Decimal(6403 * 797), Decimal(800 * 797), Decimal(800 * 6403))
    match = make_match(
        odds=odds,
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )

    draw = replace(make_draw(matches=[match]), sales=Decimal("1000000000"))
    selection = select_system(draw, Decimal(0), max_rows=1, min_row_difference=1)

    # 1.50 for 12 plus 40 * 6403/8000 for 13 is exactly 33.515.
    assert selection is not None
    row = selection.rows[0]
    assert (row.picks, f"{row.profit:.2f}", f"{row.valuation:.2f}") == (
        "X",
        "0.50",
        "33.52",
    )


def test_13_only_cap_displays_exact_half_even_valuation():
    match = make_match(
        odds=Odds(Decimal(455), Decimal(56), Decimal(520)),
        svenska_folket=SvenskaFolket(
            Decimal("99.35"), Decimal("0.000001"), Decimal("0.649999")
        ),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(5000052))

    selection = select_system(draw, Decimal("0.50"), max_rows=1, min_row_difference=1)

    assert selection is not None
    row = selection.rows[0]
    assert (row.picks, f"{row.profit:.2f}", f"{row.valuation:.2f}") == (
        "X",
        "0.50",
        "1056262.48",
    )


def test_cap_below_floor_prevents_qualification():
    draw = replace(_draw(), sales=Decimal(10))

    selection = select_system(draw, Decimal("0.50"), max_rows=2, min_row_difference=1)

    # The 12-correct pool is .975 kr, below the 15 kr floor.
    assert selection is not None
    assert selection.rows == ()


def test_unpriceable_13_correct_is_displayed_as_na():
    draw = _draw()

    selection = select_system(draw, Decimal("0.50"), max_rows=2, min_row_difference=1)

    assert selection is not None
    assert [(row.picks, row.valuation) for row in selection.rows] == [
        ("X", pytest.approx(33.5)),
        ("2", None),
    ]


def test_exact_half_cent_profit_at_minimum_displays_rounded_up():
    match = make_match(
        odds=Odds(Decimal(2797), Decimal(406), Decimal(406)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal("1000000000"))

    selection = select_system(draw, Decimal("0.015"), max_rows=1, min_row_difference=1)

    # A home result has probability 203/3000 and pays 15 kr for 12 hits.
    assert selection is not None
    assert (selection.rows[0].picks, f"{selection.rows[0].profit:.2f}") == ("X", "0.02")


@pytest.mark.parametrize(
    ("minimum", "count", "available"), [("0.51", 1, 0), ("0", 3, 2)]
)
def test_selection_uses_available_rows_without_credit_for_13(minimum, count, available):
    draw = _draw()

    selection = select_system(
        draw, Decimal(minimum), max_rows=count, min_row_difference=1
    )

    assert selection is not None
    assert len(selection.rows) == available


def test_unpriceable_11_correct_prevents_qualification_despite_12_correct_profit():
    first = make_match(
        odds=Odds(Decimal("1.25"), Decimal(10), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    match = make_match(
        event_number=2,
        svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
    )

    draw = replace(make_draw(matches=[first, match]), sales=Decimal("1000000000"))
    selection = select_system(draw, Decimal(0), max_rows=1, min_row_difference=1)

    assert selection is not None
    assert selection.qualifying_count == 1
    assert [row.picks for row in selection.rows] == ["X1"]


def test_selection_requires_public_shares_even_when_odds_are_available():
    draw = make_draw(matches=[make_match(svenska_folket=None)])

    selection = select_system(draw, Decimal(0), max_rows=1, min_row_difference=1)

    assert selection is None


def test_tied_single_one_rows_are_ranked_in_1x2_order():
    shares = SvenskaFolket(Decimal(70), Decimal(15), Decimal(15))
    draw = replace(
        make_draw(
            matches=[
                make_match(event_number=number, svenska_folket=shares)
                for number in range(1, 14)
            ]
        ),
        sales=Decimal("1000000000"),
    )

    selection = select_system(draw, Decimal(0), max_rows=8193, min_row_difference=1)

    assert selection is not None
    assert next(row.picks for row in selection.rows if row.picks.count("1") == 1) == (
        "1XXXXXXXXXXXX"
    )


def _draw() -> Draw:
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    return replace(make_draw(matches=[match]), sales=Decimal("1000000000"))
