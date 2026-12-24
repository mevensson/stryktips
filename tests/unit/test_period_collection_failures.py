"""Failure and diagnostic contract tests for Period collection.

Collection is exercised through ``collect_period`` with injected dependencies,
so failures point at the collector rather than CLI wiring.
These tests cover skipped/missing draws, propagated request failures, empty
anchors, close-time rejection, and warning ordering.
"""

from dataclasses import replace
from datetime import date, datetime
from unittest.mock import Mock, call

import pytest
from requests import RequestException

from stryktips.api import DrawNotFoundError
from stryktips.collection import collect_period
from stryktips.dependencies import Dependencies, FetchDraw, FetchMonthEntries
from stryktips.models import DatepickerEntry, Draw
from tests.builders import make_dependencies, make_draw, unexpected_fetch_draw_result


def test_collect_period_missing_interior_draw_is_skipped_and_reported():
    """An interior draw that 404s is skipped with a diagnostic instead of failing."""
    months = {
        (2025, 1): [
            DatepickerEntry(date=date(2025, 1, 4), draw_number=4882),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
            DatepickerEntry(date=date(2025, 1, 18), draw_number=4884),
            DatepickerEntry(date=date(2025, 1, 19), draw_number=4885),
        ]
    }
    diagnostics: list[str] = []
    fetch_draw = Mock(
        side_effect=[
            make_draw(draw_number=4882, reg_close_time=datetime(2025, 1, 4, 15, 59)),
            DrawNotFoundError("Draw 4883 not found"),
            make_draw(draw_number=4884),
        ]
    )
    dependencies = replace(
        make_dependencies(months, today=date(2025, 1, 4), diagnostics=diagnostics),
        fetch_draw=fetch_draw,
    )

    draws = collect_period(4882, 4884, dependencies)

    assert [draw.draw_number for draw in draws] == [4882, 4884]
    assert diagnostics == ["Warning: could not fetch draw 4883, skipping."]
    assert fetch_draw.call_args_list == [call(4882), call(4883), call(4884)]


def test_collect_period_non_not_found_failure_propagates():
    """A non-404 request failure on an interior draw fails the collection."""

    def fetch_draw(number: int) -> Draw:
        if number == 4883:
            raise RequestException("connection refused")
        return make_draw(
            draw_number=number, reg_close_time=datetime(2025, 1, 4, 15, 59)
        )

    months = {
        (2025, 1): [
            DatepickerEntry(date=date(2025, 1, 4), draw_number=4882),
            DatepickerEntry(date=date(2025, 1, 11), draw_number=4883),
            DatepickerEntry(date=date(2025, 1, 18), draw_number=4884),
        ]
    }
    dependencies = replace(
        make_dependencies(months, today=date(2025, 1, 4)),
        fetch_draw=fetch_draw,
    )

    with pytest.raises(RequestException, match="connection refused"):
        collect_period(4882, 4884, dependencies)


@pytest.mark.parametrize("end", [4900, 4901], ids=["single-draw", "spanning"])
def test_collect_period_missing_anchor_returns_empty(end):
    """An absent anchor draw yields an empty Period rather than an error."""
    fetched: list[int] = []

    def unexpected_month_lookup(year: int, month: int) -> list[DatepickerEntry]:
        raise AssertionError("a missing anchor must end collection")

    def fetch_draw(number: int) -> Draw:
        fetched.append(number)
        raise DrawNotFoundError(f"Draw {number} not found")

    dependencies = Dependencies(
        fetch_draw=fetch_draw,
        fetch_draw_result=unexpected_fetch_draw_result,
        fetch_month_entries=unexpected_month_lookup,
        clock=lambda: date(2025, 1, 1),
        diagnostic=lambda message: None,
    )

    draws = collect_period(4900, end, dependencies)

    assert (draws, fetched) == ([], [4900])


