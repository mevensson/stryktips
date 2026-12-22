"""Public CLI prize-comparison journeys with deterministic I/O."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import (
    DatepickerEntry,
    Draw,
    DrawResult,
    Match,
    Odds,
    OutcomeProbability,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


@pytest.mark.parametrize(
    ("sales", "selected", "estimates"),
    [
        (None, False, ["N/A", "N/A", "N/A", "N/A"]),
        (Decimal(0), False, ["N/A", "N/A", "0", "0"]),
        (Decimal(200), True, ["N/A", "N/A", "15", "0"]),
    ],
    ids=["missing-sales", "zero-sales", "positive-sales"],
)
def test_check_system_uses_sales_for_selection_and_actual_prizes(
    sales, selected, estimates, capsys
):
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
    draw = replace(make_draw(draw_number=4900, matches=matches), sales=sales)
    prizes = {tier: PublishedPrize(Decimal(25), 7) for tier in range(10, 14)}
    dependencies = replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: DrawResult(prizes=prizes),
    )

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "0", "--rows", "1"],
    )
    captured = capsys.readouterr()

    rows = [
        line.split()
        for line in captured.out.splitlines()
        if line.startswith(("10 ", "11 ", "12 ", "13 "))
    ]
    assert (
        exit_code,
        captured.err,
        [line for line in captured.out.splitlines() if line.startswith("Row 1:")],
        [row[1:4] for row in rows],
        "*" not in captured.out and "cap" not in captured.out.lower(),
    ) == (
        0,
        "",
        ["Row 1: X111111111111 0.50 33.50"] * 2 if selected else [],
        [[estimate, "25", "7"] for estimate in estimates],
        True,
    )


@pytest.mark.parametrize(
    ("selector", "rare_matches", "expected_calls", "estimated"),
    [
        (
            ["--draw", "4900"],
            3,
            [("draw", 4900), ("result", 4900)],
            ["0", "0", "0", "260"],
        ),
        (
            ["--date", "2025-05-10"],
            4,
            [("month", 2025, 5), ("draw", 4900), ("result", 4900)],
            ["0", "0", "27", "2,600"],
        ),
        (
            ["--week", "2025.19.2"],
            7,
            [("month", 2025, 5), ("draw", 4900), ("result", 4900)],
            ["64", "459", "15,476", "2,600,000"],
        ),
    ],
    ids=["draw", "date", "indexed-week"],
)
def test_check_system_compares_prizes_for_selected_draw(
    selector, rare_matches, expected_calls, estimated, capsys
):
    calls: list[tuple[str, int] | tuple[str, int, int]] = []
    dependencies = _comparison_dependencies(rare_matches, calls)

    exit_code = run_main(
        dependencies, ["check-system", *selector, "--min-profit", "0", "--rows", "1"]
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.err, calls) == (0, "", expected_calls)
    assert "Draw 4900" in captured.out
    assert "System unavailable: missing usable Odds" in captured.out
    assert "1X21X21X21X21" in captured.out
    assert [
        line.split() for line in captured.out.splitlines() if line.strip()[:1].isdigit()
    ] == [
        ["10", estimated[0], "136", "25,703"],
        ["11", estimated[1], "625", "2,684"],
        ["12", estimated[2], "12,876", "163"],
        ["13", estimated[3], "1,119,407", "5"],
    ]


def _comparison_dependencies(
    rare_matches: int, calls: list[tuple[str, int] | tuple[str, int, int]]
) -> Dependencies:
    draw = replace(
        make_draw(draw_number=4900, matches=_matches(rare_matches)),
        sales=Decimal("1000000000"),
    )
    result = DrawResult(
        prizes={
            10: PublishedPrize(Decimal(136), 25703),
            11: PublishedPrize(Decimal(625), 2684),
            12: PublishedPrize(Decimal(12876), 163),
            13: PublishedPrize(Decimal(1119407), 5),
        }
    )

    def fetch_month(year: int, month: int) -> list[DatepickerEntry]:
        calls.append(("month", year, month))
        return [
            DatepickerEntry(date=date(2025, 5, 8), draw_number=4899),
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
        ]

    def fetch_draw(number: int) -> Draw:
        calls.append(("draw", number))
        return draw

    def fetch_result(number: int) -> DrawResult:
        calls.append(("result", number))
        return result

    return replace(
        make_dependencies(),
        fetch_month_entries=fetch_month,
        fetch_draw=fetch_draw,
        fetch_draw_result=fetch_result,
    )


def _matches(rare_matches: int) -> list[Match]:
    scores = [(2, 0), (1, 1), (0, 2)]
    matches = []
    for index in range(13):
        outcome = index % 3
        shares = [Decimal(0)] * 3
        shares[outcome] = Decimal(10 if index >= 13 - rare_matches else 100)
        shares[(outcome + 1) % 3] = 100 - shares[outcome]
        home, away = scores[outcome]
        matches.append(
            make_match(
                event_number=index + 1,
                home_score=home,
                away_score=away,
                svenska_folket=SvenskaFolket(*shares),
                odds=None,
            )
        )
    return matches
