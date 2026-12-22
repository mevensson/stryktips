"""Formatting for prize-sharing comparisons."""

from stryktips.models import PublishedPrize
from stryktips.period_prizes import PeriodPrizes, PeriodTier
from stryktips.prize_comparison import PrizeComparison, TierComparison


def format_period_comparison(period: PeriodPrizes) -> str:
    """Render paired mean prizes for each PrizeTier across a Period."""
    rows = [_period_tier_row(tier) for tier in period.tiers]
    headers = ("Correct", "Draws", "Mean estimated (kr)", "Mean published (kr)")
    widths = [max(len(value) for value in column) for column in zip(headers, *rows)]
    return "\n".join(
        [
            f"Draws collected: {period.collected}",
            _format_row(headers, widths),
            *(_format_row(row, widths) for row in rows),
            f"Whole Draw omissions: {len(period.omissions)} Draws omitted",
            *period.omissions,
            *(
                f"Tier {tier.correct}: {period.collected - tier.count} omitted"
                for tier in period.tiers
            ),
            "Tier omissions include Draws with missing sales, a zero hit fraction, "
            "missing published amounts, or no published winners.",
        ]
    )


def _period_tier_row(tier: PeriodTier) -> tuple[str, ...]:
    estimated = "N/A" if tier.estimated is None else f"{round(tier.estimated):,}"
    published = "N/A" if tier.published is None else f"{round(tier.published):,}"
    return str(tier.correct), str(tier.count), estimated, published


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
