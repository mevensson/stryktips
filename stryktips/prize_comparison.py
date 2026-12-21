"""Estimate prize sharing for the realized outcomes of a Draw."""

from dataclasses import dataclass
from fractions import Fraction

from stryktips.hit_counts import hit_weights
from stryktips.models import Draw, DrawResult, Match, MatchOutcome, match_outcome

_MINIMUM_PRIZE = 15
_TIER_SHARES = {
    10: Fraction(25, 100),
    11: Fraction(12, 100),
    12: Fraction(15, 100),
    13: Fraction(40, 100),
}


@dataclass(frozen=True)
class PrizeComparison:
    draw_number: int
    outcome: str
    estimates: dict[int, Fraction | None]
    result: DrawResult


def compare_prizes(draw: Draw, result: DrawResult) -> PrizeComparison:
    """Calculate exact per-Row estimates from the realized public shares."""
    outcomes = [_realized_share(match) for match in draw.matches]
    weights, offset = hit_weights([share for _, share in outcomes])
    total = sum(weights)
    estimates = {}
    for correct, tier_share in _TIER_SHARES.items():
        index = correct - offset
        weight = weights[index] if 0 <= index < len(weights) else 0
        estimate = Fraction(65, 100) * tier_share * total / weight if weight else None
        estimates[correct] = (
            Fraction(0)
            if estimate is not None and estimate < _MINIMUM_PRIZE
            else estimate
        )
    return PrizeComparison(
        draw_number=draw.draw_number,
        outcome="".join(outcome.value for outcome, _ in outcomes),
        estimates=estimates,
        result=result,
    )


def _realized_share(match: Match) -> tuple[MatchOutcome, Fraction]:
    outcome = match_outcome(match.home_score, match.away_score)
    if outcome is None or match.svenska_folket is None:
        raise ValueError("Draw requires played Matches with public shares")
    shares = match.svenska_folket
    share = {
        MatchOutcome.HOME: shares.one,
        MatchOutcome.DRAW: shares.x,
        MatchOutcome.AWAY: shares.two,
    }[outcome]
    return outcome, Fraction(share) / 100
