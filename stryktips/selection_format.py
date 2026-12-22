"""Render selected Rows."""

from stryktips.system_selection import Selection


def format_selection(selection: Selection | None) -> str:
    """Render selection without changing its requested size or threshold."""
    if selection is None:
        return "System unavailable: missing usable Odds."
    if selection.qualifying_count < selection.requested:
        return (
            f"System unavailable: {selection.qualifying_count} qualifying Rows; "
            f"{selection.requested} requested."
        )
    lines = ["Selected Rows: expected profit from 10–12 (kr), RowValuation (kr)"]
    for number, row in enumerate(selection.rows, 1):
        valuation = "N/A" if row.valuation is None else f"{row.valuation:.2f}"
        lines.append(
            f"Row {number}: {row.picks} {row.profit:.2f} {valuation}"
            + (" *" if row.above_pool else "")
        )
    if any(row.above_pool for row in selection.rows):
        lines.append(
            "* Qualification depends on estimates above the available tier pool; "
            "not capped."
        )
    return "\n".join(lines)
