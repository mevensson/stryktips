"""Report formatting helpers."""

from bisect import bisect_right
from collections import defaultdict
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
from stryktips.prediction_interval import prediction_interval

_MIN_BINS = 5


@dataclass(frozen=True)
class _BucketRow:
    bin: Bin
    observed: int
    interval: tuple[int, int]

    @property
    def significant(self) -> bool:
        lower, upper = self.interval
        return not lower <= self.observed <= upper

    @property
    def mean_percent(self) -> Fraction:
        return self.bin.total * 100 / self.bin.count

    @property
    def observed_percent(self) -> Fraction:
        return Fraction(self.observed * 100, self.bin.count)

    @property
    def gap_points(self) -> Fraction:
        return (self.observed - self.bin.total) * 100 / self.bin.count

    def z_and_fit(self) -> tuple[Decimal, Decimal] | None:
        if self.bin.fit_squared is None:
            return None
        z = (
            _decimal(self.observed - self.bin.total)
            / _decimal(self.bin.variance).sqrt()
        )
        return z, _decimal(self.bin.fit_squared).sqrt()


@dataclass(frozen=True)
class _ReportStatistics:
    predictions: int
    weighted_gap: Fraction
    largest_gap: Fraction
    weakest_fit: Decimal | None


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def format_aggregate_report(draws: list[Draw], sigma: Decimal = Decimal("2.0")) -> str:
    """Report the Period at a positive finite precision target in σ units."""
    eligible, excluded = _classify_matches(draws)
    if not eligible:
        return f"eligible: 0, excluded: {excluded}, predictions: 0"
    bins, target_met = select_partition([forecast for forecast, _ in eligible], sigma)
    rows = _count_hits(bins, eligible)
    return _format_bucket_report(rows, len(eligible), excluded, (sigma, target_met))


def _count_hits(
    bins: list[Bin], eligible: list[tuple[OutcomeProbability, MatchOutcome]]
) -> list[_BucketRow]:
    # Search only interior edges so 100% stays in the last bin.
    cuts = [item.lower_bound for item in bins[1:]]
    hits = [0] * len(bins)
    probabilities: list[list[Fraction]] = [[] for _ in bins]
    for forecast, outcome in eligible:
        match_probabilities: defaultdict[int, Fraction] = defaultdict(Fraction)
        for result, value in zip(
            (MatchOutcome.HOME, MatchOutcome.DRAW, MatchOutcome.AWAY),
            forecast.exact,
            strict=True,
        ):
            index = bisect_right(cuts, value)
            match_probabilities[index] += value
            if result == outcome:
                hits[index] += 1
        for index, value in match_probabilities.items():
            probabilities[index].append(value)
    return [
        _BucketRow(item, hits[i], prediction_interval(probabilities[i], len(bins)))
        for i, item in enumerate(bins)
    ]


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
    statistics = _report_statistics(rows)
    summary = (
        f"eligible: {eligible}, excluded: {excluded}, "
        f"predictions: {statistics.predictions}"
    )
    info = _precision_summary(len(rows), statistics.weakest_fit, target)
    return "\n".join(
        [
            summary,
            *info,
            "",
            "Range   | Predictions | Mean predicted | Observed | Gap      |"
            "     Z | Fit (σ) | Corrected 95% PI",
            *(_format_bucket_row(row) for row in rows),
            "",
            f"Weighted mean absolute gap: {statistics.weighted_gap:.1f} pp",
            f"Largest absolute gap: {statistics.largest_gap:.1f} pp",
            f"Significant bins: {sum(row.significant for row in rows)} of {len(rows)}",
            "* Observed frequency outside the corrected 95% prediction interval.",
        ]
    )


def _report_statistics(rows: list[_BucketRow]) -> _ReportStatistics:
    predictions = sum(row.bin.count for row in rows)
    weighted_gap = (
        sum((abs(row.observed - row.bin.total) for row in rows), Fraction(0))
        * 100
        / predictions
    )
    largest_gap = max(abs(row.gap_points) for row in rows)
    fits = [row.bin.fit_squared for row in rows if row.bin.fit_squared is not None]
    weakest_fit = _decimal(min(fits)).sqrt() if fits else None
    return _ReportStatistics(predictions, weighted_gap, largest_gap, weakest_fit)


def _precision_summary(
    bin_count: int, weakest_fit: Decimal | None, target: tuple[Decimal, bool]
) -> list[str]:
    precision = f"{weakest_fit:.2f}σ" if weakest_fit is not None else "N/A"
    sigma, target_met = target
    header = (
        f"bins: {bin_count}, target precision: {sigma:.2f}σ, "
        f"achieved precision: {precision}"
    )
    if bin_count < _MIN_BINS:
        lines = [header, "The probability grid cannot support five populated bins."]
        if not target_met:
            lines.append(
                "Showing the maximum number of bins falls short of the requested "
                "precision."
            )
        return lines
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
    lower, upper = row.interval
    interval = (
        f"{Fraction(lower * 100, row.bin.count):.1f}%–"
        f"{Fraction(upper * 100, row.bin.count):.1f}%"
    )
    marker = " *" if row.significant else ""
    return (
        f"{label:<7} | {row.bin.count:>11} | {row.mean_percent:>13.1f}% | "
        f"{row.observed_percent:>7.1f}% | {row.gap_points:>+5.1f} pp | "
        f"{z:>5} | {fit:>7} | {interval}{marker}"
    )
