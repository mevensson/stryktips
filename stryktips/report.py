"""Report formatting helpers."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from itertools import chain

from stryktips.models import (
    Draw,
    Match,
    MatchOutcome,
    OutcomeProbability,
    match_outcome,
)


def bucket_index(probability: Decimal) -> int:
    """Map a probability in [0.0, 1.0] to a decade bucket 0..9 via [low, high)."""
    return min(int(probability * 10), 9)


@dataclass
class BucketStats:
    """Per-bucket accumulation of probability values and observed outcomes."""

    _count: int = 0
    _total: Decimal = Decimal("0")
    _observed: int = 0

    def record(self, probability: Decimal, occurred: bool) -> None:
        self._count += 1
        self._total += probability
        if occurred:
            self._observed += 1

    def is_empty(self) -> bool:
        return self._count == 0

    def row_statistics(self) -> "_BucketRow":
        """Return the count and rounded percentages for a non-empty bucket."""
        mean_percent = round(self._total / self._count * 100)
        observed_percent = round(self._observed / self._count * 100)
        return _BucketRow(
            count=self._count,
            mean_percent=mean_percent,
            observed_percent=observed_percent,
            gap_percent=observed_percent - mean_percent,
        )


@dataclass(frozen=True)
class _BucketRow:
    count: int
    mean_percent: int
    observed_percent: int
    gap_percent: int


class _Tally(Enum):
    """How a match is classified for the report."""

    UNPLAYED = "unplayed"
    ELIGIBLE = "eligible"
    EXCLUDED = "excluded"


def format_aggregate_report(draws: list[Draw]) -> str:
    """Return a merged probability-bucket report across multiple draws."""
    matches = chain.from_iterable(draw.matches for draw in draws)
    buckets, eligible, excluded = _aggregate(matches)
    return _format_bucket_report(buckets, eligible, excluded)


def _aggregate(matches: Iterable[Match]) -> tuple[list[BucketStats], int, int]:
    """Return per-bucket stats and eligible/excluded counts for the given matches."""
    buckets = [BucketStats() for _ in range(10)]
    eligible = excluded = 0
    for match in matches:
        status = _tally_match(buckets, match)
        if status is _Tally.ELIGIBLE:
            eligible += 1
        elif status is _Tally.EXCLUDED:
            excluded += 1
    return buckets, eligible, excluded


def _tally_match(buckets: list[BucketStats], match: Match) -> _Tally:
    """Accumulate an eligible match's probabilities or classify it as excluded."""
    outcome = match_outcome(match.home_score, match.away_score)
    if outcome is None:
        return _Tally.UNPLAYED
    if match.outcome_probability is None:
        return _Tally.EXCLUDED
    _accumulate_probabilities(buckets, match.outcome_probability, outcome)
    return _Tally.ELIGIBLE


def _accumulate_probabilities(
    buckets: list[BucketStats],
    probabilities: OutcomeProbability,
    outcome: MatchOutcome,
) -> None:
    """Bucket each of the three probabilities, counting observed outcomes."""
    for probability, occurred in (
        (probabilities.home, outcome is MatchOutcome.HOME),
        (probabilities.draw, outcome is MatchOutcome.DRAW),
        (probabilities.away, outcome is MatchOutcome.AWAY),
    ):
        buckets[bucket_index(probability)].record(probability, occurred)


def _format_bucket_report(
    buckets: list[BucketStats], eligible: int, excluded: int
) -> str:
    """Return a report string of the summary line and non-empty probability buckets."""
    lines = []
    predictions = 0
    for index, stats in enumerate(buckets):
        if stats.is_empty():
            continue
        row = stats.row_statistics()
        predictions += row.count
        lines.append(
            f"{index * 10}-{(index + 1) * 10}: {row.count} | "
            f"{row.mean_percent}% | {row.observed_percent}% | {row.gap_percent}%"
        )
    lines.insert(
        0, f"eligible: {eligible}, excluded: {excluded}, predictions: {predictions}"
    )
    return "\n".join(lines)
