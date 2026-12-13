"""Draw, date, and week bound resolution over injected dependencies.

The public service is ``resolve_draw`` (forward date/week resolution and the
single-Draw CLI path) and ``resolve_end`` (the report end policy). Both take a
typed selector and a ``Dependencies`` object; they never reach for the concrete
API, clock, or output stream, and this module does not import the CLI.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from stryktips.dependencies import Dependencies, Diagnostic
from stryktips.models import DatepickerEntry
from stryktips.months import MAX_SCAN_MONTHS, advance_month, previous_month
from stryktips.resolver import (
    DrawNotFound,
    ResolveResult,
    WeekDrawIndexError,
    entries_in_week,
    indexed_week_draw,
    resolve_draw_by_date,
    resolve_draw_by_week,
)
from stryktips.weeks import DrawByWeek as DrawByWeek


@dataclass(frozen=True)
class DrawByNumber:
    """Selector for an explicit draw number."""

    number: int


@dataclass(frozen=True)
class DrawByDate:
    """Selector for a calendar date (YYYY-MM-DD)."""

    value: str


DrawSelector = DrawByNumber | DrawByDate | DrawByWeek


def resolve_draw(selector: DrawSelector, dependencies: Dependencies) -> int:
    """Resolve a forward draw, date, or week selector to a draw number.

    Serves both the single-Draw CLI path and the report start bound. The
    report's end bound has its own policy in ``resolve_end``.
    """
    if isinstance(selector, DrawByNumber):
        return selector.number
    if isinstance(selector, DrawByDate):
        result = _resolve_draw_by_date(selector.value, dependencies)
    else:
        result = _resolve_draw_by_week(selector, dependencies)
    return _require_draw_number(result)


def resolve_end(selector: DrawSelector | None, dependencies: Dependencies) -> int:
    """Resolve a report end selector to a draw number.

    A ``DrawByWeek`` with no index is clamped to its ISO Sunday; an explicit
    index follows the current/completed/future week policy. ``None`` (no end
    selector given) resolves the latest draw on or before
    ``dependencies.clock()``. ``DrawByNumber`` resolves to the minimum of the
    requested number and that latest draw number, using the same bounded
    backward search as the implicit end. The CLI's date-before-week-before-draw flag
    precedence lives in ``_end_selector``, which builds the single selector.
    """
    if selector is None:
        return resolve_default_end(dependencies)
    if isinstance(selector, DrawByDate):
        return resolve_default_end(dependencies, _parse_date(selector.value))
    if isinstance(selector, DrawByWeek):
        return _resolve_end_week(selector, dependencies)
    return min(selector.number, resolve_default_end(dependencies))


def resolve_default_end(dependencies: Dependencies, limit: date | None = None) -> int:
    """Resolve the implicit report end to a draw number.

    The backward search starts from the earlier of today and ``limit``; an
    omitted ``limit`` searches from today, so the no-limit behaviour and its
    bounded scan window are unchanged.
    """
    anchor = dependencies.clock()
    if limit is not None:
        anchor = min(anchor, limit)
    return _latest_entry_on_or_before(anchor, dependencies).draw_number


def _resolve_draw_by_date(date_str: str, dependencies: Dependencies) -> ResolveResult:
    target = _parse_date(date_str)
    return _forward_scan(
        target,
        lambda entries: resolve_draw_by_date(target, entries),
        date_str,
        dependencies,
    )


def _parse_date(date_str: str) -> date:
    try:
        return date.fromisoformat(date_str)
    except ValueError:
        raise ValueError(f"Invalid date: {date_str}") from None


def _resolve_draw_by_week(
    selector: DrawByWeek, dependencies: Dependencies
) -> ResolveResult:
    """Gather the whole week, then select its draw or search the remaining months."""
    months = _forward_month_entries(selector.monday, dependencies)
    entries = _gather_week_months(selector, months)
    result = _select_forward_week_draw(selector, entries)
    if result.draw_number is None:
        result = _search_remaining_week_months(selector, entries, months)
    _print_fallback_note(result, selector.value, dependencies.diagnostic)
    return result


def _gather_week_months(
    selector: DrawByWeek, months: Iterator[list[DatepickerEntry]]
) -> list[DatepickerEntry]:
    """Take the first one or two responses, spanning Monday through Sunday."""
    sunday = selector.sunday
    entries = list(next(months))
    if selector.monday.month != sunday.month:
        entries.extend(next(months))
    return entries


def _select_forward_week_draw(
    selector: DrawByWeek, entries: list[DatepickerEntry]
) -> ResolveResult:
    """Select the index or a fallback from the responses already fetched."""
    try:
        return resolve_draw_by_week(selector.monday, entries, selector.draw_index)
    except WeekDrawIndexError as exc:
        raise ValueError(_week_draw_index_message(exc)) from None


def _search_remaining_week_months(
    selector: DrawByWeek,
    entries: list[DatepickerEntry],
    months: Iterator[list[DatepickerEntry]],
) -> ResolveResult:
    for month_entries in months:
        entries.extend(month_entries)
        # A later response can still contain a Draw from the requested week.
        result = _select_forward_week_draw(selector, entries)
        if result.draw_number is not None:
            return result
    raise DrawNotFound(selector.value)


def _forward_month_entries(
    start: date, dependencies: Dependencies
) -> Iterator[list[DatepickerEntry]]:
    """Fetch at most one scan window of month responses, oldest first."""
    year, month = start.year, start.month
    for _ in range(MAX_SCAN_MONTHS):
        yield dependencies.fetch_month_entries(year, month)
        year, month = advance_month(year, month)


def _week_draw_index_message(exc: WeekDrawIndexError) -> str:
    options = " or ".join(
        f"--week {exc.week_label}.{i}" for i in range(1, exc.count + 1)
    )
    return f"Error: {exc} Use {options}."


def _forward_scan(
    anchor: date,
    resolve: Callable[[list[DatepickerEntry]], ResolveResult],
    display_str: str,
    dependencies: Dependencies,
) -> ResolveResult:
    all_entries: list[DatepickerEntry] = []
    year, month = anchor.year, anchor.month

    for _ in range(MAX_SCAN_MONTHS):
        all_entries.extend(dependencies.fetch_month_entries(year, month))
        result = resolve(all_entries)
        if result.draw_number is not None:
            _print_fallback_note(result, display_str, dependencies.diagnostic)
            return result
        year, month = advance_month(year, month)

    raise DrawNotFound(display_str)


def _resolve_end_week(selector: DrawByWeek, dependencies: Dependencies) -> int:
    """Use the Sunday bound for an omitted index; otherwise choose by week status."""
    if selector.index is None:
        return resolve_default_end(dependencies, selector.sunday)
    sunday = selector.sunday
    today = dependencies.clock()
    if today < selector.monday:
        return resolve_default_end(dependencies, today)
    if today <= sunday:
        return _resolve_current_week_end(selector, today, dependencies)
    return _resolve_completed_week_end(selector, dependencies)


def _resolve_current_week_end(
    selector: DrawByWeek, today: date, dependencies: Dependencies
) -> int:
    """Honor the index if its Draw is dated on or before today; otherwise clamp."""
    entries = _entries_from_month_to_month(selector.monday, today, dependencies)
    week_draws = entries_in_week(selector.monday, entries)
    selected = indexed_week_draw(week_draws, selector.draw_index)
    if selected is not None and selected.date <= today:
        return _require_draw_number(selected)
    return _latest_draw_number_on_or_before(today, entries, dependencies)


def _resolve_completed_week_end(
    selector: DrawByWeek, dependencies: Dependencies
) -> int:
    """Select the index, or warn and use the final or preceding Draw."""
    months = _forward_month_entries(selector.monday, dependencies)
    week_draws = entries_in_week(selector.monday, _gather_week_months(selector, months))
    if not week_draws:
        return _warn_empty_end_week(selector.value, selector.monday, dependencies)
    selected = indexed_week_draw(week_draws, selector.draw_index)
    if selected is None:
        return _warn_excessive_end_week(
            selector.value, week_draws[-1], dependencies.diagnostic
        )
    return _require_draw_number(selected)


def _entries_from_month_to_month(
    start: date, end: date, dependencies: Dependencies
) -> list[DatepickerEntry]:
    """Fetch every month from ``start`` through ``end``, newest month first."""
    entries: list[DatepickerEntry] = []
    year, month = end.year, end.month
    while (year, month) >= (start.year, start.month):
        entries.extend(dependencies.fetch_month_entries(year, month))
        year, month = previous_month(year, month)
    return entries


def _latest_draw_number_on_or_before(
    today: date, entries: list[DatepickerEntry], dependencies: Dependencies
) -> int:
    """Return the latest entry on or before today, scanning back if needed."""
    latest = max(
        (entry for entry in entries if entry.date <= today),
        key=lambda entry: entry.date,
        default=None,
    )
    if latest is not None:
        return latest.draw_number
    return resolve_default_end(dependencies, today)


def _warn_empty_end_week(
    week_str: str, monday: date, dependencies: Dependencies
) -> int:
    """Warn that an indexed --end-week holds no draws and return the preceding draw."""
    preceding = _latest_entry_on_or_before(monday - timedelta(days=1), dependencies)
    dependencies.diagnostic(
        f"Warning: --end-week {week_str} has no draws;"
        f" using preceding draw {preceding.draw_number}"
        f" ({preceding.date.isoformat()})."
    )
    return preceding.draw_number


def _warn_excessive_end_week(
    week_str: str, final: DatepickerEntry, diagnostic: Diagnostic
) -> int:
    """Warn that an --end-week index overran and return the week's final draw."""
    diagnostic(
        f"Warning: --end-week {week_str} exceeds the draws in the week;"
        f" using final draw {final.draw_number} ({final.date.isoformat()})."
    )
    return final.draw_number


