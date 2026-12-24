"""Coordinated terminal output for CLI operations."""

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

    def __init__(  # noqa: PLR0915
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
        self._visible = False
        self._closed = False
        self._frame = 0
        self._enabled = enabled
        self._phase = "Draw lookup"
        self._counts: tuple[int, int] | None = None
        self._rendered = ""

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
            if self._visible:
                self._render()

    def counts(self, completed: int, total: int) -> None:
        """Show measurable work for the current phase."""
        with self._lock:
            self._counts = (completed, total)
            if self._visible:
                self._render()

    def _tick(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._render()
            self._timer = self._timer_factory(0.1, self._tick)
            self._timer.daemon = True
            self._timer.start()

    def _render(self) -> None:  # noqa: PLR0915
        if self._counts is None:
            frames = "|/-\\"
            line = f"{frames[self._frame % len(frames)]} {self._phase}"
            self._frame += 1
        else:
            completed, total = self._counts
            filled = completed * 20 // total
            bar = "#" * filled + "-" * (20 - filled)
            line = f"{self._phase} [{bar}] {completed}/{total}"
        if not self._visible or line != self._rendered:
            self._stream.write(f"\r\x1b[2K{line}")
            self._stream.flush()
            self._visible = True
            self._rendered = line

    def _clear(self) -> None:
        if self._visible:
            self._stream.write("\r\x1b[2K")
            self._stream.flush()
            self._visible = False