def test_collect_period_spanning_requires_anchor_close_time():
    """A spanning Period without an anchor close time fails before walking months."""
    dependencies = make_dependencies(
        draws={4900: make_draw(draw_number=4900, reg_close_time=None)}
    )

    with pytest.raises(ValueError, match="Draw 4900 has no close time"):
        collect_period(4900, 4901, dependencies)


def test_collect_period_retries_and_rewarns_a_missing_interior_draw():
    """A missing draw seen in two months is retried and warned about each time."""
    months = {
        (2025, 5): [
            DatepickerEntry(date=date(2025, 5, 3), draw_number=4882),
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4883),
        ],
        (2025, 6): [
            DatepickerEntry(date=date(2025, 6, 7), draw_number=4883),
            DatepickerEntry(date=date(2025, 6, 14), draw_number=4885),
        ],
    }
    diagnostics: list[str] = []
    fetched: list[int] = []
    dependencies = replace(
        make_dependencies(months, today=date(2025, 5, 3), diagnostics=diagnostics),
        fetch_draw=_draw_fetcher(
            {4882: make_draw(draw_number=4882), 4885: make_draw(draw_number=4885)},
            fetched,
            missing={4883},
        ),
    )

    draws = collect_period(4882, 4885, dependencies)

    assert [draw.draw_number for draw in draws] == [4882, 4885]
    assert fetched == [4882, 4883, 4883, 4885]
    assert diagnostics == [
        "Warning: could not fetch draw 4883, skipping.",
        "Warning: could not fetch draw 4883, skipping.",
    ]


def test_collect_period_collects_a_recovered_interior_draw_once_in_fetch_order():
    months = {
        (2025, 5): [
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4883),
            DatepickerEntry(date=date(2025, 5, 17), draw_number=4884),
        ],
        (2025, 6): [
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4883),
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4883),
            DatepickerEntry(date=date(2025, 6, 7), draw_number=4885),
        ],
    }
    events: list[str] = []

    def fetch_draw(number: int) -> Draw:
        events.append(f"fetch {number}")
        if number == 4883 and events.count("fetch 4883") == 1:
            raise DrawNotFoundError(f"Draw {number} not found")
        return make_draw(draw_number=number)

    dependencies = Dependencies(
        fetch_draw=fetch_draw,
        fetch_draw_result=unexpected_fetch_draw_result,
        fetch_month_entries=lambda year, month: months[(year, month)],
        clock=lambda: date(2025, 5, 10),
        diagnostic=events.append,
    )

    draws = collect_period(4882, 4885, dependencies)

    assert ([draw.draw_number for draw in draws], events) == (
        [4882, 4884, 4883, 4885],
        [
            "fetch 4882",
            "fetch 4883",
            "Warning: could not fetch draw 4883, skipping.",
            "fetch 4884",
            "fetch 4883",
            "fetch 4885",
        ],
    )


def test_collect_period_month_lookup_failure_propagates_before_interior_fetch():
    """A later datepicker failure aborts the walk before any interior fetch."""
    fetched: list[int] = []
    month_lookups: list[tuple[int, int]] = []
    months = {
        (2025, 5): [
            DatepickerEntry(date=date(2025, 5, 3), draw_number=4882),
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4883),
        ]
    }
    dependencies = replace(
        make_dependencies(
            draws={4882: make_draw(draw_number=4882)},
            today=date(2025, 5, 3),
            fetched=fetched,
        ),
        fetch_month_entries=_month_fetcher(months, month_lookups),
    )

    with pytest.raises(RequestException, match="datepicker unavailable"):
        collect_period(4882, 4885, dependencies)

    assert month_lookups == [(2025, 5), (2025, 6)]
    assert fetched == [4882]


def test_collect_period_anchor_request_failure_propagates():
    """A non-404 failure fetching the anchor draw fails the collection."""
    month_lookups: list[tuple[int, int]] = []

    def fetch_draw(number: int) -> Draw:
        raise RequestException("connection refused")

    dependencies = replace(
        make_dependencies(today=date(2025, 5, 3), month_calls=month_lookups),
        fetch_draw=fetch_draw,
    )

    with pytest.raises(RequestException, match="connection refused"):
        collect_period(4882, 4885, dependencies)

    assert month_lookups == []


