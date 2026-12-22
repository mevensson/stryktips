"""Evaluate and select Rows using result-weighted exact Hamming shells."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, product
from math import prod

import numpy as np
import numpy.typing as npt

from stryktips.models import Draw, Match
from stryktips.prize_constants import MINIMUM_PRIZE, PRIZE_FUND_SHARE, TIER_SHARES

FloatArray = npt.NDArray[np.float64]
type Picks = tuple[Fraction, ...]
type MatchForecast = tuple[tuple[Fraction, Fraction], ...]


@dataclass(frozen=True)
class SelectedRow:
    picks: str
    profit: float | Fraction
    valuation: float | Fraction | None
    above_pool: bool


@dataclass(frozen=True)
class Selection:
    rows: tuple[SelectedRow, ...]
    qualifying_count: int
    requested: int


def select_rows(draw: Draw, minimum: Decimal, count: int) -> Selection | None:
    """Rank in 1, X, 2 order; missing Odds prevent selection."""
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    if any(match.outcome_probability is None for match in matches):
        return None
    public, probabilities = _selection_inputs(matches)
    result_probability, hits = _accumulate_probabilities(public, probabilities)
    values = _price_tiers(result_probability, hits, public, draw.sales)
    ordered = _rank_exact_rows(values[0] - 1, minimum, public, probabilities, count)
    if len(ordered) < count:
        return Selection((), len(ordered), count)
    return Selection(
        _construct_rows(
            ordered[:count],
            values,
            minimum,
            _zip_forecasts(public, probabilities),
            draw.sales,
        ),
        len(ordered),
        count,
    )


def _selection_inputs(matches: list[Match]) -> tuple[list[Picks], list[Picks]]:
    public = []
    probabilities: list[Picks] = []
    for match in matches:
        shares = match.svenska_folket
        if shares is None or match.outcome_probability is None:
            raise ValueError(
                "System selection requires public shares and probabilities"
            )
        public.append(
            tuple(Fraction(v) / 100 for v in (shares.one, shares.x, shares.two))
        )
        probabilities.append(match.outcome_probability.exact)
    return public, probabilities


def _accumulate_probabilities(
    public: list[Picks],
    probabilities: list[Picks],
) -> tuple[FloatArray, list[FloatArray]]:
    n = len(public)
    shape = (3,) * n
    result_probability = np.ones(shape)
    hits = [np.ones(shape)] + [np.zeros(shape) for _ in range(3)]
    for axis, (shares, probs) in enumerate(zip(public, probabilities, strict=True)):
        axis_shape = [1] * n
        axis_shape[axis] = 3
        share = np.asarray(shares, dtype=float).reshape(axis_shape)
        miss = np.asarray([1 - p for p in shares], dtype=float).reshape(axis_shape)
        result_probability *= np.asarray(probs, dtype=float).reshape(axis_shape)
        for misses in range(3, -1, -1):
            hits[misses] = hits[misses] * share + (
                hits[misses - 1] * miss if misses else 0
            )

    return result_probability, hits


def _price_tiers(
    result_probability: FloatArray,
    hits: list[FloatArray],
    public: list[Picks],
    sales: Decimal | None,
) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    gross, full, above, remaining = (
        np.zeros_like(result_probability) for _ in range(4)
    )
    for misses in range(min(3, result_probability.ndim) + 1):
        prize, weighted = _tier_contributions(
            result_probability, hits[misses], misses, public
        )
        shell = _shell(weighted, misses)
        if misses == 0:
            full = shell
        else:
            gross += shell
            if sales is not None:
                excluded, included = _pool_contributions(
                    prize, weighted, public, misses, sales
                )
                above, remaining = above + excluded, remaining + included
    return gross.ravel(), full.ravel(), above.ravel(), remaining.ravel()


def _pool_contributions(
    prize: FloatArray,
    weighted: FloatArray,
    public: list[Picks],
    misses: int,
    sales: Decimal,
) -> tuple[FloatArray, FloatArray]:
    exceeds = _above_pool(prize, public, misses, sales)
    return _shell(np.where(exceeds, weighted, 0), misses), _shell(
        np.where(exceeds, 0, weighted), misses
    )


def _above_pool(
    prize: FloatArray, public: list[Picks], misses: int, sales: Decimal
) -> npt.NDArray[np.bool_]:
    pool = Fraction(sales) * PRIZE_FUND_SHARE * TIER_SHARES[13 - misses]
    exceeds = prize > float(pool)
    close = (prize > 0) & np.isclose(prize, float(pool), rtol=1e-12, atol=0)
    for index in np.argwhere(close):
        picks = tuple(index)
        shares = tuple(row[i] for row, i in zip(public, picks, strict=True))
        exceeds[picks] = _exact_prize(shares, misses) > pool
    return exceeds


def _tier_contributions(
    result_probability: FloatArray,
    fraction: FloatArray,
    misses: int,
    public: list[Picks],
) -> tuple[FloatArray, FloatArray]:
    prize = np.zeros_like(result_probability)
    np.divide(
        float(PRIZE_FUND_SHARE * TIER_SHARES[13 - misses]),
        fraction,
        out=prize,
        where=fraction > 0,
    )
    _apply_prize_floor(prize, public, misses)
    weighted = prize * result_probability
    weighted[(fraction == 0) & (result_probability > 0)] = np.nan
    return prize, weighted


def _apply_prize_floor(prize: FloatArray, public: list[Picks], misses: int) -> None:
    # A rounding error at the floor changes an entire payout to zero.
    close = np.isclose(prize, MINIMUM_PRIZE, rtol=1e-12, atol=0)
    prize[prize < MINIMUM_PRIZE] = 0
    for index in np.argwhere(close):
        picks = tuple(index)
        shares = tuple(row[i] for row, i in zip(public, picks, strict=True))
        prize[picks] = float(_exact_prize(shares, misses))


def _shell(values: FloatArray, distance: int) -> FloatArray:
    """Sum results differing in exactly `distance` picks, one Match axis at a time."""
    shells = [values.copy()] + [np.zeros_like(values) for _ in range(distance)]
    for axis in range(values.ndim):
        for d in range(distance, 0, -1):
            previous = shells[d - 1]
            # Positive sums avoid cancellation when one pick dominates.
            shells[d] += np.take(previous, [1, 2, 0], axis=axis) + np.take(
                previous, [2, 0, 1], axis=axis
            )
    return shells[distance]


def _rank_exact_rows(
    profit: FloatArray,
    minimum: Decimal,
    public: list[Picks],
    probabilities: list[Picks],
    count: int,
) -> npt.NDArray[np.intp]:
    eligible = (profit > 0) & (profit >= float(minimum))
    # This window only selects candidates for exact re-evaluation; it does not
    # relax either qualification boundary.
    close = np.isfinite(profit) & (
        np.isclose(profit, 0, rtol=0, atol=1e-12)
        | np.isclose(profit, float(minimum), rtol=1e-12, atol=1e-12)
    )
    forecasts = _zip_forecasts(public, probabilities)
    for index in np.flatnonzero(close):
        exact = _exact_profit(int(index), forecasts)
        eligible[index] = exact > 0 and exact >= minimum
        profit[index] = float(exact)
    ordered = np.flatnonzero(eligible)
    if len(ordered) < count:
        return ordered
    ordered = ordered[np.argsort(-profit[ordered], kind="stable")]
    _resolve_close_ranks(ordered, profit, forecasts, count)
    return ordered


def _zip_forecasts(
    public: list[Picks], probabilities: list[Picks]
) -> list[MatchForecast]:
    return [
        tuple(zip(s, p, strict=True))
        for s, p in zip(public, probabilities, strict=True)
    ]


def _resolve_close_ranks(
    ordered: npt.NDArray[np.intp],
    profit: FloatArray,
    forecasts: list[MatchForecast],
    count: int,
) -> None:
    values = profit[ordered]
    adjacent = np.isclose(values[:-1], values[1:], rtol=1e-12, atol=1e-12)
    boundaries = np.flatnonzero(~adjacent) + 1
    starts = np.concatenate(([0], boundaries))
    ends = np.concatenate((boundaries, [len(ordered)]))
    for start, end in zip(starts, ends, strict=True):
        if start >= count:
            break
        if end - start > 1 and np.isfinite(values[start]):
            ordered[start:end] = _exact_order(ordered[start:end], forecasts)


def _exact_order(
    indices: npt.NDArray[np.intp], forecasts: list[MatchForecast]
) -> npt.NDArray[np.intp]:
    match_codes = _match_codes(forecasts)
    digits = np.array(np.unravel_index(indices, (3,) * len(forecasts))).T
    signatures = np.sort(match_codes[np.arange(len(forecasts)), digits], axis=1)
    _, representatives, groups = np.unique(
        signatures, axis=0, return_index=True, return_inverse=True
    )
    exact = [_exact_profit(int(indices[i]), forecasts) for i in representatives]
    positions = sorted(
        range(len(indices)), key=lambda i: (-exact[groups[i]], int(indices[i]))
    )
    return indices[positions]


def _match_codes(forecasts: list[MatchForecast]) -> npt.NDArray[np.intp]:
    # Equivalent chosen picks and alternatives receive the same code.
    codes: dict[MatchForecast, int] = {}
    match_codes = []
    for pairs in forecasts:
        row = []
        for pick in range(3):
            signature = (pairs[pick], *sorted(pairs[i] for i in range(3) if i != pick))
            if signature not in codes:
                codes[signature] = len(codes)
            row.append(codes[signature])
        match_codes.append(row)
    return np.asarray(match_codes, dtype=np.intp)


def _exact_profit(
    index: int, forecasts: list[MatchForecast], sales: Decimal | None = None
) -> Fraction:
    # Put the chosen pick first so equivalent Rows share a cached valuation.
    picks = np.unravel_index(index, (3,) * len(forecasts))
    signature = tuple(
        sorted(
            (pairs[pick], *sorted(pairs[i] for i in range(3) if i != pick))
            for pick, pairs in zip(picks, forecasts, strict=True)
        )
    )
    return _exact_signature_gross(signature, sales) - 1


@lru_cache(maxsize=4096)
def _exact_signature_gross(
    signature: tuple[MatchForecast, ...], sales: Decimal | None = None
) -> Fraction:
    # Only finite candidates reach this point: unpriceable Rows are already NaN.
    gross = Fraction(0)
    for misses in range(1, min(3, len(signature)) + 1):
        for axes in combinations(range(len(signature)), misses):
            for choices in product((1, 2), repeat=misses):
                result = [match[0] for match in signature]
                for axis, choice in zip(axes, choices, strict=True):
                    result[axis] = signature[axis][choice]
                probability = prod((p for _, p in result), start=Fraction(1))
                prize = _exact_prize(tuple(s for s, _ in result), misses)
                if sales is None or prize <= (
                    Fraction(sales) * PRIZE_FUND_SHARE * TIER_SHARES[13 - misses]
                ):
                    gross += probability * prize
    return gross


def _exact_prize(shares: Picks, misses: int) -> Fraction:
    hits = [Fraction(1)] + [Fraction(0) for _ in range(misses)]
    for share in shares:
        for m in range(misses, -1, -1):
            hits[m] = hits[m] * share + (hits[m - 1] * (1 - share) if m else 0)
    prize = PRIZE_FUND_SHARE * TIER_SHARES[13 - misses] / hits[misses]
    return prize if prize >= MINIMUM_PRIZE else Fraction(0)


def _construct_rows(
    ordered: npt.NDArray[np.intp],
    contributions: tuple[FloatArray, FloatArray, FloatArray, FloatArray],
    minimum: Decimal,
    forecasts: list[MatchForecast],
    sales: Decimal | None,
) -> tuple[SelectedRow, ...]:
    gross, full, above, remaining = contributions
    profit = gross - 1
    rows = []
    for index in ordered:
        picks = "".join(
            "1X2"[int(digit)]
            for digit in np.unravel_index(int(index), (3,) * len(forecasts))
        )
        affected = _warning(
            int(index), (above[index], remaining[index]), minimum, forecasts, sales
        )
        rows.append(
            SelectedRow(
                picks,
                _display_profit(float(profit[index]), int(index), forecasts),
                _display_valuation(
                    float(gross[index] + full[index]), int(index), forecasts
                ),
                bool(affected),
            )
        )
    return tuple(rows)


def _display_profit(
    value: float, index: int, forecasts: list[MatchForecast]
) -> float | Fraction:
    return _exact_profit(index, forecasts) if _near_half_cent(value) else value


def _display_valuation(
    value: float, index: int, forecasts: list[MatchForecast]
) -> float | Fraction | None:
    if np.isnan(value):
        return None
    if not _near_half_cent(value):
        return value
    result = tuple(
        pairs[pick]
        for pick, pairs in zip(
            np.unravel_index(index, (3,) * len(forecasts)), forecasts, strict=True
        )
    )
    probability = prod((p for _, p in result), start=Fraction(1))
    full = (
        probability * _exact_prize(tuple(s for s, _ in result), 0)
        if probability
        else Fraction(0)
    )
    return _exact_profit(index, forecasts) + 1 + full


def _near_half_cent(value: float) -> bool:
    cents = value * 100
    return bool(np.isclose(cents % 1, 0.5, rtol=0, atol=1e-10))


def _warning(
    index: int,
    contributions: tuple[float, float],
    minimum: Decimal,
    forecasts: list[MatchForecast],
    sales: Decimal | None,
) -> bool:
    above, remaining = contributions
    profit = remaining - 1
    if above > 0 and (
        np.isclose(profit, 0, rtol=0, atol=1e-12)
        or np.isclose(profit, float(minimum), rtol=1e-12, atol=1e-12)
    ):
        exact = _exact_profit(index, forecasts, sales)
        return exact <= 0 or exact < minimum
    return bool(above > 0 and (profit <= 0 or profit < float(minimum)))
