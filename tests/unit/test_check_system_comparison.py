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
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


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
    draw = make_draw(draw_number=4900, matches=_matches(rare_matches))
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
