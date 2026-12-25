"""Combine System forecasts with historical settlement."""

from dataclasses import dataclass
from decimal import Decimal

from stryktips.prize_comparison import PrizeComparison
from stryktips.prize_model import tier_pool
from stryktips.system_replay import (
    SystemSettlement,
    UnresolvedPrizeReason,
    replay_system,
)
from stryktips.system_selection import SystemForecast, TierForecast

_TOP_TIER = 13


@dataclass(frozen=True)
class TierReport:
    forecast: TierForecast
    picks: tuple[str, ...]
    gross: Decimal | None
    unresolved_reason: UnresolvedPrizeReason | None = None
    estimated: bool = False


@dataclass(frozen=True)
class SettledSystem:
    tiers: tuple[TierReport, ...]
    settlement: SystemSettlement


def settle_system(
    system_forecast: SystemForecast,
    comparison: PrizeComparison,
    sales: Decimal | None = None,
) -> SettledSystem:
    """Combine tier forecasts and historical settlement without financial summaries."""
    settlement = replay_system(system_forecast.system.rows, comparison)
    settled = {tier.correct: tier for tier in settlement.tiers}
    estimate = None
    if (
        sales is not None
        and _TOP_TIER in settled
        and settled[_TOP_TIER].unresolved_reason == "no published winners"
    ):
        pool = tier_pool(_TOP_TIER, sales)
        estimate = Decimal(pool.numerator) / Decimal(pool.denominator)
    tiers = tuple(
        TierReport(
            forecast,
            settled[forecast.correct].picks if forecast.correct in settled else (),
            estimate
            if forecast.correct == _TOP_TIER and estimate is not None
            else settled[forecast.correct].gross
            if forecast.correct in settled
            else Decimal(0),
            None
            if forecast.correct == _TOP_TIER and estimate is not None
            else settled[forecast.correct].unresolved_reason
            if forecast.correct in settled
            else None,
            forecast.correct == _TOP_TIER and estimate is not None,
        )
        for forecast in system_forecast.tier_forecasts
    )
    return SettledSystem(tiers, settlement)
