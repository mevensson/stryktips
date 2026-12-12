"""End-to-end default and end-date bound tests for the report CLI.

Requests are mocked so the concrete API adapter and parser run for real against
JSON fixtures. The clock is fixed through the public ``create_dependencies``
composition seam instead of patching ``date``.
"""

from datetime import date
from typing import Any

import pytest
import requests
from flexmock import flexmock

from stryktips import main
from tests.e2e.report_support import (
    DATEPICKER_URL,
    DRAW_4900_REPORT,
    DRAW_URL,
    DRAWS_4881_TO_4884_REPORT,
    inject_clock,
    load_fixture,
)


def test_start_draw_without_end_draw_defaults_to_most_recent_draw(  # noqa: PLR0915
    mock_response, capsys
):
    """--start-draw 4881 (no --end-draw) runs up to the most recent draw before today.

    With "today" pinned to 2025-01-20, the defaulted end resolves to draw 4884
    (the latest datepicker entry on or before that date; the Feb 1 entry 4886 is
    after it). The report aggregates draws 4881-4884 exactly like an explicit
    --end-draw 4884, and no draw outside that range is fetched.
    """
    inject_clock(date(2025, 1, 20))
    for draw_number in (4881, 4882, 4883, 4884):
        flexmock(requests).should_receive("get").with_args(
            DRAW_URL.format(n=draw_number), timeout=30
        ).and_return(mock_response(load_fixture(f"draw_{draw_number}.json")))

    for year, month in ((2024, 12), (2025, 1)):
        flexmock(requests).should_receive("get").with_args(
            DATEPICKER_URL.format(year=year, month=month), timeout=30
        ).and_return(mock_response(load_fixture(f"datepicker_{year}_{month:02d}.json")))

    # No draw outside the range may be fetched, on either side of the boundary.
    for out_of_range in (4880, 4885, 4886):
        flexmock(requests).should_receive("get").with_args(
            DRAW_URL.format(n=out_of_range), timeout=30
        ).never()

    exit_code = main(["--start-draw", "4881"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    lines = captured.out.strip().split("\n")
    assert "eligible: 47, excluded: 0" in lines[0]
    assert len(lines) == 9
    assert lines[1:] == DRAWS_4881_TO_4884_REPORT[1:]


def test_start_draw_after_most_recent_draw_prints_empty_report(  # noqa: PLR0915
    mock_response, capsys
):
    """--start-draw 4900 (no --end-draw) after the latest draw prints an empty report.

    With "today" pinned to 2025-01-20, the defaulted end resolves to draw 4884
    (the latest datepicker entry on or before that date). The start 4900 is
    after that most recent draw, so the report is empty (exit 0) and the anchor
    draw 4900 is never fetched.
    """
    inject_clock(date(2025, 1, 20))
    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4900), timeout=30
    ).never()

    for year, month in ((2024, 12), (2025, 1)):
        flexmock(requests).should_receive("get").with_args(
            DATEPICKER_URL.format(year=year, month=month), timeout=30
        ).and_return(mock_response(load_fixture(f"datepicker_{year}_{month:02d}.json")))

    exit_code = main(["--start-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.strip() == "eligible: 0, excluded: 0"


def test_start_date_resolves_to_draw(mock_response, capsys):  # noqa: PLR0915
    """--start-date 2025-05-10 --end-draw 4900 reuses the date resolver."""
    inject_clock(date(2025, 5, 20))
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2025, month=5), timeout=30
    ).and_return(mock_response(load_fixture("datepicker_2025_05.json")))

    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4900), timeout=30
    ).and_return(mock_response(load_fixture("draw_4900.json")))

    exit_code = main(["--start-date", "2025-05-10", "--end-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    lines = captured.out.strip().split("\n")
    assert "eligible: 13, excluded: 0" in lines[0]
    assert lines[1:] == DRAW_4900_REPORT[1:]


@pytest.mark.parametrize("end_date", ["2025-05-10", "2025-05-11"])
def test_end_date_resolves_to_draw(mock_response, capsys, end_date):  # noqa: PLR0915
    """--start-draw 4900 --end-date resolves to the latest draw on or before the bound.

    With "today" pinned to 2025-06-01, both an exact-date bound (2025-05-10) and
    a non-draw bound (2025-05-11) resolve to draw 4900. The later draw 4901 is
    excluded, and the bound month (May) is scanned without a today-month (June)
    lookup.
    """
    inject_clock(date(2025, 6, 1))
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2025, month=5), timeout=30
    ).and_return(mock_response(load_fixture("datepicker_2025_05.json")))

    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4900), timeout=30
    ).and_return(mock_response(load_fixture("draw_4900.json")))

    # The draw after the bound and the today-month datepicker are never fetched.
    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4901), timeout=30
    ).never()
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2025, month=6), timeout=30
    ).never()

    exit_code = main(["--start-draw", "4900", "--end-date", end_date])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    lines = captured.out.strip().split("\n")
    assert "eligible: 13, excluded: 0" in lines[0]
    assert lines[1:] == DRAW_4900_REPORT[1:]


