"""Deterministic terminal and timer collaborators for CLI tests."""

import io
from collections.abc import Callable


class ManualTimers:
    """Run started timers deterministically as the simulated clock advances."""

    def __init__(self) -> None:
        self.now = 0.0
        self.pending: list[ManualTimer] = []
        self.cancelled: list[ManualTimer] = []

    def timer(
        self,
        interval: float,
        function: Callable[[], None],
    ) -> "ManualTimer":
        return ManualTimer(self, interval, function)

    def deliver_cancelled(self) -> None:
        for timer in self.cancelled[:]:
            self.cancelled.remove(timer)
            timer.function()

    def advance(self, seconds: float) -> None:
        end = self.now + seconds
        while self.pending:
            timer = min(self.pending, key=lambda item: item.deadline)
            if timer.deadline > end:
                break
            self.pending.remove(timer)
            self.now = timer.deadline
            timer.function()
        self.now = end


class ManualTimer:
    def __init__(
        self,
        clock: ManualTimers,
        interval: float,
        function: Callable[[], None],
    ) -> None:
        self.clock = clock
        self.interval = interval
        self.function = function
        self.deadline = 0.0
        self.daemon = False

    def start(self) -> None:
        self.deadline = self.clock.now + self.interval
        self.clock.pending.append(self)

    def cancel(self) -> None:
        if self in self.clock.pending:
            self.clock.pending.remove(self)
            self.clock.cancelled.append(self)


class Stderr(io.StringIO):
    def __init__(self, interactive: bool) -> None:
        super().__init__()
        self.interactive = interactive

    def isatty(self) -> bool:
        return self.interactive
