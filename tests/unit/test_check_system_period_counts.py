"""System counts and skipped Draws through the CLI."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

from stryktips.api import DrawNotFoundError
from stryktips.models import (
    DatepickerEntry,
    Draw,
    DrawResult,
    Odds,
    PublishedPrize,
    SvenskaFolket,
)
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main
from tests.unit.test_check_system_selection import symmetric_dependencies


def test_period_hit_percentage_excludes_unresolved_draw(capsys):  # noqa: PLR0915 - complete CLI journey
    shares = SvenskaFolket(Decimal(25), Decimal(25), Decimal(50))
    probabilities = [(1, 2)] * 3 + [(n, n + 1) for n in range(3, 12)] + [(12, 15)]
    matches = [
        make_match(
            event_number=i,
            svenska_folket=shares,
            odds=Odds(Decimal(2 * (d - n)), Decimal(4 * n), Decimal(4 * n)),
        )
        for i, (n, d) in enumerate(probabilities, 1)
    ]
    draw = replace(
        make_draw(draw_number=4900, matches=matches), sales=Decimal("1000000000")
    )
    entries = [
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
        DatepickerEntry(date=date(2025, 5, 17), draw_number=4901),
    ]
    diagnostics: list[str] = []

    def fetch_draw(number: int) -> Draw:
        if number == 4901:
            raise DrawNotFoundError("Draw 4901 not found")
        return draw

    dependencies = replace(
        make_dependencies(
            {(2025, 5): entries}, today=date(2025, 5, 17), diagnostics=diagnostics
        ),
        fetch_draw=fetch_draw,
        fetch_draw_result=lambda number: DrawResult(prizes={}),
    )

    args = "check-system --start-draw 4900 --end-draw 4901 --min-profit 2 --max-rows 1"
    exit_code = run_main(dependencies, args.split())
    captured = capsys.readouterr()

    # The all-home Row has probability (1/2)^3 * (3/4)...(11/12) * 12/15 = 1/40.
    assert (exit_code, captured.err, diagnostics) == (
        0,
        "",
        ["Warning: could not fetch draw 4901, skipping."],
    )
    assert "Systems    1 of 2 Draws" in captured.out
    assert "Skipped    1 Draw  |  not found: 1" in captured.out
    assert any(
        line.split()[:4] == ["13", "2.5%", "0.0", "1"]
        for line in captured.out.splitlines()
    )


def test_period_counts_hits_even_with_unknown_prizes(capsys):  # noqa: PLR0915 - complete CLI journey
    base = symmetric_dependencies().fetch_draw(4900)
    entries = [
        DatepickerEntry(
            date=date(2025, 5, 10) + timedelta(days=i), draw_number=4900 + i
        )
        for i in range(4)
    ]
    draws = {
        entry.draw_number: replace(
            base,
            draw_number=entry.draw_number,
            reg_close_time=datetime.combine(entry.date, datetime.min.time()),
            sales=(Decimal("1000000000"), Decimal("1000000000"), Decimal(0), None)[i],
        )
        for i, entry in enumerate(entries)
    }
    results = {
        number: DrawResult(
            {
                tier: PublishedPrize(
                    None if number == 4900 and tier == 13 else Decimal(0), 1
                )
                for tier in range(10, 14)
            }
        )
        for number in draws
    }
    dependencies = replace(
        make_dependencies({(2025, 5): entries}, draws=draws, today=entries[-1].date),
        fetch_draw_result=results.__getitem__,
    )

    args = (
        "check-system --start-draw 4900 --end-draw 4903 "
        "--min-profit 2 --max-rows 3 --min-row-difference 1"
    )
    exit_code = run_main(dependencies, args.split())
    captured = capsys.readouterr()

    # Both Systems hit two 12s and one 13. One has an unknown 13-correct
    # payment and the other pays zero; all six hitting Rows count.
    labels = ("10 ", "11 ", "12 ", "13 ", "10–")
    table = [
        " ".join(line.split()[:4])
        for line in captured.out.splitlines()
        if line.strip().startswith(labels)
    ]
    assert (
        exit_code,
        captured.err,
        "Finances   1 of 2 Systems  |  Stake 3 kr  |  0 estimated prizes"
        in captured.out.splitlines(),
        table,
    ) == (
        0,
        "",
        True,
        [
            "10 0.4% 0.0 0",
            "11 0.1% 0.0 0",
            "12 0.0% 0.0 4",
            "13 0.0% 0.0 2",
            "10–11 0.4% 0.0 0",
            "10–12 0.4% 0.0 4",
            "10–13 0.4% 0.0 6",
        ],
    )
