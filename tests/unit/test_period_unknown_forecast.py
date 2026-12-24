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
