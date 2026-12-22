"""Replay a System against a historical PrizeComparison."""

from dataclasses import dataclass
from decimal import Decimal

from stryktips.prize_comparison import PrizeComparison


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
) -> SystemSettlement | None:
    """Settle selected Rows against published prizes."""
    return None
