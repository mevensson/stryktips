"""System selection through the injected CLI boundary."""

from dataclasses import replace
from decimal import Decimal

from stryktips.models import DrawResult, Odds, SvenskaFolket
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_check_system_selects_distinct_highest_profit_rows_in_stable_order(capsys):
    shares = SvenskaFolket(Decimal(25), Decimal(25), Decimal(25))
    odds = Odds(Decimal(3), Decimal(3), Decimal(3))
    matches = [
        make_match(event_number=number, svenska_folket=shares, odds=odds)
        for number in range(1, 14)
    ]
    draw = make_draw(draw_number=4900, matches=matches)
    dependencies = replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: DrawResult(prizes={}),
    )

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "5", "--rows", "3"],
    )
    captured = capsys.readouterr()

    # Each tier contributes .65 * tier share * (4/3)**k * (8/9)**(13-k).
    # The 10–12 sum is 6.22187869; adding 13 gives 17.16589985.
    assert (
        exit_code,
        captured.err,
        [line for line in captured.out.splitlines() if line.startswith("Row ")],
    ) == (
        0,
        "",
        [
            "Row 1: 1111111111111 5.22 17.17",
            "Row 2: 111111111111X 5.22 17.17",
            "Row 3: 1111111111112 5.22 17.17",
        ],
    )
