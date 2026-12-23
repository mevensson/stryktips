"""Period System reporting and forecast aggregation."""

from dataclasses import replace
from decimal import Decimal

from stryktips.models import Odds, PublishedPrize, SvenskaFolket
from stryktips.period_systems import PeriodSystems
from stryktips.prize_comparison import PrizeComparison, TierComparison
from tests.builders import make_draw, make_match


def test_empty_system_samples_report_each_event_as_omitted():
    systems = PeriodSystems(Decimal(0), 1, 2)

    report = systems.format(())

    event_lines = [
        line
        for line in report.splitlines()
        if line.startswith(("Hit ", "Any payment:"))
    ]
    assert event_lines == [
        f"{label}: - - 0 2 -"
        for _ in range(2)
        for label in ("Hit 10", "Hit 11", "Hit 12", "Hit 13", "Any payment")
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
    lines = systems.format(()).splitlines()

    # Each Draw forecasts 1.6575 kr for 12 correct; their sum is exactly 3.315.
    assert [
        line for line in lines if line.startswith(("Gross 12:", "Forecast 10–12:"))
    ] == [
        "Gross 12: 2 0 3.32 0.00",
        "Forecast 10–12: gross 3.32 kr, cost 2.00 kr, net 1.32 kr, return 65.75%",
    ] * 2
