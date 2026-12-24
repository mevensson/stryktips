"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips.models import Odds, SvenskaFolket
from stryktips.system_selection import (
    forecast_system,
    select_rows,
)
from tests.builders import make_draw, make_match


def test_payment_probability_counts_overlapping_paying_tiers_once():
    matches = [
        make_match(
            event_number=number,
            odds=Odds(Decimal(3), Decimal(3), Decimal(3)),
            svenska_folket=SvenskaFolket(*map(Decimal, ("99.8", ".1", ".1"))),
        )
        for number in (1, 2)
    ]
    draw = replace(make_draw(matches=matches), sales=Decimal(1000))

    forecast = forecast_system(draw, Decimal(0), 2, min_row_difference=1)

    assert forecast is not None
    assert forecast.payout_probability == Fraction(8, 9)


def test_selected_system_forecasts_exact_tier_hits_and_gross():
    matches = [
        make_match(
            event_number=number,
            odds=Odds(Decimal(3), Decimal(3), Decimal(3)),
            svenska_folket=SvenskaFolket(*map(Decimal, ("99.8", ".1", ".1"))),
        )
        for number in (1, 2)
    ]
    draw = replace(make_draw(matches=matches), sales=Decimal(1000))

    forecast = forecast_system(draw, Decimal(0), 2, min_row_difference=1)

    assert forecast is not None
    assert [
        value for tier in forecast.selection.tier_forecasts for value in tier
    ] == pytest.approx(
        [
            10,
            0,
            0,
            0,
            11,
            6 / 9,
            8 / 9,
            34.684017350684,
            12,
            7 / 9,
            8 / 9,
            21.688355021688,
            13,
            2 / 9,
            2 / 9,
            520 / 9,
        ]
    )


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
