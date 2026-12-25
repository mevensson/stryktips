"""Combine System forecasts with historical settlement."""

from dataclasses import dataclass
from decimal import Decimal

from stryktips.prize_comparison import PrizeComparison
from stryktips.system_replay import (
    SystemSettlement,
    UnresolvedPrizeReason,
    replay_system,
)
from stryktips.system_selection import SystemForecast, TierForecast


@dataclass(frozen=True)
class TierReport:
    forecast: TierForecast
    picks: tuple[str, ...]
    gross: Decimal | None
    unresolved_reason: UnresolvedPrizeReason | None = None


@dataclass(frozen=True)
class SettledSystem:
    tiers: tuple[TierReport, ...]
    settlement: SystemSettlement


def settle_system(
    system_forecast: SystemForecast, comparison: PrizeComparison
) -> SettledSystem:
    """Combine tier forecasts and historical settlement without financial summaries."""
    settlement = replay_system(system_forecast.system.rows, comparison)
    settled = {tier.correct: tier for tier in settlement.tiers}
    tiers = tuple(
        TierReport(
            forecast,
            settled[forecast.correct].picks if forecast.correct in settled else (),
            settled[forecast.correct].gross
            if forecast.correct in settled
            else Decimal(0),
            settled[forecast.correct].unresolved_reason
            if forecast.correct in settled
            else None,
        )
        for forecast in system_forecast.tier_forecasts
    )
    return SettledSystem(tiers, settlement)
