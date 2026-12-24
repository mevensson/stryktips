"""Matched System gross winnings through the injected CLI."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, DrawResult, PublishedPrize
from tests.builders import make_dependencies
from tests.cli_harness import run_main
from tests.unit.test_check_system_selection import symmetric_dependencies


@pytest.fixture(scope="module")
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


@pytest.fixture(scope="module")
def period_gross_output(
    period_gross_dependencies: Dependencies,
) -> tuple[int, str, str]:
    stdout, stderr = StringIO(), StringIO()
    args = "check-system --start-draw 4900 --end-draw 4904 --min-profit 2 --max-rows 3"
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code = run_main(period_gross_dependencies, args.split())
    return exit_code, stdout.getvalue(), stderr.getvalue()


def test_period_financial_omissions_identify_affected_systems_and_reasons(
    period_gross_output,
):
    exit_code, stdout, stderr = period_gross_output
    omissions = [
        [line.strip() for line in section.splitlines() if "omitted from gross" in line]
        for section in stdout.split("Greedy System")
    ]

    assert (exit_code, stderr, omissions) == (
        0,
        "",
        [
            [
                "Draw 4902: 12 correct omitted from gross and 10–13, 10–12 "
                "(missing published prize)",
                "Draw 4902: 13 correct omitted from gross and 10–13 "
                "(missing published prize)",
                "Draw 4903: 12 correct omitted from gross and 10–13, 10–12 "
                "(no published winners)",
                "Draw 4903: 13 correct omitted from gross and 10–13 "
                "(no published winners)",
            ],
            [
                "Draw 4902: 13 correct omitted from gross and 10–13 "
                "(missing published prize)",
                "Draw 4903: 13 correct omitted from gross and 10–13 "
                "(no published winners)",
            ],
        ],
    )


def test_period_gross_matches_forecasts_and_historical_winnings_by_tier(
    period_gross_output,
):
    exit_code, stdout, stderr = period_gross_output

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
        stderr,
        gross_lines(stdout),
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
    )


def test_period_gross_with_empty_sample(capsys, period_gross_dependencies):
    unknown = replace(
        period_gross_dependencies, fetch_draw_result=lambda number: DrawResult({})
    )
    args = "check-system --start-draw 4902 --end-draw 4902 --min-profit 2 --max-rows 3"

    exit_code = run_main(unknown, args.split())
    captured = capsys.readouterr()
    gross = [
        [
            " ".join(line.split())
            for line in section.splitlines()
            if line.strip().startswith("Gross ")
        ]
        for section in captured.out.split("Greedy System")
    ]

    assert (exit_code, captured.err, gross) == (
        0,
        "",
        [
            [
                "Gross 10: 1 0 3.07 0.00",
                "Gross 11: 1 0 2.66 0.00",
                "Gross 12: 0 1 - -",
                "Gross 13: 0 1 - -",
            ],
            [
                "Gross 10: 1 0 3.07 0.00",
                "Gross 11: 1 0 2.66 0.00",
                "Gross 12: 1 0 6.27 0.00",
                "Gross 13: 0 1 - -",
            ],
        ],
    )


def test_period_financial_summaries_match_available_draws(
    period_gross_output,
):
    exit_code, stdout, stderr = period_gross_output
    summaries = [
        [
            line.strip()
            for line in section.splitlines()
            if line.strip().startswith(
                ("Matched 10–", "Forecast 10–", "Historical 10–")
            )
        ]
        for section in stdout.split("Greedy System")
    ]

    assert (exit_code, stderr, summaries) == (
        0,
        "",
        [
            [
                "Matched 10–13: 3 included, 2 omitted",
                "Forecast 10–13: gross 134.48 kr, cost 9.00 kr, "
                "net 125.48 kr, return 1394.23%",
                "Historical 10–13: gross 52.00 kr, cost 9.00 kr, "
                "net 43.00 kr, return 477.78%",
                "Matched 10–12: 3 included, 2 omitted",
                "Forecast 10–12: gross 35.98 kr, cost 9.00 kr, "
                "net 26.98 kr, return 299.82%",
                "Historical 10–12: gross 42.00 kr, cost 9.00 kr, "
                "net 33.00 kr, return 366.67%",
            ],
            [
                "Matched 10–13: 3 included, 2 omitted",
                "Forecast 10–13: gross 134.48 kr, cost 9.00 kr, "
                "net 125.48 kr, return 1394.23%",
                "Historical 10–13: gross 10.00 kr, cost 9.00 kr, "
                "net 1.00 kr, return 11.11%",
                "Matched 10–12: 5 included, 0 omitted",
                "Forecast 10–12: gross 59.97 kr, cost 15.00 kr, "
                "net 44.97 kr, return 299.82%",
                "Historical 10–12: gross 0.00 kr, cost 15.00 kr, "
                "net -15.00 kr, return -100.00%",
            ],
        ],
    )
