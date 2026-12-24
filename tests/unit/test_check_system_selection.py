"""System selection through the injected CLI boundary."""

import re
from dataclasses import replace
from decimal import Decimal

from stryktips.dependencies import Dependencies
from stryktips.models import DrawResult, Odds, SvenskaFolket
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


def test_empty_system_is_currently_reported_as_unavailable(capsys):
    dependencies = symmetric_dependencies()
    draw = replace(dependencies.fetch_draw(4900), sales=Decimal(0))
    dependencies = replace(dependencies, fetch_draw=lambda number: draw)

    exit_code = run_main(
        dependencies, ["check-system", "--draw", "4900", "--min-profit", "0"]
    )
    output = capsys.readouterr().out

    assert (
        exit_code,
        "System unavailable: missing usable Odds or sales." in output,
    ) == (
        0,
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
