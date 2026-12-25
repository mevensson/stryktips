"""Estimated prizes outside the Period Financial Sample."""

import re
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from unittest.mock import patch

from stryktips.models import PublishedPrize
from stryktips.period_systems import PeriodSystems
from stryktips.prize_comparison import PrizeComparison, TierComparison
from stryktips.system_report import settle_system
from stryktips.system_selection import (
    ExactForecast,
    System,
    SystemForecast,
    TierForecast,
)
from tests.builders import make_draw


def test_excluded_estimate_is_explained_without_marking_financial_cells():
    excluded = replace(make_draw(draw_number=4900), sales=Decimal(20_000_000))
    included = replace(make_draw(draw_number=4901), sales=Decimal(20_000_000))
    excluded_prizes = PrizeComparison(
        4900,
        "1" * 13,
        (
            TierComparison(12, None, PublishedPrize(None, 1)),
            TierComparison(13, None, PublishedPrize(Decimal(0), 0)),
        ),
    )
    included_prizes = PrizeComparison(
        4901,
        "1" * 13,
        (TierComparison(13, None, PublishedPrize(Decimal(10), 1)),),
    )
    systems = PeriodSystems(Decimal(0), None, 2)

    def replay(draw, prizes, minimum, max_rows, min_row_difference):
        rows = ("1" * 13, "X" + "1" * 12) if draw.draw_number == 4900 else ("1" * 13,)
        forecast = SystemForecast(
            System(rows, len(rows)),
            tuple(TierForecast(tier, Fraction(0), 0.0, 0) for tier in range(10, 14)),
            ExactForecast((), [], Decimal(20_000_000)),
            dict.fromkeys((11, 12, 13), Fraction(0)),
        )
        return None, forecast, settle_system(forecast, prizes, draw.sales)

    with patch("stryktips.period_systems.replay_draw", side_effect=replay):
        systems.add(excluded, excluded_prizes)
        systems.add(included, included_prizes)
    lines = systems.format("Period 4900–4901").splitlines()

    table = [
        re.split(r" {2,}", line.strip())
        for line in lines
        if line.strip().startswith(("10 ", "11 ", "12 ", "13 ", "10–"))
    ]
    assert (
        "Finances   1 of 2 Systems  |  Stake 1 kr  |  1 estimated prize" in lines,
        "Draw 4900: 12 correct (missing published prize)" in lines,
        [row[-4:] for row in table],
        [line for line in lines if line.startswith("*")],
    ) == (
        True,
        True,
        [
            ["0 kr", "0 kr", "-", "-"],
            ["0 kr", "0 kr", "-", "-"],
            ["0 kr", "0 kr", "-", "-"],
            ["0 kr", "10 kr", "-", "-"],
            ["0 kr", "0 kr", "-1 kr", "-1 kr"],
            ["0 kr", "0 kr", "-1 kr", "-1 kr"],
            ["0 kr", "10 kr", "-1 kr", "+9 kr"],
        ],
        [
            "* Draw 4900: zero published 13-correct winners; sales 20 000 000 kr × "
            "65% × 40% = 5 200 000 kr estimated sole-winner prize. "
            "Excludes jackpot, guarantee and redistribution."
        ],
    )
