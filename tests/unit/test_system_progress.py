"""Interactive System calculation progress at the CLI boundary."""

import re
import sys
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from stryktips import core
from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, DrawResult, SvenskaFolket
from stryktips.period_systems import PeriodSystems
from stryktips.system_selection import compare_systems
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


def test_period_progress_counts_omitted_and_successful_draws(monkeypatch, streams):
    terminal, stdout, timers = streams
    redirect_streams(monkeypatch, terminal, stdout)

    def fetch_result(number):
        timers.advance(1.01)
        if number == 4900:
            raise ValueError("Result unavailable")
        return DrawResult(prizes={})

    dependencies = replace(system_dependencies(), fetch_draw_result=fetch_result)
    status = run_main(
        dependencies,
        [
            "check-system",
            "--start-draw",
            "4900",
            "--end-draw",
            "4902",
            "--rows",
            "1",
            "--min-profit",
            "0",
        ],
        progress_stream=terminal,
        timer_factory=timers.timer,
    )

    assert status == 0 and re.findall(
        r"System calculations \[[#-]+\] (\d/2)", terminal.getvalue()
    ) == [
        "0/2",
        "1/2",
        "2/2",
    ]
    assert (
        "Draw 4900: Result unavailable" in stdout.getvalue()
        and all(
            text not in stdout.getvalue() for text in ("System calculations", "\x1b")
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

    def observe_calculation(draw, minimum, count):
        timers.advance(1.01)
        snapshots.append((rendered_terminal(terminal.getvalue()), stdout.getvalue()))
        return compare_systems(draw, minimum, count)

    monkeypatch.setattr(core, "compare_systems", observe_calculation)
    status = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--rows", "1", "--min-profit", "0"],
        progress_stream=terminal,
        timer_factory=timers.timer,
    )

    assert (
        status == 0
        and re.search(r"[|/\\-] System calculations", snapshots[0][0])
        and "Draw 4900" in snapshots[0][1]
    )


def test_slow_period_system_summary_shows_spinner(monkeypatch, streams):
    terminal, stdout, timers = streams
    redirect_streams(monkeypatch, terminal, stdout)
    snapshots = []
    original_format = PeriodSystems.format

    def observe_format(systems, omissions):
        timers.advance(1.01)
        snapshots.append(rendered_terminal(terminal.getvalue()))
        return original_format(systems, omissions)

    monkeypatch.setattr(PeriodSystems, "format", observe_format)
    run_main(
        replace(
            system_dependencies(),
            fetch_draw_result=lambda number: DrawResult(prizes={}),
        ),
        [
            "check-system",
            "--start-draw",
            "4900",
            "--end-draw",
            "4902",
            "--rows",
            "1",
            "--min-profit",
            "0",
        ],
        progress_stream=terminal,
        timer_factory=timers.timer,
    )

    assert re.fullmatch(r"[|/\\-] System summary", snapshots[0])
