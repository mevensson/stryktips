"""Combine System forecasts with historical settlement."""

from dataclasses import dataclass
from decimal import Decimal

from stryktips.prize_comparison import PrizeComparison
from stryktips.system_financials import FinancialSummary, summarize_financials
from stryktips.system_replay import SystemSettlement, replay_system
from stryktips.system_selection import Selection, TierForecast


@dataclass(frozen=True)
class TierReport:
    forecast: TierForecast
    picks: tuple[str, ...]
    gross: Decimal | None


@dataclass(frozen=True)
class SystemReport:
    tiers: tuple[TierReport, ...]
    settlement: SystemSettlement
    financials: FinancialSummary


def build_system_report(
    selection: Selection, comparison: PrizeComparison
) -> SystemReport:
    """Replay selected Rows and combine their forecasts and financial summaries."""
    settlement = replay_system(tuple(row.picks for row in selection.rows), comparison)
    settled = {tier.correct: tier for tier in settlement.tiers}
    tiers = tuple(
        TierReport(
            forecast,
            settled[forecast.correct].picks if forecast.correct in settled else (),
            settled[forecast.correct].gross
            if forecast.correct in settled
            else Decimal(0),
        )
        for forecast in selection.tier_forecasts
    )
    return SystemReport(tiers, settlement, summarize_financials(selection, settlement))
