"""Public CLI prize-comparison journeys with deterministic I/O."""

from dataclasses import replace
from datetime import date, datetime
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


def test_check_system_compares_paired_prizes_across_inclusive_period(capsys):  # noqa: PLR0915 - complete CLI journey
    calls: list[tuple[str, int] | tuple[str, int, int]] = []
    entries = [
        DatepickerEntry(date=date(2025, 5, 8), draw_number=4899),
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
        DatepickerEntry(date=date(2025, 5, 17), draw_number=4902),
        DatepickerEntry(date=date(2025, 5, 24), draw_number=4903),
    ]
    draws = {
        entry.draw_number: replace(
            make_draw(
                draw_number=entry.draw_number,
                reg_close_time=datetime.combine(entry.date, datetime.min.time()),
                matches=_matches(7),
            ),
            sales=Decimal("1000000000"),
        )
        for entry in entries
    }

    def fetch_month(year: int, month: int) -> list[DatepickerEntry]:
        calls.append(("month", year, month))
        return entries

    def fetch_draw(number: int) -> Draw:
        calls.append(("draw", number))
        return draws[number]

    def fetch_result(number: int) -> DrawResult:
        calls.append(("result", number))
        amounts = {4900: 100, 4902: 200, 4903: 300}
        return DrawResult(
            prizes={
                tier: PublishedPrize(
                    None if tier == 10 and number == 4902 else Decimal(amounts[number]),
                    1,
                )
                for tier in range(10, 14)
            }
        )

    dependencies = replace(
        make_dependencies(today=date(2025, 5, 31)),
        fetch_month_entries=fetch_month,
        fetch_draw=fetch_draw,
        fetch_draw_result=fetch_result,
    )

    exit_code = run_main(
        dependencies,
        [
            "check-system",
            "--start-week",
            "2025.19.2",
            "--end-draw",
            "4903",
            "--min-profit",
            "999999999999",
            "--max-rows",
            "1",
        ],
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.err, calls) == (
        0,
        "",
        [
            ("month", 2025, 5),
            ("draw", 4900),
            ("month", 2025, 5),
            ("draw", 4902),
            ("draw", 4903),
            ("result", 4900),
            ("result", 4902),
            ("result", 4903),
        ],
    )
    assert "Draws collected: 3" in captured.out
    assert [
        line.split()[:4]
        for line in captured.out.splitlines()
        if line.strip()[:1].isdigit()
    ] == [
        ["10", "2", "64", "200"],
        ["11", "3", "459", "200"],
        ["12", "3", "15,476", "200"],
        ["13", "3", "2,600,000", "200"],
    ]


@pytest.mark.parametrize(
    (
        "score",
        "prize",
        "tier",
        "payment",
        "actual_rows",
        "historical_full",
        "historical_lower",
    ),
    [
        (
            (0, 0),
            Decimal("25"),
            13,
            "yes",
            (
                "12 correct 20.000000% 0.200000 0 1.50 kr 0.00 kr",
                "13 correct 80.000000% 0.800000 1 32.00 kr 25.00 kr",
            ),
            "gross 25.00 kr, cost 1.00 kr, net 24.00 kr, return 2400.00%",
            "gross 0.00 kr, cost 1.00 kr, net -1.00 kr, return -100.00%",
        ),
        (
            (0, 0),
            Decimal(0),
            13,
            "no",
            (
                "12 correct 20.000000% 0.200000 0 1.50 kr 0.00 kr",
                "13 correct 80.000000% 0.800000 1 32.00 kr 0.00 kr",
            ),
            "gross 0.00 kr, cost 1.00 kr, net -1.00 kr, return -100.00%",
            "gross 0.00 kr, cost 1.00 kr, net -1.00 kr, return -100.00%",
        ),
        (
            (0, 0),
            None,
            13,
            "N/A",
            (
                "12 correct 20.000000% 0.200000 0 1.50 kr 0.00 kr",
                "13 correct 80.000000% 0.800000 1 32.00 kr N/A",
            ),
            "gross N/A, cost 1.00 kr, net N/A, return N/A",
            "gross 0.00 kr, cost 1.00 kr, net -1.00 kr, return -100.00%",
        ),
        (
            (1, 0),
            None,
            12,
            "N/A",
            (
                "12 correct 20.000000% 0.200000 1 1.50 kr N/A",
                "13 correct 80.000000% 0.800000 0 32.00 kr 0.00 kr",
            ),
            "gross N/A, cost 1.00 kr, net N/A, return N/A",
            "gross N/A, cost 1.00 kr, net N/A, return N/A",
        ),
    ],
    ids=["known-payment", "confirmed-zero", "missing-13", "missing-12"],
)
def test_check_system_renders_complete_replay(  # noqa: PLR0913 - explicit scenario fields
    score, prize, tier, payment, actual_rows, historical_full, historical_lower, capsys
):
    draw = _sales_draw(Decimal(200), score)
    dependencies = replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: DrawResult({tier: PublishedPrize(prize, 1)}),
    )
    report = [
        "Hit probability Expected Rows Actual Rows Expected gross Actual gross",
        "10 correct 0.000000% 0.000000 0 0.00 kr 0.00 kr",
        "11 correct 0.000000% 0.000000 0 0.00 kr 0.00 kr",
        *actual_rows,
        f"Any payment: {payment}",
        "Forecast 10–13: gross 33.50 kr, cost 1.00 kr, net 32.50 kr, return 3250.00%",
        "Forecast 10–12: gross 1.50 kr, cost 1.00 kr, net 0.50 kr, return 50.00%",
        f"Historical 10–13: {historical_full}",
        f"Historical 10–12: {historical_lower}",
        "Historical prizes assume unchanged payouts; "
        "an additional winner could change the split.",
    ]

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "0", "--max-rows", "1"],
    )
    captured = capsys.readouterr()

    assert (
        exit_code,
        captured.err,
        [
            " ".join(line.split())
            for line in captured.out.splitlines()
            if line.strip().startswith(
                (
                    "Hit probability",
                    "10 correct",
                    "11 correct",
                    "12 correct",
                    "13 correct",
                    "Any payment:",
                    "Forecast 10–",
                    "Historical 10–",
                    "Historical prizes assume",
                )
            )
        ],
    ) == (0, "", report)


