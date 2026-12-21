"""CLI behavior tests for stryktips.core, exercised through main().

Every test drives the CLI through ``main`` with dependencies injected through
the public ``create_dependencies`` seam, so no private helper is called or
mocked.
"""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest
from requests import RequestException

from stryktips.api import DrawNotFoundError
from stryktips.core import create_dependencies
from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, Draw, OutcomeProbability
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main

_FIXED_TODAY = date(2025, 1, 1)


def test_main_draw_flag_displays_the_draw(capsys):
    """--draw renders the requested draw's header."""
    dependencies = make_dependencies(
        draws={
            4900: make_draw(draw_number=4900, draw_comment="Stryktipset v. 2025-19")
        },
    )

    run_main(dependencies, ["--draw", "4900"])
    captured = capsys.readouterr()

    assert "Stryktipset v. 2025-19 (draw 4900)" in captured.out


def test_main_draw_flag_returns_success():
    """Displaying an available draw exits successfully."""
    dependencies = make_dependencies(draws={4900: make_draw(draw_number=4900)})

    exit_code = run_main(dependencies, ["--draw", "4900"])

    assert exit_code == 0


def test_main_draw_flag_fetches_only_the_requested_draw():
    """--draw fetches the requested draw exactly once."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        draws={4900: make_draw(draw_number=4900)}, fetched=fetched
    )

    run_main(dependencies, ["--draw", "4900"])

    assert fetched == [4900]


def test_main_draw_flag_resolves_without_datepicker_or_clock(capsys):
    """--draw resolves to the given number without looking up a date."""

    def unexpected_lookup(year: int, month: int) -> list[DatepickerEntry]:
        raise AssertionError("--draw must not consult the datepicker")

    clock = Mock(return_value=_FIXED_TODAY)
    dependencies = replace(
        make_dependencies(draws={4900: make_draw(draw_number=4900)}),
        fetch_month_entries=unexpected_lookup,
        clock=clock,
    )

    exit_code = run_main(dependencies, ["--draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset Draw 4900" in captured.out
    clock.assert_not_called()


def test_main_date_flag_resolves_and_displays_the_draw(capsys):
    """--date resolves through the datepicker and displays the resolved draw."""
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        draws={4900: make_draw(draw_number=4900)},
    )

    exit_code = run_main(dependencies, ["--date", "2025-05-10"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset Draw 4900" in captured.out
    assert captured.err == ""


def test_main_week_flag_resolves_and_displays_the_draw(capsys):
    """--week displays the header and matches of the indexed Draw."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 8), draw_number=4899),
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
            ]
        },
        draws={
            4900: make_draw(
                draw_number=4900,
                draw_comment="Stryktipset v. 2025-19",
                matches=[make_match(home_team="Brighton")],
            )
        },
        fetched=fetched,
    )

    exit_code = run_main(dependencies, ["--week", "2025.19.2"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset v. 2025-19 (draw 4900)" in captured.out
    assert "Brighton" in captured.out
    assert captured.err == ""
    assert fetched == [4900]


@pytest.mark.parametrize("suffix", ["", ".1"], ids=["unindexed", "indexed"])
@pytest.mark.parametrize("flag", ["--week", "--start-week", "--end-week"])
def test_main_last_representable_week_handles_calendar_limit(flag, suffix, capsys):
    week = f"9999.52{suffix}"
    month_calls: list[tuple[int, int]] = []
    fetched: list[int] = []
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        draws={4900: make_draw(draw_number=4900)},
        today=date(2025, 5, 10),
        month_calls=month_calls,
        fetched=fetched,
    )
    argv = (
        ["--start-draw", "4900", flag, week] if flag == "--end-week" else [flag, week]
    )

    exit_code = run_main(dependencies, argv)
    captured = capsys.readouterr()

    expected = (
        (0, _DEFAULT_DRAW_REPORT, "", [(2025, 5)], [4900])
        if flag == "--end-week"
        else (
            1,
            "",
            f"No draw found within 12 months of {week}\n",
            [(9999, 12)],
            [],
        )
    )
    assert (exit_code, captured.out, captured.err, month_calls, fetched) == expected


def test_main_start_draw_end_draw_prints_bucket_report(capsys):
    """--start-draw/--end-draw prints the bucket report for the single draw."""
    dependencies = _may_10_draw_dependencies(today=date(2025, 5, 20))

    exit_code = run_main(dependencies, ["--start-draw", "4900", "--end-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0, predictions: 39"


def test_main_start_draw_end_draw_prints_single_aggregated_report(capsys):
    """A spanning range folds both draws into one aggregated report."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4901),
                DatepickerEntry(date=date(2025, 5, 17), draw_number=4902),
            ]
        },
        draws={
            4901: make_draw(draw_number=4901),
            4902: make_draw(draw_number=4902),
        },
        today=date(2025, 5, 20),
        fetched=fetched,
    )

    exit_code = run_main(dependencies, ["--start-draw", "4901", "--end-draw", "4902"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 26, excluded: 0, predictions: 78"
    assert captured.out.count("eligible:") == 1
    assert fetched == [4901, 4902]


def test_main_reports_week_bound_fallbacks_in_order(capsys):
    dependencies = replace(
        make_dependencies(
            {(2025, 5): [DatepickerEntry(date=date(2025, 5, 17), draw_number=4901)]},
            draws={4901: make_draw(draw_number=4901)},
            today=date(2025, 5, 27),
        ),
        diagnostic=create_dependencies().diagnostic,
    )

    exit_code = run_main(
        dependencies, ["--start-week", "2025.19", "--end-week", "2025.021.001"]
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.err) == (
        0,
        "Note: No draw found for 2025.19, using 2025-05-17 (draw 4901)\n"
        "Warning: --end-week 2025.021.001 has no draws;"
        " using preceding draw 4901 (2025-05-17).\n",
    )


def test_main_reports_reduced_period_after_missing_interior_draw(capsys):
    month = {
        (2025, 1): [
            DatepickerEntry(date=date(2025, 1, 4), draw_number=4882),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
            DatepickerEntry(date=date(2025, 1, 18), draw_number=4884),
        ]
    }
    draws = {
        4882: make_draw(draw_number=4882, reg_close_time=datetime(2025, 1, 4, 15, 59)),
        4884: make_draw(
            draw_number=4884,
            matches=[
                make_match(event_number=number, home_score=0, away_score=1)
                for number in range(1, 14)
            ],
        ),
    }

    def fetch_draw(number: int) -> Draw:
        if number == 4883:
            raise DrawNotFoundError("404 Client Error")
        return draws[number]

    dependencies = replace(
        make_dependencies(month, today=date(2025, 1, 20)),
        fetch_draw=fetch_draw,
        diagnostic=create_dependencies().diagnostic,
    )

    exit_code = run_main(dependencies, ["--start-draw", "4882", "--end-draw", "4884"])
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err) == (
        0,
        """eligible: 26, excluded: 0, predictions: 78
bins: 2, target precision: 2.00σ, achieved precision: 1.63σ
The probability grid cannot support five populated bins.
Showing the maximum number of bins falls short of the requested precision.

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ) \
| Corrected 95% PI
0-33%   |          52 |          25.0% |    25.0% |  +0.0 pp | +0.00 |    1.63 \
| 13.5%–36.5%
33-100% |          26 |          50.0% |    50.0% |  +0.0 pp | +0.00 |    1.73 \
| 26.9%–73.1%

Weighted mean absolute gap: 0.0 pp
Largest absolute gap: 0.0 pp
Significant bins: 0 of 2
* Observed frequency outside the corrected 95% prediction interval.
""",
        "Warning: could not fetch draw 4883, skipping.\n",
    )


@pytest.mark.parametrize("end", [4900, 4901], ids=["single-draw", "spanning"])
def test_main_prints_empty_report_when_anchor_is_missing(end, capsys):
    def fetch_draw(number: int) -> Draw:
        raise DrawNotFoundError(f"Draw {number} not found")

    dependencies = replace(
        make_dependencies(
            {(2025, 5): [DatepickerEntry(date=date(2025, 5, 17), draw_number=4901)]},
            today=date(2025, 5, 20),
        ),
        fetch_draw=fetch_draw,
    )

    exit_code = run_main(dependencies, ["--start-draw", "4900", "--end-draw", str(end)])
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err) == (
        0,
        "eligible: 0, excluded: 0, predictions: 0\n",
        "",
    )


def test_main_start_draw_end_draw_reports_network_error_to_stderr(capsys):
    """A request failure while collecting the report maps to exit 1 and stderr."""

    def raise_network(number: int) -> Draw:
        raise RequestException("connection refused")

    dependencies = replace(
        make_dependencies(
            {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
            today=date(2025, 5, 20),
        ),
        fetch_draw=raise_network,
    )

    exit_code = run_main(dependencies, ["--start-draw", "4900", "--end-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "connection refused" in captured.err
    assert captured.out == ""


def test_main_start_draw_without_end_draw_uses_default_end(capsys):
    """--start-draw without an end defaults to the latest draw on or before today."""
    dependencies = make_dependencies(
        {
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
                DatepickerEntry(date=date(2025, 5, 17), draw_number=4901),
            ]
        },
        draws={4900: make_draw(draw_number=4900)},
        today=date(2025, 5, 12),
    )

    exit_code = run_main(dependencies, ["--start-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0, predictions: 39"


def test_main_start_draw_after_default_end_prints_empty_report_without_fetch(capsys):
    """A start after the default end prints an empty report and never fetches."""
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    clock = Mock(return_value=date(2025, 1, 20))
    dependencies = replace(
        make_dependencies(
            {(2025, 1): [DatepickerEntry(date=date(2025, 1, 18), draw_number=4884)]},
            fetched=fetched,
            month_calls=month_calls,
        ),
        clock=clock,
    )

    exit_code = run_main(dependencies, ["--start-draw", "4900"])
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err) == (
        0,
        "eligible: 0, excluded: 0, predictions: 0\n",
        "",
    )
    assert (month_calls, fetched) == ([(2025, 1)], [])
    clock.assert_called_once_with()


def test_main_start_date_end_draw_prints_report(capsys):
    """--start-date/--end-draw prints the report for the resolved start draw."""
    dependencies = _may_10_draw_dependencies(today=date(2025, 6, 1))

    exit_code = run_main(
        dependencies, ["--start-date", "2025-05-10", "--end-draw", "4900"]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0, predictions: 39"


@pytest.mark.parametrize(
    ("argv", "today", "expected_bounds", "expected_month"),
    [
        (
            ["--start-date", "2025-05-10", "--end-draw", "4884"],
            date(2025, 5, 20),
            (4900, 4884),
            (2025, 5),
        ),
        (
            ["--start-week", "2025.19", "--end-draw", "4884"],
            date(2025, 5, 20),
            (4900, 4884),
            (2025, 5),
        ),
        (
            ["--start-draw", "4901", "--end-date", "2025-05-11"],
            date(2025, 6, 1),
            (4901, 4900),
            (2025, 5),
        ),
        (
            ["--start-draw", "4902", "--end-week", "2025.20"],
            date(2025, 6, 1),
            (4902, 4900),
            (2025, 5),
        ),
        (
            ["--start-draw", "4902", "--end-date", "2025-06-01"],
            date(2025, 5, 10),
            (4902, 4900),
            (2025, 5),
        ),
        (
            ["--start-draw", "4902", "--end-week", "2025.23"],
            date(2025, 5, 10),
            (4902, 4900),
            (2025, 5),
        ),
        (
            ["--start-draw", "4902", "--end-week", "2025.20.1"],
            date(2025, 6, 1),
            (4902, 4900),
            (2025, 5),
        ),
        (
            ["--start-draw", "4900", "--end-draw", "4901"],
            date(2025, 1, 20),
            (4900, 4884),
            (2025, 1),
        ),
        (
            ["--start-draw", "4881", "--end-week", "2024.52.1"],
            date(2025, 1, 20),
            (4881, 4880),
            (2024, 12),
        ),
    ],
)
def test_main_resolved_start_after_end_fails_without_fetching(
    argv, today, expected_bounds, expected_month, capsys
):
    """A resolved start after an explicit end errors before any draw is fetched."""
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(
        {
            (2024, 12): [
                DatepickerEntry(date=date(2024, 12, 26), draw_number=4880),
                DatepickerEntry(date=date(2024, 12, 29), draw_number=4881),
            ],
            (2025, 1): [DatepickerEntry(date=date(2025, 1, 18), draw_number=4884)],
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
                DatepickerEntry(date=date(2025, 5, 24), draw_number=4902),
            ],
        },
        today=today,
        fetched=fetched,
        month_calls=month_calls,
    )

    exit_code = run_main(dependencies, argv)
    captured = capsys.readouterr()

    start, end = expected_bounds
    assert (exit_code, captured.out, captured.err.splitlines()[-1]) == (
        1,
        "",
        f"--start bound resolved to draw {start}, which must not be"
        f" greater than --end bound (draw {end})",
    )
    assert set(month_calls) == {expected_month}
    assert fetched == []


def test_main_start_draw_end_date_prints_report(capsys):
    """--start-draw/--end-date prints the report for the resolved end draw."""
    dependencies = _may_10_draw_dependencies(today=date(2025, 6, 1))

    exit_code = run_main(
        dependencies, ["--start-draw", "4900", "--end-date", "2025-05-10"]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0, predictions: 39"


_DEFAULT_DRAW_REPORT = """eligible: 13, excluded: 0, predictions: 39
bins: 2, target precision: 2.00σ, achieved precision: 1.15σ
The probability grid cannot support five populated bins.
Showing the maximum number of bins falls short of the requested precision.

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ) \
| Corrected 95% PI
0-33%   |          26 |          25.0% |     0.0% | -25.0 pp | -3.61 |    1.15 \
| 11.5%–38.5% *
33-100% |          13 |          50.0% |   100.0% | +50.0 pp | +3.61 |    1.23 \
| 23.1%–76.9% *

Weighted mean absolute gap: 33.3 pp
Largest absolute gap: 50.0 pp
Significant bins: 2 of 2
* Observed frequency outside the corrected 95% prediction interval.
"""


@pytest.mark.parametrize(
    "start",
    [
        ["--start-draw", "4900"],
        ["--start-date", "2025-05-10"],
        ["--start-week", "2025.19"],
    ],
)
@pytest.mark.parametrize(
    ("sigma", "summary", "shortfall"),
    [
        (
            [],
            "bins: 5, target precision: 2.00σ, achieved precision: 0.10σ",
            [
                "The Period cannot support five bins at the requested precision.",
                "Showing five bins at the best achievable precision.",
            ],
        ),
        (
            ["--sigma", "2.0"],
            "bins: 5, target precision: 2.00σ, achieved precision: 0.10σ",
            [
                "The Period cannot support five bins at the requested precision.",
                "Showing five bins at the best achievable precision.",
            ],
        ),
        (
            ["--sigma", "0.1001"],
            "bins: 5, target precision: 0.10σ, achieved precision: 0.10σ",
            [],
        ),
    ],
)
def test_main_report_selects_bins_and_shortfall_for_sigma(
    start, sigma, summary, shortfall, capsys
):
    matches = [
        make_match(
            outcome_probability=OutcomeProbability(
                home=Decimal(home), draw=Decimal(draw), away=Decimal(away)
            )
        )
        for home, draw, away in [
            ("0.01", "0.10", "0.89"),
            ("0.04", "0.17", "0.79"),
        ]
    ]
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        draws={4900: make_draw(draw_number=4900, matches=matches)},
        today=date(2025, 5, 20),
    )

    exit_code = run_main(dependencies, [*start, "--end-draw", "4900", *sigma])
    captured = capsys.readouterr()

    lines = captured.out.splitlines()
    assert (
        exit_code,
        captured.err,
        lines[: lines.index("")],
        [line.split("|")[0].strip() for line in lines if line[:1].isdigit()],
    ) == (
        0,
        "",
        ["eligible: 2, excluded: 0, predictions: 6", summary, *shortfall],
        ["0-2%", "2-6%", "6-14%", "14-80%", "80-100%"],
    )


def test_main_start_week_end_draw_prints_report(capsys):
    """An indexed start week sets the inclusive start of the report."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 8), draw_number=4899),
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
            ]
        },
        draws={4900: make_draw(draw_number=4900)},
        today=date(2025, 5, 20),
        fetched=fetched,
    )

    exit_code = run_main(
        dependencies, ["--start-week", "2025.19.2", "--end-draw", "4900"]
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err, fetched) == (
        0,
        _DEFAULT_DRAW_REPORT,
        "",
        [4900],
    )


