"""CLI accounting for unavailable Period prize comparisons."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

from requests.exceptions import JSONDecodeError

from stryktips.models import (
    DatepickerEntry,
    Draw,
    DrawResult,
    PublishedPrize,
    SvenskaFolket,
)
from stryktips.period_prizes import PeriodTier, aggregate_period_prizes
from stryktips.prize_display import format_period_comparison
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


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


def test_period_start_after_latest_draw_has_no_pairs(capsys):
    today = date(2025, 5, 10)
    dependencies = make_dependencies(
        {(2025, 5): [DatepickerEntry(date=today, draw_number=4900)]}, today=today
    )
    args = "check-system --start-draw 4901 --min-profit 0 --max-rows 1"

    status = run_main(dependencies, args.split())
    captured = capsys.readouterr()

    assert (status, captured.err, "Draws collected: 0" in captured.out) == (0, "", True)
    assert captured.out.count("N/A") == 8
    assert captured.out.count("Hit 10: - - 0 0 -") == 2
    assert captured.out.count("Any payment: - - 0 0 -") == 2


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


def test_period_prizes_average_only_available_pairs():
    _, draws, results = make_period_scenario()

    def fetch_result(number: int) -> DrawResult:
        if number == 4905:
            raise ValueError("Result for Draw 4905 is unavailable")
        return results[number]

    period = aggregate_period_prizes(list(draws.values()), fetch_result)

    assert period.tiers == (
        PeriodTier(10, 0, None, None),
        PeriodTier(11, 0, None, None),
        PeriodTier(12, 2, Fraction(0), Fraction(25, 2)),
        PeriodTier(13, 2, Fraction(1300), Fraction(10)),
    )


def test_period_prizes_accepts_one_pass_draws():
    _, draws, results = make_period_scenario()
    observed = []

    def fetch_result(number: int) -> DrawResult:
        if number == 4905:
            raise ValueError("Result unavailable")
        return results[number]

    period = aggregate_period_prizes(
        iter(draws.values()),
        fetch_result,
        on_comparison=lambda draw, comparison: observed.append(draw.draw_number),
    )

    assert period.collected == len(draws)
    assert period.omissions
    assert observed == [4900, 4901, 4902, 4903]


def test_period_report_breaks_down_omissions_and_confirmed_zeroes_per_tier():
    _, draws, results = make_period_scenario()

    def fetch_result(number: int) -> DrawResult:
        if number == 4905:
            raise ValueError("Result for Draw 4905 is unavailable")
        return results[number]

    report = format_period_comparison(
        aggregate_period_prizes(list(draws.values()), fetch_result)
    )

    assert all(
        line in report
        for line in (
            "Tier 10: 6 omitted (2 whole Draws, 1 missing sales, "
            "3 zero hit fraction); 0 confirmed zero",
            "Tier 12: 4 omitted (2 whole Draws, 1 missing sales, "
            "1 missing published prize); 1 confirmed zero",
            "Tier 13: 4 omitted (2 whole Draws, 1 missing sales, "
            "1 no published winners); 1 confirmed zero",
        )
    )


def test_check_system_period_reports_omissions_and_retains_available_pairs(capsys):  # noqa: PLR0915 - complete CLI journey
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
    assert "Draws collected: 6" in captured.out
    assert [
        line.split()[:4]
        for line in captured.out.splitlines()
        if line.strip().startswith(("10 ", "11 ", "12 ", "13 "))
    ] == [
        ["10", "0", "N/A", "N/A"],
        ["11", "0", "N/A", "N/A"],
        ["12", "2", "0", "12"],
        # 4900 pays below the floor; 4903's 26,000 kr estimate is limited
        # to 2,600 kr. A missing winner count still permits the known 20 kr.
        ["13", "2", "1,300", "10"],
    ]
    report = "\n".join([captured.out, *diagnostics]).lower()
    assert all(
        reason in report
        for reason in (
            "4904",
            "unplayed",
            "4905",
            "unavailable",
            "missing sales",
            "zero hit fraction",
            "published",
            "winners",
            "omitted",
        )
    )
    assert "2 draws omitted" in report
    assert all(
        line in report
        for line in ("10: 6 omitted", "11: 6 omitted", "12: 4 omitted", "13: 4 omitted")
    )
