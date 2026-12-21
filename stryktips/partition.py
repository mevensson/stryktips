"""Select contiguous probability bins using match-aware forecast precision."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
from typing import cast

from stryktips.models import OutcomeProbability

_GRID = 100


@dataclass(frozen=True)
class _Candidate:
    count: int
    fit_squared: Fraction | None  # None represents unconstrained precision.


def select_partition(forecasts: list[OutcomeProbability]) -> tuple[int, ...]:
    """Return the best populated five-bin partition, or the largest possible one."""
    candidates = _candidates(forecasts)
    occupied = sum(candidates[i][i + 1] is not None for i in range(_GRID))
    bins = min(5, occupied)
    threshold = _best_fit(candidates, bins)
    return _best_balance(candidates, bins, threshold)


def _candidates(forecasts: list[OutcomeProbability]) -> list[list[_Candidate | None]]:  # noqa: PLR0915
    values = [(p.home, p.draw, p.away) for p in forecasts]
    places = max(
        (max(0, -cast(int, p.as_tuple().exponent)) for row in values for p in row),
        default=0,
    )
    scale = 10 ** max(places, 2)
    counts, totals, diagonal, cross = _cell_data(values, scale)
    result: list[list[_Candidate | None]] = [[None] * 101 for _ in range(101)]
    for low in range(_GRID):
        count = total = variance = 0
        cross_by_high = [
            sum(cross[cell][high] for cell in range(low, high + 1))
            for high in range(low, _GRID)
        ]
        for high in range(low + 1, 101):
            cell = high - 1
            count += counts[cell]
            total += totals[cell]
            variance += diagonal[cell] + cross_by_high[cell - low]
            if count:
                distance = min(
                    total * _GRID - low * scale * count,
                    high * scale * count - total * _GRID,
                )
                fit = (
                    Fraction(distance * distance, _GRID * _GRID * variance)
                    if variance
                    else None
                )
                result[low][high] = _Candidate(count, fit)
    return result


def _cell_data(  # noqa: PLR0915
    values: list[tuple[Decimal, Decimal, Decimal]], scale: int
) -> tuple[list[int], list[int], list[int], list[list[int]]]:
    counts = [0] * _GRID
    totals = [0] * _GRID
    diagonal = [0] * _GRID
    cross = [[0] * _GRID for _ in range(_GRID)]
    for row in values:
        amounts = [
            p.as_integer_ratio()[0] * scale // p.as_integer_ratio()[1] for p in row
        ]
        cells = [min(amount * _GRID // scale, _GRID - 1) for amount in amounts]
        for cell, amount in zip(cells, amounts, strict=True):
            counts[cell] += 1
            totals[cell] += amount
            diagonal[cell] += amount * (scale - amount)
        for i, j in combinations(range(3), 2):
            low, high = sorted((cells[i], cells[j]))
            cross[low][high] -= 2 * amounts[i] * amounts[j]
        # The three mutually exclusive outcomes exhaust the Match, even when
        # decimal normalization leaves a tiny residual in their sum.
        total = sum(amounts)
        cross[min(cells)][max(cells)] -= total * (scale - total)
    return counts, totals, diagonal, cross


def _weaker(a: Fraction | None, b: Fraction | None) -> Fraction | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def _best_fit(candidates: list[list[_Candidate | None]], bins: int) -> Fraction | None:
    # Reachability is separate from None, which denotes infinite Fit.
    previous: dict[int, Fraction | None] = {0: None}
    for _ in range(bins):
        current: dict[int, Fraction | None] = {}
        for low, fit in previous.items():
            for high in range(low + 1, 101):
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
    return previous[100]


def _best_balance(  # noqa: PLR0915
    candidates: list[list[_Candidate | None]], bins: int, threshold: Fraction | None
) -> tuple[int, ...]:
    previous: dict[int, tuple[int, tuple[int, ...]]] = {0: (0, (0,))}
    for _ in range(bins):
        current: dict[int, tuple[int, tuple[int, ...]]] = {}
        for low, (balance, edges) in previous.items():
            for high in range(low + 1, 101):
                candidate = candidates[low][high]
                if candidate is None:
                    continue
                fit = candidate.fit_squared
                if not _meets_threshold(fit, threshold):
                    continue
                choice = (balance + candidate.count**2, (*edges, high))
                if high not in current or choice < current[high]:
                    current[high] = choice
        previous = current
    return previous[100][1]


def _meets_threshold(fit: Fraction | None, threshold: Fraction | None) -> bool:
    return fit is None or (threshold is not None and fit >= threshold)
