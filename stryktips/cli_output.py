"""Coordinated terminal output for CLI operations."""

import os
import threading
from collections.abc import Callable
from typing import Protocol, TextIO

from stryktips.dependencies import Diagnostic


class Timer(Protocol):
    daemon: bool

    def start(self) -> None: ...

    def cancel(self) -> None: ...


TimerFactory = Callable[[float, Callable[[], None]], Timer]


class CliOutput:
    """Coordinate delayed progress, diagnostics, and reports."""

    def __init__(
        self,
        diagnostic: Diagnostic,
        stream: TextIO,
        stdout: TextIO,
        timer_factory: TimerFactory | None = None,
        *,
        enabled: bool = True,
    ) -> None:
        self._diagnostic = diagnostic
        self._stream = stream
        self._stdout = stdout
        self._timer_factory = (
            threading.Timer if timer_factory is None else timer_factory
        )
        self._lock = threading.Lock()
        self._timer = self._timer_factory(1.0, self._tick)
        self._closed, self._frame = False, 0
        self._enabled = enabled
        self._phase, self._rendered = "Draw lookup", ""
        self._counts: tuple[int, int] | None = None

    def __enter__(self) -> "CliOutput":
        if self._enabled:
            self._timer.daemon = True
            self._timer.start()
        return self

    def __exit__(self, *exc: object) -> None:
        with self._lock:
            self._closed = True
            self._timer.cancel()
            self._clear()

    def diagnostic(self, message: str) -> None:
        with self._lock:
            self._clear()
            self._diagnostic(message)

    def report(self, message: str) -> None:
        with self._lock:
            self._clear()
            print(message, file=self._stdout)

    def phase(self, label: str) -> None:
        """Select an indeterminate phase without restarting the delay."""
        with self._lock:
            self._phase = label
            self._counts = None
            if self._rendered:
                self._render()

    def counts(self, completed: int, total: int) -> None:
        """Show measurable work for the current phase."""
        with self._lock:
            self._counts = (completed, total)
            if self._rendered:
                self._render()

    def _tick(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._render()
            self._timer = self._timer_factory(0.1, self._tick)
            self._timer.daemon = True
            self._timer.start()

    def _render(self) -> None:
        line = self._progress_line()
        if line != self._rendered:
            self._stream.write(f"\r\x1b[2K{line}")
            self._stream.flush()
            self._rendered = line

    def _progress_line(self) -> str:
        width = self._terminal_width()
        if self._counts is None:
            frames = "|/-\\"
            line = f"{frames[self._frame % len(frames)]} {self._phase}"
            self._frame += 1
        else:
            line = _bar_line(self._phase, self._counts, width)
        return line[:width]

    def _terminal_width(self) -> int:
        try:
            return max(0, os.get_terminal_size(self._stream.fileno()).columns - 1)
        except OSError:
            return 79

    def _clear(self) -> None:
        if self._rendered:
            self._stream.write("\r\x1b[2K")
            self._stream.flush()
            self._rendered = ""


def _bar_line(label: str, counts: tuple[int, int], width: int) -> str:
    completed, total = counts
    count_text = f"{completed}/{total}"
    label_width = width - len(count_text) - 5
    if label_width < 1:
        return count_text
    label = label[:label_width]
    bar_width = min(20, width - len(label) - len(count_text) - 4)
    filled = completed * bar_width // total
    bar = "#" * filled + "-" * (bar_width - filled)
    return f"{label} [{bar}] {count_text}"
