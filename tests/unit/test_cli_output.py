"""Tests for coordinated CLI progress output."""

import os
import re

from stryktips.cli_output import CliOutput
from tests.controlled_terminal import ManualTimers, Stderr, rendered_terminal


class Terminal(Stderr):
    def fileno(self):
        return 42


def test_system_calculations_bar_fits_narrow_terminal(monkeypatch):
    terminal = Terminal(True)
    timers = ManualTimers()
    monkeypatch.setattr(
        os, "get_terminal_size", lambda fd: {42: os.terminal_size((32, 24))}[fd]
    )
    output = CliOutput(lambda message: None, terminal, Stderr(False), timers.timer)

    with output:
        output.phase("System calculations")
        output.counts(1, 2)
        timers.advance(1.01)
        visible = rendered_terminal(terminal.getvalue())

    assert len(visible) <= 32 and re.fullmatch(
        r"System calculations \[[#-]+\] 1/2", visible
    )


def test_progress_bar_is_clipped_when_label_exceeds_terminal_width(monkeypatch):
    terminal = Terminal(True)
    timers = ManualTimers()
    monkeypatch.setattr(os, "get_terminal_size", lambda fd: os.terminal_size((10, 24)))
    output = CliOutput(lambda message: None, terminal, Stderr(False), timers.timer)

    with output:
        output.phase("System calculations")
        output.counts(1, 2)
        timers.advance(1.01)
        visible = rendered_terminal(terminal.getvalue())

    assert visible == "System ca"
