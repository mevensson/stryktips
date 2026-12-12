"""CLI behavior tests for stryktips.core, exercised through main().

Every test drives the CLI through ``main`` with dependencies injected through
the public ``create_dependencies`` seam, so no private helper is called or
mocked.
"""

from datetime import date

from requests import RequestException

from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, Draw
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


def test_main_draw_flag_does_not_consult_datepicker(capsys):
    """--draw resolves to the given number without a datepicker lookup."""

    def unexpected_lookup(year: int, month: int) -> list[DatepickerEntry]:
        raise AssertionError("--draw must not consult the datepicker")

    dependencies = Dependencies(
        fetch_draw=lambda number: make_draw(draw_number=number),
        fetch_month_entries=unexpected_lookup,
        clock=lambda: _FIXED_TODAY,
        diagnostic=lambda message: None,
    )

    exit_code = run_main(dependencies, ["--draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset Draw 4900" in captured.out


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


def test_main_start_draw_end_draw_prints_bucket_report(capsys):
    """--start-draw/--end-draw prints the bucket report for the single draw."""
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        draws={4900: make_draw(draw_number=4900)},
        today=date(2025, 5, 20),
    )

    exit_code = run_main(dependencies, ["--start-draw", "4900", "--end-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0"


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
    assert captured.out.splitlines()[0] == "eligible: 26, excluded: 0"
    assert captured.out.count("eligible:") == 1
    assert fetched == [4901, 4902]


def test_main_start_draw_end_draw_reports_network_error_to_stderr(capsys):
    """A request failure while collecting the report maps to exit 1 and stderr."""

    def raise_network(number: int) -> Draw:
        raise RequestException("connection refused")

    dependencies = Dependencies(
        fetch_draw=raise_network,
        fetch_month_entries=make_dependencies(
            {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]}
        ).fetch_month_entries,
        clock=lambda: date(2025, 5, 20),
        diagnostic=lambda message: None,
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
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0"


def test_main_start_draw_after_default_end_prints_empty_report_without_fetch(capsys):
    """A start after the default end prints an empty report and never fetches."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {(2025, 1): [DatepickerEntry(date=date(2025, 1, 18), draw_number=4884)]},
        today=date(2025, 1, 20),
        fetched=fetched,
    )

    exit_code = run_main(dependencies, ["--start-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.strip() == "eligible: 0, excluded: 0"
    assert fetched == []


def test_main_start_date_end_draw_prints_report(capsys):
    """--start-date/--end-draw prints the report for the resolved start draw."""
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        draws={4900: make_draw(draw_number=4900)},
        today=date(2025, 6, 1),
    )

    exit_code = run_main(
        dependencies, ["--start-date", "2025-05-10", "--end-draw", "4900"]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0"


def test_main_start_date_resolved_after_end_draw_fails_without_fetching(capsys):
    """A resolved start after an explicit end errors before any draw is fetched."""
    fetched: list[int] = []
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        today=date(2025, 6, 1),
        fetched=fetched,
    )

    exit_code = run_main(
        dependencies, ["--start-date", "2025-05-10", "--end-draw", "4884"]
    )
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "must not be greater than" in captured.err
    assert "4900" in captured.err
    assert "4884" in captured.err
    assert fetched == []


def test_main_start_draw_end_date_prints_report(capsys):
    """--start-draw/--end-date prints the report for the resolved end draw."""
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
        draws={4900: make_draw(draw_number=4900)},
        today=date(2025, 6, 1),
    )

    exit_code = run_main(
        dependencies, ["--start-draw", "4900", "--end-date", "2025-05-10"]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0"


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
        "eligible: 13, excluded: 0\n20-30: 26 | 25% | 0% | -25%\n"
        "50-60: 13 | 50% | 100% | 50%\n",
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
        "eligible: 13, excluded: 0\n20-30: 26 | 25% | 0% | -25%\n"
        "50-60: 13 | 50% | 100% | 50%\n",
        "",
        [4900],
    )


def test_main_reports_draw_not_found(capsys):
    """Exhausted forward resolution maps DrawNotFound to exit 1 and stderr."""
    dependencies = make_dependencies(today=_FIXED_TODAY)

    exit_code = run_main(dependencies, ["--date", "2000-01-01"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "No draw found within 12 months of 2000-01-01" in captured.err
    assert captured.out == ""


def test_main_returns_network_error_to_stderr(capsys):
    """A request failure in the display path maps to exit 1 and stderr."""

    def raise_network(number: int) -> Draw:
        raise RequestException("connection refused")

    dependencies = Dependencies(
        fetch_draw=raise_network,
        fetch_month_entries=lambda year, month: [],
        clock=lambda: _FIXED_TODAY,
        diagnostic=lambda message: None,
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
    assert captured.out.splitlines()[0] == "eligible: 39, excluded: 0"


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
    assert captured.out.splitlines()[0] == "eligible: 13, excluded: 0"
