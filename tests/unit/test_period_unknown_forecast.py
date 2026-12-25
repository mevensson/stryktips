"""Financial samples for an unpriceable 13-correct outcome."""

from dataclasses import replace
from decimal import Decimal

from stryktips.models import Odds, PublishedPrize, SvenskaFolket
from stryktips.period_systems import PeriodSystems
from stryktips.prize_comparison import PrizeComparison, TierComparison
from tests.builders import make_draw, make_match


def test_unknown_top_tier_forecast_excludes_the_system_from_all_financial_columns():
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
    lines = systems.format("Period 4900–4901").splitlines()

    financial_details = [
        line for line in lines if line.startswith(("Financial Systems: ", "Draw 4900:"))
    ]
    financial_columns = [
        line.split()[-4:]
        for line in lines
        if line.startswith(("10 ", "11 ", "12 ", "13 ", "10–"))
    ]
    assert (financial_details, financial_columns) == (
        [
            "Financial Systems: 0 / 1; matched stake: 0 kr",
            "Draw 4900: 13 correct (unknown forecast)",
        ],
        [["-", "-", "-", "-"]] * 6,
    )


def test_matched_stake_charges_only_the_actual_sizes_of_included_systems():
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
    lines = systems.format("Period 4900–4901").splitlines()

    actual_profits = [
        line.split()[-1] for line in lines if line.startswith(("10–12 ", "10–13 "))
    ]
    assert (
        "Financial Systems: 1 / 2; matched stake: 1 kr" in lines,
        actual_profits,
    ) == (
        True,
        ["-1", "-1"],
    )
