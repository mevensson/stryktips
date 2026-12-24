"""Interactive Draw lookup progress at the CLI boundary."""

import re
import sys
from dataclasses import replace
from datetime import date

import pytest
from requests import RequestException

from stryktips.models import DatepickerEntry, DrawResult
from tests.builders import make_dependencies, make_draw
from tests.cli_harness import run_main
from tests.controlled_terminal import ManualTimers, Stderr


@pytest.mark.parametrize(
    "argv",
    [
        ["fetch", "--date", "2025-05-10"],
        ["check-odds", "--start-date", "2025-05-10", "--end-draw", "4900"],
        [
            "check-system",
            "--start-date",
            "2025-05-10",
            "--end-draw",
            "4900",
            "--rows",
            "1",
            "--min-profit",
            "0",
        ],
    ],
    ids=["fetch", "check-odds", "check-system"],
)
def test_main_clears_visible_lookup_before_successful_output(argv, monkeypatch):  # noqa: PLR0915
    terminal = Stderr(True)
    clean_terminal = Stderr(False)
    timers = ManualTimers()
    entries = [DatepickerEntry(date=date(2025, 5, 10), draw_number=4900)]
    dependencies = replace(
        make_dependencies(
            {(2025, 5): entries},
            draws={4900: make_draw(draw_number=4900)},
            today=date(2025, 5, 20),
        ),
        fetch_draw_result=lambda number: DrawResult(prizes={}),
    )
    monkeypatch.setattr(sys, "stdout", clean_terminal)
    monkeypatch.setattr(sys, "stderr", clean_terminal)
    assert run_main(dependencies, argv, progress_stream=clean_terminal) == 0
    clean_output = clean_terminal.getvalue()
    snapshots = []

    def slow_lookup(year: int, month: int) -> list[DatepickerEntry]:
        if timers.now == 0:
            timers.advance(1.01)
            snapshots.append(terminal.getvalue())
        return entries

    monkeypatch.setattr(sys, "stdout", terminal)
    monkeypatch.setattr(sys, "stderr", terminal)
    status = run_main(
        replace(dependencies, fetch_month_entries=slow_lookup),
        argv,
        progress_stream=terminal,
        timer_factory=timers.timer,
    )

    assert clean_output
    assert "lookup" in snapshots[0].lower()
    assert (status, rendered_terminal(terminal.getvalue())) == (0, clean_output)


def rendered_terminal(output: str) -> str:  # noqa: PLR0915
    """Render carriage returns and line erasures as a terminal would."""
    lines = [""]
    column = 0
    for token in re.findall(r"\x1b\[[0-9;]*[A-Za-z]|.", output, re.DOTALL):
        if token == "\r":
            column = 0
        elif token == "\n":
            lines.append("")
            column = 0
        elif token.startswith("\x1b[") and token.endswith("K"):
            mode = token[2:-1] or "0"
            if mode == "2":
                lines[-1] = ""
            elif mode == "0":
                lines[-1] = lines[-1][:column]
            elif mode == "1":
                lines[-1] = (
                    " " * min(column + 1, len(lines[-1])) + lines[-1][column + 1 :]
                )
        else:
            line = lines[-1].ljust(column)
            lines[-1] = line[:column] + token + line[column + 1 :]
            column += 1
    return "\n".join(lines)


@pytest.mark.parametrize(
    "argv",
    [
        ["fetch", "--date", "2025-05-10"],
        ["check-odds", "--start-date", "2025-05-10"],
        [
            "check-system",
            "--start-date",
            "2025-05-10",
            "--rows",
            "1",
            "--min-profit",
            "0",
        ],
    ],
    ids=["fetch", "check-odds", "check-system"],
)
@pytest.mark.parametrize(
    "scenario",
    [(True, 0.5, False), (True, 1.01, True), (False, 1.01, False)],
    ids=["fast", "slow", "redirected"],
)
def test_main_lookup_progress_is_delayed_and_cleared_on_failure(
    argv, scenario, monkeypatch, capsys
):
    interactive, duration, visible = scenario
    lookup = FailedLookup(interactive, duration)
    monkeypatch.setattr(sys, "stderr", lookup.stderr)
    snapshots, finished, status, after = lookup.run(argv)

    assert status == 1
    assert capsys.readouterr().out == ""
    assert after == finished
    assert_progress(snapshots, finished, visible)


class FailedLookup:
    def __init__(self, interactive: bool, duration: float) -> None:
        self.timers = ManualTimers()
        self.stderr = Stderr(interactive)
        self.duration = duration
        self.snapshots: list[str] = []

    def fetch(self, year: int, month: int) -> list[DatepickerEntry]:
        self.timers.advance(min(self.duration, 0.99))
        self.snapshots.append(self.stderr.getvalue())
        self.timers.advance(max(0, self.duration - 0.99))
        self.snapshots.append(self.stderr.getvalue())
        raise RequestException("datepicker unavailable")

    def run(self, argv: list[str]) -> tuple[list[str], str, int, str]:
        dependencies = replace(make_dependencies(), fetch_month_entries=self.fetch)
        status = run_main(
            dependencies,
            argv,
            progress_stream=self.stderr,
            timer_factory=self.timers.timer,
        )
        finished = self.stderr.getvalue()
        self.timers.advance(10)
        self.timers.deliver_cancelled()
        return self.snapshots, finished, status, self.stderr.getvalue()


def assert_progress(snapshots: list[str], finished: str, visible: bool) -> None:
    before_error = finished.removesuffix("datepicker unavailable\n")
    assert snapshots[0] == ""
    assert ("lookup" in snapshots[1].lower()) == visible
    assert bool(re.search(r"[|/\\\-⠋-⣿]", snapshots[1])) == visible
    assert (
        bool(re.search(r"\r(?:\x1b\[2K| *\r)", before_error[len(snapshots[1]) :]))
        == visible
    )
    assert finished.endswith("datepicker unavailable\n")
    if not visible:
        assert before_error == ""
