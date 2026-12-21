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

_OUTCOME_COUNT = 3


def bucket_index(probability: Decimal) -> int:
    """Map a probability in [0.0, 1.0] to a decade bucket 0..9 via [low, high)."""
    return min(int(probability * 10), 9)


@dataclass
class BucketStats:
    """Per-bucket accumulation of probability values and observed outcomes."""

    _count: int = 0
    _total: Decimal = Decimal("0")
    _observed: int = 0
    _variance: Decimal = Decimal("0")

    def record_match(self, predictions: list[tuple[Decimal, bool]]) -> None:
        self._count += len(predictions)
        total = sum((probability for probability, _ in predictions), Decimal(0))
        self._total += total
        self._observed += sum(occurred for _, occurred in predictions)
        q = Decimal(1) if len(predictions) == _OUTCOME_COUNT else total
        self._variance += q * (1 - q)

    def is_empty(self) -> bool:
        return self._count == 0

    def row_statistics(self) -> "_BucketRow":
        """Return raw statistics for a non-empty bucket."""
        return _BucketRow(self._count, self._total, self._observed, self._variance)


@dataclass(frozen=True)
class _BucketRow:
    count: int
    total: Decimal
    observed: int
    variance: Decimal

    @property
    def mean_percent(self) -> Decimal:
        return self.total * 100 / self.count

    @property
    def observed_percent(self) -> Decimal:
        return Decimal(self.observed) * 100 / self.count

    @property
    def gap_points(self) -> Decimal:
        return (self.observed - self.total) * 100 / self.count

    def z_and_fit(self, index: int) -> tuple[Decimal, Decimal] | None:
        if not self.variance:
            return None
        deviation = self.variance.sqrt()
        low = Decimal(index) / 10 * self.count
        high = Decimal(index + 1) / 10 * self.count
        return (self.observed - self.total) / deviation, min(
            self.total - low, high - self.total
        ) / deviation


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
    grouped: dict[int, list[tuple[Decimal, bool]]] = {}
    for probability, occurred in (
        (probabilities.home, outcome is MatchOutcome.HOME),
        (probabilities.draw, outcome is MatchOutcome.DRAW),
        (probabilities.away, outcome is MatchOutcome.AWAY),
    ):
        grouped.setdefault(bucket_index(probability), []).append(
            (probability, occurred)
        )
    for index, predictions in grouped.items():
        buckets[index].record_match(predictions)


def _format_bucket_report(
    buckets: list[BucketStats], eligible: int, excluded: int
) -> str:
    """Return a report string of the summary line and non-empty probability buckets."""
    rows = [
        (index, stats.row_statistics())
        for index, stats in enumerate(buckets)
        if not stats.is_empty()
    ]
    predictions = sum(row.count for _, row in rows)
    summary = f"eligible: {eligible}, excluded: {excluded}, predictions: {predictions}"
    if not rows:
        return summary
    weighted = sum(abs(row.observed - row.total) for _, row in rows) * 100 / predictions
    largest = max(abs(row.gap_points) for _, row in rows)
    return "\n".join(
        [
            summary,
            "",
            "Range   | Predictions | Mean predicted | Observed | Gap      |"
            "     Z | Fit (σ)",
            *(_format_bucket_row(index, row) for index, row in rows),
            "",
            f"Weighted mean absolute gap: {weighted:.1f} pp",
            f"Largest absolute gap: {largest:.1f} pp",
        ]
    )


def _format_bucket_row(index: int, row: _BucketRow) -> str:
    label = f"{index * 10}-{(index + 1) * 10}%"
    statistics = row.z_and_fit(index)
    if statistics is None:
        z, fit = "N/A", "N/A"
    else:
        z, fit = f"{statistics[0]:+.2f}", f"{statistics[1]:.2f}"
    return (
        f"{label:<7} | {row.count:>11} | {row.mean_percent:>13.1f}% | "
        f"{row.observed_percent:>7.1f}% | {row.gap_points:>+5.1f} pp | "
        f"{z:>5} | {fit:>7}"
    )
