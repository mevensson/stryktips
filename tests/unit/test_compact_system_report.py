"""Compact Period hit reporting through the injected CLI."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from stryktips.models import (
    DatepickerEntry,
    DrawResult,
    Odds,
    OutcomeProbability,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_period_hit_table_counts_unions_and_all_unpaid_rows(capsys):  # noqa: PLR0915 - complete CLI journey
    entries = [
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
        DatepickerEntry(date=date(2025, 5, 17), draw_number=4901),
    ]
    draws = {}
    for number, uncertain_matches in ((4900, 2), (4901, 1)):
        matches = [
            make_match(
                event_number=i,
                odds=(
                    Odds(Decimal(21), Decimal(8), Decimal(8))
                    if number == 4900
                    else Odds(Decimal(10), Decimal("1.25"), Decimal(10))
                ),
                svenska_folket=SvenskaFolket(
                    Decimal("99.35"), Decimal("0.65"), Decimal(0)
                ),
            )
            if i <= uncertain_matches
            else make_match(
                event_number=i,
                svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
                outcome_probability=OutcomeProbability(
                    Decimal(1), Decimal(0), Decimal(0)
                ),
            )
            for i in range(1, 14)
        ]
        draws[number] = replace(
            make_draw(draw_number=number, matches=matches), sales=Decimal(200)
        )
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
    # 4901 selects X (.1/.8/.1). Each other Match is certain.
    # In 4900, X2 and 2X each hit 12 twice but contribute once to its
    # 12-hit union. Both Rows actually hit 11, while 4901 hits 12.
    # All published prizes are zero, so none of these hits are payments.
    # Hit percentages average Draw-level unions, not individual Row chances;
    # range expectations sum unrounded tier expectations before formatting.
    lines = [" ".join(line.split()) for line in captured.out.splitlines()]
    header = "Correct Hit % Expected Rows Actual Rows"
    table = (
        lines[lines.index(header) : lines.index(header) + 7] if header in lines else []
    )
    assert (exit_code, captured.err, table) == (
        0,
        "",
        [
            header,
            "10 0.0% 0.0 0",
            "11 32.4% 0.7 2",
            "12 41.1% 1.2 1",
            "13 57.6% 1.2 0",
            "10–12 60.0% 1.8 3",
            "10–13 100.0% 3.0 3",
        ],
    )
