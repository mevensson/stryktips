"""System selection through the injected CLI boundary."""

import re
from dataclasses import replace
from decimal import Decimal

from stryktips.dependencies import Dependencies
from stryktips.models import DrawResult, Odds, SvenskaFolket
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_check_system_selects_distinct_highest_profit_rows_in_stable_order(capsys):
    dependencies = symmetric_dependencies()

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "2", "--max-rows", "3"],
    )
    captured = capsys.readouterr()

    # For d misses and m of those results being 2, multiplicity is
    # C(13,d)*C(d,m); public hits are Bin(13-m,.25) + Bin(m,.50).
    # Independently computed tiers: 1.0240476924, .8852120009,
    # 2.088977011, 10.944021155.
    profit = captured.out.partition("Greedy System")[0]
    assert (
        exit_code,
        captured.err,
        [line for line in profit.splitlines() if line.startswith("Row ")],
    ) == (
        0,
        "",
        [
            "Row 1: 1111111111111 3.00 14.94",
            "Row 2: 111111111111X 3.00 14.94",
            "Row 3: 11111111111X1 3.00 14.94",
        ],
    )


def test_check_system_compares_payout_probabilities_for_diverging_systems(capsys):
    dependencies = symmetric_dependencies()

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "2", "--max-rows", "3"],
    )
    captured = capsys.readouterr()

    # All results have probability 1/3**13. Every 10–13 hit pays: independently
    # counting the union of each Row's Hamming-distance <= 3 neighborhoods
    # gives 5927 and 7881 results. This includes exact (13-correct) results
    # and counts overlapping payouts once. Equal profits use stable Row order.
    profit, _, greedy = captured.out.partition("Greedy System")

    def summary(section: str) -> tuple[list[str], list[str]]:
        return (
            re.findall(r"^Row \d+: ([1X2]{13})", section, re.MULTILINE),
            re.findall(r"System Payout Probability:\s*([\d.]+%)", section),
        )

    assert (exit_code, captured.err, summary(profit), summary(greedy)) == (
        0,
        "",
        (["1111111111111", "111111111111X", "11111111111X1"], ["0.37%"]),
        (["1111111111111", "111111XXXXXXX", "11XXXX1111XXX"], ["0.49%"]),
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
