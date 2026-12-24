"""Terminal progress for CLI operations."""

import threading
from collections.abc import Callable
from typing import Protocol, TextIO

from stryktips.dependencies import Diagnostic


class Timer(Protocol):
    daemon: bool

    def start(self) -> None: ...

    def cancel(self) -> None: ...


TimerFactory = Callable[[float, Callable[[], None]], Timer]


class LookupProgress:
    """Show delayed progress without racing cleanup or diagnostics."""

    def __init__(
        self,
        diagnostic: Diagnostic,
        stream: TextIO,
        timer_factory: TimerFactory | None = None,
        *,
        enabled: bool = True,
    ) -> None:
        self._diagnostic = diagnostic
        self._stream = stream
        self._timer_factory = (
            threading.Timer if timer_factory is None else timer_factory
        )
        self._lock = threading.Lock()
        self._timer = self._timer_factory(1.0, self._tick)
        self._visible = False
        self._closed = False
        self._frame = 0
        self._enabled = enabled

    def __enter__(self) -> "LookupProgress":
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
            print(message)  # noqa: T201

    def _tick(self) -> None:
        with self._lock:
            if self._closed:
                return
            frames = "|/-\\"
            self._stream.write(f"\r{frames[self._frame % len(frames)]} Draw lookup")
            self._stream.flush()
            self._visible = True
            self._frame += 1
            self._timer = self._timer_factory(0.1, self._tick)
            self._timer.daemon = True
            self._timer.start()

    def _clear(self) -> None:
        if self._visible:
            self._stream.write("\r\x1b[2K")
            self._stream.flush()
            self._visible = False
