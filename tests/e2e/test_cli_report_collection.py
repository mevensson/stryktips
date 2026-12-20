"""End-to-end collection tests for the Prediction Quality report CLI."""

from datetime import date

from stryktips import main
from tests.e2e.report_support import (
    DATEPICKER_URL,
    DRAW_4900_REPORT,
    DRAW_URL,
    DRAWS_4881_TO_4884_REPORT,
    inject_clock,
)


def test_start_draw_end_draw_4900_reports_buckets(svenska_spel, capsys):
    """--start-draw 4900 --end-draw 4900 prints the bucket report for draw 4900."""
    inject_clock(date(2025, 5, 20))

    exit_code = main(["--start-draw", "4900", "--end-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    lines = captured.out.strip().split("\n")
    assert "eligible: 13, excluded: 0" in lines[0]
    assert lines[1:] == DRAW_4900_REPORT[1:]


def test_start_draw_end_draw_excludes_played_without_odds(svenska_spel, capsys):
    """--start-draw 4642 --end-draw 4642 counts odds-less played matches as excluded."""
    inject_clock(date(2020, 6, 20))

    exit_code = main(["--start-draw", "4642", "--end-draw", "4642"])
    captured = capsys.readouterr()

    assert exit_code == 0
    lines = captured.out.strip().split("\n")
    assert "eligible: 0, excluded: 13" in lines[0]
    assert len(lines) == 1  # no bucket rows for an all-excluded draw


def test_start_draw_end_draw_spanning_months_aggregates(svenska_spel, capsys):
    """--start-draw 4881 --end-draw 4884 folds every draw in range into one report.

    Draws 4881-4884 span the Dec 2024/Jan 2025 month boundary. The result is a
    single aggregated summary (eligible/excluded summed) plus merged bucket rows;
    no draw outside [4881, 4884] is fetched.
    """
    inject_clock(date(2025, 1, 20))
    january = DATEPICKER_URL.format(year=2025, month=1)

    exit_code = main(["--start-draw", "4881", "--end-draw", "4884"])
    captured = capsys.readouterr()

    assert (exit_code, captured.err) == (0, "")
    assert captured.out.splitlines() == DRAWS_4881_TO_4884_REPORT
    through_december_lookup = [
        january,  # Resolve the numeric end against the latest known Draw.
        DRAW_URL.format(n=4881),
        DATEPICKER_URL.format(year=2024, month=12),
    ]
    interior_draws = [DRAW_URL.format(n=number) for number in range(4882, 4885)]
    # The Period walk can reuse January's response from end resolution.
    assert svenska_spel in (
        through_december_lookup + interior_draws,
        [*through_december_lookup, january, *interior_draws],
    )


def test_start_draw_end_draw_walks_datepicker_across_drawless_months(
    svenska_spel, capsys
):
    """--start-draw 4641 --end-draw 4642 walks across the Apr/May 2020 gap.

    Draw 4641 (Mar 2020) and draw 4642 (Jun 2020) straddle April and May 2020,
    which have no draws and so return 404 from the datepicker. The walk must query
    every month in between and collect only the draws in [4641, 4642], fetching
    nothing outside that range.
    """
    inject_clock(date(2020, 6, 20))

    exit_code = main(["--start-draw", "4641", "--end-draw", "4642"])
    captured = capsys.readouterr()

    assert exit_code == 0
    lines = captured.out.strip().split("\n")
    assert lines == ["eligible: 0, excluded: 20"]
    assert set(svenska_spel) == {
        *(DATEPICKER_URL.format(year=2020, month=month) for month in range(3, 7)),
        DRAW_URL.format(n=4641),
        DRAW_URL.format(n=4642),
    }
    assert svenska_spel.count(DATEPICKER_URL.format(year=2020, month=4)) == 1
    assert svenska_spel.count(DATEPICKER_URL.format(year=2020, month=5)) == 1
