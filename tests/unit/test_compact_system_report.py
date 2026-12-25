"""Compact Period hit reporting through the injected CLI."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from stryktips.models import (
    DatepickerEntry,
    Draw,
    DrawResult,
    Odds,
    OutcomeProbability,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_period_hit_table_counts_unions_and_all_unpaid_rows(capsys):
    entries = [
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
        DatepickerEntry(date=date(2025, 5, 17), draw_number=4901),
    ]
    draws = {
        4900: _hit_report_draw(4900, 2, Odds(Decimal(21), Decimal(8), Decimal(8))),
        4901: _hit_report_draw(4901, 1, Odds(Decimal(99), Decimal(13), Decimal(99))),
    }
    dependencies = replace(
        make_dependencies({(2025, 5): entries}, draws=draws, today=entries[-1].date),
        fetch_draw_result=lambda number: DrawResult(
            {tier: PublishedPrize(Decimal(0), 1) for tier in range(10, 14)}
        ),
    )

    exit_code = run_main(
        dependencies,
        (
            "check-system --start-draw 4900 --end-draw 4901 --min-profit 0 "
            "--max-rows 2 --min-row-difference 2"
        ).split(),
    )
    captured = capsys.readouterr()

    # 4900 selects XX and 22 (.16/.42/.42 per uncertain Match);
    # 4901 selects X (.104/.792/.104). Each other Match is certain.
    # In 4900, X2 and 2X each hit 12 twice but contribute once to its
    # 12-hit union. Both Rows actually hit 11, while 4901 hits 12.
    # All published prizes are zero, so none of these hits are payments.
    # Hit percentages average Draw-level unions, not individual Row chances;
    # 10–12 expected Rows are 1.6472 + .208 = 1.8552, displayed as 1.9;
    # rounding each System first would instead give 1.6 + .2 = 1.8.
    table = [
        " ".join(line.split()[:4])
        for line in captured.out.splitlines()
        if line.startswith(("10 ", "11 ", "12 ", "13 ", "10–"))
    ]
    assert (exit_code, captured.err, table) == (
        0,
        "",
        [
            "10 0.0% 0.0 0",
            "11 32.4% 0.7 2",
            "12 41.5% 1.2 1",
            "13 57.2% 1.1 0",
            "10–11 32.4% 0.7 2",
            "10–12 60.4% 1.9 3",
            "10–13 100.0% 3.0 3",
        ],
    )


def test_10_to_11_total_counts_outcomes_once_and_all_hitting_rows(capsys):
    draw = _hit_report_draw(4900, 3, Odds(Decimal(21), Decimal(8), Decimal(8)))
    draw = replace(
        draw,
        matches=[
            replace(match, home_score=0, away_score=0 if i == 2 else 1)
            if i in (2, 3)
            else match
            for i, match in enumerate(draw.matches, 1)
        ],
    )
    dependencies = replace(
        make_dependencies(
            {(2025, 5): [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]},
            draws={4900: draw},
            today=date(2025, 5, 10),
        ),
        fetch_draw_result=lambda number: DrawResult(
            {
                tier: PublishedPrize(Decimal(5 if tier == 10 else 7), 1)
                for tier in range(10, 14)
            }
        ),
    )

    exit_code = run_main(
        dependencies,
        (
            "check-system --draw 4900 --min-profit 0 "
            "--max-rows 2 --min-row-difference 3"
        ).split(),
    )
    captured = capsys.readouterr()

    # Selected Rows start 111 and XXX; the first ends X, the second ends 1.
    # The Correct Row starts 1X2 and ends 1, so they hit 10 and 11.
    # Enumerating the three uncertain Matches gives union probability
    # .703648 and 1.022176 expected hits, counting overlapping hits twice.
    # Historical gross is 5 + 7 kr, less the full 2 kr stake.
    total = [
        " ".join(line.split())
        for line in captured.out.splitlines()
        if line.startswith("10–11 ")
    ]
    assert (
        exit_code,
        captured.err,
        [line.split()[:4] + line.split()[-1:] for line in total],
    ) == (
        0,
        "",
        [["10–11", "70.4%", "1.0", "2", "+10"]],
    )


def _hit_report_draw(number: int, uncertain_matches: int, odds: Odds) -> Draw:
    matches = [
        make_match(
            event_number=i,
            odds=odds,
            svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
        )
        if i <= uncertain_matches
        else make_match(
            event_number=i,
            svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
            outcome_probability=OutcomeProbability(Decimal(1), Decimal(0), Decimal(0)),
        )
        for i in range(1, 14)
    ]
    return replace(make_draw(draw_number=number, matches=matches), sales=Decimal(200))
