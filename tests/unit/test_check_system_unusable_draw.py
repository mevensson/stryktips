"""CLI skip reasons for Draws unsuitable for System replay."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Draw, DrawResult, Match, PublishedPrize, SvenskaFolket
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def _shares(one: str = "50", x: str = "25", two: str = "25") -> SvenskaFolket:
    return SvenskaFolket(Decimal(one), Decimal(x), Decimal(two))


def _draw(*, count: int = 13, change: Callable[[Match], Match] | None = None) -> Draw:
    matches = [
        make_match(event_number=number, svenska_folket=_shares(), odds=None)
        for number in range(1, count + 1)
    ]
    if change is not None:
        matches[3] = change(matches[3])
    return make_draw(draw_number=4900, matches=matches)


@pytest.mark.parametrize(
    ("draw", "lottery_events", "diagnostic"),
    [
        (_draw(count=12), frozenset(), ("draw 4900", "13", "12")),
        (_draw(count=14), frozenset(), ("draw 4900", "13", "14")),
        (
            _draw(change=lambda match: replace(match, event_number=3)),
            frozenset(),
            ("draw 4900", "3", "duplicate"),
        ),
        (_draw(), frozenset({4}), ("draw 4900", "4", "lottery")),
        (
            _draw(change=lambda match: replace(match, home_score=None)),
            frozenset(),
            ("draw 4900", "4", "unplayed"),
        ),
        (
            _draw(change=lambda match: replace(match, svenska_folket=None)),
            frozenset(),
            ("draw 4900", "4", "public", "missing"),
        ),
        (
            _draw(
                change=lambda match: replace(
                    match, svenska_folket=_shares("-1", "51", "50")
                )
            ),
            frozenset(),
            ("draw 4900", "4", "public", "invalid"),
        ),
        (
            _draw(
                change=lambda match: replace(
                    match, svenska_folket=_shares("50", "101", "0")
                )
            ),
            frozenset(),
            ("draw 4900", "4", "public", "invalid"),
        ),
        (
            _draw(
                change=lambda match: replace(
                    match, svenska_folket=_shares("50", "NaN", "50")
                )
            ),
            frozenset(),
            ("draw 4900", "4", "public", "invalid"),
        ),
    ],
    ids=[
        "too-few-matches",
        "too-many-matches",
        "duplicate-event",
        "scored-lottery-match",
        "unplayed",
        "missing-public-shares",
        "negative-realized-share",
        "above-100-unrealized-share",
        "nonfinite-unrealized-share",
    ],
)
def test_check_system_explains_skip_for_unusable_draw(
    draw, lottery_events, diagnostic, capsys
):
    result = DrawResult(
        prizes={correct: PublishedPrize(Decimal(100), 1) for correct in range(10, 14)},
        lottery_picks=dict.fromkeys(lottery_events),
    )
    dependencies = replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: result,
    )

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "0", "--max-rows", "1"],
    )
    captured = capsys.readouterr()

    assert (
        exit_code,
        captured.err,
        all(part in captured.out.lower() for part in diagnostic),
        "Systems    0 of 1 Draws" in captured.out,
    ) == (
        0,
        "",
        True,
        True,
    )
