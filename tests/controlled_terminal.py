"""Deterministic terminal and timer collaborators for CLI tests."""

import io
import re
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
