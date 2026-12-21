"""End-to-end completed end-week bound tests for the report CLI."""

from datetime import date

import pytest

from stryktips import main
from tests.e2e.report_support import (
    DATEPICKER_URL,
    DRAW_4880_REPORT,
    DRAW_4881_REPORT,
    DRAW_URL,
    DRAWS_4880_TO_4881_REPORT,
    inject_clock,
)


@pytest.mark.parametrize(
    ("end_week", "included_draws", "expected_lines"),
    [
        ("2024.52", (4880, 4881), DRAWS_4880_TO_4881_REPORT),
        ("2024.52.1", (4880,), DRAW_4880_REPORT),
        ("2024.52.2", (4880, 4881), DRAWS_4880_TO_4881_REPORT),
    ],
)
def test_end_week_resolves_to_draw(
    svenska_spel, capsys, end_week, included_draws, expected_lines
):
    """A historical end week includes both Draws unless index .1 is explicit.

    Draws 4880 (December 26) and 4881 (December 29) are in ISO week 2024.52.
    The 4880 fixture is trimmed from the API response, retaining all 13 matches.
    With today pinned to January 20, only the historical month is needed.
    """
    inject_clock(date(2025, 1, 20))

    exit_code = main(["--start-draw", "4880", "--end-week", end_week])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == expected_lines
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2024, month=12),
        *(DRAW_URL.format(n=number) for number in included_draws),
    }


def test_historical_end_week_searches_back_across_empty_months(svenska_spel, capsys):
    """A May 2020 unindexed-week end resolves back to Draw 4641.

    With today pinned to 2020-06-01, --end-week 2020.20 (Sunday 2020-05-17)
    bounds the report in May 2020. May and April return 404, and March holds
    the latest preceding Draw 4641 (2020-03-14). The backward search must
    query the bound and intervening months in order, skip June, and fetch only
    Draw 4641.
    """
    inject_clock(date(2020, 6, 1))

    exit_code = main(["--start-draw", "4641", "--end-week", "2020.20"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == ["eligible: 0, excluded: 7, predictions: 0"]
    assert svenska_spel == [
        DATEPICKER_URL.format(year=2020, month=5),
        DATEPICKER_URL.format(year=2020, month=4),
        DATEPICKER_URL.format(year=2020, month=3),
        DRAW_URL.format(n=4641),
    ]


def test_mixed_start_date_end_week_aggregates(svenska_spel, capsys):
    """--start-date 2025-01-04 --end-week 2025.02 mixes formats and aggregates.

    With today pinned to January 20, week 2025.02 (Mon 2025-01-06 to Sun
    2025-01-12) is a historical completed week. The start date resolves to draw
    4882 (dated 2025-01-04) and the week end resolves to the latest draw no
    later than Sunday 2025-01-12, draw 4883 (dated 2025-01-11). No fallback note
    is printed. The report folds draws 4882 + 4883 into a single aggregate and
    fetches nothing outside the range.
    """
    inject_clock(date(2025, 1, 20))

    exit_code = main(["--start-date", "2025-01-04", "--end-week", "2025.02"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == [
        "eligible: 21, excluded: 0, predictions: 63",
        "",
        "Range   | Predictions | Mean predicted | Observed | Gap",
        "0-10%   |           1 |           7.9% |   100.0% | +92.1 pp",
        "10-20%  |          13 |          15.5% |     0.0% | -15.5 pp",
        "20-30%  |          24 |          24.6% |    37.5% | +12.9 pp",
        "30-40%  |           5 |          33.4% |    40.0% |  +6.6 pp",
        "40-50%  |           6 |          43.6% |    50.0% |  +6.4 pp",
        "50-60%  |           8 |          56.4% |    25.0% | -31.4 pp",
        "60-70%  |           3 |          65.4% |    66.7% |  +1.3 pp",
        "70-80%  |           3 |          74.4% |    66.7% |  -7.8 pp",
        "",
        "Weighted mean absolute gap: 15.1 pp",
        "Largest absolute gap: 92.1 pp",
    ]
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2025, month=1),
        DRAW_URL.format(n=4882),
        DRAW_URL.format(n=4883),
    }


def test_excessive_end_week_index_resolves_to_final_draw(svenska_spel, capsys):
    """--end-week 2024.52.3 falls back to the week's final Draw 4881.

    ISO week 2024.52 holds two Draws: 4880 (December 26) and 4881 (December 29).
    The out-of-range index .3 selects no third Draw, so resolution falls back to
    the week's final Draw 4881. Starting at 4880, the report still spans the whole
    week, and the warning names the requested indexed week plus the fallback Draw
    and date. With today pinned to January 20, only the historical month is used.
    """
    inject_clock(date(2025, 1, 20))

    exit_code = main(["--start-draw", "4880", "--end-week", "2024.52.3"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err.splitlines() == [
        "Warning: --end-week 2024.52.3 exceeds the draws in the week;"
        " using final draw 4881 (2024-12-29)."
    ]
    assert captured.out.splitlines() == DRAWS_4880_TO_4881_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2024, month=12),
        DRAW_URL.format(n=4880),
        DRAW_URL.format(n=4881),
    }


@pytest.mark.parametrize(
    "end_week",
    [
        pytest.param("2024.52", id="omitted-index"),
        pytest.param("2024.52.2", id="second-index"),
    ],
)
def test_second_draw_start_bounds_completed_end_week(svenska_spel, capsys, end_week):
    """Starting at the second Draw of completed week 2024.52 bounds the report.

    ISO week 2024.52 holds two Draws: 4880 (December 26) and 4881 (December 29).
    With today pinned to January 20, the week is wholly historical. Starting at
    the second Draw 4881, both ``--end-week 2024.52`` (index omitted) and
    ``2024.52.2`` resolve the end to 4881, so the report covers only that Draw
    and fetches no first or outside Draw.
    """
    inject_clock(date(2025, 1, 20))

    exit_code = main(["--start-draw", "4881", "--end-week", end_week])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == DRAW_4881_REPORT
    assert set(svenska_spel) == {
        DATEPICKER_URL.format(year=2024, month=12),
        DRAW_URL.format(n=4881),
    }
    assert svenska_spel.count(DRAW_URL.format(n=4881)) == 1
