"""Financial summaries for a selected and settled System."""

from dataclasses import dataclass
from decimal import Decimal

from stryktips.system_replay import SystemSettlement
from stryktips.system_selection import Selection


@dataclass(frozen=True)
class FinancialFigures:
    gross: float | Decimal | None
    net: float | Decimal | None
    return_on_cost: float | Decimal | None


@dataclass(frozen=True)
class FinancialSummary:
    cost: Decimal
    forecast_10_13: FinancialFigures
    forecast_10_12: FinancialFigures
    historical_10_13: FinancialFigures
    historical_10_12: FinancialFigures


def summarize_financials(
    selection: Selection, settlement: SystemSettlement
) -> FinancialSummary | None:
    """Summarize forecast and historical System finances."""
    return None
