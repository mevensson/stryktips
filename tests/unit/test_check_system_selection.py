"""System selection through the injected CLI boundary."""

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


@pytest.fixture
def no_qualifying_rows_dependencies():
    draw = symmetric_dependencies().fetch_draw(4900)
    entries = [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]
    return replace(
        make_dependencies(
            {(2025, 5): entries}, draws={4900: draw}, today=date(2025, 5, 31)
        ),
        fetch_draw_result=lambda number: DrawResult(
            {tier: PublishedPrize(Decimal(25), 1) for tier in range(10, 14)}
        ),
    )


@pytest.mark.parametrize(
    "selector", ["--draw 4900", "--start-draw 4900 --end-draw 4900"]
)
def test_replay_without_qualifying_rows_keeps_the_hit_table(
    selector, no_qualifying_rows_dependencies, capsys
):
    exit_code = run_main(
        no_qualifying_rows_dependencies,
        f"check-system {selector} --min-profit 999999999999999".split(),
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.err) == (0, "")
    assert "Max Rows unlimited" in captured.out
    assert "Systems    0 of 1 Draws" in captured.out
    assert "Skipped    1 Draw  |  no qualifying Rows: 1" in captured.out
    assert "0 Rows  |  Stake 0 kr" in captured.out
    assert (
        "Finances   0 of 0 Systems  |  Stake 0 kr  |  0 estimated prizes"
        in captured.out
    )
    assert [
        " ".join(line.split())
        for line in captured.out.splitlines()
        if line.lstrip().startswith(
            ("Correct   Hit ", "10 ", "11 ", "12 ", "13 ", "10–")
        )
    ] == [
        "Correct Hit % Expected Rows Actual Rows Forecast Historical "
        "Forecast profit Actual profit",
        *(
            f"{correct} - - - - - - -"
            for correct in ("10", "11", "12", "13", "10–11", "10–12", "10–13")
        ),
    ]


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