def test_collect_period_multi_year_period_emits_only_skip_warning():
    """A reachable multi-year end yields only the missing interior Draw warning."""
    diagnostics: list[str] = []
    months = {
        (2023, 5): [
            DatepickerEntry(date=date(2023, 5, 6), draw_number=4882),
            DatepickerEntry(date=date(2023, 5, 13), draw_number=4883),
        ],
        (2025, 5): [DatepickerEntry(date=date(2025, 5, 3), draw_number=4890)],
    }

    def fetch_month_entries(year: int, month: int) -> list[DatepickerEntry]:
        assert (2023, 5) <= (year, month) <= (2025, 5), (
            "collection must not walk beyond the terminal month"
        )
        return list(months.get((year, month), []))

    dependencies = Dependencies(
        fetch_draw=_draw_fetcher(
            {
                4882: make_draw(
                    draw_number=4882, reg_close_time=datetime(2023, 5, 6, 15, 59)
                ),
                4890: make_draw(
                    draw_number=4890, reg_close_time=datetime(2025, 5, 3, 15, 59)
                ),
            },
            [],
            missing={4883},
        ),
        fetch_month_entries=fetch_month_entries,
        fetch_draw_result=unexpected_fetch_draw_result,
        clock=lambda: date(2025, 5, 3),
        diagnostic=diagnostics.append,
    )

    collect_period(4882, 4890, dependencies)

    assert diagnostics == ["Warning: could not fetch draw 4883, skipping."]


def _draw_fetcher(
    draws: dict[int, Draw],
    fetched: list[int],
    *,
    missing: set[int],
) -> FetchDraw:
    """Return a fetcher that records draw numbers and 404s the missing ones."""

    def fetch(number: int) -> Draw:
        fetched.append(number)
        if number in missing:
            raise DrawNotFoundError(f"Draw {number} not found")
        return draws[number]

    return fetch


def _month_fetcher(
    months: dict[tuple[int, int], list[DatepickerEntry]],
    lookups: list[tuple[int, int]],
) -> FetchMonthEntries:
    """Return a datepicker lookup that records months and fails unknown ones."""

    def fetch(year: int, month: int) -> list[DatepickerEntry]:
        lookups.append((year, month))
        if (year, month) not in months:
            raise RequestException("datepicker unavailable")
        return list(months[(year, month)])

    return fetch


@pytest.mark.parametrize(
    "recover", [True, False], ids=["recovered", "terminal-missing"]
)
def test_collection_progress_finishes_after_retries(recover):
    entries = [
        DatepickerEntry(date=date(2025, 5, 3), draw_number=number)
        for number in (4882, 4883, 4884, 4883)
    ]
    counts = []
    anchor = make_draw(draw_number=4882, reg_close_time=datetime(2025, 5, 3))
    retry = make_draw(draw_number=4883) if recover else DrawNotFoundError("missing")
    fetch = Mock(
        side_effect=[
            anchor,
            DrawNotFoundError("missing"),
            make_draw(draw_number=4884),
            retry,
        ]
    )
    dependencies = replace(
        make_dependencies(), fetch_draw=fetch, fetch_month_entries=lambda y, m: entries
    )

    collect_period(
        4882, 4884, dependencies, lambda done, total: counts.append((done, total))
    )

    assert counts == [(1, 3), (2, 3), (2, 3), (3, 3)]


@pytest.mark.parametrize("missing", [True, False], ids=["missing", "found"])
def test_single_draw_collection_reports_final_progress(missing):
    counts = []

    def fetch(number):
        if missing:
            raise DrawNotFoundError("missing")
        return make_draw(draw_number=number)

    dependencies = replace(make_dependencies(), fetch_draw=fetch)

    collect_period(
        4900, 4900, dependencies, lambda done, total: counts.append((done, total))
    )

    assert counts == [(0, 1), (1, 1)]
