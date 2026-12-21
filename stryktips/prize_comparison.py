"""Estimate prize sharing for the realized outcomes of a Draw."""

from dataclasses import dataclass
from fractions import Fraction

from stryktips.hit_counts import hit_weights
from stryktips.models import (
    Draw,
    DrawResult,
    Match,
    MatchOutcome,
    PublishedPrize,
    match_outcome,
)

_MINIMUM_PRIZE = 15
_MATCH_COUNT = 13
_PERCENT = 100
_PRIZE_FUND_SHARE = Fraction(65, 100)
_TIER_SHARES = {
    10: Fraction(25, 100),
    11: Fraction(12, 100),
    12: Fraction(15, 100),
    13: Fraction(40, 100),
}


@dataclass(frozen=True)
class TierComparison:
    correct: int
    estimate: Fraction | None
    published: PublishedPrize | None
    above_pool: bool


@dataclass(frozen=True)
class PrizeComparison:
    draw_number: int
    outcome: str
    tiers: tuple[TierComparison, ...]


def compare_prizes(draw: Draw, result: DrawResult) -> PrizeComparison:
    """Calculate exact per-Row estimates from the realized public shares."""
    matches = _eligible_matches(draw, result)
    outcomes = [_realized_share(draw.draw_number, match) for match in matches]
    weights, offset = hit_weights([share for _, share in outcomes])
    return PrizeComparison(
        draw_number=draw.draw_number,
        outcome="".join(outcome.value for outcome, _ in outcomes),
        tiers=_tier_comparisons(draw, result, weights, offset),
    )


def _tier_comparisons(
    draw: Draw, result: DrawResult, weights: list[int], offset: int
) -> tuple[TierComparison, ...]:
    rows = []
    for correct, tier_share in _TIER_SHARES.items():
        estimate = _estimate(weights, offset, correct, tier_share)
        above_pool = (
            draw.sales is not None
            and estimate is not None
            and estimate > Fraction(draw.sales) * _PRIZE_FUND_SHARE * tier_share
        )
        rows.append(
            TierComparison(correct, estimate, result.prizes.get(correct), above_pool)
        )
    return tuple(rows)


def _estimate(
    weights: list[int], offset: int, correct: int, tier_share: Fraction
) -> Fraction | None:
    index = correct - offset
    weight = weights[index] if 0 <= index < len(weights) else 0
    if not weight:
        return None
    estimate = _PRIZE_FUND_SHARE * tier_share * sum(weights) / weight
    return Fraction(0) if estimate < _MINIMUM_PRIZE else estimate


def _eligible_matches(draw: Draw, result: DrawResult) -> list[Match]:
    if len(draw.matches) != _MATCH_COUNT:
        raise ValueError(
            f"Draw {draw.draw_number} requires {_MATCH_COUNT} Matches; "
            f"found {len(draw.matches)}"
        )
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    seen: set[int] = set()
    for match in matches:
        if match.event_number in seen:
            raise ValueError(
                f"Draw {draw.draw_number} has duplicate Match {match.event_number}"
            )
        seen.add(match.event_number)
    for match in matches:
        if match.event_number in result.lottery_event_numbers:
            raise ValueError(
                f"Draw {draw.draw_number} Match {match.event_number} "
                "was decided by lottery"
            )
    return matches


def _realized_share(draw_number: int, match: Match) -> tuple[MatchOutcome, Fraction]:
    location = f"Draw {draw_number} Match {match.event_number}"
    outcome = match_outcome(match.home_score, match.away_score)
    if outcome is None:
        raise ValueError(f"{location} is unplayed")
    if match.svenska_folket is None:
        raise ValueError(f"{location} is missing public shares")
    shares = match.svenska_folket
    if any(
        not value.is_finite() or not 0 <= value <= _PERCENT
        for value in (shares.one, shares.x, shares.two)
    ):
        raise ValueError(f"{location} has invalid public percentages")
    share = {
        MatchOutcome.HOME: shares.one,
        MatchOutcome.DRAW: shares.x,
        MatchOutcome.AWAY: shares.two,
    }[outcome]
    return outcome, Fraction(share) / _PERCENT
