"""Render selected Rows and their forecasts and historical settlements."""

from decimal import Decimal
from fractions import Fraction

from stryktips.prize_comparison import PrizeComparison
from stryktips.system_financials import FinancialFigures
from stryktips.system_report import SystemReport, TierReport, build_system_report
from stryktips.system_selection import Selection, SystemComparison


def format_system_comparison(
    comparison: SystemComparison | Selection | None, prizes: PrizeComparison
) -> str:
    if not isinstance(comparison, SystemComparison):
        return format_selection(comparison)
    return "\n".join(
        [
            "Highest-profit System",
            format_selection(comparison.profit),
            f"System Payout Probability: {comparison.profit_probability:.2%}",
            _format_report(build_system_report(comparison.profit, prizes)),
            "Greedy System (no guarantee of a global optimum)",
            format_selection(comparison.greedy),
            f"System Payout Probability: {comparison.greedy_probability:.2%}",
            _format_report(build_system_report(comparison.greedy, prizes)),
        ]
    )


def format_selection(selection: Selection | None) -> str:
    """Render selection without changing its requested size or threshold."""
    if selection is None:
        return "System unavailable: missing usable Odds or sales."
    if selection.qualifying_count < selection.requested:
        return (
            f"System unavailable: {selection.qualifying_count} qualifying Rows; "
            f"{selection.requested} requested."
        )
    lines = ["Selected Rows: expected profit from 10–12 (kr), RowValuation (kr)"]
    for number, row in enumerate(selection.rows, 1):
        valuation = "N/A" if row.valuation is None else f"{row.valuation:.2f}"
        lines.append(f"Row {number}: {row.picks} {row.profit:.2f} {valuation}")
    return "\n".join(lines)


def _format_report(report: SystemReport) -> str:
    headers = (
        "",
        "Hit probability",
        "Expected Rows",
        "Actual Rows",
        "Expected gross",
        "Actual gross",
    )
    rows = [_tier_row(tier) for tier in report.tiers]
    widths = [max(len(value) for value in column) for column in zip(headers, *rows)]
    lines = [_format_row(headers, widths), *(_format_row(row, widths) for row in rows)]
    lines.extend(
        f"{tier.forecast.correct} correct: {' '.join(tier.picks)}"
        for tier in report.tiers
        if tier.picks
    )
    paid = report.settlement.paid
    lines.append(f"Any payment: {'N/A' if paid is None else 'yes' if paid else 'no'}")
    financials = report.financials
    lines.extend(
        [
            _format_financials(
                "Forecast 10–13", financials.forecast_10_13, financials.cost
            ),
            _format_financials(
                "Forecast 10–12", financials.forecast_10_12, financials.cost
            ),
            _format_financials(
                "Historical 10–13", financials.historical_10_13, financials.cost
            ),
            _format_financials(
                "Historical 10–12", financials.historical_10_12, financials.cost
            ),
            "Historical prizes assume unchanged payouts; "
            "an additional winner could change the split.",
        ]
    )
    return "\n".join(f"  {line}" for line in lines)


def _tier_row(tier: TierReport) -> tuple[str, ...]:
    forecast = tier.forecast
    return (
        f"{forecast.correct} correct",
        f"{forecast.hit_probability:.6%}",
        f"{forecast.expected_rows:.6f}",
        str(len(tier.picks)),
        _money(forecast.gross),
        _money(tier.gross),
    )


def _format_row(row: tuple[str, ...], widths: list[int]) -> str:
    return " ".join(
        [row[0].ljust(widths[0])]
        + [value.rjust(width) for value, width in zip(row[1:], widths[1:])]
    )


def _format_financials(label: str, figures: FinancialFigures, cost: Decimal) -> str:
    rate = "N/A" if figures.return_on_cost is None else f"{figures.return_on_cost:.2%}"
    return (
        f"{label}: gross {_money(figures.gross)}, cost {_money(cost)}, "
        f"net {_money(figures.net)}, return {rate}"
    )


def _money(amount: float | Decimal | Fraction | None) -> str:
    return "N/A" if amount is None else f"{amount:.2f} kr"
