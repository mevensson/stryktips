"""Report formatting helpers."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import chain

from stryktips.models import (
    Draw,
    MatchOutcome,
    OutcomeProbability,
    match_outcome,
)
from stryktips.partition import Bin, select_partition

_GRID = 100
_MIN_BINS = 5


@dataclass(frozen=True)
class _BucketRow:
    bin: Bin
    observed: int

    @property
    def total(self) -> Fraction:
        return Fraction(self.bin.total, self.bin.scale)

    @property
    def mean_percent(self) -> Fraction:
        return self.total * 100 / self.bin.count

    @property
    def observed_percent(self) -> Fraction:
        return Fraction(self.observed * 100, self.bin.count)

    @property
    def gap_points(self) -> Fraction:
        return (self.observed - self.total) * 100 / self.bin.count

    def z_and_fit(self) -> tuple[Decimal, Decimal] | None:
        if self.bin.fit_squared is None:
            return None
        variance = Fraction(self.bin.variance, self.bin.scale**2)
        z = _decimal(self.observed - self.total) / _decimal(variance).sqrt()
        return z, _decimal(self.bin.fit_squared).sqrt()


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def format_aggregate_report(draws: list[Draw], sigma: Decimal = Decimal("2.0")) -> str:
    """Return a merged prediction quality report across the Period."""
    eligible, excluded = _classify_matches(draws)
    if not eligible:
        return f"eligible: 0, excluded: {excluded}, predictions: 0"
    bins, target_met = select_partition([forecast for forecast, _ in eligible], sigma)
    hits = [0] * len(bins)
    for forecast, outcome in eligible:
        probability = {
            MatchOutcome.HOME: forecast.home,
            MatchOutcome.DRAW: forecast.draw,
            MatchOutcome.AWAY: forecast.away,
        }[outcome]
        index = next(
            i
            for i, bin in enumerate(bins)
            if probability < Decimal(bin.edges[1]) / 100 or bin.edges[1] == _GRID
        )
        hits[index] += 1
    rows = [_BucketRow(bin, observed) for bin, observed in zip(bins, hits, strict=True)]
    return _format_bucket_report(rows, len(eligible), excluded, (sigma, target_met))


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


def _format_bucket_report(
    rows: list[_BucketRow],
    eligible: int,
    excluded: int,
    target: tuple[Decimal, bool],
) -> str:
    """Return a report string of the summary line and non-empty probability buckets."""
    predictions = sum(row.bin.count for row in rows)
    summary = f"eligible: {eligible}, excluded: {excluded}, predictions: {predictions}"
    weighted = sum(abs(row.observed - row.total) for row in rows) * 100 / predictions
    largest = max(abs(row.gap_points) for row in rows)
    info = _precision_summary(rows, target)
    return "\n".join(
        [
            summary,
            *info,
            "",
            "Range   | Predictions | Mean predicted | Observed | Gap      |"
            "     Z | Fit (σ)",
            *(_format_bucket_row(row) for row in rows),
            "",
            f"Weighted mean absolute gap: {weighted:.1f} pp",
            f"Largest absolute gap: {largest:.1f} pp",
        ]
    )


def _precision_summary(
    rows: list[_BucketRow], target: tuple[Decimal, bool]
) -> list[str]:
    fits = [row.z_and_fit() for row in rows]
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


def _format_bucket_row(row: _BucketRow) -> str:
    low, high = row.bin.edges
    label = f"{low}-{high}%"
    statistics = row.z_and_fit()
    if statistics is None:
        z, fit = "N/A", "N/A"
    else:
        z, fit = f"{statistics[0]:+.2f}", f"{statistics[1]:.2f}"
    return (
        f"{label:<7} | {row.bin.count:>11} | {row.mean_percent:>13.1f}% | "
        f"{row.observed_percent:>7.1f}% | {row.gap_points:>+5.1f} pp | "
        f"{z:>5} | {fit:>7}"
    )
