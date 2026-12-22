"""System selection through the injected CLI boundary."""

from dataclasses import replace
from decimal import Decimal

from stryktips.models import DrawResult, Odds, SvenskaFolket
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_check_system_selects_distinct_highest_profit_rows_in_stable_order(capsys):
    shares = SvenskaFolket(Decimal(25), Decimal(25), Decimal(50))
    odds = Odds(Decimal(3), Decimal(3), Decimal(3))
    matches = [
        make_match(event_number=number, svenska_folket=shares, odds=odds)
        for number in range(1, 14)
    ]
    draw = replace(
        make_draw(draw_number=4900, matches=matches), sales=Decimal("1000000000")
    )
    dependencies = replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: DrawResult(prizes={}),
    )

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "2", "--rows", "3"],
    )
    captured = capsys.readouterr()

    # For d misses and m of those results being 2, multiplicity is
    # C(13,d)*C(d,m); public hits are Bin(13-m,.25) + Bin(m,.50).
    # Independently computed tiers: 1.0240476924, .8852120009,
    # 2.088977011, 10.944021155.
    assert (
        exit_code,
        captured.err,
        [line for line in captured.out.splitlines() if line.startswith("Row ")],
    ) == (
        0,
        "",
        [
            "Row 1: 1111111111111 3.00 14.94",
            "Row 2: 111111111111X 3.00 14.94",
            "Row 3: 11111111111X1 3.00 14.94",
        ],
    )
