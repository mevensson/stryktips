"""Correct Row statistics through the injected CLI."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from stryktips.models import (
    DatepickerEntry,
    DrawResult,
    Odds,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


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
            "--start-draw 4900 --end-draw 4904",
            "--min-profit 0.04 --max-rows 2 --min-row-difference 13",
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
    ],
)
def test_correct_row_statistics_use_all_computable_settled_draws(  # noqa: PLR0915 - construct the mixed Draw sample
    selector, settings, expected, capsys
):
    entries = [
        DatepickerEntry(
            date=date(2025, 5, 10) + timedelta(days=i), draw_number=4900 + i
        )
        for i in range(5)
    ]
    shares = SvenskaFolket(Decimal(34), Decimal(33), Decimal(33))
    draws = {}
    for i, entry in enumerate(entries):
        matches = [
            make_match(
                event_number=number,
                svenska_folket=shares,
                odds=Odds(Decimal(2), Decimal(4), Decimal(4)),
            )
            for number in range(1, 14)
        ]
        if i == 1:
            matches[-1] = make_match(
                event_number=13,
                svenska_folket=shares,
                odds=Odds(Decimal(4), Decimal(2), Decimal(2)),
            )
        if i == 2:
            matches[-1] = replace(matches[-1], outcome_probability=None)
        if i == 3:
            matches[-1] = replace(matches[-1], home_score=None, away_score=None)
        if i == 4:
            matches = [
                replace(
                    match,
                    svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
                    home_score=0 if number <= 3 else 1,
                    away_score=1 if number <= 3 else 0,
                )
                for number, match in enumerate(matches, start=1)
            ]
        draws[entry.draw_number] = replace(
            make_draw(
                draw_number=entry.draw_number,
                matches=matches,
                reg_close_time=datetime.combine(entry.date, datetime.min.time()),
            ),
            sales=Decimal(180),
        )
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
        if line.startswith(("Correct Row Expected Profit", "Correct Rows qualifying:"))
    ]
    # Capped 10/11/12 prizes are 29.25/0/17.55. For q=1/2 and 1/4,
    # P(10)=(66+154q)/4096 and P(12)=(1+11q)/4096. The profits are
    # 0.049029541015625 and -0.2376861572265625, before aggregation.
    assert (status, captured.err, lines) == (
        0,
        "",
        [
            f"Correct Row Expected Profit from 10–12 (kr): min {minimum}; "
            f"mean {mean}; max {maximum}",
            f"Correct Rows qualifying: {qualifying}",
        ],
    )
