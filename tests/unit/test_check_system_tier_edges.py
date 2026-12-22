"""Prize-tier edge cases at the injected CLI boundary."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import DrawResult, PublishedPrize, SvenskaFolket
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


@pytest.mark.parametrize(
    ("realized_share", "sales", "tier", "expected_row", "above_pool"),
    [
        (
            "100",
            Decimal("10000"),
            PublishedPrize(Decimal("25"), 7),
            ["12", "N/A", "25", "7"],
            False,
        ),
        (
            "99.35",
            Decimal("10000"),
            PublishedPrize(Decimal("25"), 7),
            ["12", "15", "25", "7"],
            False,
        ),
        (
            "99.34",
            Decimal("10000"),
            PublishedPrize(Decimal("25"), 7),
            ["12", "0", "25", "7"],
            False,
        ),
        (
            "99.35",
            Decimal("10"),
            PublishedPrize(Decimal("25"), 7),
            ["12", "0", "25", "7", "*"],
            True,
        ),
        (
            "99.35",
            Decimal("10000"),
            PublishedPrize(Decimal("25"), 7),
            ["12", "15", "25", "7"],
            False,
        ),
        (
            "99.35",
            Decimal("10000"),
            PublishedPrize(None, 7),
            ["12", "15", "N/A", "7"],
            False,
        ),
        ("99.35", Decimal("10000"), None, ["12", "15", "N/A", "N/A"], False),
        (
            "99.35",
            Decimal("10000"),
            PublishedPrize(Decimal("0"), 0),
            ["12", "15", "N/A", "0"],
            False,
        ),
        (
            "99.35",
            Decimal("10000"),
            PublishedPrize(Decimal("0"), 7),
            ["12", "15", "0", "7"],
            False,
        ),
        (
            "99.35",
            Decimal("10000"),
            PublishedPrize(Decimal("136.50"), 7),
            ["12", "15", "136.50", "7"],
            False,
        ),
    ],
    ids=[
        "unpriceable",
        "exact-floor",
        "below-floor",
        "above-known-pool",
        "within-known-pool",
        "missing-amount",
        "absent-tier",
        "no-winners",
        "published-zero",
        "fractional-amount",
    ],
)
def test_check_system_renders_prize_tier_edge_conditions(  # noqa: PLR0913 (case inputs and expected output)
    realized_share, sales, tier, expected_row, above_pool, capsys
):
    dependencies = _dependencies(realized_share, sales, tier)

    exit_code = run_main(
        dependencies,
        ["check-system", "--draw", "4900", "--min-profit", "0", "--rows", "1"],
    )
    captured = capsys.readouterr()

    row = next(
        line.split() for line in captured.out.splitlines() if line.startswith("12 ")
    )
    assert (
        exit_code,
        captured.err,
        row,
        "cap" in captured.out.lower() and "not capped" not in captured.out.lower(),
    ) == (
        0,
        "",
        expected_row,
        above_pool,
    )


def _dependencies(
    realized_share: str, sales: Decimal | None, tier: PublishedPrize | None
) -> Dependencies:
    share = Decimal(realized_share)
    matches = [
        make_match(
            event_number=number,
            svenska_folket=SvenskaFolket(
                share if number == 13 else Decimal(100),
                100 - share if number == 13 else Decimal(0),
                Decimal(0),
            ),
            odds=None,
        )
        for number in range(1, 14)
    ]
    draw = replace(make_draw(draw_number=4900, matches=matches), sales=sales)
    prizes = {correct: PublishedPrize(Decimal("25"), 7) for correct in (10, 11, 13)}
    if tier is not None:
        prizes[12] = tier
    return replace(
        make_dependencies(draws={4900: draw}),
        fetch_draw_result=lambda number: DrawResult(prizes=prizes),
    )
