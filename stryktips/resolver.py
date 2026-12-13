"""Draw number resolution from CLI arguments."""

from datetime import date
from typing import NamedTuple

from stryktips.models import DatepickerEntry
from stryktips.weeks import DrawByWeek, sunday_from_monday


class ResolveResult(NamedTuple):
    draw_number: int | None
    exact_match: bool
    match_date: date | None


class DrawNotFound(Exception):
    """Raised when no draw is found within the scan window.

    The constructor argument carries the CLI value that failed to resolve
    (a date string or ISO week string) so the caller can format a message.
    """

    def __init__(self, value: str) -> None:
        super().__init__(value)
        self.value = value


def resolve_draw_by_date(target: date, entries: list[DatepickerEntry]) -> ResolveResult:
    """Resolve the first entry on or after the target date."""
    result = _first_on_or_after(target, entries)
    if result is None:
        return _not_found()
    return result


def resolve_draw_by_week(
    monday: date, entries: list[DatepickerEntry], n: int = 1
) -> ResolveResult:
    """Resolve the N-th draw dated inside the ISO week, else the next after Monday."""
    if n < 1:
        raise ValueError("Draw number must be a positive integer")
    week_draws = entries_in_week(monday, entries)
    if not week_draws:
        return resolve_draw_by_date(monday, entries)
    selected = indexed_week_draw(week_draws, n)
    if selected is None:
        raise WeekDrawIndexError(monday, week_draws)
    return ResolveResult(
        draw_number=selected.draw_number,
        exact_match=True,
        match_date=selected.date,
    )


def indexed_week_draw(
    week_draws: list[DatepickerEntry], index: int
) -> DatepickerEntry | None:
    """Look up a one-based index in the distinct, chronological week draws."""
    if 1 <= index <= len(week_draws):
        return week_draws[index - 1]
    return None


class WeekDrawIndexError(ValueError):
    """Raised when the draw index ``.N`` exceeds the draws in an ISO week.

    Carries the ISO week label, draw count, and draw dates so the CLI layer
    can format a user-facing message.
    """

    def __init__(self, monday: date, in_week: list[DatepickerEntry]) -> None:
        iso = monday.isocalendar()
        self.week_label = f"{iso.year}.{iso.week}"
        self.count = len(in_week)
        dates = ", ".join(e.date.isoformat() for e in in_week)
        super().__init__(
            f"Week {self.week_label} has {self.count} draws (dates: {dates})."
        )


def week_monday(week_str: str) -> date:
    """Return the Monday of the ISO week described by ``week_str`` (YYYY.WW)."""
    return DrawByWeek(week_str).monday


def entries_in_week(
    monday: date, entries: list[DatepickerEntry]
) -> list[DatepickerEntry]:
    """Return one entry per distinct draw dated within the ISO week, chronological.

    Datepicker rows can repeat the same draw, often because overlapping month
    responses both list it, so entries are collapsed by ``draw_number`` before
    an ``.N`` index counts them. Draws are ordered by date. If a draw number
    carries conflicting dates the earliest date wins, which keeps the choice
    independent of the order the month responses happened to be gathered in.
    """
    sunday = sunday_from_monday(monday)
    in_week = sorted(
        (e for e in entries if monday <= e.date <= sunday),
        key=lambda e: (e.date, e.draw_number),
    )
    distinct: dict[int, DatepickerEntry] = {}
    for entry in in_week:
        distinct.setdefault(entry.draw_number, entry)
    return list(distinct.values())


def parse_week(value: str) -> tuple[int, int, int]:
    """Parse an ISO week string ``YYYY.WW[.N]`` into ``(year, week, draw_index)``."""
    selector = DrawByWeek(value)
    return selector.year, selector.week, selector.draw_index


def _first_on_or_after(
    target: date, entries: list[DatepickerEntry]
) -> ResolveResult | None:
    """Return the first entry on or after ``target``, or None if there is none."""
    for entry in entries:
        if entry.date >= target:
            return ResolveResult(
                draw_number=entry.draw_number,
                exact_match=(entry.date == target),
                match_date=entry.date,
            )
    return None


def _not_found() -> ResolveResult:
    """Return the ResolveResult shape used when no entry satisfies the query."""
    return ResolveResult(draw_number=None, exact_match=False, match_date=None)
