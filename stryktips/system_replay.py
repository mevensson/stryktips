"""Replay a System against a historical PrizeComparison."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from stryktips.prize_comparison import PrizeComparison, TierComparison


@dataclass(frozen=True)
class TierSettlement:
    correct: int
    picks: tuple[str, ...]
    gross: Decimal | None
    unresolved_reason: (
        Literal["no published winners", "missing published prize"] | None
    ) = field(default=None, compare=False)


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
            tiers.append(_settle_tier(tier, matching))
    paid: bool | None = False
    if any(tier.gross is not None and tier.gross > 0 for tier in tiers):
        paid = True
    elif any(tier.gross is None for tier in tiers):
        paid = None
    return SystemSettlement(tuple(tiers), paid)


def _settle_tier(tier: TierComparison, matching: tuple[str, ...]) -> TierSettlement:
    gross, reason = _gross(tier, matching)
    return TierSettlement(tier.correct, matching, gross, reason)


def _gross(
    tier: TierComparison, matching: tuple[str, ...]
) -> tuple[
    Decimal | None, Literal["no published winners", "missing published prize"] | None
]:
    prize = tier.published
    if prize is not None and prize.winners == 0:
        return None, "no published winners"
    if prize is None or prize.amount is None:
        return None, "missing published prize"
    return prize.amount * len(matching), None
