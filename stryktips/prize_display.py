"""Formatting for prize-sharing comparisons."""

from stryktips.models import PublishedPrize
from stryktips.prize_comparison import PrizeComparison, TierComparison


def format_prize_comparison(comparison: PrizeComparison) -> str:
    """Render the realized Row and the estimated and published PrizeTiers."""
    rows = [_tier_row(tier) for tier in comparison.tiers]
    headers = ("Correct", "Estimated (kr)", "Published (kr)", "Winners")
    widths = [max(len(value) for value in column) for column in zip(headers, *rows)]
    lines = [
        f"Draw {comparison.draw_number}",
        f"Result: {comparison.outcome}",
        _format_row(headers, widths),
        *(
            _format_row(row, widths) + (" *" if tier.above_pool else "")
            for row, tier in zip(rows, comparison.tiers)
        ),
    ]
    if any("N/A" in row for row in rows):
        lines.append(
            "N/A: estimate unavailable for missing sales or a zero hit fraction; "
            "published amount "
            "or winners unavailable, or no published winners."
        )
    if any(tier.above_pool for tier in comparison.tiers):
        lines.append("* Estimate capped at the available tier pool.")
    return "\n".join(lines)


def _tier_row(tier: TierComparison) -> tuple[str, ...]:
    estimated = "N/A" if tier.estimate is None else f"{round(tier.estimate):,}"
    published, winners = _published(tier.published)
    return str(tier.correct), estimated, published, winners


def _published(prize: PublishedPrize | None) -> tuple[str, str]:
    if prize is None:
        return "N/A", "N/A"
    if prize.amount is None or prize.winners == 0:
        amount = "N/A"
    elif prize.amount == prize.amount.to_integral_value():
        amount = f"{prize.amount:,.0f}"
    else:
        amount = f"{prize.amount:,f}"
    winners = "N/A" if prize.winners is None else f"{prize.winners:,}"
    return amount, winners


def _format_row(row: tuple[str, ...], widths: list[int]) -> str:
    return " ".join(
        [row[0].ljust(widths[0])]
        + [value.rjust(width) for value, width in zip(row[1:], widths[1:])]
    )
