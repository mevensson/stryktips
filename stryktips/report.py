"""Report formatting helpers."""

from dataclasses import dataclass
from decimal import Decimal
from itertools import chain

from stryktips.models import (
    Draw,
    Match,
    MatchOutcome,
    OutcomeProbability,
    match_outcome,
)
from stryktips.partition import select_partition

_OUTCOME_COUNT = 3
_GRID = 100
_MIN_BINS = 5
_TARGET = 2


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

    def z_and_fit(
        self, low_edge: int, high_edge: int
    ) -> tuple[Decimal, Decimal] | None:
        if not self.variance:
            return None
        deviation = self.variance.sqrt()
        low = Decimal(low_edge) / 100 * self.count
        high = Decimal(high_edge) / 100 * self.count
        return (self.observed - self.total) / deviation, min(
            self.total - low, high - self.total
        ) / deviation


def format_aggregate_report(draws: list[Draw]) -> str:
    """Return a merged prediction quality report across the Period."""
    matches = list(chain.from_iterable(draw.matches for draw in draws))
    eligible = [
        match
        for match in matches
        if match_outcome(match.home_score, match.away_score) is not None
        and match.outcome_probability is not None
    ]
    excluded = sum(
        match_outcome(match.home_score, match.away_score) is not None
        and match.outcome_probability is None
        for match in matches
    )
    if not eligible:
        return f"eligible: 0, excluded: {excluded}, predictions: 0"
    forecasts = [
        match.outcome_probability
        for match in eligible
        if match.outcome_probability is not None
    ]
    edges = select_partition(forecasts)
    buckets = [BucketStats() for _ in range(len(edges) - 1)]
    for match, probabilities in zip(eligible, forecasts, strict=True):
        _accumulate_probabilities(buckets, edges, match, probabilities)
    return _format_bucket_report(buckets, edges, len(eligible), excluded)


def _accumulate_probabilities(
    buckets: list[BucketStats],
    edges: tuple[int, ...],
    match: Match,
    probabilities: OutcomeProbability,
) -> None:
    outcome = match_outcome(match.home_score, match.away_score)
    grouped: dict[int, list[tuple[Decimal, bool]]] = {}
    for probability, occurred in (
        (probabilities.home, outcome is MatchOutcome.HOME),
        (probabilities.draw, outcome is MatchOutcome.DRAW),
        (probabilities.away, outcome is MatchOutcome.AWAY),
    ):
        index = next(
            i
            for i, high in enumerate(edges[1:])
            if probability < Decimal(high) / 100 or high == _GRID
        )
        grouped.setdefault(index, []).append((probability, occurred))
    for index, predictions in grouped.items():
        buckets[index].record_match(predictions)


def _format_bucket_report(
    buckets: list[BucketStats], edges: tuple[int, ...], eligible: int, excluded: int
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
    info = _precision_summary(rows, edges)
    return "\n".join(
        [
            summary,
            *info,
            "",
            "Range   | Predictions | Mean predicted | Observed | Gap      |"
            "     Z | Fit (σ)",
            *(
                _format_bucket_row(edges[index], edges[index + 1], row)
                for index, row in rows
            ),
            "",
            f"Weighted mean absolute gap: {weighted:.1f} pp",
            f"Largest absolute gap: {largest:.1f} pp",
        ]
    )


def _precision_summary(
    rows: list[tuple[int, _BucketRow]], edges: tuple[int, ...]
) -> list[str]:
    fits = [row.z_and_fit(edges[index], edges[index + 1]) for index, row in rows]
    constrained = [fit for fit in fits if fit is not None]
    achieved = min((fit[1] for fit in constrained), default=None)
    precision = f"{achieved:.2f}σ" if achieved is not None else "N/A"
    header = (
        f"bins: {len(rows)}, target precision: 2.00σ, achieved precision: {precision}"
    )
    if len(rows) < _MIN_BINS:
        return [header, "The probability grid cannot support five populated bins."]
    if achieved is not None and achieved < _TARGET:
        return [
            header,
            "The Period cannot support five bins at the requested precision.",
            "Showing five bins at the best achievable precision.",
        ]
    return [header]


def _format_bucket_row(low: int, high: int, row: _BucketRow) -> str:
    label = f"{low}-{high}%"
    statistics = row.z_and_fit(low, high)
    if statistics is None:
        z, fit = "N/A", "N/A"
    else:
        z, fit = f"{statistics[0]:+.2f}", f"{statistics[1]:.2f}"
    return (
        f"{label:<7} | {row.count:>11} | {row.mean_percent:>13.1f}% | "
        f"{row.observed_percent:>7.1f}% | {row.gap_points:>+5.1f} pp | "
        f"{z:>5} | {fit:>7}"
    )
