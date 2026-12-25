"""Period System reporting and forecast aggregation."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips.models import Odds, PublishedPrize, SvenskaFolket
from stryktips.period_systems import CorrectRowObservation, PeriodSystems, replay_draw
from stryktips.prize_comparison import PrizeComparison, TierComparison
from tests.builders import make_draw, make_match


def test_replay_observes_nonqualifying_correct_row_when_system_abstains():
    match = make_match(
        svenska_folket=SvenskaFolket(Decimal(34), Decimal(33), Decimal(33))
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(0))
    prizes = PrizeComparison(draw.draw_number, "1", ())

    observation, forecast, report = replay_draw(draw, prizes, Decimal(0), 1, 1)

    assert (
        observation,
        forecast != "unavailable" and forecast.system.rows,
        report,
    ) == (
        CorrectRowObservation(Fraction(-1), False),
        (),
        None,
    )


def test_report_includes_required_heading_and_system_summary():
    systems = PeriodSystems(Decimal(0), 1, 0)

    report = systems.format("Period 1–2")

    assert report.splitlines()[:7] == [
        "Period 1–2",
        "Minimum profit: 0 kr",
        "Minimum Row Difference: 3",
        "Maximum Rows: 1",
        "Systems: 0 / 0 Draws",
        "Skipped Draws: 0",
        "Selected Rows: 0; total stake: 0 kr",
    ]


@pytest.mark.parametrize(
    ("sales", "odds", "tier_gross", "total"),
    [
        ("170", ("10", "1.25", "10"), "3", ["3", "0", "+1", "-2"]),
        ("380", ("9", "5", "9"), "20", ["20", "0", "+18", "-2"]),
    ],
)
def test_period_forecast_rounds_to_whole_kr_after_aggregation(
    sales, odds, tier_gross, total
):
    match = make_match(
        odds=Odds(*(Decimal(value) for value in odds)),
        svenska_folket=SvenskaFolket(Decimal("99.9"), Decimal(".05"), Decimal(".05")),
    )
    systems = PeriodSystems(Decimal(0), 1, 2)
    tiers = tuple(
        TierComparison(correct, None, PublishedPrize(Decimal(10), 1))
        for correct in range(10, 14)
    )
    draws = [
        replace(make_draw(draw_number=n, matches=[match]), sales=Decimal(sales))
        for n in (1, 2)
    ]

    for draw in draws:
        systems.add(draw, PrizeComparison(draw.draw_number, "1", tiers))
    lines = systems.format("Period 1–2").splitlines()

    # The home result contributes the capped 12-correct prize at probability .1;
    # the away result's prize is below the payout floor.
    # This gives an aggregate of 3.315 kr or exactly 19.5 kr before stake.
    assert [
        line.split()[-4:] for line in lines if line.startswith(("12 ", "10–12 "))
    ] == [
        [tier_gross, "0", "-", "-"],
        total,
    ]
