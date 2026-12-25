"""CLI accounting for unavailable System replays."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

from requests.exceptions import JSONDecodeError

from stryktips.api import DrawNotFoundError
from stryktips.models import (
    DatepickerEntry,
    Draw,
    DrawResult,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_missing_resolved_draw_has_same_compact_report_for_draw_and_period(capsys):  # noqa: PLR0915 - compare complete CLI journeys
    today = date(2025, 5, 10)
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=today, draw_number=4900)]}, today=today
    )

    def missing_draw(number: int) -> Draw:
        raise DrawNotFoundError(f"Draw {number} not found")

    dependencies = replace(dependencies, fetch_draw=missing_draw)
    common = "--min-profit 0 --max-rows 1"

    draw_status = run_main(dependencies, f"check-system --draw 4900 {common}".split())
    draw_output = capsys.readouterr()
    period_status = run_main(
        dependencies,
        f"check-system --start-draw 4900 --end-draw 4900 {common}".split(),
    )
    period_output = capsys.readouterr()

    draw_lines = draw_output.out.splitlines()
    period_lines = period_output.out.splitlines()
    hit_lines = [
        " ".join(line.split()[:4])
        for line in period_lines
        if line.strip().startswith(("10 ", "11 ", "12 ", "13 ", "10–"))
    ]
    assert draw_lines[0].startswith("Draw 4900  |")
    assert period_lines[0].startswith("Period 4900–4900  |")
    assert draw_lines[1:] == period_lines[1:]
    assert (
        draw_status,
        period_status,
        draw_output.err,
        period_output.err,
        "Systems    0 of 1 Draws" in period_output.out,
        "Skipped    1 Draw  |  not found: 1" in period_output.out,
        hit_lines,
    ) == (
        0,
        0,
        "",
        "",
        True,
        True,
        [
            "10 - - -",
            "11 - - -",
            "12 - - -",
            "13 - - -",
            "10–11 - - -",
            "10–12 - - -",
            "10–13 - - -",
        ],
    )


def test_period_result_request_failure_is_fatal_even_for_invalid_json(capsys):
    today = date(2025, 5, 10)
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=today, draw_number=4900)]},
        today=today,
        draws={4900: make_draw(draw_number=4900)},
    )
    # requests' JSONDecodeError is also a ValueError.
    error = JSONDecodeError("Invalid response", "?", 0)

    def failed_result(number: int) -> DrawResult:
        raise error

    args = "check-system --start-draw 4900 --min-profit 0 --max-rows 1"

    status = run_main(
        replace(dependencies, fetch_draw_result=failed_result), args.split()
    )
    captured = capsys.readouterr()

    assert (status, captured.out, captured.err) == (1, "", f"{error}\n")


def test_period_start_after_latest_draw_has_no_systems(capsys):
    today = date(2025, 5, 10)
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=today, draw_number=4900)]}, today=today
    )
    args = "check-system --start-draw 4901 --min-profit 0 --max-rows 1"

    status = run_main(dependencies, args.split())
    captured = capsys.readouterr()

    assert (status, captured.err) == (0, "")
    assert "Period 4901–4900  |" in captured.out
    assert "Systems    0 of 0 Draws" in captured.out
    assert "Skipped    0 Draws" in captured.out
    assert any(
        line.split() == ["10–13", "-", "-", "-", "-", "-", "-", "-"]
        for line in captured.out.splitlines()
    )


def make_period_scenario() -> tuple[
    list[DatepickerEntry], dict[int, Draw], dict[int, DrawResult]
]:
    start = date(2025, 5, 1)
    entries = [
        DatepickerEntry(date=start + timedelta(days=index), draw_number=4900 + index)
        for index in range(6)
    ]
    draws = {}
    for index, entry in enumerate(entries):
        share = Decimal(("99.34", "99.35", "99.35", "0.001", "99.35", "99.35")[index])
        matches = [
            make_match(
                event_number=number,
                home_score=None if index == 4 and number == 1 else 1,
                svenska_folket=SvenskaFolket(
                    share if number == 13 else Decimal(100),
                    100 - share if number == 13 else Decimal(0),
                    Decimal(0),
                ),
                odds=None,
            )
            for number in range(1, 14)
        ]
        draws[entry.draw_number] = replace(
            make_draw(
                draw_number=entry.draw_number,
                matches=matches,
                reg_close_time=datetime.combine(entry.date, datetime.min.time()),
            ),
            sales=(None if index == 2 else Decimal(10 if index == 1 else 10000)),
        )
    results = {
        4900: DrawResult(
            {12: PublishedPrize(Decimal(0), 7), 13: PublishedPrize(Decimal(20), None)}
        ),
        4901: DrawResult(
            {12: PublishedPrize(Decimal(25), 7), 13: PublishedPrize(Decimal(0), 0)}
        ),
        4902: DrawResult(
            {12: PublishedPrize(Decimal(25), 7), 13: PublishedPrize(Decimal(25), 7)}
        ),
        4903: DrawResult(
            {12: PublishedPrize(None, 7), 13: PublishedPrize(Decimal(0), 7)}
        ),
        4904: DrawResult({}),
    }
    return entries, draws, results


def test_check_system_period_groups_skips_by_reason(capsys):  # noqa: PLR0915 - complete CLI journey
    entries, draws, results = make_period_scenario()
    fetched: list[int] = []
    result_calls: list[int] = []
    months: list[tuple[int, int]] = []
    diagnostics: list[str] = []

    def fetch_result(number: int) -> DrawResult:
        result_calls.append(number)
        if number == 4905:
            raise ValueError("Result for Draw 4905 is unavailable")
        return results[number]

    dependencies = replace(
        make_dependencies(
            {(2025, 5): entries},
            draws=draws,
            today=entries[-1].date,
            fetched=fetched,
            month_calls=months,
            diagnostics=diagnostics,
        ),
        fetch_draw_result=fetch_result,
    )

    exit_code = run_main(
        dependencies,
        [
            "check-system",
            "--start-date",
            "2025-05-01",
            "--min-profit",
            "0",
            "--max-rows",
            "1",
        ],
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.err, fetched, result_calls, months) == (
        0,
        "",
        list(range(4900, 4906)),
        list(range(4900, 4906)),
        [(2025, 5), (2025, 5)],
    )
    assert "Systems    0 of 6 Draws" in captured.out
    assert (
        "Skipped    6 Draws  |  missing Odds: 3; missing sales: 1; "
        "result unavailable: 1; unplayed Match: 1" in captured.out
    )
