"""Inclusive Period collection over injected dependencies.

The public service is ``collect_period``: given inclusive start and end draw
numbers and a ``Dependencies`` object, it returns the ``Draw``s in that Period.
It never reaches for the concrete API, clock, or output stream, and this module
does not import the CLI.
"""

from collections.abc import Callable

from stryktips.api import DrawNotFoundError
from stryktips.dependencies import Dependencies, Diagnostic
from stryktips.models import Draw
from stryktips.months import advance_month


def collect_period(  # noqa: PLR0915
    start: int,
    end: int,
    dependencies: Dependencies,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[Draw]:
    """Collect every Draw in the inclusive ``[start, end]`` Period.

    A single-draw Period fetches only that Draw. A spanning Period walks the
    datepicker from the anchor's month without a month limit until a response
    contains a Draw numbered at least ``end``, including all in-range entries
    from that month. Draws that return not-found are skipped and reported through
    ``dependencies.diagnostic``. A missing anchor yields an empty Period without
    walking the datepicker.
    """
    if start == end and on_progress is not None:
        on_progress(0, 1)
    try:
        anchor = dependencies.fetch_draw(start)
    except DrawNotFoundError:
        if start == end and on_progress is not None:
            on_progress(1, 1)
        return []
    draws = [anchor]
    if start == end:
        if on_progress is not None:
            on_progress(1, 1)
    else:
        draws.extend(
            _interior_draws(start, end, _draw_month(anchor), dependencies, on_progress)
        )
    return draws


def _interior_draws(  # noqa: PLR0915
    start: int,
    end: int,
    anchor_month: tuple[int, int],
    dependencies: Dependencies,
    on_progress: Callable[[int, int], None] | None,
) -> list[Draw]:
    """Fetch non-anchor Draws, warning when missing and propagating other failures."""
    collected: dict[int, Draw] = {}
    numbers = _draw_numbers_in_period(start, end, anchor_month, dependencies)
    total = len(set(numbers) | {start})
    handled = {start}
    if on_progress is not None:
        on_progress(1, total)
    for index, number in enumerate(numbers):
        if number == start or number in collected:
            continue
        try:
            draw = dependencies.fetch_draw(number)
        except DrawNotFoundError:
            _warn_skipped_draw(number, dependencies.diagnostic)
        else:
            collected[number] = draw
        handled.add(number)
        if on_progress is not None:
            remaining = any(
                candidate != start and candidate not in collected
                for candidate in numbers[index + 1 :]
            )
            on_progress(min(len(handled), total - int(remaining)), total)
    return list(collected.values())


def _draw_month(draw: Draw) -> tuple[int, int]:
    """Return the (year, month) of a draw's registration close time."""
    if draw.reg_close_time is None:
        raise ValueError(f"Draw {draw.draw_number} has no close time")
    return draw.reg_close_time.year, draw.reg_close_time.month


def _draw_numbers_in_period(
    start: int, end: int, anchor_month: tuple[int, int], dependencies: Dependencies
) -> list[int]:
    """Walk the datepicker month-by-month, collecting draw numbers in the Period."""
    numbers: list[int] = []
    year, month = anchor_month
    while True:
        entries = dependencies.fetch_month_entries(year, month)
        numbers.extend(
            entry.draw_number for entry in entries if start <= entry.draw_number <= end
        )
        if any(entry.draw_number >= end for entry in entries):
            break
        year, month = advance_month(year, month)
    return numbers


def _warn_skipped_draw(number: int, diagnostic: Diagnostic) -> None:
    """Print a warning that a draw could not be fetched and was skipped."""
    diagnostic(f"Warning: could not fetch draw {number}, skipping.")
