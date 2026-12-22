"""Formatting for prize-sharing comparisons."""

from fractions import Fraction

from stryktips.models import PublishedPrize
from stryktips.prize_comparison import PrizeComparison, TierComparison


def format_period_comparison(comparisons: list[PrizeComparison]) -> str:
    """Render paired mean prizes for each PrizeTier across a Period."""
    rows = [_period_tier_row(comparisons, correct) for correct in range(10, 14)]
    headers = ("Correct", "Draws", "Mean estimated (kr)", "Mean published (kr)")
    widths = [max(len(value) for value in column) for column in zip(headers, *rows)]
    return "\n".join(
        [
            f"Draws collected: {len(comparisons)}",
            _format_row(headers, widths),
            *(_format_row(row, widths) for row in rows),
        ]
    )


def _period_tier_row(
    comparisons: list[PrizeComparison], correct: int
) -> tuple[str, ...]:
    pairs = [
        (tier.estimate, Fraction(tier.published.amount))
        for comparison in comparisons
        for tier in comparison.tiers
        if tier.correct == correct
        and tier.estimate is not None
        and tier.published is not None
        and tier.published.amount is not None
        and tier.published.winners != 0
    ]
    if not pairs:
        return str(correct), "0", "N/A", "N/A"
    count = len(pairs)
    estimated = f"{round(sum(pair[0] for pair in pairs) / count):,}"
    published = f"{round(sum(pair[1] for pair in pairs) / count):,}"
    return str(correct), str(count), estimated, published


def format_prize_comparison(comparison: PrizeComparison) -> str:
    """Render the realized Row and the estimated and published PrizeTiers."""
    rows = [_tier_row(tier) for tier in comparison.tiers]
    headers = ("Correct", "Estimated (kr)", "Published (kr)", "Winners")
    widths = [max(len(value) for value in column) for column in zip(headers, *rows)]
    lines = [
        f"Draw {comparison.draw_number}",
        f"Result: {comparison.outcome}",
        _format_row(headers, widths),
        *(_format_row(row, widths) for row in rows),
    ]
    if any("N/A" in row for row in rows):
        lines.append(
            "N/A: estimate unavailable for missing sales or a zero hit fraction; "
            "published amount "
            "or winners unavailable, or no published winners."
        )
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
