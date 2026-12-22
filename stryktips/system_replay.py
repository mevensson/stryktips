"""Replay a System against a historical PrizeComparison."""

from dataclasses import dataclass
from decimal import Decimal

from stryktips.prize_comparison import PrizeComparison, TierComparison


@dataclass(frozen=True)
class TierSettlement:
    correct: int
    picks: tuple[str, ...]
    gross: Decimal | None


@dataclass(frozen=True)
class SystemSettlement:
    tiers: tuple[TierSettlement, ...]
    paid: bool | None


def replay_system(
    picks: tuple[str, ...], comparison: PrizeComparison
) -> SystemSettlement:
    """Settle selected Rows against published prizes."""
    tiers = []
    for tier in comparison.tiers:
        matching = tuple(
            row
            for row in picks
            if sum(pick == outcome for pick, outcome in zip(row, comparison.outcome))
            == tier.correct
        )
        if matching:
            tiers.append(TierSettlement(tier.correct, matching, _gross(tier, matching)))
    paid: bool | None = False
    if any(tier.gross is not None and tier.gross > 0 for tier in tiers):
        paid = True
    elif any(tier.gross is None for tier in tiers):
        paid = None
    return SystemSettlement(tuple(tiers), paid)


def _gross(tier: TierComparison, matching: tuple[str, ...]) -> Decimal | None:
    prize = tier.published
    if prize is None or prize.amount is None or prize.winners == 0:
        return None
    return prize.amount * len(matching)
