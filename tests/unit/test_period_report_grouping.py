"""Digit grouping in Period System reports."""

import re
from collections.abc import Iterator
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, islice, product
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


def test_period_report_groups_expected_and_actual_row_counts():
    rows = tuple(islice(ten_correct_rows(), 1_200))
    forecast = SystemForecast(
        System(rows, len(rows)),
        (
            TierForecast(10, Fraction(1), 1_010.25, 16_000),
            *(TierForecast(tier, Fraction(0), 0.0, 0) for tier in range(11, 14)),
        ),
        ExactForecast((), [], Decimal(20_000_000)),
        dict.fromkeys((11, 12, 13), Fraction(1)),
    )
    draw = make_draw()
    prizes = PrizeComparison(
        draw.draw_number,
        "1" * 13,
        (TierComparison(10, None, PublishedPrize(Decimal(10_000), 1)),),
    )
    systems = PeriodSystems(Decimal(0), None, 1, min_row_difference=1)
    with patch(
        "stryktips.period_systems.replay_draw",
        return_value=(None, forecast, settle_system(forecast, prizes)),
    ):
        systems.add(draw, prizes)

    report = systems.format("Draw 1")

    total = next(
        line for line in report.splitlines() if line.lstrip().startswith("10–11 ")
    )
    assert re.split(r" {2,}", total.strip())[2:4] == ["1 010.2", "1 200"]


def ten_correct_rows() -> Iterator[str]:
    for misses in combinations(range(13), 3):
        for alternatives in product("X2", repeat=3):
            row = ["1"] * 13
            for position, alternative in zip(misses, alternatives, strict=True):
                row[position] = alternative
            yield "".join(row)
