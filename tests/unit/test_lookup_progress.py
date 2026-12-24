"""Interactive Draw lookup progress at the CLI boundary."""

import re
import sys
from dataclasses import replace

import pytest
from requests import RequestException

from stryktips.models import DatepickerEntry
from tests.builders import make_dependencies
from tests.cli_harness import run_main
from tests.controlled_terminal import ManualTimers, Stderr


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
