"""Render selected Rows and their forecasts and historical settlements."""

from decimal import Decimal
from fractions import Fraction

from stryktips.system_financials import FinancialFigures


def format_financials(label: str, figures: FinancialFigures, cost: Decimal) -> str:
    return (
        f"{label}: gross {_money(figures.gross)}, cost {cost:.0f} kr, "
        f"net {_money(figures.net)}"
    )


def _money(amount: float | Decimal | Fraction | None) -> str:
    return "N/A" if amount is None else f"{amount:.2f} kr"