@pytest.mark.parametrize(
    ("sales", "estimates"),
    [
        (None, ["N/A", "N/A", "N/A", "N/A"]),
        (Decimal(0), ["N/A", "N/A", "0", "0"]),
        (Decimal(200), ["N/A", "N/A", "15", "0"]),
    ],
    ids=["missing-sales", "zero-sales", "positive-sales"],
)
def test_check_system_uses_sales_for_selection_and_actual_prizes(
    sales, estimates, capsys
):
    draw = _sales_draw(sales)
    prizes = {tier: PublishedPrize(Decimal(25), 7) for tier in range(10, 14)}
    dependencies = replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: DrawResult(prizes=prizes),
    )

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "0", "--max-rows", "1"],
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
        [row[1:4] for row in rows],
        "*" not in captured.out and "cap" not in captured.out.lower(),
    ) == (
        0,
        "",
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
        dependencies,
        ["check-system", *selector, "--min-profit", "0", "--max-rows", "1"],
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


@pytest.mark.parametrize(
    ("selector", "options", "cost"),
    [
        (selector, options, cost)
        for selector in (
            ["--draw", "4900"],
            ["--start-draw", "4900", "--end-draw", "4900"],
        )
        for options, cost in (
            ([], "1.00"),
            (["--max-rows", "13"], "1.00"),
            (["--min-row-difference", "1"], "2.00"),
        )
    ],
)
def test_check_system_charges_actual_selected_row_cost(selector, options, cost, capsys):
    draw = replace(_sales_draw(Decimal(200)), reg_close_time=datetime(2025, 5, 10))
    entries = [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]
    dependencies = replace(
        make_dependencies(
            {(2025, 5): entries}, draws={4900: draw}, today=date(2025, 5, 31)
        ),
        fetch_draw_result=lambda number: DrawResult(
            {tier: PublishedPrize(Decimal(25), 1) for tier in range(10, 14)}
        ),
    )

    status = run_main(
        dependencies, ["check-system", *selector, "--min-profit", "0", *options]
    )
    output = capsys.readouterr()

    # The second qualifying Row has an unknown 13-correct forecast, so
    # only the 10–12 sample is matched for every selection.
    costs = [
        line.split("cost ", 1)[1].split(",", 1)[0]
        for line in output.out.splitlines()
        if line.strip().startswith(("Forecast 10–12:", "Historical 10–12:"))
    ]
    assert (status, output.err, costs) == (0, "", [f"{cost} kr"] * 2)


def _sales_draw(sales: Decimal | None, score: tuple[int, int] = (1, 0)) -> Draw:
    match = make_match(
        home_score=score[0],
        away_score=score[1],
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
