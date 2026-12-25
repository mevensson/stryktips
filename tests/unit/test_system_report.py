"""Historical settlement with estimated top-tier prizes."""

from decimal import Decimal
from fractions import Fraction
from typing import cast

import pytest

from stryktips.models import PublishedPrize
from stryktips.prize_comparison import PrizeComparison, TierComparison
from stryktips.system_report import PrizeEstimate, settle_system
from stryktips.system_selection import (
    ExactForecast,
    System,
    SystemForecast,
    TierForecast,
)


@pytest.mark.parametrize(
    ("sales", "prize", "gross", "reason", "estimate", "published_gross"),
    [
        (
            Decimal("57.69"),
            PublishedPrize(Decimal(0), 0),
            Decimal(0),
            None,
            PrizeEstimate(Decimal("57.69"), Decimal("14.9994"), Decimal(0)),
            None,
        ),
        (
            Fraction(750, 13),
            PublishedPrize(Decimal(0), 0),
            Decimal(15),
            None,
            PrizeEstimate(cast(Decimal, Fraction(750, 13)), Decimal(15), Decimal(15)),
            None,
        ),
        (
            Decimal("57.70"),
            PublishedPrize(Decimal(0), 0),
            Decimal("15.002"),
            None,
            PrizeEstimate(Decimal("57.70"), Decimal("15.002"), Decimal("15.002")),
            None,
        ),
        (None, PublishedPrize(Decimal(0), 0), None, "no published winners", None, None),
        (
            Decimal("57.70"),
            PublishedPrize(Decimal(42), None),
            Decimal(42),
            None,
            None,
            Decimal(42),
        ),
        (
            Decimal("57.70"),
            PublishedPrize(None, None),
            None,
            "missing published prize",
            None,
            None,
        ),
        (
            Decimal("57.70"),
            PublishedPrize(None, 0),
            Decimal("15.002"),
            None,
            PrizeEstimate(Decimal("57.70"), Decimal("15.002"), Decimal("15.002")),
            None,
        ),
    ],
    ids=[
        "below-floor",
        "at-floor",
        "above-floor",
        "missing-sales",
        "missing-count",
        "missing-count-and-prize",
        "zero-winners-absent-amount",
    ],
)
def test_settle_system_top_tier_prize_floor_and_published_data(  # noqa: PLR0913
    sales, prize, gross, reason, estimate, published_gross
):
    row = "1" * 13
    forecast = SystemForecast(
        System((row,), 1),
        (TierForecast(13, 1, 1, 0),),
        ExactForecast((), [], Decimal(0)),
    )
    comparison = PrizeComparison(4900, row, (TierComparison(13, None, prize),))

    result = settle_system(forecast, comparison, sales)

    tier = result.tiers[0]
    assert (
        tier.picks,
        tier.gross,
        tier.unresolved_reason,
        tier.estimate,
        result.settlement.tiers[0].gross,
    ) == ((row,), gross, reason, estimate, published_gross)
