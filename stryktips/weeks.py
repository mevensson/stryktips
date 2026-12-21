"""ISO week selectors and their calendar boundaries."""

from dataclasses import dataclass, field
from datetime import date, timedelta

_WEEK_PARTS = 2
_WEEK_PARTS_WITH_INDEX = 3


@dataclass(frozen=True)
class DrawByWeek:
    """An ISO week selector retaining its original spelling and optional index."""

    value: str
    year: int = field(init=False)
    week: int = field(init=False)
    index: int | None = field(init=False)
    monday: date = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        year, week, index, monday = _parse_week(self.value)
        object.__setattr__(self, "year", year)
        object.__setattr__(self, "week", week)
        object.__setattr__(self, "index", index)
        object.__setattr__(self, "monday", monday)

    @property
    def sunday(self) -> date:
        """Return the final day, calculating it only when requested."""
        return sunday_from_monday(self.monday)

    @property
    def draw_index(self) -> int:
        """Return the requested index, defaulting to the first Draw."""
        return 1 if self.index is None else self.index


def sunday_from_monday(monday: date) -> date:
    """Return the end of the selection window, bounded by the calendar."""
    return monday + min(timedelta(days=6), date.max - monday)


def _parse_week(value: str) -> tuple[int, int, int | None, date]:
    parts = value.split(".")
    if len(parts) not in (_WEEK_PARTS, _WEEK_PARTS_WITH_INDEX) or not all(
        part.isdigit() for part in parts
    ):
        raise ValueError(f"Invalid week: {value}")
    year, week, *draw = (int(part) for part in parts)
    index = draw[0] if draw else None
    if index is not None and index < 1:
        raise ValueError(f"Invalid week: {value}")
    try:
        return year, week, index, date.fromisocalendar(year, week, 1)
    except ValueError:
        raise ValueError(f"Invalid week: {value}") from None
