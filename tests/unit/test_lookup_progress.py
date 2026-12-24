"""Interactive Draw lookup progress at the CLI boundary."""

import io
import re
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from requests import RequestException

from stryktips.models import DatepickerEntry
from tests.builders import make_dependencies
from tests.cli_harness import run_main


class ManualTimers:
    """Run started timers deterministically as the simulated clock advances."""

    def __init__(self) -> None:
        self.now = 0.0
        self.pending: list[ManualTimer] = []

    def timer(
        self,
        interval: float,
        function: Callable[..., Any],
        args: Any = None,
        kwargs: Any = None,
    ) -> "ManualTimer":
        return ManualTimer(self, interval, function, args or (), kwargs or {})

    def advance(self, seconds: float) -> None:
        end = self.now + seconds
        while self.pending:
            timer = min(self.pending, key=lambda item: item.deadline)
            if timer.deadline > end:
                break
            self.pending.remove(timer)
            self.now = timer.deadline
            timer.function(*timer.args, **timer.kwargs)
        self.now = end


class ManualTimer:
    def __init__(
        self,
        clock: ManualTimers,
        interval: float,
        function: Callable[..., Any],
        args: Any,
        kwargs: Any,
    ) -> None:
        self.clock = clock
        self.interval = interval
        self.function = function
        self.args = args
        self.kwargs = kwargs
        self.deadline = 0.0
        self.daemon = False

    def start(self) -> None:
        self.deadline = self.clock.now + self.interval
        self.clock.pending.append(self)

    def cancel(self) -> None:
        if self in self.clock.pending:
            self.clock.pending.remove(self)


class Stderr(io.StringIO):
    def __init__(self, interactive: bool) -> None:
        super().__init__()
        self.interactive = interactive

    def isatty(self) -> bool:
        return self.interactive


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
    ("interactive", "duration", "visible"),
    [(True, 0.5, False), (True, 1.01, True), (False, 1.01, False)],
    ids=["fast", "slow", "redirected"],
)
def test_main_lookup_progress_is_delayed_and_cleared_on_failure(  # noqa: PLR0913, PLR0915
    argv, interactive, duration, visible, monkeypatch, capsys
):
    timers = ManualTimers()
    stderr = Stderr(interactive)
    snapshots = []
    monkeypatch.setattr(threading, "Timer", timers.timer)
    monkeypatch.setattr(time, "monotonic", lambda: timers.now)
    monkeypatch.setattr(sys, "stderr", stderr)

    def fail_lookup(year: int, month: int) -> list[DatepickerEntry]:
        timers.advance(min(duration, 0.99))
        snapshots.append(stderr.getvalue())
        timers.advance(max(0, duration - 0.99))
        snapshots.append(stderr.getvalue())
        raise RequestException("datepicker unavailable")

    dependencies = replace(make_dependencies(), fetch_month_entries=fail_lookup)

    status = run_main(dependencies, argv)
    finished = stderr.getvalue()
    timers.advance(10)
    stdout = capsys.readouterr().out

    before_error = finished.removesuffix("datepicker unavailable\n")
    assert (
        status,
        stdout,
        snapshots[0],
        "lookup" in snapshots[1].lower()
        and bool(re.search(r"[|/\\\-⠋-⣿]", snapshots[1])),
        bool(re.search(r"\r(?:\x1b\[2K| *\r)", before_error[len(snapshots[1]) :])),
        finished.endswith("datepicker unavailable\n"),
        stderr.getvalue() == finished,
        before_error == "" if not visible else True,
    ) == (1, "", "", visible, visible, True, True, True)
