"""Formatting for prize-sharing comparisons."""

from stryktips.prize_comparison import PrizeComparison


def format_prize_comparison(comparison: PrizeComparison) -> str:
    """Render the realized Row and the estimated and published PrizeTiers."""
    lines = [
        f"Draw {comparison.draw_number}",
        f"Result: {comparison.outcome}",
        "Correct Estimated Published Winners",
    ]
    for correct, estimate in comparison.estimates.items():
        prize = comparison.result.prizes[correct]
        estimated = "N/A" if estimate is None else f"{round(estimate):,}"
        lines.append(f"{correct} {estimated} {prize.amount:,.0f} {prize.winners:,}")
    return "\n".join(lines)
