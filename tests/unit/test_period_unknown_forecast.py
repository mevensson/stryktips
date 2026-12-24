"""Financial samples for an unpriceable 13-correct outcome."""

from dataclasses import replace
from decimal import Decimal

from stryktips.models import Odds, PublishedPrize, SvenskaFolket
from stryktips.period_systems import PeriodSystems
from stryktips.prize_comparison import PrizeComparison, TierComparison
from tests.builders import make_draw, make_match


def test_unknown_forecast_leaves_only_the_lower_range_measurable():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal(".65"), Decimal(0)),
    )
    draw = replace(make_draw(draw_number=4900, matches=[match]), sales=Decimal(200))
    # One selected Row picks the away team, whose public share is zero.
    zero = PublishedPrize(Decimal(0), 1)
    tiers = tuple(TierComparison(k, None, zero) for k in range(10, 14))
    systems = PeriodSystems(Decimal(0), 2, 1, min_row_difference=1)

    systems.add(draw, PrizeComparison(4900, "1", tiers))
    lines = systems.format(()).splitlines()

    assert [
        line
        for line in lines
        if line.startswith(("Matched ", "Historical 10–13:", "Draw 4900:"))
    ] == [
        "Matched 10–13: 0 included, 1 omitted",
        "Historical 10–13: gross -, cost -, net -, return -",
        "Matched 10–12: 1 included, 0 omitted",
        "Draw 4900: 13 correct omitted from gross and 10–13 (unknown forecast)",
    ]


def test_matched_ranges_charge_only_the_actual_sizes_of_included_systems():
    unknown = replace(
        make_draw(
            draw_number=4900,
            matches=[
                make_match(
                    odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
                    svenska_folket=SvenskaFolket(
                        Decimal("99.35"), Decimal(".65"), Decimal(0)
                    ),
                )
            ],
        ),
        sales=Decimal(200),
    )
    known = replace(
        make_draw(
            draw_number=4901,
            matches=[
                make_match(
                    odds=Odds(Decimal("1.25"), Decimal(10), Decimal(10)),
                    svenska_folket=SvenskaFolket(
                        Decimal("99.35"), Decimal(".65"), Decimal(0)
                    ),
                ),
                make_match(
                    event_number=2,
                    svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
                ),
            ],
        ),
        sales=Decimal(1000000000),
    )
    zero = PublishedPrize(Decimal(0), 1)
    tiers = tuple(TierComparison(k, None, zero) for k in range(10, 14))
    systems = PeriodSystems(Decimal(0), 2, 2, min_row_difference=1)

    systems.add(unknown, PrizeComparison(4900, "1", tiers))
    systems.add(known, PrizeComparison(4901, "11", tiers))
    lines = systems.format(()).splitlines()

    assert [
        line
        for line in lines
        if line.startswith(("Matched ", "Forecast 10–", "Historical 10–"))
    ] == [
        "Matched 10–13: 1 included, 1 omitted",
        "Forecast 10–13: gross 8.75 kr, cost 1.00 kr, net 7.75 kr, return 775.00%",
        "Historical 10–13: gross 0.00 kr, cost 1.00 kr, net -1.00 kr, return -100.00%",
        "Matched 10–12: 2 included, 0 omitted",
        "Forecast 10–12: gross 9.75 kr, cost 3.00 kr, net 6.75 kr, return 225.00%",
        "Historical 10–12: gross 0.00 kr, cost 3.00 kr, net -3.00 kr, return -100.00%",
    ]
