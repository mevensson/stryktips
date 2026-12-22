"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Odds, SvenskaFolket
from stryktips.system_selection import SystemComparison, compare_systems, select_rows
from tests.builders import make_draw, make_match


def test_equal_coverage_favors_profit_then_stable_order_before_adding_new_results():
    matches = [
        make_match(
            event_number=number,
            odds=Odds(Decimal(3), Decimal(3), Decimal(3)),
            svenska_folket=SvenskaFolket(*map(Decimal, ("99.8", ".1", ".1"))),
        )
        for number in (1, 2)
    ]
    draw = replace(make_draw(matches=matches), sales=Decimal("1000000000"))

    systems = compare_systems(draw, Decimal(0), 2)

    # All eight qualifiers pay on six of nine equally likely results.
    # XX, X2, 2X and 22 earn more from 10–12 than the four containing 1.
    # XX pays on 11, 12, XX, X2, 21, 2X. X2 adds 1X and 22; 22 also adds X1.
    assert isinstance(systems, SystemComparison)
    assert [row.picks for row in systems.profit.rows] == ["XX", "X2"]
    assert [row.picks for row in systems.greedy.rows] == ["XX", "22"]
    assert (systems.profit_probability, systems.greedy_probability) == pytest.approx(
        (8 / 9, 1)
    )


def test_only_the_13_correct_payment_separates_nearly_equal_gains():
    match = make_match(
        odds=Odds(Decimal(9), Decimal("2.000000000000000001"), Decimal(2)),
        svenska_folket=SvenskaFolket(*map(Decimal, ("99.35", ".325", ".325"))),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(1000))

    systems = compare_systems(draw, Decimal(0), 1)

    # Both Rows earn 15 kr for missing 1. Missing X or 2 pays nothing.
    # Only the exact result adds coverage; 2 is slightly likelier than X.
    assert isinstance(systems, SystemComparison)
    assert systems.profit.rows[0].picks == "X"
    assert systems.greedy.rows[0].picks == "2"
    assert systems.greedy_probability == pytest.approx(0.55)


@pytest.mark.parametrize(
    ("odds", "sales"),
    [(None, Decimal(1000)), (Odds(Decimal(3), Decimal(3), Decimal(3)), None)],
)
def test_profit_selection_requires_odds_and_sales(odds, sales):
    match = make_match(
        odds=odds, svenska_folket=SvenskaFolket(*map(Decimal, ("50", "30", "20")))
    )
    draw = replace(make_draw(matches=[match]), sales=sales)

    selection = select_rows(draw, Decimal(0), 1)

    assert selection is None
