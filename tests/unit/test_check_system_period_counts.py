"""Matched System counts and event intervals through the CLI."""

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


def test_period_hit_interval_excludes_unresolved_draw_at_exact_lower_tail(capsys):  # noqa: PLR0915 - complete CLI journey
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
    hit_lines = [
        " ".join(line.split())
        for line in captured.out.splitlines()
        if line.strip().startswith("Hit 13:")
    ]
    assert (exit_code, captured.err, hit_lines, diagnostics) == (
        0,
        "",
        ["Hit 13: 0.025000 1 1 1 [0, 0]"] * 2,
        ["Warning: could not fetch draw 4901, skipping."],
    )


def test_period_counts_match_forecasts_to_observed_system_events(capsys):  # noqa: PLR0915 - complete CLI journey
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

    args = "check-system --start-draw 4900 --end-draw 4903 --min-profit 2 --max-rows 3"
    exit_code = run_main(dependencies, args.split())
    captured = capsys.readouterr()

    # Uniform odds give 3**13 equally likely results. Per Row, exactly
    # C(13,k)*2**(13-k) results have k hits. Enumerating unions of the
    # three selected Rows gives tier-hit counts (5896,844,74,3) for
    # highest-profit and (6864,936,78,3) for greedy; their payment unions
    # have 5927 and 7881 results. For these small probabilities even the
    # 97.5% Poisson-binomial quantile is zero. Unknown 13 payment in 4900
    # excludes that Draw only from payment, while 4901's zero is retained.
    labels = (
        "Rows 10:",
        "Rows 11:",
        "Rows 12:",
        "Rows 13:",
        "Rows total:",
        "Hit 10:",
        "Hit 11:",
        "Hit 12:",
        "Hit 13:",
        "Any payment:",
    )
    tables = [
        [
            " ".join(line.split())
            for line in section.splitlines()
            if line.strip().startswith(labels)
        ]
        for section in captured.out.split("Greedy System")
    ]
    assert (exit_code, captured.err, tables) == (
        0,
        "",
        [
            [
                "Rows 10: 0.008611 0",
                "Rows 11: 0.001174 0",
                "Rows 12: 0.000098 4",
                "Rows 13: 0.000004 2",
                "Rows total: 0.009886 6",
                "Hit 10: 0.007396 0 2 2 [0, 0]",
                "Hit 11: 0.001059 0 2 2 [0, 0]",
                "Hit 12: 0.000093 2 2 2 [0, 0]",
                "Hit 13: 0.000004 2 2 2 [0, 0]",
                "Any payment: 0.003718 0 1 3 [0, 0]",
            ],
            [
                "Rows 10: 0.008611 0",
                "Rows 11: 0.001174 0",
                "Rows 12: 0.000098 0",
                "Rows 13: 0.000004 2",
                "Rows total: 0.009886 2",
                "Hit 10: 0.008611 0 2 2 [0, 0]",
                "Hit 11: 0.001174 0 2 2 [0, 0]",
                "Hit 12: 0.000098 0 2 2 [0, 0]",
                "Hit 13: 0.000004 2 2 2 [0, 0]",
                "Any payment: 0.004943 0 1 3 [0, 0]",
            ],
        ],
    )
