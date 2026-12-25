"""Combine System forecasts with historical settlement."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from stryktips.prize_comparison import PrizeComparison
from stryktips.system_replay import SystemSettlement, replay_system
from stryktips.system_selection import SystemForecast, TierForecast


@dataclass(frozen=True)
class TierReport:
    forecast: TierForecast
    picks: tuple[str, ...]
    gross: Decimal | None
    unresolved_reason: (
        Literal["no published winners", "missing published prize"] | None
    ) = None


@dataclass(frozen=True)
class SettledSystem:
    tiers: tuple[TierReport, ...]
    settlement: SystemSettlement


def classify_forecast(
    forecast: SystemForecast | None,
) -> SystemForecast | Literal["unavailable", "no qualifying Rows"]:
    """Distinguish unavailable inputs, abstention, and a played System."""
    if forecast is None:
        return "unavailable"
    if not forecast.system.rows:
        return "no qualifying Rows"
    return forecast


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
