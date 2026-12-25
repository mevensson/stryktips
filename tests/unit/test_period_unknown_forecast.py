"""Financial samples for an unpriceable 13-correct outcome."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Odds, PublishedPrize, SvenskaFolket
from stryktips.period_systems import PeriodSystems
from stryktips.prize_comparison import PrizeComparison, TierComparison
from tests.builders import make_draw, make_match
from tests.unit.report_table import report_table


@pytest.mark.parametrize("label", ["10", "11", "12", "13", "10–11", "10–12", "10–13"])
def test_report_table_rejects_malformed_tier_rows(label):
    with pytest.raises(AssertionError, match="Malformed tier row"):
        report_table(f"{label}  too few columns")


def test_report_table_rejects_duplicate_tier_rows():
    row = "10  a  b  c  d  e  f  g"

    with pytest.raises(AssertionError, match="Duplicate tier row"):
        report_table(f"{row}\n{row}")


def test_report_table_preserves_tier_order():
    report = "13  a  b  c  d  e  f  g\n10  a  b  c  d  e  f  g"

    assert list(report_table(report)) == ["13", "10"]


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
        line for line in lines if line.startswith(("Finances", "Draw 4900:"))
    ]
    financial_columns = [row[-4:] for row in report_table("\n".join(lines)).values()]
    assert (financial_details, financial_columns) == (
        [
            "Finances   0 of 1 Systems  |  Stake 0 kr  |  0 estimated prizes",
            "Draw 4900: 13 correct (unknown forecast)",
        ],
        [["-", "-", "-", "-"]] * 7,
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
        report_table("\n".join(lines))[label][-1] for label in ("10–12", "10–13")
    ]
    assert (
        "Finances   1 of 2 Systems  |  Stake 1 kr  |  0 estimated prizes" in lines,
        actual_profits,
    ) == (
        True,
        ["-1 kr", "-1 kr"],
    )
