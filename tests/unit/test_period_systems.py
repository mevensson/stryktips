"""Period System reporting and forecast aggregation."""

from dataclasses import replace
from decimal import Decimal

from stryktips.models import Odds, PublishedPrize, SvenskaFolket
from stryktips.period_systems import PeriodSystems
from stryktips.prize_comparison import PrizeComparison, TierComparison
from tests.builders import make_draw, make_match


def test_report_includes_required_heading_and_system_summary():
    systems = PeriodSystems(Decimal(0), 1, 0)

    report = systems.format((), "Period 1–2")

    assert report.splitlines()[:7] == [
        "Period 1–2",
        "Minimum profit: 0 kr",
        "Minimum Row Difference: 3",
        "Maximum Rows: 1",
        "Systems: 0 / 0 Draws",
        "Skipped Draws: 0",
        "Selected Rows: 0; total stake: 0 kr",
    ]


def test_period_forecast_rounds_exact_aggregate_half_cent():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.8"), Decimal(".1"), Decimal(".1")),
    )
    systems = PeriodSystems(Decimal(0), 1, 2)
    tiers = tuple(
        TierComparison(correct, None, PublishedPrize(Decimal(10), 1))
        for correct in range(10, 14)
    )
    draws = [
        replace(make_draw(draw_number=n, matches=[match]), sales=Decimal(170))
        for n in (1, 2)
    ]

    for draw in draws:
        systems.add(draw, PrizeComparison(draw.draw_number, "1", tiers))
    lines = systems.format((), "Period 4900–4901").splitlines()

    # Each Draw forecasts 1.6575 kr for 12 correct; their sum is exactly 3.315.
    assert [
        line for line in lines if line.startswith(("Gross 12:", "Forecast 10–12:"))
    ] == [
        "Gross 12: 2 0 3.32 0.00",
        "Forecast 10–12: gross 3.32 kr, cost 2 kr, net 1.32 kr",
    ]
