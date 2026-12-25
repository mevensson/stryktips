"""Correct Row statistics through the injected CLI."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from stryktips.models import (
    DatepickerEntry,
    Draw,
    DrawResult,
    Odds,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main

POSITIVE_PROFIT_DRAW = 4900
NEGATIVE_PROFIT_DRAW = 4901
MISSING_ODDS_DRAW = 4902
MISSING_RESULT_DRAW = 4903
UNPRICEABLE_ROW_DRAW = 4904
ZERO_PROFIT_DRAW = 4905
SECOND_RANKED_CORRECT_ROW_DRAW = 4906


@pytest.mark.parametrize(
    ("selector", "settings", "expected"),
    [
        (
            "--start-draw 4900 --end-draw 4904",
            "--min-profit 0.05 --max-rows 1",
            ("-0.24", "-0.09", "0.05", "0 / 2"),
        ),
        (
            "--start-draw 4900 --end-draw 4904",
            "--min-profit 0.04 --max-rows 1 --min-row-difference 1",
            ("-0.24", "-0.09", "0.05", "1 / 2"),
        ),
        (
            "--draw 4900",
            "--min-profit 0.05 --max-rows 1",
            ("0.05", "0.05", "0.05", "0 / 1"),
        ),
        (
            "--draw 4900",
            "--min-profit 0.049029541015625 --max-rows 1",
            ("0.05", "0.05", "0.05", "1 / 1"),
        ),
        (
            "--draw 4902",
            "--min-profit 0.05 --max-rows 1",
            ("-", "-", "-", "0 / 0"),
        ),
        (
            "--draw 4905",
            "--min-profit 0 --max-rows 1",
            ("0.00", "0.00", "0.00", "0 / 1"),
        ),
    ],
    ids=[
        "mixed-sample-above-positive-profit",
        "mixed-sample-below-positive-profit",
        "single-skipped-system",
        "exact-minimum-equality",
        "single-missing-odds",
        "zero-profit-does-not-qualify",
    ],
)
def test_correct_row_statistics_use_all_computable_settled_draws(
    selector, settings, expected, capsys
):
    entries = [
        DatepickerEntry(
            date=date(2025, 5, 10) + timedelta(days=i),
            draw_number=POSITIVE_PROFIT_DRAW + i,
        )
        for i in range(6)
    ]
    draws = {entry.draw_number: _draw_for(entry) for entry in entries}
    dependencies = replace(
        make_dependencies({(2025, 5): entries}, draws=draws, today=entries[-1].date),
        fetch_draw_result=lambda number: DrawResult(
            {tier: PublishedPrize(Decimal(0), 0) for tier in range(10, 14)}
        ),
    )

    status = run_main(dependencies, f"check-system {selector} {settings}".split())
    captured = capsys.readouterr()

    minimum, mean, maximum, qualifying = expected
    lines = [
        line
        for line in captured.out.splitlines()
        if line.startswith("Correct Row profit")
    ]
    # Capped 10/11/12 prizes are 29.25/0/17.55. For last home probability q,
    # P(10)=(66+154q)/4096 and P(12)=(1+11q)/4096. The profits for q=1/2
    # and 1/4 are 0.049029541015625 and -0.2376861572265625.
    # Solving for zero profit gives q=42959/93951.
    assert (status, captured.err, lines) == (
        0,
        "",
        [
            f"Correct Row profit (10–12)   Min {_signed(minimum)}   "
            f"Mean {_signed(mean)}   Max {_signed(maximum)}   "
            f"Qualified {qualifying.replace(' ', '')}",
        ],
    )


@pytest.mark.parametrize(
    ("maximum", "difference", "rows"),
    [(1, 1, 1), (2, 1, 2), (2, 2, 1)],
    ids=["one-row-limit", "both-rows-selected", "difference-excludes-correct-row"],
)
def test_correct_row_statistics_do_not_change_with_selected_rows(
    maximum, difference, rows, capsys
):
    draw = _draw_for(
        DatepickerEntry(
            date=date(2025, 5, 10), draw_number=SECOND_RANKED_CORRECT_ROW_DRAW
        )
    )
    dependencies = replace(
        make_dependencies(draws={SECOND_RANKED_CORRECT_ROW_DRAW: draw}),
        fetch_draw_result=lambda number: DrawResult({}),
    )
    args = (
        f"check-system --draw {SECOND_RANKED_CORRECT_ROW_DRAW} --min-profit 0.04 "
        f"--max-rows {maximum} --min-row-difference {difference}"
    )

    status = run_main(dependencies, args.split())
    captured = capsys.readouterr()

    # The last Match's two favoured picks (p=.500 and .498) both qualify.
    # Only the larger System can include the second-ranked Correct Row.
    lines = captured.out.splitlines()
    top_tier = next(line.split() for line in lines if line.lstrip().startswith("13 "))
    assert (
        status,
        captured.err,
        int(top_tier[3]),
        any(f"{rows} Rows  |  Stake {rows} kr" in line for line in lines),
        "Correct Row profit (10–12)   Min +0.05 kr   Mean +0.05 kr   "
        "Max +0.05 kr   Qualified 1/1" in lines,
    ) == (0, "", rows - 1, True, True)


def _signed(value: str) -> str:
    return value if value == "-" else f"{Decimal(value):+.2f} kr"


def _draw_for(entry: DatepickerEntry) -> Draw:
    shares = SvenskaFolket(Decimal(34), Decimal(33), Decimal(33))
    number = entry.draw_number
    last_odds = {
        NEGATIVE_PROFIT_DRAW: Odds(Decimal(3), Decimal(2), Decimal(2)),
        ZERO_PROFIT_DRAW: Odds(Decimal(50992), Decimal(85918), Decimal(85918)),
        SECOND_RANKED_CORRECT_ROW_DRAW: Odds(
            Decimal(498), Decimal(500), Decimal(124500)
        ),
    }
    matches = [
        make_match(
            event_number=event,
            away_score=int(event == 13 and number == SECOND_RANKED_CORRECT_ROW_DRAW),
            svenska_folket=shares,
            odds=last_odds.get(number, Odds(Decimal(2), Decimal(4), Decimal(4)))
            if event == 13
            else Odds(Decimal(2), Decimal(4), Decimal(4)),
        )
        for event in range(1, 14)
    ]
    if number == MISSING_ODDS_DRAW:
        matches[-1] = replace(matches[-1], outcome_probability=None)
    if number == MISSING_RESULT_DRAW:
        matches[-1] = replace(matches[-1], home_score=None, away_score=None)
    if number == UNPRICEABLE_ROW_DRAW:
        matches = [
            replace(
                match,
                svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
                home_score=0 if match.event_number <= 3 else 1,
                away_score=1 if match.event_number <= 3 else 0,
            )
            for match in matches
        ]
    return replace(
        make_draw(
            draw_number=number,
            matches=matches,
            reg_close_time=datetime.combine(entry.date, datetime.min.time()),
        ),
        sales=Decimal(180),
    )
