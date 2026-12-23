"""Combine System forecasts with historical settlement."""

from dataclasses import dataclass
from decimal import Decimal

from stryktips.prize_comparison import PrizeComparison
from stryktips.system_financials import FinancialSummary, summarize_financials
from stryktips.system_replay import SystemSettlement, replay_system
from stryktips.system_selection import Selection, SystemComparison, TierForecast


@dataclass(frozen=True)
class TierReport:
    forecast: TierForecast
    picks: tuple[str, ...]
    gross: Decimal | None


@dataclass(frozen=True)
class SettledSystem:
    tiers: tuple[TierReport, ...]
    settlement: SystemSettlement


@dataclass(frozen=True)
class SystemReport(SettledSystem):
    financials: FinancialSummary


@dataclass(frozen=True)
class SystemComparisonReport:
    comparison: SystemComparison
    profit: SystemReport
    greedy: SystemReport


def build_system_comparison_report(
    comparison: SystemComparison | Selection | None, prizes: PrizeComparison
) -> SystemComparisonReport | Selection | None:
    """Combine both selected Systems with their historical settlements."""
    if not isinstance(comparison, SystemComparison):
        return comparison
    return SystemComparisonReport(
        comparison,
        build_system_report(comparison.profit, prizes),
        build_system_report(comparison.greedy, prizes),
    )


def build_system_report(
    selection: Selection, comparison: PrizeComparison
) -> SystemReport:
    """Replay selected Rows and combine their forecasts and financial summaries."""
    settled = settle_system(selection, comparison)
    return SystemReport(
        settled.tiers,
        settled.settlement,
        summarize_financials(selection, settled.settlement),
    )


def settle_system(selection: Selection, comparison: PrizeComparison) -> SettledSystem:
    """Combine tier forecasts and historical settlement without financial summaries."""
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
    return SettledSystem(tiers, settlement)
