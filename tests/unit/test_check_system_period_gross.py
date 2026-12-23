"""Matched System gross winnings through the injected CLI."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, DrawResult, PublishedPrize
from tests.builders import make_dependencies
from tests.cli_harness import run_main
from tests.unit.test_check_system_selection import symmetric_dependencies


@pytest.fixture
def period_gross_dependencies() -> Dependencies:
    """Five Draws with known, unknown and absent tier hits."""
    base = symmetric_dependencies().fetch_draw(4900)
    entries = [
        DatepickerEntry(
            date=date(2025, 5, 10) + timedelta(days=i), draw_number=4900 + i
        )
        for i in range(5)
    ]
    draws = {
        entry.draw_number: replace(
            base,
            draw_number=entry.draw_number,
            reg_close_time=datetime.combine(entry.date, datetime.min.time()),
            matches=(
                [replace(match, home_score=0, away_score=1) for match in base.matches]
                if i == 4
                else base.matches
            ),
        )
        for i, entry in enumerate(entries)
    }
    results = {
        4900: DrawResult(
            {12: PublishedPrize(Decimal(21), 1), 13: PublishedPrize(Decimal(10), 1)}
        ),
        4901: DrawResult(
            {12: PublishedPrize(Decimal(0), 1), 13: PublishedPrize(Decimal(0), 1)}
        ),
        4902: DrawResult({12: PublishedPrize(None, 1), 13: PublishedPrize(None, 1)}),
        4903: DrawResult(
            {12: PublishedPrize(Decimal(21), 0), 13: PublishedPrize(Decimal(10), 0)}
        ),
        4904: DrawResult({}),
    }
    return replace(
        make_dependencies({(2025, 5): entries}, draws=draws, today=entries[-1].date),
        fetch_draw_result=results.__getitem__,
    )


def test_period_gross_matches_forecasts_and_historical_winnings_by_tier(
    capsys, period_gross_dependencies
):
    dependencies = period_gross_dependencies
    unknown = replace(dependencies, fetch_draw_result=lambda number: DrawResult({}))

    args = "check-system --start-draw 4900 --end-draw 4904 --min-profit 2 --rows 3"
    exit_code = run_main(dependencies, args.split())
    captured = capsys.readouterr()
    empty_exit = run_main(unknown, args.replace("4904", "4903").split())
    empty = capsys.readouterr()

    # Each Row forecasts 1.0240476924, .8852120009, 2.088977011 and
    # 10.944021155 kr by tier. The all-home result hits two profit Rows
    # at 12 and one Row in each System at 13; greedy has no 12 hits.
    # Unknown winnings exclude a Draw only from the affected System and tier.
    def gross_lines(output: str) -> list[list[str]]:
        return [
            [
                " ".join(line.split())
                for line in section.splitlines()
                if line.strip().startswith("Gross ")
            ]
            for section in output.split("Greedy System")
        ]

    assert (
        exit_code,
        captured.err,
        gross_lines(captured.out),
        empty_exit,
        empty.err,
        gross_lines(empty.out),
    ) == (
        0,
        "",
        [
            [
                "Gross 10: 5 0 15.36 0.00",
                "Gross 11: 5 0 13.28 0.00",
                "Gross 12: 3 2 18.80 42.00",
                "Gross 13: 3 2 98.50 10.00",
            ],
            [
                "Gross 10: 5 0 15.36 0.00",
                "Gross 11: 5 0 13.28 0.00",
                "Gross 12: 5 0 31.33 0.00",
                "Gross 13: 3 2 98.50 10.00",
            ],
        ],
        0,
        "",
        [
            [
                "Gross 10: 4 0 12.29 0.00",
                "Gross 11: 4 0 10.62 0.00",
                "Gross 12: 0 4 - -",
                "Gross 13: 0 4 - -",
            ],
            [
                "Gross 10: 4 0 12.29 0.00",
                "Gross 11: 4 0 10.62 0.00",
                "Gross 12: 4 0 25.07 0.00",
                "Gross 13: 0 4 - -",
            ],
        ],
    )