def test_main_start_draw_end_week_prints_report(capsys):
    """An indexed end week sets the inclusive end of the report."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
                DatepickerEntry(date=date(2025, 5, 11), draw_number=4901),
            ]
        },
        draws={4900: make_draw(draw_number=4900)},
        today=date(2025, 6, 1),
        fetched=fetched,
    )

    exit_code = run_main(
        dependencies, ["--start-draw", "4900", "--end-week", "2025.19.1"]
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err, fetched) == (
        0,
        _DEFAULT_DRAW_REPORT,
        "",
        [4900],
    )


@pytest.mark.parametrize("target", ["2000-01-01", "2099-01-01"])
def test_main_reports_draw_not_found(target, capsys):
    """Exhausted forward resolution maps DrawNotFound to exit 1 and stderr."""
    dependencies = make_dependencies(today=_FIXED_TODAY)

    exit_code = run_main(dependencies, ["--date", target])
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err) == (
        1,
        "",
        f"No draw found within 12 months of {target}\n",
    )


@pytest.mark.parametrize(
    ("flag", "value", "limit"),
    [
        ("--end-date", "2025-05-15", "2025-05-15"),
        ("--end-week", "2025.20", "2025-05-18"),
        ("--end-week", "2025.20.1", "2025-05-11"),
    ],
)
def test_main_reports_end_bound_without_preceding_draw(flag, value, limit, capsys):
    fetched: list[int] = []
    diagnostics: list[str] = []
    dependencies = make_dependencies(
        today=date(2025, 6, 1), diagnostics=diagnostics, fetched=fetched
    )

    exit_code = run_main(dependencies, ["--start-draw", "4884", flag, value])
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err) == (
        1,
        "",
        f"No draw found within 12 months of {limit}\n",
    )
    assert (diagnostics, fetched) == ([], [])


@pytest.mark.parametrize(
    ("argv", "week", "dates"),
    [
        (["--week", "2024.52.3"], "2024.52", "2024-12-26, 2024-12-29"),
        (["--week", "2025.01.3"], "2025.1", "2024-12-30, 2025-01-04"),
        (
            ["--start-week", "2025.01.3", "--end-draw", "4882"],
            "2025.1",
            "2024-12-30, 2025-01-04",
        ),
    ],
)
def test_main_reports_excessive_week_index(
    argv, week, dates, cross_year_week_months, capsys
):
    months = {
        **cross_year_week_months,
        (2024, 12): [
            *cross_year_week_months[(2024, 12)],
            DatepickerEntry(date=date(2024, 12, 26), draw_number=4880),
            DatepickerEntry(date=date(2024, 12, 29), draw_number=4881),
        ],
    }
    fetched: list[int] = []
    dependencies = make_dependencies(months, fetched=fetched)

    exit_code = run_main(dependencies, argv)
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err) == (
        1,
        "",
        f"Error: Week {week} has 2 draws (dates: {dates}). "
        f"Use --week {week}.1 or --week {week}.2.\n",
    )
    assert fetched == []


def test_main_returns_network_error_to_stderr(capsys):
    """A request failure in the display path maps to exit 1 and stderr."""

    def raise_network(number: int) -> Draw:
        raise RequestException("connection refused")

    dependencies = replace(
        make_dependencies(today=_FIXED_TODAY),
        fetch_draw=raise_network,
    )

    exit_code = run_main(dependencies, ["--draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "connection refused" in captured.err
    assert captured.out == ""


def test_main_invalid_date_reports_error(capsys):
    """An unparseable --date maps to exit 1 and a stderr message."""
    dependencies = make_dependencies()

    exit_code = run_main(dependencies, ["--date", "not-a-date"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Invalid date" in captured.err
    assert captured.out == ""


def test_main_spanning_report_errors_when_anchor_has_no_close_time(capsys):
    """A spanning report whose anchor has no close time exits 1 with stderr."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 17), draw_number=4901)]},
        draws={4900: make_draw(draw_number=4900, reg_close_time=None)},
        today=date(2025, 5, 20),
        fetched=fetched,
    )

    exit_code = run_main(dependencies, ["--start-draw", "4900", "--end-draw", "4901"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Draw 4900 has no close time" in captured.err
    assert captured.out == ""
    assert fetched == [4900]


def test_main_end_date_takes_precedence_over_end_week_and_end_draw(capsys):
    """When all three end flags are given, the date bound selects the end."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
                DatepickerEntry(date=date(2025, 5, 17), draw_number=4901),
                DatepickerEntry(date=date(2025, 5, 25), draw_number=4902),
            ]
        },
        draws={
            4900: make_draw(draw_number=4900),
            4901: make_draw(draw_number=4901),
            4902: make_draw(draw_number=4902),
        },
        today=date(2025, 6, 1),
        fetched=fetched,
    )

    exit_code = run_main(
        dependencies,
        [
            "--start-draw",
            "4900",
            "--end-date",
            "2025-05-25",
            "--end-week",
            "2025.19",
            "--end-draw",
            "4900",
        ],
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert fetched == [4900, 4901, 4902]
    assert captured.out.splitlines()[0] == "eligible: 39, excluded: 0, predictions: 117"


def test_main_end_week_takes_precedence_over_end_draw(capsys):
    """When --end-week and --end-draw compete, the week bound selects the end."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {
            (2025, 5): [
                DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
                DatepickerEntry(date=date(2025, 5, 17), draw_number=4901),
            ]
        },
        draws={
            4900: make_draw(draw_number=4900),
            4901: make_draw(draw_number=4901),
        },
        today=date(2025, 6, 1),
        fetched=fetched,
    )

    exit_code = run_main(
        dependencies,
        ["--start-draw", "4900", "--end-week", "2025.19", "--end-draw", "4901"],
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert fetched == [4900]
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0, predictions: 39"


def _may_10_draw_dependencies(*, today: date) -> Dependencies:
    return make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        draws={4900: make_draw(draw_number=4900)},
        today=today,
    )
