"""Public contract tests for Period collection in stryktips.collection.

Collection is exercised through ``collect_period`` with directly constructed
``Dependencies``, so failures point at the collector rather than CLI wiring.
These tests cover successful collection and traversal only; failure and
diagnostic behavior lives in ``test_period_collection_failures.py``.
"""

from dataclasses import replace
from datetime import date, datetime

from stryktips.collection import collect_period
from stryktips.dependencies import Dependencies, FetchMonthEntries
from stryktips.models import DatepickerEntry, Draw
from tests.builders import make_dependencies, make_draw

_MULTI_YEAR_MONTHS = [
    (year, month) for year in (2023, 2024) for month in range(1, 13)
] + [(2025, 1)]


def test_collect_period_single_draw_skips_datepicker():
    """A single-draw Period fetches only that draw, never walking the datepicker."""

    def unexpected_lookup(year: int, month: int) -> list[DatepickerEntry]:
        raise AssertionError("a single-draw Period must not walk the datepicker")

    dependencies = Dependencies(
        fetch_draw=lambda number: make_draw(draw_number=number),
        fetch_month_entries=unexpected_lookup,
        clock=lambda: date(2025, 1, 1),
        diagnostic=lambda message: None,
    )

    draws = collect_period(4900, 4900, dependencies)

    assert [draw.draw_number for draw in draws] == [4900]


def test_collect_period_spanning_includes_both_bounds_in_order():
    """A spanning Period includes both resolved bounds and no out-of-range draw."""
    months = {
        (2025, 5): [
            DatepickerEntry(date=date(2025, 5, 3), draw_number=4880),
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
            DatepickerEntry(date=date(2025, 5, 17), draw_number=4901),
        ]
    }
    dependencies = make_dependencies(
        draws={4900: make_draw(draw_number=4900), 4901: make_draw(draw_number=4901)},
        months=months,
    )

    draws = collect_period(4900, 4901, dependencies)

    assert [draw.draw_number for draw in draws] == [4900, 4901]


def test_collect_period_walks_across_drawless_months():
    """The month walk skips empty months and still reaches the inclusive end."""
    calls: list[tuple[int, int]] = []
    months = {
        (2020, 3): [
            DatepickerEntry(date=date(2020, 3, 7), draw_number=4639),
            DatepickerEntry(date=date(2020, 3, 14), draw_number=4641),
        ],
        (2020, 6): [DatepickerEntry(date=date(2020, 6, 20), draw_number=4642)],
    }

    def fetch_month_entries(year: int, month: int) -> list[DatepickerEntry]:
        calls.append((year, month))
        return list(months.get((year, month), []))

    dependencies = Dependencies(
        fetch_draw=lambda number: make_draw(
            draw_number=number, reg_close_time=datetime(2020, 3, 14, 15, 59)
        ),
        fetch_month_entries=fetch_month_entries,
        clock=lambda: date(2020, 3, 14),
        diagnostic=lambda message: None,
    )

    draws = collect_period(4641, 4642, dependencies)

    assert [draw.draw_number for draw in draws] == [4641, 4642]
    assert calls == [(2020, 3), (2020, 4), (2020, 5), (2020, 6)]


def test_collect_period_walks_all_25_months_to_the_inclusive_end():
    """The walk crosses empty months and year boundaries to reach the end draw."""
    months = {
        (2023, 1): [DatepickerEntry(date=date(2023, 1, 7), draw_number=4881)],
        (2024, 2): [DatepickerEntry(date=date(2024, 2, 3), draw_number=4882)],
        (2025, 1): [DatepickerEntry(date=date(2025, 1, 4), draw_number=4883)],
    }
    close_times = {
        4881: datetime(2023, 1, 7, 15, 59),
        4882: datetime(2024, 2, 3, 15, 59),
        4883: datetime(2025, 1, 4, 15, 59),
    }
    calls: list[tuple[int, int]] = []
    fetched: list[int] = []
    diagnostics: list[str] = []
    dependencies = replace(
        make_dependencies(
            draws={
                number: make_draw(draw_number=number, reg_close_time=close_time)
                for number, close_time in close_times.items()
            },
            fetched=fetched,
            diagnostics=diagnostics,
        ),
        fetch_month_entries=_strict_month_fetcher(months, (2025, 1), calls),
    )

    draws = collect_period(4881, 4883, dependencies)

    assert [draw.draw_number for draw in draws] == fetched == [4881, 4882, 4883]
    assert (calls, diagnostics) == (_MULTI_YEAR_MONTHS, [])


