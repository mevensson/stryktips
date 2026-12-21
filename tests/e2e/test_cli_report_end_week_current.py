"""End-to-end future and current end-week bound tests for the report CLI."""

from datetime import date

import pytest

from stryktips import main
from tests.e2e.report_support import (
    DATEPICKER_URL,
    DRAW_4880_REPORT,
    DRAW_4900_REPORT,
    DRAW_URL,
    DRAWS_4880_TO_4881_REPORT,
    inject_clock,
)


@pytest.mark.parametrize("end_week", ["2025.23", "2025.23.1", "2025.23.3"])
def test_future_end_week_clamps_to_today(svenska_spel, capsys, end_week):
    """A wholly future end week clamps to Draw 4900 (2025-05-10) without a warning.

    With "today" pinned to 2025-05-10, ISO week 2025.23 (June 2-8) is wholly in
    the future. Whether the week is unindexed or carries an explicit .1/.3
    index, it must end at the latest draw on or before today, 4900, without an
    index warning. The later published May draws 4901-4903 are excluded and the
    future June month is never looked up, because future draws need not be
    published.
    """
    inject_clock(date(2025, 5, 10))

    exit_code = main(["check-odds", "--start-draw", "4900", "--end-week", end_week])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == DRAW_4900_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2025, month=5),
        DRAW_URL.format(n=4900),
    }


def test_current_week_indexed_end_selects_first_draw(svenska_spel, capsys):
    """On Sunday 2024-12-29, --end-week 2024.52.1 ends at draw 4880.

    ISO week 2024.52 holds draws 4880 (December 26) and 4881 (December 29).
    With "today" pinned to Sunday 2024-12-29, both draws are dated on or before
    today, so the week is current but already available. The explicit index .1
    must still select only 4880 as the report end without a warning, even though
    a later draw in the same week is also available. Draws 4881 and every other
    draw outside [4880, 4880] must not be fetched.
    """
    inject_clock(date(2024, 12, 29))

    exit_code = main(["check-odds", "--start-draw", "4880", "--end-week", "2024.52.1"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == DRAW_4880_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2024, month=12),
        DRAW_URL.format(n=4880),
    }


@pytest.mark.parametrize(
    ("today", "expected_stderr"),
    [
        pytest.param(date(2024, 12, 29), "", id="sunday-current-week"),
        pytest.param(
            date(2024, 12, 30),
            "Warning: --end-week 2024.52.3 exceeds the draws in the week;"
            " using final draw 4881 (2024-12-29).\n",
            id="monday-completed-week",
        ),
    ],
)
def test_excessive_end_week_index_clamps_silently_only_while_week_is_current(
    svenska_spel, capsys, today, expected_stderr
):
    """--end-week 2024.52.3 falls back to Draw 4881 on the Sunday and Monday.

    ISO week 2024.52 holds Draws 4880 (December 26) and 4881 (December 29).
    On Sunday 2024-12-29 the week is current, so the excessive index .3 clamps
    silently to the latest Draw on or before today (4881). On Monday
    2024-12-30 the week has completed, so the same request warns that it
    exceeds the draws in the week and falls back to final Draw 4881
    (2024-12-29). Both aggregate the full [4880, 4881] report, and Draws
    outside the range and the future January datepicker month are never
    fetched.
    """
    inject_clock(today)

    exit_code = main(["check-odds", "--start-draw", "4880", "--end-week", "2024.52.3"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == expected_stderr
    assert captured.out.splitlines() == DRAWS_4880_TO_4881_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2024, month=12),
        DRAW_URL.format(n=4880),
        DRAW_URL.format(n=4881),
    }


@pytest.mark.parametrize(
    "end_week",
    [
        pytest.param("2025.20.1", id="published-draw-after-today"),
        pytest.param("2025.20.2", id="unavailable-index"),
    ],
)
def test_current_week_later_or_missing_index_clamps_to_latest_draw(
    svenska_spel, capsys, end_week
):
    """A current-week end index past today clamps to Draw 4900 (2025-05-10).

    With "today" pinned to Monday 2025-05-12, ISO week 2025.20 is current and
    its only Draw 4901 (May 17) is later in the week. An index selecting that
    Draw or an unavailable index ends at Draw 4900 without a warning.
    """
    inject_clock(date(2025, 5, 12))

    exit_code = main(["check-odds", "--start-draw", "4900", "--end-week", end_week])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == DRAW_4900_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2025, month=5),
        DRAW_URL.format(n=4900),
    }


def test_unindexed_current_end_week_clamps_to_latest_draw(svenska_spel, capsys):
    """An unindexed end week containing today ends at the latest Draw on/before today.

    With "today" pinned to Wednesday 2025-05-14, ISO week 2025.20 (May 12-18)
    is current and its Sunday is still in the future. The unindexed end must
    clamp to the latest Draw on or before today, 4900 (May 10), without a
    warning. The later published May draws 4901-4903 are excluded and the
    future June month is never looked up.
    """
    inject_clock(date(2025, 5, 14))

    exit_code = main(["check-odds", "--start-draw", "4900", "--end-week", "2025.20"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == DRAW_4900_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2025, month=5),
        DRAW_URL.format(n=4900),
    }
