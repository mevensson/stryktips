"""Interactive System calculation progress at the CLI boundary."""

import re
import sys
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from stryktips import core, period_systems
from stryktips.models import DatepickerEntry, DrawResult, SvenskaFolket
from stryktips.system_selection import compare_systems
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main
from tests.controlled_terminal import ManualTimers, Stderr, rendered_terminal


@pytest.mark.parametrize(
    ("selector", "expected"),
    [
        (["--draw", "4900"], [r"[|/\\-] System calculations"]),
        (
            ["--start-draw", "4900", "--end-draw", "4902"],
            [
                r"System calculations.*\[.*\].*\b0\s*/\s*2\b",
                r"System calculations.*\[.*\].*\b1\s*/\s*2\b",
            ],
        ),
    ],
    ids=["single-draw", "period-with-skipped-draw"],
)
def test_main_shows_system_calculation_progress(selector, expected, monkeypatch):  # noqa: PLR0915
    terminal = Stderr(True)
    stdout = Stderr(False)
    timers = ManualTimers()
    snapshots = []
    entries = [
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
        DatepickerEntry(date=date(2025, 5, 17), draw_number=4902),
    ]
    draws = {
        entry.draw_number: make_draw(
            draw_number=entry.draw_number,
            reg_close_time=datetime.combine(entry.date, datetime.min.time()),
            matches=[
                make_match(
                    event_number=number,
                    svenska_folket=SvenskaFolket(Decimal(50), Decimal(25), Decimal(25)),
                )
                for number in range(1, 14)
            ],
        )
        for entry in entries
    }
    dependencies = replace(
        make_dependencies({(2025, 5): entries}, draws=draws, today=date(2025, 5, 31)),
        fetch_draw_result=lambda number: DrawResult(prizes={}),
    )

    def observe_calculation(draw, minimum, count):
        timers.advance(1.01)
        snapshots.append((rendered_terminal(terminal.getvalue()), stdout.getvalue()))
        return compare_systems(draw, minimum, count)

    monkeypatch.setattr(core, "compare_systems", observe_calculation)
    monkeypatch.setattr(period_systems, "compare_systems", observe_calculation)
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", terminal)

    status = run_main(
        dependencies,
        ["check-system", *selector, "--rows", "1", "--min-profit", "0"],
        progress_stream=terminal,
        timer_factory=timers.timer,
    )

    assert status == 0
    assert len(snapshots) == len(expected)
    if len(expected) == 1:
        assert "Draw 4900" in snapshots[0][1]
    assert all(
        re.search(pattern, snapshot.splitlines()[-1] if snapshot.splitlines() else "")
        for (snapshot, _), pattern in zip(snapshots, expected, strict=True)
    )