def test_collect_period_multi_year_gap_includes_eligible_unsorted_terminal_entry():
    """A missing numeric end still includes eligible entries after an overshoot."""
    calls: list[tuple[int, int]] = []
    fetched: list[int] = []
    diagnostics: list[str] = []
    months = {
        (2023, 1): [DatepickerEntry(date=date(2023, 1, 7), draw_number=4800)],
        (2024, 1): [DatepickerEntry(date=date(2024, 1, 6), draw_number=4801)],
        (2025, 1): [
            DatepickerEntry(date=date(2025, 1, 18), draw_number=4804),
            DatepickerEntry(date=date(2025, 1, 4), draw_number=4802),
        ],
    }
    available_draws = {
        number: make_draw(
            draw_number=number, reg_close_time=datetime(2023, 1, 7, 15, 59)
        )
        for number in (4800, 4801, 4802)
    }

    dependencies = replace(
        make_dependencies(
            draws=available_draws, fetched=fetched, diagnostics=diagnostics
        ),
        fetch_month_entries=_strict_month_fetcher(months, (2025, 1), calls),
    )

    draws = collect_period(4800, 4803, dependencies)

    assert [draw.draw_number for draw in draws] == fetched == [4800, 4801, 4802]
    assert (calls, diagnostics) == (_MULTI_YEAR_MONTHS, [])


def test_collect_period_multi_year_overlapping_entries_fetches_each_draw_once():
    """Overlapping responses across a year boundary never refetch a Draw."""
    fetched: list[int] = []
    calls: list[tuple[int, int]] = []
    diagnostics: list[str] = []
    months = {
        (2023, 1): [
            DatepickerEntry(date=date(2023, 1, 1), draw_number=4799),
            DatepickerEntry(date=date(2023, 1, 7), draw_number=4800),
        ],
        (2023, 12): [
            DatepickerEntry(date=date(2023, 12, 30), draw_number=4802),
        ],
        (2024, 1): [
            DatepickerEntry(date=date(2023, 12, 30), draw_number=4802),
            DatepickerEntry(date=date(2024, 1, 6), draw_number=4804),
        ],
        (2024, 12): [DatepickerEntry(date=date(2024, 12, 14), draw_number=4806)],
        (2025, 1): [
            DatepickerEntry(date=date(2025, 1, 18), draw_number=4809),
            DatepickerEntry(date=date(2024, 12, 14), draw_number=4806),
            DatepickerEntry(date=date(2025, 1, 4), draw_number=4808),
        ],
    }
    available_draws = {
        number: make_draw(
            draw_number=number, reg_close_time=datetime(2023, 1, 7, 15, 59)
        )
        for number in (4800, 4802, 4804, 4806, 4808)
    }

    dependencies = replace(
        make_dependencies(
            draws=available_draws, fetched=fetched, diagnostics=diagnostics
        ),
        fetch_month_entries=_strict_month_fetcher(months, (2025, 1), calls),
    )

    draws = collect_period(4800, 4808, dependencies)

    assert (
        [draw.draw_number for draw in draws]
        == fetched
        == [4800, 4802, 4804, 4806, 4808]
    )
    assert (calls, diagnostics) == (_MULTI_YEAR_MONTHS, [])


def test_collect_period_deduplicates_repeated_month_entries():
    """A draw repeated within and across month responses is reported once."""
    months = {
        (2025, 1): [
            DatepickerEntry(date=date(2025, 1, 4), draw_number=4882),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
        ],
        (2025, 2): [
            DatepickerEntry(date=date(2025, 2, 1), draw_number=4884),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
        ],
    }

    dependencies = make_dependencies(
        months=months,
        draws={
            number: make_draw(
                draw_number=number, reg_close_time=datetime(2025, 1, 4, 15, 59)
            )
            for number in (4882, 4883, 4884)
        },
        today=date(2025, 1, 4),
    )

    draws = collect_period(4882, 4884, dependencies)

    assert [draw.draw_number for draw in draws] == [4882, 4883, 4884]


