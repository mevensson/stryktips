"""Report formatting helpers."""

from dataclasses import dataclass
from decimal import Decimal
from itertools import chain, pairwise

from stryktips.models import (
    Draw,
    MatchOutcome,
    OutcomeProbability,
    match_outcome,
)
from stryktips.partition import select_partition

_OUTCOME_COUNT = 3
_GRID = 100
_MIN_BINS = 5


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


def format_aggregate_report(draws: list[Draw], sigma: Decimal = Decimal("2.0")) -> str:
    """Return a merged prediction quality report across the Period."""
    eligible, excluded = _classify_matches(draws)
    if not eligible:
        return f"eligible: 0, excluded: {excluded}, predictions: 0"
    edges, target_met = select_partition([forecast for forecast, _ in eligible], sigma)
    buckets = [BucketStats() for _ in pairwise(edges)]
    for forecast, outcome in eligible:
        _accumulate_probabilities(buckets, edges, outcome, forecast)
    return _format_bucket_report(
        buckets, edges, len(eligible), excluded, (sigma, target_met)
    )


def _classify_matches(
    draws: list[Draw],
) -> tuple[list[tuple[OutcomeProbability, MatchOutcome]], int]:
    eligible: list[tuple[OutcomeProbability, MatchOutcome]] = []
    excluded = 0
    for match in chain.from_iterable(draw.matches for draw in draws):
        outcome = match_outcome(match.home_score, match.away_score)
        if outcome is None:
            continue
        if match.outcome_probability is None:
            excluded += 1
        else:
            eligible.append((match.outcome_probability, outcome))
    return eligible, excluded


def _accumulate_probabilities(
    buckets: list[BucketStats],
    edges: tuple[int, ...],
    outcome: MatchOutcome,
    probabilities: OutcomeProbability,
) -> None:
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
    buckets: list[BucketStats],
    edges: tuple[int, ...],
    eligible: int,
    excluded: int,
    target: tuple[Decimal, bool],
) -> str:
    """Return a report string of the summary line and non-empty probability buckets."""
    rows = [stats.row_statistics() for stats in buckets]
    predictions = sum(row.count for row in rows)
    summary = f"eligible: {eligible}, excluded: {excluded}, predictions: {predictions}"
    weighted = sum(abs(row.observed - row.total) for row in rows) * 100 / predictions
    largest = max(abs(row.gap_points) for row in rows)
    info = _precision_summary(rows, edges, target)
    return "\n".join(
        [
            summary,
            *info,
            "",
            "Range   | Predictions | Mean predicted | Observed | Gap      |"
            "     Z | Fit (σ)",
            *(
                _format_bucket_row(low, high, row)
                for (low, high), row in zip(pairwise(edges), rows, strict=True)
            ),
            "",
            f"Weighted mean absolute gap: {weighted:.1f} pp",
            f"Largest absolute gap: {largest:.1f} pp",
        ]
    )


def _precision_summary(
    rows: list[_BucketRow], edges: tuple[int, ...], target: tuple[Decimal, bool]
) -> list[str]:
    fits = [
        row.z_and_fit(low, high)
        for (low, high), row in zip(pairwise(edges), rows, strict=True)
    ]
    constrained = [fit for fit in fits if fit is not None]
    achieved = min((fit[1] for fit in constrained), default=None)
    precision = f"{achieved:.2f}σ" if achieved is not None else "N/A"
    sigma, target_met = target
    header = (
        f"bins: {len(rows)}, target precision: {sigma:.2f}σ, "
        f"achieved precision: {precision}"
    )
    if len(rows) < _MIN_BINS:
        return [header, "The probability grid cannot support five populated bins."] + (
            []
            if target_met
            else [
                "Showing the maximum number of bins falls short of the requested "
                "precision."
            ]
        )
    if not target_met:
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
