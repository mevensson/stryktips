"""Lottery settlement in System replay through the injected CLI."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from stryktips.models import (
    DatepickerEntry,
    DrawResult,
    MatchOutcome,
    Odds,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main
from tests.unit.report_table import report_table


@pytest.mark.parametrize(
    "selector", ["--draw 4900", "--start-draw 4900 --end-draw 4900"]
)
@pytest.mark.parametrize(
    ("pick", "score", "missing_odds", "prize", "expected"),
    [
        ({13: MatchOutcome.HOME}, (0, 1), False, 41, ("0.05", "1 / 1", 13, 41)),
        ({13: MatchOutcome.AWAY}, (0, 1), False, 41, ("-0.24", "0 / 1", 12, 41)),
        ({13: MatchOutcome.HOME}, (0, 1), False, 73, ("0.05", "1 / 1", 13, 73)),
        ({13: MatchOutcome.HOME}, (None, None), False, 41, ("0.05", "1 / 1", 13, 41)),
        ({}, (0, 1), False, 41, ("-0.24", "0 / 1", 12, 41)),
        ({13: None}, (0, 1), False, 41, None),
        ({13: MatchOutcome.HOME}, (0, 1), True, 41, None),
    ],
    ids=[
        "lottery-overrides-score",
        "different-pick",
        "different-prize",
        "lottery-without-score",
        "ordinary-score",
        "missing-lottery-pick",
        "lottery-without-odds",
    ],
)
def test_replay_uses_settled_picks_without_changing_forecasts(  # noqa: PLR0913, PLR0915
    selector, pick, score, missing_odds, prize, expected, capsys
):
    shares = SvenskaFolket(Decimal(34), Decimal(33), Decimal(33))
    odds = Odds(Decimal(2), Decimal(4), Decimal(4))
    matches = [
        make_match(event_number=number, svenska_folket=shares, odds=odds)
        for number in range(1, 14)
    ]
    matches[-1] = replace(matches[-1], home_score=score[0], away_score=score[1])
    if missing_odds:
        matches[-1] = replace(matches[-1], odds=None, outcome_probability=None)
    draw = replace(make_draw(draw_number=4900, matches=matches), sales=Decimal(180))
    entries = [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]
    result = DrawResult(
        prizes={tier: PublishedPrize(Decimal(prize), 1) for tier in range(10, 14)},
        lottery_picks=pick,
    )
    dependencies = replace(
        make_dependencies(
            {(2025, 5): entries}, draws={4900: draw}, today=date(2025, 5, 31)
        ),
        fetch_draw_result=lambda number: result,
    )

    status = run_main(
        dependencies,
        f"check-system {selector} --min-profit 0.04 --max-rows 1".split(),
    )
    captured = capsys.readouterr()

    lines = captured.out.splitlines()
    if expected is None:
        assert (
            status,
            captured.err,
            any("Systems    0 of 1 Draws" in line for line in lines),
            "missing Odds" in captured.out
            if missing_odds
            else "lottery" in captured.out.lower(),
        ) == (0, "", True, True)
    else:
        profit, qualifying, hits, payout = expected
        table = [" ".join(row) for row in report_table(captured.out).values()]
        assert (
            status,
            captured.err,
            any("1 Rows  |  Stake 1 kr" in line for line in lines),
            "Finances   1 of 1 Systems  |  Stake 1 kr  |  0 estimated prizes" in lines,
            f"Correct Row profit (10–12)   Min {Decimal(profit):+.2f} kr   "
            f"Mean {Decimal(profit):+.2f} kr   Max {Decimal(profit):+.2f} kr   "
            f"Qualified {qualifying.replace(' ', '')}" in lines,
            table,
        ) == (
            0,
            "",
            True,
            True,
            True,
            [
                "10 3.5% 0.0 0 1 kr 0 kr - -",
                "11 1.0% 0.0 0 0 kr 0 kr - -",
                f"12 0.2% 0.0 {int(hits == 12)} 0 kr "
                f"{payout if hits == 12 else 0} kr - -",
                f"13 0.0% 0.0 {int(hits == 13)} 0 kr "
                f"{payout if hits == 13 else 0} kr - -",
                "10–11 4.4% 0.0 0 1 kr 0 kr +0 kr -1 kr",
                f"10–12 4.6% 0.0 {int(hits == 12)} 1 kr "
                f"{payout if hits == 12 else 0} kr +0 kr "
                f"{f'+{payout - 1}' if hits == 12 else '-1'} kr",
                f"10–13 4.6% 0.0 1 1 kr {payout} kr +0 kr +{payout - 1} kr",
            ],
        )