def test_collect_period_fetches_repeated_month_entries_once():
    """A draw repeated within and across month responses is fetched once."""
    fetched: list[int] = []
    months = {
        (2025, 1): [
            DatepickerEntry(date=date(2025, 1, 4), draw_number=4882),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
        ],
        (2025, 2): [
            DatepickerEntry(date=date(2025, 2, 1), draw_number=4884),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
        ],
    }
    dependencies = make_dependencies(
        months=months,
        draws={
            number: make_draw(
                draw_number=number, reg_close_time=datetime(2025, 1, 4, 15, 59)
            )
            for number in (4882, 4883, 4884)
        },
        today=date(2025, 1, 4),
        fetched=fetched,
    )

    collect_period(4882, 4884, dependencies)

    assert fetched == [4882, 4883, 4884]


def test_collect_period_single_draw_without_close_time_skips_datepicker():
    """A single-draw Period needs no close time and never walks the datepicker."""

    def unexpected_lookup(year: int, month: int) -> list[DatepickerEntry]:
        raise AssertionError("a single-draw Period must not walk the datepicker")

    dependencies = Dependencies(
        fetch_draw=lambda number: make_draw(draw_number=number, reg_close_time=None),
        fetch_month_entries=unexpected_lookup,
        clock=lambda: date(2025, 1, 1),
        diagnostic=lambda message: None,
    )

    draws = collect_period(4900, 4900, dependencies)

    assert [draw.draw_number for draw in draws] == [4900]


def test_collect_period_walks_all_months_before_fetching_interior_draws():
    """The month walk completes first, and a missing number is never fetched."""
    events: list[str] = []

    def fetch_draw(number: int) -> Draw:
        events.append(f"draw {number}")
        return make_draw(draw_number=number)

    def fetch_month_entries(year: int, month: int) -> list[DatepickerEntry]:
        events.append(f"month {year}-{month:02d}")
        return (
            [DatepickerEntry(date=date(2025, 5, 3), draw_number=4882)]
            if (year, month) == (2025, 5)
            else [DatepickerEntry(date=date(2025, 6, 14), draw_number=4885)]
        )

    dependencies = Dependencies(
        fetch_draw=fetch_draw,
        fetch_month_entries=fetch_month_entries,
        clock=lambda: date(2025, 5, 3),
        diagnostic=lambda message: None,
    )

    draws = collect_period(4882, 4885, dependencies)

    assert [draw.draw_number for draw in draws] == [4882, 4885]
    assert events == ["draw 4882", "month 2025-05", "month 2025-06", "draw 4885"]


def test_collect_period_stops_when_an_entry_exceeds_end_without_warning():
    """An entry past the end ends the walk even when the exact end is absent."""
    calls: list[tuple[int, int]] = []
    diagnostics: list[str] = []
    fetched: list[int] = []

    months = {
        (2025, 5): [
            DatepickerEntry(date=date(2025, 5, 3), draw_number=4882),
            DatepickerEntry(date=date(2025, 5, 17), draw_number=4884),
        ]
    }
    dependencies = replace(
        make_dependencies(
            draws={4882: make_draw(draw_number=4882)},
            diagnostics=diagnostics,
            fetched=fetched,
        ),
        fetch_month_entries=_strict_month_fetcher(months, (2025, 5), calls),
    )

    draws = collect_period(4882, 4883, dependencies)

    assert [draw.draw_number for draw in draws] == fetched == [4882]
    assert (calls, diagnostics) == ([(2025, 5)], [])


def _strict_month_fetcher(
    months: dict[tuple[int, int], list[DatepickerEntry]],
    last_month: tuple[int, int],
    calls: list[tuple[int, int]],
) -> FetchMonthEntries:
    """Return a datepicker lookup that records calls and rejects later months."""

    def fetch(year: int, month: int) -> list[DatepickerEntry]:
        assert (year, month) <= last_month, "walked past the final month"
        calls.append((year, month))
        return list(months.get((year, month), []))

    return fetch