def test_future_end_date_clamps_to_today(mock_response, capsys):  # noqa: PLR0915
    """--start-draw 4900 --end-date 2025-06-01 clamps a future bound to today.

    With "today" pinned to 2025-05-10, the June bound is capped at today and
    resolves to draw 4900, the draw dated exactly today. The later draws already
    published in the May datepicker (4901, 4902, 4903) are excluded, and the
    future bound month (June) is never looked up.
    """
    inject_clock(date(2025, 5, 10))
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2025, month=5), timeout=30
    ).and_return(mock_response(load_fixture("datepicker_2025_05.json")))

    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4900), timeout=30
    ).and_return(mock_response(load_fixture("draw_4900.json")))

    # The later published draws and the future (June) bound month are never fetched.
    for later_draw in (4901, 4902, 4903):
        flexmock(requests).should_receive("get").with_args(
            DRAW_URL.format(n=later_draw), timeout=30
        ).never()
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2025, month=6), timeout=30
    ).never()

    exit_code = main(["--start-draw", "4900", "--end-date", "2025-06-01"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    lines = captured.out.strip().split("\n")
    assert "eligible: 13, excluded: 0" in lines[0]
    assert lines[1:] == DRAW_4900_REPORT[1:]


def test_start_week_resolves_to_draw(mock_response, capsys):  # noqa: PLR0915
    """--start-week 2025.19 --end-draw 4900 reuses the week resolver."""
    inject_clock(date(2025, 5, 20))
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2025, month=5), timeout=30
    ).and_return(mock_response(load_fixture("datepicker_2025_05.json")))

    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4900), timeout=30
    ).and_return(mock_response(load_fixture("draw_4900.json")))

    exit_code = main(["--start-week", "2025.19", "--end-draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    lines = captured.out.strip().split("\n")
    assert "eligible: 13, excluded: 0" in lines[0]
    assert lines[1:] == DRAW_4900_REPORT[1:]


def test_historical_end_date_searches_back_across_empty_months(  # noqa: PLR0915
    mock_response, capsys
):
    """A May 2020 date end resolves back to Draw 4641.

    With today pinned to 2020-06-01, --end-date 2020-05-15 bounds the report in
    May 2020. May returns an empty 200, April 2020 returns 404, and March 2020
    holds the latest preceding Draw 4641 (2020-03-14). The backward search must
    query the bound and intervening months in order, never the today month
    (June), and fetch only Draw 4641.
    """
    inject_clock(date(2020, 6, 1))

    empty_data: dict[str, list[Any]] = {"resultDates": []}
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2020, month=5), timeout=30
    ).once().ordered().and_return(mock_response(empty_data))
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2020, month=4), timeout=30
    ).once().ordered().and_return(
        mock_response({"error": "not_found"}, status_code=404)
    )
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2020, month=3), timeout=30
    ).once().ordered().and_return(
        mock_response(load_fixture("datepicker_2020_03.json"))
    )

    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4641), timeout=30
    ).once().and_return(mock_response(load_fixture("draw_4641.json")))

    # Neither the today month nor any Draw outside the resolved end is fetched.
    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2020, month=6), timeout=30
    ).never()
    for draw_number in (4639, 4640, 4642, 4643, 4644):
        flexmock(requests).should_receive("get").with_args(
            DRAW_URL.format(n=draw_number), timeout=30
        ).never()

    exit_code = main(["--start-draw", "4641", "--end-date", "2020-05-15"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.splitlines() == ["eligible: 0, excluded: 7"]


def test_start_date_forward_scans_across_empty_months(  # noqa: PLR0915
    mock_response, capsys
):
    """--start-date 2020-04-01 --end-draw 4642 forward-scans empty months.

    April and May 2020 have no draws, so the date resolver forward-scans to
    June, resolving draw 4642 (dated 2020-06-20). A fallback note is printed on
    stderr and the report aggregates the single resolved draw, fetching nothing
    after the resolved end.
    """
    inject_clock(date(2020, 6, 20))
    empty_data: dict[str, list[Any]] = {"resultDates": []}
    for year, month in ((2020, 4), (2020, 5)):
        flexmock(requests).should_receive("get").with_args(
            DATEPICKER_URL.format(year=year, month=month), timeout=30
        ).and_return(mock_response(empty_data))

    flexmock(requests).should_receive("get").with_args(
        DATEPICKER_URL.format(year=2020, month=6), timeout=30
    ).and_return(mock_response(load_fixture("datepicker_2020_06.json")))

    flexmock(requests).should_receive("get").with_args(
        DRAW_URL.format(n=4642), timeout=30
    ).and_return(mock_response(load_fixture("draw_4642.json")))

    # No draw after the resolved end may be fetched.
    for out_of_range in (4643, 4644):
        flexmock(requests).should_receive("get").with_args(
            DRAW_URL.format(n=out_of_range), timeout=30
        ).never()

    exit_code = main(["--start-date", "2020-04-01", "--end-draw", "4642"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert (
        "Note: No draw found for 2020-04-01, using 2020-06-20 (draw 4642)"
        in captured.err
    )
    lines = captured.out.strip().split("\n")
    assert lines == ["eligible: 0, excluded: 13"]
