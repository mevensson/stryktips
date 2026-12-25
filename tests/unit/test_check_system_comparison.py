"""Replay selectors and selection settings through the injected CLI."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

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


@pytest.mark.parametrize(
    ("selector", "bounds"),
    [
        ("--draw 4900", "Draw 4900"),
        ("--date 2025-05-10", "Draw 4900"),
        ("--week 2025.19.2", "Draw 4900"),
        ("--start-week 2025.19.2 --end-draw 4900", "Period 4900–4900"),
    ],
)
def test_check_system_reports_resolved_bounds(selector, bounds, capsys):
    entries = [
        DatepickerEntry(date=date(2025, 5, 8), draw_number=4899),
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
    ]
    dependencies = replace(
        make_dependencies(
            {(2025, 5): entries},
            draws={4900: _sales_draw(None)},
            today=date(2025, 5, 10),
        ),
        fetch_draw_result=lambda number: DrawResult({}),
    )

    status = run_main(
        dependencies,
        f"check-system {selector} --min-profit 0.000 --max-rows 13".split(),
    )
    captured = capsys.readouterr()

    assert (status, captured.err, captured.out.splitlines()[:7]) == (
        0,
        "",
        [
            bounds,
            "Minimum profit: 0.000 kr",
            "Minimum Row Difference: 3",
            "Maximum Rows: 13",
            "Systems: 0 / 1 Draws",
            "Skipped Draws: 1 (missing sales: 1)",
            "Selected Rows: 0; total stake: 0 kr",
        ],
    )


@pytest.mark.parametrize(
    ("options", "rows"),
    [("", 1), ("--max-rows 13", 1), ("--min-row-difference 1", 2)],
)
def test_check_system_charges_actual_selected_row_cost(options, rows, capsys):
    dependencies = replace(
        make_dependencies(draws={4900: _sales_draw(Decimal(200))}),
        fetch_draw_result=lambda number: DrawResult(
            {tier: PublishedPrize(Decimal(25), 1) for tier in range(10, 14)}
        ),
    )

    status = run_main(
        dependencies, f"check-system --draw 4900 --min-profit 0 {options}".split()
    )
    captured = capsys.readouterr()

    assert (status, captured.err) == (0, "")
    assert f"Selected Rows: {rows}; total stake: {rows} kr" in captured.out


def _sales_draw(sales: Decimal | None) -> Draw:
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    matches = [
        match,
        *[
            make_match(
                event_number=number,
                svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
                outcome_probability=OutcomeProbability(
                    Decimal(1), Decimal(0), Decimal(0)
                ),
            )
            for number in range(2, 14)
        ],
    ]
    return replace(make_draw(draw_number=4900, matches=matches), sales=sales)
