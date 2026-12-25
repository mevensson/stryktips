"""Interactive System calculation progress at the CLI boundary."""

import re
import sys
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from stryktips import period_systems
from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, DrawResult, SvenskaFolket
from stryktips.period_systems import PeriodSystems
from stryktips.system_selection import forecast_system
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main
from tests.controlled_terminal import ManualTimers, Stderr, rendered_terminal


def system_dependencies() -> Dependencies:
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
    return make_dependencies({(2025, 5): entries}, draws=draws, today=date(2025, 5, 31))


@pytest.fixture
def streams():
    terminal = Stderr(True)
    stdout = Stderr(False)
    timers = ManualTimers()
    return terminal, stdout, timers


def redirect_streams(
    monkeypatch: pytest.MonkeyPatch, terminal: Stderr, stdout: Stderr
) -> None:
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", terminal)


def test_period_progress_transitions_from_calculations_to_summary(  # noqa: PLR0915
    monkeypatch, streams
):
    terminal, stdout, timers = streams
    redirect_streams(monkeypatch, terminal, stdout)
    calculations = []
    summary = []
    original_format = PeriodSystems.format

    def fetch_result(number):
        timers.advance(1.01)
        calculations.append(rendered_terminal(terminal.getvalue()))
        if number == 4900:
            raise ValueError("Result unavailable")
        return DrawResult(prizes={})

    def observe_format(systems, *args):
        timers.advance(1.01)
        summary.append(rendered_terminal(terminal.getvalue()))
        return original_format(systems, *args)

    monkeypatch.setattr(PeriodSystems, "format", observe_format)
    dependencies = replace(system_dependencies(), fetch_draw_result=fetch_result)
    status = run_main(
        dependencies,
        [
            "check-system",
            "--start-draw",
            "4900",
            "--end-draw",
            "4902",
            "--max-rows",
            "1",
            "--min-profit",
            "0",
        ],
        progress_stream=terminal,
        timer_factory=timers.timer,
    )

    milestones = iter(
        re.findall(r"System calculations \[[#-]+\] (\d/2)", terminal.getvalue())
    )
    assert status == 0 and all(
        any(actual == expected for actual in milestones)
        for expected in ("0/2", "1/2", "2/2")
    )
    assert (
        all(
            re.fullmatch(rf"System calculations \[[#-]+\] {count}/2", snapshot)
            for count, snapshot in enumerate(calculations)
        )
        and len(calculations) == 2
        and len(summary) == 1
        and re.fullmatch(r"[|/\\-] System summary", summary[0])
        and "Draw 4900: Result unavailable" in stdout.getvalue()
        and all(
            text not in stdout.getvalue()
            for text in ("System calculations", "System summary", "\x1b")
        )
        and rendered_terminal(terminal.getvalue()) == ""
    )


def test_single_draw_shows_system_calculation_progress(monkeypatch, streams):
    terminal, stdout, timers = streams
    redirect_streams(monkeypatch, terminal, stdout)
    snapshots = []
    dependencies = replace(
        system_dependencies(), fetch_draw_result=lambda number: DrawResult(prizes={})
    )

    def observe_calculation(
        draw, minimum, count=None, min_row_difference=3, *, correct_row=None
    ):
        timers.advance(1.01)
        snapshots.append((rendered_terminal(terminal.getvalue()), stdout.getvalue()))
        return forecast_system(
            draw, minimum, count, min_row_difference, correct_row=correct_row
        )

    monkeypatch.setattr(period_systems, "forecast_system", observe_calculation)
    status = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--max-rows", "1", "--min-profit", "0"],
        progress_stream=terminal,
        timer_factory=timers.timer,
    )

    assert (
        status == 0
        and re.fullmatch(r"System calculations \[[#-]+\] 0/1", snapshots[0][0])
        and snapshots[0][1] == ""
    )
