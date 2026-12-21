"""Select contiguous probability bins using match-aware forecast precision."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, pairwise
from math import lcm
from typing import NamedTuple, cast

from stryktips.models import OutcomeProbability

_GRID = 100
_MIN_BINS = 5
_POINTS = _GRID + 1


@dataclass(frozen=True)
class _Fit:
    numerator: int
    denominator: int
    key: int

    @classmethod
    def ratio(cls, numerator: int, denominator: int) -> "_Fit":
        return cls(numerator, denominator, (numerator << 32) // denominator)

    def __lt__(self, other: "_Fit") -> bool:
        if self is other:
            return False
        # The coarse key preserves order; only ties require exact products.
        if self.key != other.key:
            return self.key < other.key
        return self.numerator * other.denominator < other.numerator * self.denominator


@dataclass(frozen=True)
class Bin:
    edges: tuple[int, int]
    count: int
    _scaled_total: int
    _scaled_variance: int
    _scale: int
    _fit: _Fit | None  # None represents unconstrained precision.

    @property
    def fit_squared(self) -> Fraction | None:
        if self._fit is None:
            return None
        return Fraction(self._fit.numerator, self._fit.denominator)

    @property
    def total(self) -> Fraction:
        return Fraction(self._scaled_total, self._scale)

    @property
    def variance(self) -> Fraction:
        return Fraction(self._scaled_variance, self._scale**2)

    @property
    def lower_bound(self) -> Fraction:
        return Fraction(self.edges[0], _GRID)


class _Cells(NamedTuple):
    counts: list[int]
    totals: list[int]
    diagonal: list[int]
    cross: list[list[int]]


def select_partition(
    forecasts: list[OutcomeProbability], sigma: Decimal
) -> tuple[list[Bin], bool]:
    """Return the optimal partition and whether it meets the precision target."""
    candidates = _candidates(forecasts)
    occupied = sum(candidates[i][i + 1] is not None for i in range(_GRID))
    target_squared = Fraction(sigma) ** 2
    target = _Fit.ratio(target_squared.numerator, target_squared.denominator)
    feasible = _max_bins(candidates, target)
    bins = feasible if feasible >= _MIN_BINS else min(_MIN_BINS, occupied)
    threshold = _best_fit(candidates, bins)
    edges = _best_balance(candidates, bins, threshold)
    selected = [cast(Bin, candidates[low][high]) for low, high in pairwise(edges)]
    return selected, _meets_threshold(threshold, target)


def _max_bins(candidates: list[list[Bin | None]], target: _Fit) -> int:
    longest = [-1] * _POINTS
    longest[0] = 0
    for high in range(1, _POINTS):
        for low in range(high):
            candidate = candidates[low][high]
            if (
                longest[low] >= 0
                and candidate is not None
                and _meets_threshold(candidate._fit, target)
            ):
                longest[high] = max(longest[high], longest[low] + 1)
    return max(0, longest[_GRID])


def _candidates(forecasts: list[OutcomeProbability]) -> list[list[Bin | None]]:
    values = [p.exact for p in forecasts]
    scale = lcm(_GRID, *(p.denominator for row in values for p in row))
    data = _cell_data(values, scale)
    result: list[list[Bin | None]] = [[] for _ in range(_POINTS)]
    # Moving the lower edge left adds just the pairs starting in that cell.
    cross_by_high = [0] * _GRID
    for low in range(_GRID - 1, -1, -1):
        for cell in range(low, _GRID):
            cross_by_high[cell] += data.cross[low][cell]
        result[low] = _candidate_row(low, scale, data, cross_by_high)
    return result


def _candidate_row(
    low: int,
    scale: int,
    data: _Cells,
    cross_by_high: list[int],
) -> list[Bin | None]:
    row: list[Bin | None] = [None] * _POINTS
    count = total = variance = 0
    for high in range(low + 1, _POINTS):
        cell = high - 1
        count += data.counts[cell]
        total += data.totals[cell]
        variance += data.diagonal[cell] + cross_by_high[cell]
        if count:
            row[high] = _candidate((low, high), count, total, variance, scale)
    return row


def _candidate(
    edges: tuple[int, int], count: int, total: int, variance: int, scale: int
) -> Bin:
    low, high = edges
    distance = min(
        total * _GRID - low * scale * count,
        high * scale * count - total * _GRID,
    )
    fit = (
        _Fit.ratio(distance * distance, _GRID * _GRID * variance) if variance else None
    )
    return Bin(edges, count, total, variance, scale, fit)


def _cell_data(values: list[tuple[Fraction, Fraction, Fraction]], scale: int) -> _Cells:
    data = _Cells(
        counts=[0] * _GRID,
        totals=[0] * _GRID,
        diagonal=[0] * _GRID,
        cross=[[0] * _GRID for _ in range(_GRID)],
    )
    squared_scale = scale * scale
    for row in values:
        # Multiply small per-Match numerators before converting to the common scale.
        row_scale = lcm(*(p.denominator for p in row))
        amounts = [_scaled_amount(p, row_scale) for p in row]
        _add_cell_data(amounts, row_scale, scale, squared_scale, data)
    return data


def _scaled_amount(probability: Fraction, scale: int) -> int:
    return probability.numerator * (scale // probability.denominator)


def _add_cell_data(
    amounts: list[int],
    row_scale: int,
    scale: int,
    squared_scale: int,
    data: _Cells,
) -> None:
    cells = [min(amount * _GRID // row_scale, _GRID - 1) for amount in amounts]
    total_factor = scale // row_scale
    variance_factor = squared_scale // (row_scale * row_scale)
    for cell, amount in zip(cells, amounts, strict=True):
        data.counts[cell] += 1
        data.totals[cell] += amount * total_factor
        data.diagonal[cell] += amount * (row_scale - amount) * variance_factor
    # Distinct outcomes of a Match are mutually exclusive, so their covariance
    # is -p_i * p_j; variance of their sum includes each pair twice.
    for i, j in combinations(range(3), 2):
        low, high = sorted((cells[i], cells[j]))
        data.cross[low][high] -= 2 * amounts[i] * amounts[j] * variance_factor
    # The three mutually exclusive outcomes exhaust the Match, even when
    # decimal normalization leaves a tiny residual in their sum.
    total = sum(amounts)
    data.cross[min(cells)][max(cells)] -= total * (row_scale - total) * variance_factor


def _weaker(a: _Fit | None, b: _Fit | None) -> _Fit | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def _best_fit(candidates: list[list[Bin | None]], bins: int) -> _Fit | None:
    # Reachability is separate from None, which denotes infinite Fit.
    previous: dict[int, _Fit | None] = {0: None}
    for _ in range(bins):
        current: dict[int, _Fit | None] = {}
        for low, fit in previous.items():
            for high in range(low + 1, _POINTS):
                candidate = candidates[low][high]
                if candidate is None:
                    continue
                weakest = _weaker(fit, candidate._fit)
                old = current.get(high)
                if (
                    high not in current
                    or weakest is None
                    or (old is not None and old < weakest)
                ):
                    current[high] = weakest
        previous = current
    return previous[_GRID]


def _best_balance(
    candidates: list[list[Bin | None]], bins: int, threshold: _Fit | None
) -> tuple[int, ...]:
    # At fixed bin count, sum(n²) differs from squared imbalance by a constant.
    previous: dict[int, tuple[int, tuple[int, ...]]] = {0: (0, (0,))}
    for _ in range(bins):
        current: dict[int, tuple[int, tuple[int, ...]]] = {}
        for low, (balance, edges) in previous.items():
            for high in range(low + 1, _POINTS):
                candidate = candidates[low][high]
                if candidate is None or not _meets_threshold(candidate._fit, threshold):
                    continue
                choice = (balance + candidate.count**2, (*edges, high))
                if high not in current or choice < current[high]:
                    current[high] = choice
        previous = current
    return previous[_GRID][1]


def _meets_threshold(fit: _Fit | None, threshold: _Fit | None) -> bool:
    return fit is None or (threshold is not None and not fit < threshold)
