"""Financial summaries for a selected and settled System."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from stryktips.report_ranges import REPORT_RANGES
from stryktips.system_replay import SystemSettlement
from stryktips.system_selection import SystemForecast


@dataclass(frozen=True)
class FinancialFigures:
    gross: float | Decimal | Fraction | None
    net: float | Decimal | Fraction | None
    return_on_cost: float | Decimal | Fraction | None


@dataclass(frozen=True)
class FinancialSummary:
    cost: Decimal
    forecast_10_13: FinancialFigures
    forecast_10_12: FinancialFigures
    historical_10_13: FinancialFigures
    historical_10_12: FinancialFigures


def summarize_financials(
    forecast: SystemForecast, settlement: SystemSettlement
) -> FinancialSummary:
    """Summarize forecast and historical System finances."""
    cost = Decimal(len(forecast.system.rows))
    forecasts = {tier.correct: tier.gross for tier in forecast.tier_forecasts}
    historical = {tier.correct: tier.gross for tier in settlement.tiers}
    return FinancialSummary(
        cost,
        _forecast_figures(forecasts, cost, REPORT_RANGES[13]),
        _forecast_figures(forecasts, cost, REPORT_RANGES[12]),
        _historical_figures(historical, cost, REPORT_RANGES[13]),
        _historical_figures(historical, cost, REPORT_RANGES[12]),
    )


def _forecast_figures(
    tiers: dict[int, float | Fraction | None], cost: Decimal, included: range
) -> FinancialFigures:
    amounts = [tiers.get(tier) for tier in included]
    if any(amount is None for amount in amounts):
        return FinancialFigures(None, None, None)
    gross = sum(amount for amount in amounts if amount is not None)
    return forecast_total(gross, cost)


def forecast_total(gross: float | Fraction, cost: Decimal) -> FinancialFigures:
    """Calculate forecast net and return from an unrounded gross total."""
    row_cost = Fraction(cost) if isinstance(gross, Fraction) else float(cost)
    net = gross - row_cost
    return FinancialFigures(gross, net, net / row_cost if cost else None)


def _historical_figures(
    tiers: dict[int, Decimal | None], cost: Decimal, included: range
) -> FinancialFigures:
    amounts = [tiers.get(tier, Decimal(0)) for tier in included]
    if any(amount is None for amount in amounts):
        return FinancialFigures(None, None, None)
    gross = sum((amount for amount in amounts if amount is not None), Decimal(0))
    return historical_total(gross, cost)


def historical_total(gross: Decimal, cost: Decimal) -> FinancialFigures:
    """Calculate historical net and return from an unrounded gross total."""
    net = gross - cost
    return FinancialFigures(gross, net, net / cost if cost else None)
