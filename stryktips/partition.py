"""Select contiguous probability bins using match-aware forecast precision."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, pairwise
from typing import NamedTuple, cast

from stryktips.models import OutcomeProbability

_GRID = 100
_MIN_BINS = 5
_POINTS = _GRID + 1


@dataclass(frozen=True)
class Bin:
    edges: tuple[int, int]
    count: int
    _scaled_total: int
    _scaled_variance: int
    _scale: int
    fit_squared: Fraction | None  # None represents unconstrained precision.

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
    target = Fraction(sigma) ** 2
    feasible = _max_bins(candidates, target)
    bins = feasible if feasible >= _MIN_BINS else min(_MIN_BINS, occupied)
    threshold = _best_fit(candidates, bins)
    edges = _best_balance(candidates, bins, threshold)
    selected = [cast(Bin, candidates[low][high]) for low, high in pairwise(edges)]
    return selected, _meets_threshold(threshold, target)


def _max_bins(candidates: list[list[Bin | None]], target: Fraction) -> int:
    longest = [-1] * _POINTS
    longest[0] = 0
    for high in range(1, _POINTS):
        for low in range(high):
            candidate = candidates[low][high]
            if (
                longest[low] >= 0
                and candidate is not None
                and _meets_threshold(candidate.fit_squared, target)
            ):
                longest[high] = max(longest[high], longest[low] + 1)
    return max(0, longest[_GRID])


def _candidates(forecasts: list[OutcomeProbability]) -> list[list[Bin | None]]:
    values = [(p.home, p.draw, p.away) for p in forecasts]
    places = max(
        (max(0, -cast(int, p.as_tuple().exponent)) for row in values for p in row),
        default=0,
    )
    scale = 10 ** max(places, 2)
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
    fit = Fraction(distance * distance, _GRID * _GRID * variance) if variance else None
    return Bin(edges, count, total, variance, scale, fit)


def _cell_data(values: list[tuple[Decimal, Decimal, Decimal]], scale: int) -> _Cells:
    data = _Cells(
        counts=[0] * _GRID,
        totals=[0] * _GRID,
        diagonal=[0] * _GRID,
        cross=[[0] * _GRID for _ in range(_GRID)],
    )
    for row in values:
        amounts = [_scaled_amount(p, scale) for p in row]
        _add_cell_data(amounts, scale, data)
    return data


def _scaled_amount(probability: Decimal, scale: int) -> int:
    numerator, denominator = probability.as_integer_ratio()
    return numerator * scale // denominator


def _add_cell_data(
    amounts: list[int],
    scale: int,
    data: _Cells,
) -> None:
    cells = [min(amount * _GRID // scale, _GRID - 1) for amount in amounts]
    for cell, amount in zip(cells, amounts, strict=True):
        data.counts[cell] += 1
        data.totals[cell] += amount
        data.diagonal[cell] += amount * (scale - amount)
    # Distinct outcomes of a Match are mutually exclusive, so their covariance
    # is -p_i * p_j; variance of their sum includes each pair twice.
    for i, j in combinations(range(3), 2):
        low, high = sorted((cells[i], cells[j]))
        data.cross[low][high] -= 2 * amounts[i] * amounts[j]
    # The three mutually exclusive outcomes exhaust the Match, even when
    # decimal normalization leaves a tiny residual in their sum.
    total = sum(amounts)
    data.cross[min(cells)][max(cells)] -= total * (scale - total)


def _weaker(a: Fraction | None, b: Fraction | None) -> Fraction | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def _best_fit(candidates: list[list[Bin | None]], bins: int) -> Fraction | None:
    # Reachability is separate from None, which denotes infinite Fit.
    previous: dict[int, Fraction | None] = {0: None}
    for _ in range(bins):
        current: dict[int, Fraction | None] = {}
        for low, fit in previous.items():
            for high in range(low + 1, _POINTS):
                candidate = candidates[low][high]
                if candidate is None:
                    continue
                weakest = _weaker(fit, candidate.fit_squared)
                old = current.get(high)
                if (
                    high not in current
                    or weakest is None
                    or (old is not None and weakest > old)
                ):
                    current[high] = weakest
        previous = current
    return previous[_GRID]


def _best_balance(
    candidates: list[list[Bin | None]], bins: int, threshold: Fraction | None
) -> tuple[int, ...]:
    # At fixed bin count, sum(n²) differs from squared imbalance by a constant.
    previous: dict[int, tuple[int, tuple[int, ...]]] = {0: (0, (0,))}
    for _ in range(bins):
        current: dict[int, tuple[int, tuple[int, ...]]] = {}
        for low, (balance, edges) in previous.items():
            for high in range(low + 1, _POINTS):
                candidate = candidates[low][high]
                if candidate is None or not _meets_threshold(
                    candidate.fit_squared, threshold
                ):
                    continue
                choice = (balance + candidate.count**2, (*edges, high))
                if high not in current or choice < current[high]:
                    current[high] = choice
        previous = current
    return previous[_GRID][1]


def _meets_threshold(fit: Fraction | None, threshold: Fraction | None) -> bool:
    return fit is None or (threshold is not None and fit >= threshold)
