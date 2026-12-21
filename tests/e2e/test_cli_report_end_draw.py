"""End-to-end end-draw clamping through the real CLI and API adapter."""

from datetime import date

from stryktips import main
from tests.e2e.report_support import (
    DATEPICKER_URL,
    DRAW_URL,
    DRAWS_4881_TO_4883_REPORT,
    DRAWS_4881_TO_4884_REPORT,
    inject_clock,
)


def test_end_draw_below_latest_stops_spanning_report_inclusively(svenska_spel, capsys):
    """An explicit end at 4883 includes it but excludes eligible draw 4884."""
    inject_clock(date(2025, 1, 20))

    exit_code = main(["check-odds", "--start-draw", "4881", "--end-draw", "4883"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == DRAWS_4881_TO_4883_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2024, month=12),
        DATEPICKER_URL.format(year=2025, month=1),
        *(DRAW_URL.format(n=number) for number in range(4881, 4884)),
    }


def test_future_end_draw_clamps_to_latest_available_draw(svenska_spel, capsys):
    """A future numeric end silently aggregates through draw 4884 on January 20."""
    inject_clock(date(2025, 1, 20))

    exit_code = main(["check-odds", "--start-draw", "4881", "--end-draw", "4999"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == DRAWS_4881_TO_4884_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2024, month=12),
        DATEPICKER_URL.format(year=2025, month=1),
        *(DRAW_URL.format(n=number) for number in range(4881, 4885)),
    }
