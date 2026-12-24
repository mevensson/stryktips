"""Interactive Period collection progress at the CLI boundary."""

import re
import sys
from dataclasses import replace
from datetime import date, datetime

import pytest
from requests import RequestException

from stryktips.api import DrawNotFoundError
from stryktips.models import DatepickerEntry, Draw
from tests.builders import make_dependencies, make_draw
from tests.cli_harness import run_main
from tests.controlled_terminal import ManualTimers, Stderr
from tests.unit.test_lookup_progress import rendered_terminal


@pytest.mark.parametrize(
    "argv",
    [
        ["check-odds", "--start-draw", "4900", "--end-draw", "4906"],
        [
            "check-system",
            "--start-draw",
            "4900",
            "--end-draw",
            "4906",
            "--rows",
            "1",
            "--min-profit",
            "0",
        ],
    ],
    ids=["check-odds", "check-system"],
)
def test_main_period_collection_shows_distinct_draw_progress(argv, monkeypatch):  # noqa: PLR0915
    terminal = Stderr(True)
    timers = ManualTimers()
    snapshots: list[tuple[str, str]] = []
    months = {
        (2025, 5): [
            DatepickerEntry(date=date(2025, 5, 3), draw_number=4900),
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4902),
            DatepickerEntry(date=date(2025, 5, 17), draw_number=4904),
        ],
        (2025, 6): [
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4902),
            DatepickerEntry(date=date(2025, 5, 17), draw_number=4904),
            DatepickerEntry(date=date(2025, 6, 7), draw_number=4906),
        ],
    }

    def fetch_month(year: int, month: int) -> list[DatepickerEntry]:
        if (year, month) == (2025, 7):
            return [DatepickerEntry(date=date(2025, 7, 1), draw_number=4906)]
        timers.advance(1.01)
        snapshots.append((f"month {month}", terminal.getvalue()))
        return months[year, month]

    def fetch_draw(number: int) -> Draw:
        if number != 4900:
            timers.advance(0.2)
            snapshots.append((f"draw {number}", terminal.getvalue()))
        if number == 4902:
            raise DrawNotFoundError("missing")
        if number == 4906:
            raise RequestException("connection refused")
        return make_draw(
            draw_number=number, reg_close_time=datetime(2025, 5, 3, 15, 59)
        )

    dependencies = replace(
        make_dependencies(today=date(2025, 7, 2)),
        fetch_draw=fetch_draw,
        fetch_month_entries=fetch_month,
        diagnostic=lambda message: print(message, file=terminal),
    )
    monkeypatch.setattr(sys, "stderr", terminal)

    status = run_main(
        dependencies, argv, progress_stream=terminal, timer_factory=timers.timer
    )

    assert status == 1
    assert [name for name, _ in snapshots] == [
        "month 5",
        "month 6",
        "draw 4902",
        "draw 4904",
        "draw 4902",
        "draw 4906",
    ]
    discovery = rendered_terminal(snapshots[0][1]).splitlines()[-1]
    assert re.search(r"[|/\\-]", discovery)
    assert "period collection" in discovery.lower()
    for (_, snapshot), count in zip(snapshots[2:], [1, 2, 3, 3], strict=True):
        progress = rendered_terminal(snapshot).splitlines()[-1]
        assert "period collection" in progress.lower()
        assert "[" in progress and "]" in progress
        assert re.search(rf"\b{count}\s*/\s*4\b", progress)
    lines = rendered_terminal(terminal.getvalue()).splitlines()
    assert lines.count("Warning: could not fetch draw 4902, skipping.") == 2
    assert lines[-1] == "connection refused"