def _latest_entry_on_or_before(
    limit: date, dependencies: Dependencies
) -> DatepickerEntry:
    """Return the most recent datepicker entry dated on or before ``limit``.

    Searches backward month-by-month for up to ``MAX_SCAN_MONTHS``, raising
    ``DrawNotFound`` when no entry exists within the scan window.
    """
    year, month = limit.year, limit.month
    for _ in range(MAX_SCAN_MONTHS):
        entries = [
            entry
            for entry in dependencies.fetch_month_entries(year, month)
            if entry.date <= limit
        ]
        if entries:
            return max(entries, key=lambda entry: entry.date)
        year, month = previous_month(year, month)
    raise DrawNotFound(limit.isoformat())


def _require_draw_number(result: ResolveResult | DatepickerEntry) -> int:
    """Return the resolved draw number, raising if resolution produced none."""
    if result.draw_number is None:
        raise ValueError("Resolved draw has no draw number")
    return result.draw_number


def _print_fallback_note(
    result: ResolveResult, display_str: str, diagnostic: Diagnostic
) -> None:
    """Report that resolution fell back to the next draw."""
    if result.exact_match:
        return
    diagnostic(
        f"Note: No draw found for {display_str},"
        f" using {result.match_date} (draw {result.draw_number})"
    )
