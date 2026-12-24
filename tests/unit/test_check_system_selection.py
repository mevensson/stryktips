"""System selection through the injected CLI boundary."""

import re
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import (
    DatepickerEntry,
    DrawResult,
    Odds,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_check_system_reports_payout_probability_for_selected_rows(capsys):
    dependencies = symmetric_dependencies()

    exit_code = run_main(
        dependencies,
        [
            "check-system",
            "--draw",
            "4900",
            "--min-profit",
            "2",
            "--max-rows",
            "3",
            "--min-row-difference",
            "1",
        ],
    )
    captured = capsys.readouterr()

    # The union of the three Rows' Hamming-distance <= 3 neighborhoods
    # contains 5927 equiprobable results; each hit pays.
    assert (
        exit_code,
        captured.err,
        re.findall(r"System Payout Probability:\s*([\d.]+%)", captured.out),
    ) == (0, "", ["0.37%"])


@pytest.mark.parametrize(
    ("selector", "period"),
    [
        (["--draw", "4900"], False),
        (["--start-draw", "4900", "--end-draw", "4900"], True),
    ],
    ids=["draw", "period"],
)
def test_no_qualifying_rows_abstains_but_preserves_prize_comparison(
    selector, period, capsys
):
    draw = symmetric_dependencies().fetch_draw(4900)
    entries = [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]
    dependencies = replace(
        make_dependencies(
            {(2025, 5): entries}, draws={4900: draw}, today=date(2025, 5, 31)
        ),
        fetch_draw_result=lambda number: DrawResult(
            {tier: PublishedPrize(Decimal(25), 1) for tier in range(10, 14)}
        ),
    )

    exit_code = run_main(
        dependencies, ["check-system", *selector, "--min-profit", "999999999999999"]
    )
    captured = capsys.readouterr()

    assert (
        exit_code,
        captured.err,
        "no qualifying rows" in captured.out.lower(),
        "missing usable odds" not in captured.out.lower(),
        bool(re.search(r"13\s+(?:1\s+)?17,448,305\s+25", captured.out)),
        (
            all(
                line in captured.out
                for line in (
                    "Hit 13: - - 0 1 -",
                    "Any payment: - - 0 1 -",
                    "Matched 10–13: 0 included, 1 omitted",
                    "Historical 10–13: gross -, cost -, net -, return -",
                )
            )
            if period
            else "cost" not in captured.out.lower()
        ),
    ) == (
        0,
        "",
        True,
        True,
        True,
        True,
    )


def symmetric_dependencies() -> Dependencies:
    shares = SvenskaFolket(Decimal(25), Decimal(25), Decimal(50))
    odds = Odds(Decimal(3), Decimal(3), Decimal(3))
    matches = [
        make_match(event_number=number, svenska_folket=shares, odds=odds)
        for number in range(1, 14)
    ]
    draw = replace(
        make_draw(draw_number=4900, matches=matches), sales=Decimal("1000000000")
    )
    return replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: DrawResult(prizes={}),
    )
