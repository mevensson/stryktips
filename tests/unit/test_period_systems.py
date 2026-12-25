"""Period System reporting and forecast aggregation."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips.models import (
    DrawResult,
    MatchOutcome,
    Odds,
    OutcomeProbability,
    PublishedPrize,
    SvenskaFolket,
)
from stryktips.period_systems import CorrectRowObservation, PeriodSystems, replay_draw
from stryktips.prize_comparison import PrizeComparison, TierComparison, resolved_prizes
from tests.builders import make_draw, make_match


def test_replay_forecast_and_selected_picks_ignore_lottery_pick_and_prize():  # noqa: PLR0915
    shares = SvenskaFolket(Decimal(34), Decimal(33), Decimal(33))
    odds = Odds(Decimal(2), Decimal(4), Decimal(4))
    matches = [
        make_match(event_number=n, svenska_folket=shares, odds=odds)
        for n in range(1, 14)
    ]
    draw = replace(make_draw(matches=matches), sales=Decimal(180))
    prizes = {tier: PublishedPrize(Decimal(41), 1) for tier in range(10, 14)}
    original = DrawResult(prizes=prizes, lottery_picks={13: MatchOutcome.HOME})
    changed_pick = replace(original, lottery_picks={13: MatchOutcome.AWAY})
    changed_prize = replace(
        original, prizes={**prizes, 13: PublishedPrize(Decimal(73), 1)}
    )

    forecasts = [
        replay_draw(draw, resolved_prizes(draw, result), Decimal("0.04"), 1, 3)[1]
        for result in (original, changed_pick, changed_prize)
    ]

    assert all(forecast != "unavailable" for forecast in forecasts)
    first, second, third = forecasts
    assert first != "unavailable"
    assert second != "unavailable"
    assert third != "unavailable"
    assert first.system.rows == ("1" * 13,)
    assert (
        (
            first.system.rows,
            first.tier_forecasts,
            first.range_probabilities,
            tuple(first.exact.tier(tier) for tier in range(10, 14)),
        )
        == (
            second.system.rows,
            second.tier_forecasts,
            second.range_probabilities,
            tuple(second.exact.tier(tier) for tier in range(10, 14)),
        )
        == (
            third.system.rows,
            third.tier_forecasts,
            third.range_probabilities,
            tuple(third.exact.tier(tier) for tier in range(10, 14)),
        )
    )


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


def test_empty_report_uses_compact_layout():
    systems = PeriodSystems(Decimal("1200.50"), 10_000, 0)

    report = systems.format("Period 1–2")

    assert report.splitlines() == [
        "Period 1–2  |  Min profit 1 200.50 kr  |  Min Row Difference 3"
        "  |  Max Rows 10 000",
        "",
        "Systems    0 of 0 Draws  |  0 Rows  |  Stake 0 kr",
        "Skipped    0 Draws",
        "Finances   0 of 0 Systems  |  Stake 0 kr  |  0 estimated prizes",
        "",
        "Correct Row profit (10–12)   Min -   Mean -   Max -   Qualified 0/0",
        "",
        "Correct   Hit %   Expected Rows   Actual Rows   Forecast   Historical"
        "   Forecast profit   Actual profit",
        "     10       -               -             -          -            -"
        "                 -               -",
        "     11       -               -             -          -            -"
        "                 -               -",
        "     12       -               -             -          -            -"
        "                 -               -",
        "     13       -               -             -          -            -"
        "                 -               -",
        "-" * 103,
        "  10–11       -               -             -          -            -"
        "                 -               -",
        "  10–12       -               -             -          -            -"
        "                 -               -",
        "  10–13       -               -             -          -            -"
        "                 -               -",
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


def test_10_through_11_forecast_rechecks_whole_kr_rounding_boundary():
    matches = [
        make_match(
            event_number=number,
            outcome_probability=OutcomeProbability(
                Decimal(".5"), Decimal(".5"), Decimal(0)
            ),
            svenska_folket=SvenskaFolket(
                Decimal("99.9"), Decimal(".05"), Decimal(".05")
            ),
        )
        for number in (1, 2)
    ]
    systems = PeriodSystems(Decimal(0), 1, 2)
    draws = [
        replace(make_draw(draw_number=number, matches=matches), sales=Decimal(sales))
        for number, sales in enumerate((400, 600), start=1)
    ]

    for draw in draws:
        systems.add(draw, PrizeComparison(draw.draw_number, "11", ()))
    report = systems.format("Period 1–2")

    # Each System hits 11 on one result with probability 1/4. The capped
    # prizes produce 7.8 + 11.7 kr exactly. The binary approximations put
    # both gross and net just below the half-kr rounding boundary.
    total = next(
        line.split() for line in report.splitlines() if line.startswith("10–11 ")
    )
    assert total[-4:] == ["20", "0", "+18", "-2"]
