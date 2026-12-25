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
    SvenskaFolket,
    match_outcome,
)
from stryktips.prize_constants import TIER_SHARES
from stryktips.prize_model import tier_prize

_MATCH_COUNT = 13
_PERCENT = 100


class InvalidResult(ValueError):
    """A Draw cannot be replayed against its result."""

    def __init__(self, message: str, reason: str = "invalid result") -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class TierComparison:
    correct: int
    estimate: Fraction | None
    published: PublishedPrize | None


@dataclass(frozen=True)
class PrizeComparison:
    draw_number: int
    outcome: str
    tiers: tuple[TierComparison, ...]


def compare_prizes(draw: Draw, result: DrawResult) -> PrizeComparison:
    """Calculate exact per-Row estimates from the realized public shares."""
    matches = _eligible_matches(draw)
    settled = [
        _validated_settlement(draw.draw_number, match, result) for match in matches
    ]
    outcomes = [
        (outcome, _realized_share(outcome, shares)) for outcome, shares in settled
    ]
    weights, offset = hit_weights([share for _, share in outcomes])
    return PrizeComparison(
        draw_number=draw.draw_number,
        outcome="".join(outcome.value for outcome, _ in outcomes),
        tiers=_tier_comparisons(draw, result, weights, offset),
    )


def resolved_prizes(draw: Draw, result: DrawResult) -> PrizeComparison:
    """Validate a historical result without estimating realized Row prizes."""
    matches = _eligible_matches(draw)
    outcomes = [
        _validated_settlement(draw.draw_number, match, result)[0] for match in matches
    ]
    return PrizeComparison(
        draw.draw_number,
        "".join(outcome.value for outcome in outcomes),
        tuple(
            TierComparison(correct, None, result.prizes.get(correct))
            for correct in TIER_SHARES
        ),
    )


def _tier_comparisons(
    draw: Draw, result: DrawResult, weights: list[int], offset: int
) -> tuple[TierComparison, ...]:
    rows = []
    for correct in TIER_SHARES:
        index = correct - offset
        weight = weights[index] if 0 <= index < len(weights) else 0
        estimate = None
        if weight and draw.sales is not None:
            fraction = Fraction(weight, sum(weights))
            estimate = tier_prize(fraction, correct, draw.sales)
        rows.append(TierComparison(correct, estimate, result.prizes.get(correct)))
    return tuple(rows)


def _eligible_matches(draw: Draw) -> list[Match]:
    if len(draw.matches) != _MATCH_COUNT:
        raise InvalidResult(
            f"Draw {draw.draw_number} requires {_MATCH_COUNT} Matches; "
            f"found {len(draw.matches)}"
        )
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    seen: set[int] = set()
    for match in matches:
        if match.event_number in seen:
            raise InvalidResult(
                f"Draw {draw.draw_number} has duplicate Match {match.event_number}"
            )
        seen.add(match.event_number)
    return matches


def _validated_settlement(
    draw_number: int, match: Match, result: DrawResult
) -> tuple[MatchOutcome, SvenskaFolket]:
    location = f"Draw {draw_number} Match {match.event_number}"
    outcome = _settled_pick(location, match, result)
    if match.svenska_folket is None:
        raise InvalidResult(
            f"{location} is missing public shares", "missing public shares"
        )
    shares = match.svenska_folket
    if any(
        not value.is_finite() or not 0 <= value <= _PERCENT
        for value in (shares.one, shares.x, shares.two)
    ):
        raise InvalidResult(f"{location} has invalid public percentages")
    return outcome, shares


def _realized_share(outcome: MatchOutcome, shares: SvenskaFolket) -> Fraction:
    share = {
        MatchOutcome.HOME: shares.one,
        MatchOutcome.DRAW: shares.x,
        MatchOutcome.AWAY: shares.two,
    }[outcome]
    return Fraction(share) / _PERCENT


def _settled_pick(location: str, match: Match, result: DrawResult) -> MatchOutcome:
    if match.event_number in result.lottery_picks:
        outcome = result.lottery_picks[match.event_number]
        if outcome is None:
            raise InvalidResult(
                f"{location} is missing lottery pick", "missing lottery pick"
            )
        return outcome
    outcome = match_outcome(match.home_score, match.away_score)
    if outcome is None:
        raise InvalidResult(f"{location} is unplayed", "unplayed Match")
    return outcome
