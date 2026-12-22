"""Render selected Rows."""

from stryktips.system_selection import Selection, SystemComparison


def format_system_comparison(comparison: SystemComparison | Selection | None) -> str:
    if not isinstance(comparison, SystemComparison):
        return format_selection(comparison)
    return "\n".join(
        [
            "Highest-profit System",
            format_selection(comparison.profit),
            f"System Payout Probability: {comparison.profit_probability:.2%}",
            "Greedy System (no guarantee of a global optimum)",
            format_selection(comparison.greedy),
            f"System Payout Probability: {comparison.greedy_probability:.2%}",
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
