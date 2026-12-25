"""Combine System forecasts with historical settlement."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from stryktips.prize_comparison import PrizeComparison
from stryktips.prize_constants import MINIMUM_PRIZE
from stryktips.prize_model import tier_pool
from stryktips.system_replay import (
    SystemSettlement,
    TierSettlement,
    UnresolvedPrizeReason,
    replay_system,
)
from stryktips.system_selection import SystemForecast, TierForecast

_TOP_TIER = 13


@dataclass(frozen=True)
class PrizeEstimate:
    sales: Decimal | Fraction
    pool: Decimal
    payout: Decimal


@dataclass(frozen=True)
class TierReport:
    forecast: TierForecast
    picks: tuple[str, ...]
    gross: Decimal | None
    unresolved_reason: UnresolvedPrizeReason | None = None
    estimate: PrizeEstimate | None = None


@dataclass(frozen=True)
class SettledSystem:
    tiers: tuple[TierReport, ...]
    settlement: SystemSettlement


def settle_system(
    system_forecast: SystemForecast,
    comparison: PrizeComparison,
    sales: Decimal | Fraction | None = None,
) -> SettledSystem:
    """Combine tier forecasts and historical settlement without financial summaries."""
    settlement = replay_system(system_forecast.system.rows, comparison)
    settled = {tier.correct: tier for tier in settlement.tiers}
    tiers = tuple(
        _tier_report(forecast, settled.get(forecast.correct), sales)
        for forecast in system_forecast.tier_forecasts
    )
    return SettledSystem(tiers, settlement)


def _tier_report(
    forecast: TierForecast,
    settled: TierSettlement | None,
    sales: Decimal | Fraction | None,
) -> TierReport:
    if settled is None:
        return TierReport(forecast, (), Decimal(0))
    if (
        forecast.correct == _TOP_TIER
        and settled.unresolved_reason == "no published winners"
        and sales is not None
    ):
        pool = tier_pool(_TOP_TIER, sales)
        amount = Decimal(pool.numerator) / Decimal(pool.denominator)
        payout = amount if pool >= MINIMUM_PRIZE else Decimal(0)
        estimate = PrizeEstimate(sales, amount, payout)
        return TierReport(forecast, settled.picks, estimate.payout, estimate=estimate)
    return TierReport(forecast, settled.picks, settled.gross, settled.unresolved_reason)
