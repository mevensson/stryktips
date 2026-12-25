"""Matched System gross winnings through the injected CLI."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from io import StringIO
from itertools import islice, product

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, DrawResult, PublishedPrize
from stryktips.system_report import settle_system
from stryktips.system_selection import (
    ExactForecast,
    System,
    SystemForecast,
    TierForecast,
)
from tests.builders import make_dependencies
from tests.cli_harness import run_main
from tests.unit.test_check_system_selection import symmetric_dependencies


@pytest.fixture(scope="module")
def period_gross_dependencies() -> Dependencies:
    """Five Draws with known, unknown and absent tier hits."""
    base = symmetric_dependencies().fetch_draw(4900)
    entries = [
        DatepickerEntry(
            date=date(2025, 5, 10) + timedelta(days=i), draw_number=4900 + i
        )
        for i in range(5)
    ]
    draws = {
        entry.draw_number: replace(
            base,
            draw_number=entry.draw_number,
            reg_close_time=datetime.combine(entry.date, datetime.min.time()),
            matches=(
                [replace(match, home_score=0, away_score=1) for match in base.matches]
                if i == 4
                else base.matches
            ),
        )
        for i, entry in enumerate(entries)
    }
    results = {
        4900: DrawResult(
            {12: PublishedPrize(Decimal(21), 1), 13: PublishedPrize(Decimal(10), 1)}
        ),
        4901: DrawResult(
            {12: PublishedPrize(Decimal(0), 1), 13: PublishedPrize(Decimal(0), 1)}
        ),
        4902: DrawResult({12: PublishedPrize(None, 1), 13: PublishedPrize(None, 1)}),
        4903: DrawResult(
            {12: PublishedPrize(Decimal(21), 0), 13: PublishedPrize(Decimal(10), 0)}
        ),
        4904: DrawResult({}),
    }
    return replace(
        make_dependencies({(2025, 5): entries}, draws=draws, today=entries[-1].date),
        fetch_draw_result=results.__getitem__,
    )


@pytest.fixture(scope="module")
def period_gross_output(
    period_gross_dependencies: Dependencies,
) -> tuple[int, str, str]:
    stdout, stderr = StringIO(), StringIO()
    args = (
        "check-system --start-draw 4900 --end-draw 4904 "
        "--min-profit 2 --max-rows 3 --min-row-difference 1"
    )
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code = run_main(period_gross_dependencies, args.split())
    return exit_code, stdout.getvalue(), stderr.getvalue()


def test_period_financial_omissions_identify_affected_systems_and_reasons(
    period_gross_output,
):
    exit_code, stdout, stderr = period_gross_output
    omissions = [line for line in stdout.splitlines() if line.startswith("Draw ")]

    assert (exit_code, stderr, omissions) == (
        0,
        "",
        [
            "Draw 4902: 12 correct (missing published prize)",
            "Draw 4902: 13 correct (missing published prize)",
            "Draw 4903: 12 correct (no published winners)",
        ],
    )


@pytest.fixture
def sole_winner_dependencies(monkeypatch, period_gross_dependencies, request):
    base = period_gross_dependencies.fetch_draw(4900)
    draw = replace(base, sales=getattr(request, "param", Decimal(20_000_000)))
    result = DrawResult(
        {
            10: PublishedPrize(Decimal(0), 1),
            11: PublishedPrize(Decimal(0), 1),
            12: PublishedPrize(Decimal(136), 1),
            13: PublishedPrize(Decimal(0), 0),
        }
    )
    dependencies = replace(
        period_gross_dependencies,
        fetch_draw=lambda number: draw,
        fetch_draw_result=lambda number: result,
    )
    rows = (
        ("1" * 13,)
        + tuple("1" * i + "X" + "1" * (12 - i) for i in range(4))
        + tuple(
            islice(
                (
                    "".join(picks)
                    for picks in product("1X", repeat=13)
                    if picks.count("1") <= 9
                ),
                865,
            )
        )
    )
    forecast = SystemForecast(
        System(rows, len(rows)),
        tuple(
            TierForecast(tier, 0.01, 0.01, gross)
            for tier, gross in zip(range(10, 14), (100, 200, 720, 280), strict=True)
        ),
        ExactForecast((), [], Decimal(20_000_000)),
        {11: Fraction(0), 12: Fraction(3, 100), 13: Fraction(4, 100)},
    )

    def replay(draw, prizes, minimum, max_rows, min_row_difference):
        assert min_row_difference == 1
        return None, forecast, settle_system(forecast, prizes, draw.sales)

    monkeypatch.setattr("stryktips.period_systems.replay_draw", replay)
    return dependencies


def test_zero_published_13_winners_are_estimated_in_financial_report(
    capsys, sole_winner_dependencies
):
    args = (
        "check-system --draw 4900 --min-profit 0 --max-rows 870 --min-row-difference 1"
    )

    exit_code = run_main(sole_winner_dependencies, args.split())
    captured = capsys.readouterr()

    lines = captured.out.splitlines()
    table = {
        parts[0]: parts
        for line in lines
        if (parts := line.split())
        and parts[0] in {"10", "11", "12", "13", "10–11", "10–12", "10–13"}
    }
    marked = [
        (tier, index)
        for tier, parts in table.items()
        for index, value in enumerate(parts)
        if "*" in value
    ]
    note = " ".join(line.lower() for line in lines if line.startswith("*"))
    assert (
        exit_code,
        captured.err,
        "Financial Systems: 1 / 1; matched stake: 870 kr" in lines,
        "Estimated sole-winner prizes: 1" in lines,
        [table[tier][-4:] for tier in ("13", "10–11", "10–12", "10–13")],
        marked,
        note,
    ) == (
        0,
        "",
        True,
        True,
        [
            ["280", "5200000*", "-", "-"],
            ["300", "0", "-570", "-870"],
            ["1020", "544", "+150", "-326"],
            ["1300", "5200544*", "+430", "+5199674*"],
        ],
        [("13", 5), ("10–13", 5), ("10–13", 7)],
        "* draw 4900: zero published 13-correct winners; sales 20,000,000 kr × "
        "65% × 40% = 5,200,000 kr estimated sole-winner prize. "
        "excludes jackpot, guarantee and redistribution.",
    )


@pytest.mark.parametrize("sole_winner_dependencies", [Decimal("57.69")], indirect=True)
def test_below_floor_estimate_is_explained_and_marked(capsys, sole_winner_dependencies):
    args = (
        "check-system --draw 4900 --min-profit 0 --max-rows 870 --min-row-difference 1"
    )

    exit_code = run_main(sole_winner_dependencies, args.split())
    captured = capsys.readouterr()

    lines = captured.out.splitlines()
    top = next(line.split() for line in lines if line.startswith("13 "))
    note = next(line for line in lines if line.startswith("*"))
    assert (exit_code, captured.err, top[5], note) == (
        0,
        "",
        "0*",
        "* Draw 4900: zero published 13-correct winners; sales 57.69 kr × "
        "65% × 40% = 14.9994 kr modeled pool, below the 15 kr floor; 0 kr "
        "estimated sole-winner prize. Excludes jackpot, guarantee and redistribution.",
    )


def test_real_selection_estimates_zero_winner_top_prize(capsys):
    dependencies = replace(
        symmetric_dependencies(),
        fetch_draw_result=lambda number: DrawResult(
            {13: PublishedPrize(Decimal(0), 0)}
        ),
    )

    exit_code = run_main(
        dependencies, "check-system --draw 4900 --min-profit 2 --max-rows 1".split()
    )
    captured = capsys.readouterr()

    top = next(
        line.split() for line in captured.out.splitlines() if line.startswith("13 ")
    )
    assert (exit_code, captured.err, top[3], top[5]) == (0, "", "1", "260000000*")


@pytest.mark.parametrize(
    ("prize", "expected"),
    [
        (PublishedPrize(Decimal(136), None), ("272", "+269", [])),
        (PublishedPrize(Decimal("135.70"), 1), ("271", "+268", [])),
        (PublishedPrize(Decimal(0), 1), ("0", "-3", [])),
        (
            PublishedPrize(Decimal(0), 0),
            ("-", "-", ["Draw 4900: 12 correct (no published winners)"]),
        ),
        (
            PublishedPrize(None, 0),
            ("-", "-", ["Draw 4900: 12 correct (no published winners)"]),
        ),
    ],
)
def test_published_prize_for_two_hitting_rows(
    capsys,
    period_gross_dependencies,
    prize,
    expected,
):
    dependencies = replace(
        period_gross_dependencies,
        fetch_draw_result=lambda number: DrawResult(
            {12: prize, 13: PublishedPrize(Decimal(0), 1)}
        ),
    )
    args = "check-system --draw 4900 --min-profit 2 --max-rows 3 --min-row-difference 1"

    exit_code = run_main(dependencies, args.split())
    captured = capsys.readouterr()

    lines = captured.out.splitlines()
    tier = next(line.split() for line in lines if line.startswith("12 "))
    total = next(line.split() for line in lines if line.startswith("10–12 "))
    omissions = [line for line in lines if line.startswith("Draw 4900:")]
    assert (exit_code, captured.err, tier[5], total[7], omissions) == (
        0,
        "",
        *expected,
    )


def test_period_gross_with_empty_sample(capsys, period_gross_dependencies):
    unknown = replace(
        period_gross_dependencies, fetch_draw_result=lambda number: DrawResult({})
    )
    args = (
        "check-system --start-draw 4902 --end-draw 4902 "
        "--min-profit 2 --max-rows 3 --min-row-difference 1"
    )

    exit_code = run_main(unknown, args.split())
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    amounts = [
        line.split()[-4:]
        for line in lines
        if line.startswith(("10 ", "11 ", "12 ", "13 ", "10–"))
    ]

    assert (
        exit_code,
        captured.err,
        "Financial Systems: 0 / 1; matched stake: 0 kr" in lines,
        "Estimated sole-winner prizes: 0" in lines,
        amounts,
    ) == (
        0,
        "",
        True,
        True,
        [["-", "-", "-", "-"]] * 7,
    )


def test_period_financial_table_uses_the_same_complete_sample_for_all_tiers(
    period_gross_output,
):
    exit_code, stdout, stderr = period_gross_output
    table = [
        " ".join(line.split())
        for line in stdout.splitlines()
        if line.strip().startswith(
            ("Financial Systems:", "Correct Hit ", "10 ", "11 ", "12 ", "13 ", "10–")
        )
    ]

    # Three complete Systems each have three Rows: nine forecasts per tier.
    # The historical sample contains two 12-correct hits at 21 kr and
    # one 13-correct hit at 10 kr, with no hits on the other tiers.
    assert (exit_code, stderr, table) == (
        0,
        "",
        [
            "Financial Systems: 3 / 5; matched stake: 9 kr",
            "Correct Hit % Expected Rows Actual Rows Forecast Historical "
            "Forecast profit Actual profit",
            "10 0.4% 0.0 0 9 0 - -",
            "11 0.1% 0.0 0 8 0 - -",
            "12 0.0% 0.0 8 19 42 - -",
            "13 0.0% 0.0 4 98 10 - -",
            "10–11 0.4% 0.0 0 17 0 +8 -9",
            "10–12 0.4% 0.0 8 36 42 +27 +33",
            "10–13 0.4% 0.0 12 134 52 +125 +43",
        ],
    )
