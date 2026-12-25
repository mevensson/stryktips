"""Historical System settlement at the replay boundary."""

from decimal import Decimal

import pytest

from stryktips.models import PublishedPrize
from stryktips.prize_comparison import PrizeComparison, TierComparison
from stryktips.system_replay import SystemSettlement, TierSettlement, replay_system


@pytest.mark.parametrize(
    ("picks", "prizes", "expected"),
    [
        (
            ("1111111111111", "X111111111111", "XX11111111111"),
            {
                13: PublishedPrize(Decimal("100.25"), 1),
                12: PublishedPrize(Decimal("20.50"), 4),
                11: PublishedPrize(Decimal("5"), 8),
            },
            SystemSettlement(
                (
                    TierSettlement(13, ("1111111111111",), Decimal("100.25")),
                    TierSettlement(12, ("X111111111111",), Decimal("20.50")),
                    TierSettlement(11, ("XX11111111111",), Decimal("5")),
                ),
                True,
            ),
        ),
        (
            ("X111111111111", "1X11111111111"),
            {12: PublishedPrize(Decimal("2.35"), 3)},
            SystemSettlement(
                (
                    TierSettlement(
                        12, ("X111111111111", "1X11111111111"), Decimal("4.70")
                    ),
                ),
                True,
            ),
        ),
        (
            ("1111111111111",),
            {13: PublishedPrize(Decimal(0), 2)},
            SystemSettlement(
                (TierSettlement(13, ("1111111111111",), Decimal(0)),), False
            ),
        ),
        (("XXXX111111111",), {}, SystemSettlement((), False)),
        (
            ("1111111111111",),
            {13: PublishedPrize(None, 1)},
            SystemSettlement((TierSettlement(13, ("1111111111111",), None),), None),
        ),
        (
            ("1111111111111",),
            {},
            SystemSettlement((TierSettlement(13, ("1111111111111",), None),), None),
        ),
        (
            ("1111111111111",),
            {13: PublishedPrize(Decimal(100), 0)},
            SystemSettlement((TierSettlement(13, ("1111111111111",), None),), None),
        ),
        (
            ("1111111111111",),
            {13: PublishedPrize(Decimal("100.25"), None)},
            SystemSettlement(
                (TierSettlement(13, ("1111111111111",), Decimal("100.25")),), True
            ),
        ),
        (
            ("1111111111111", "X111111111111"),
            {13: PublishedPrize(None, 1), 12: PublishedPrize(Decimal(5), 1)},
            SystemSettlement(
                (
                    TierSettlement(13, ("1111111111111",), None),
                    TierSettlement(12, ("X111111111111",), Decimal(5)),
                ),
                True,
            ),
        ),
    ],
    ids=[
        "simultaneous-tiers",
        "repeated-tier",
        "confirmed-zero",
        "no-hits",
        "missing-amount",
        "missing-prize",
        "zero-winners",
        "missing-winners",
        "known-payment-with-unknown",
    ],
)
def test_replay_system_settles_all_matching_rows(picks, prizes, expected):
    comparison = PrizeComparison(
        4900,
        "1111111111111",
        tuple(
            TierComparison(tier, None, prizes.get(tier)) for tier in (13, 12, 11, 10)
        ),
    )

    settlement = replay_system(picks, comparison)

    assert settlement == expected


@pytest.mark.parametrize(
    ("prize", "reason"),
    [
        (None, "missing published prize"),
        (PublishedPrize(None, 1), "missing published prize"),
        (PublishedPrize(None, 0), "no published winners"),
    ],
)
def test_replay_reports_reason_for_unresolved_prize(prize, reason):
    comparison = PrizeComparison(1, "1111111111111", (TierComparison(13, None, prize),))

    settlement = replay_system(("1111111111111",), comparison)

    assert settlement.tiers[0].unresolved_reason == reason
