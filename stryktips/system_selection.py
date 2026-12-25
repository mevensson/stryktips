"""Evaluate and select Rows using result-weighted exact Hamming shells."""

from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, product
from math import lcm, prod
from typing import NamedTuple

import numpy as np
import numpy.typing as npt

from stryktips.models import Draw, Match
from stryktips.neighborhood import neighborhood_offsets, neighborhood_results
from stryktips.prize_constants import MINIMUM_PRIZE, PRIZE_FUND_SHARE, TIER_SHARES
from stryktips.prize_model import tier_pool, tier_prize, uncapped_tier_prize
from stryktips.report_ranges import REPORT_RANGES
from stryktips.row_difference import ranked_system_rows
from stryktips.selection_settings import (
    DEFAULT_MAX_ROWS,
    DEFAULT_MIN_ROW_DIFFERENCE,
    validate_max_rows,
    validate_min_row_difference,
    validate_minimum,
)

FloatArray = npt.NDArray[np.float64]
type Picks = tuple[Fraction, ...]
type MatchForecast = tuple[tuple[Fraction, Fraction], ...]

_QUALIFICATION_TOLERANCE = 1e-12


@dataclass(frozen=True)
class SelectedRow:
    picks: str
    profit: float | Fraction
    valuation: float | Fraction | None


class TierForecast(NamedTuple):
    correct: int
    hit_probability: float | Fraction
    expected_rows: float
    gross: float | Fraction | None


@dataclass(frozen=True)
class System[Row]:
    rows: tuple[Row, ...]
    qualifying_count: int


@dataclass
class ExactForecast:
    """Compact inputs for exact System tier forecasts."""

    rows: tuple[int, ...]
    matches: list[MatchForecast]
    sales: Decimal
    totals: dict[int, Fraction] = field(default_factory=dict)

    def tier(self, correct: int) -> Fraction:
        if correct not in self.totals:
            self.totals[correct] = sum(
                (
                    _exact_signature_tier(
                        _row_signature(row, self.matches), self.sales, 13 - correct
                    )
                    for row in self.rows
                ),
                Fraction(0),
            )
        return self.totals[correct]


def display_forecast(
    forecast: Fraction,
    inputs: list[tuple[ExactForecast, tuple[int, ...]]],
) -> Fraction:
    """Re-evaluate a combined forecast only near a display rounding boundary."""
    gross = float(forecast)
    if not _near_half_integer(gross):
        return forecast
    return sum(
        (exact.tier(correct) for exact, tiers in inputs for correct in tiers),
        Fraction(0),
    )


@dataclass(frozen=True)
class SystemForecast:
    system: System[str]
    tier_forecasts: tuple[TierForecast, ...]
    exact: ExactForecast
    range_probabilities: dict[int, Fraction] = field(
        default_factory=lambda: dict.fromkeys(REPORT_RANGES, Fraction(0))
    )


@dataclass(frozen=True)
class _RankedCandidates:
    ordered: npt.NDArray[np.intp]
    exact_profits: dict[int, Fraction]


@dataclass(frozen=True)
class PricedDraw:
    result_probability: FloatArray
    hits: list[FloatArray]
    values: tuple[FloatArray, FloatArray]
    tier_values: list[FloatArray]
    forecasts: list[MatchForecast]
    sales: Decimal

    def exact_profit(self, row: str) -> Fraction | None:
        """Return exact profit for a priceable Row."""
        index = 0
        for pick in row:
            index = index * 3 + "1X2".index(pick)
        if not np.isfinite(self.values[0][index]):
            return None
        return _exact_profit(index, self.forecasts, self.sales)

    def forecast(
        self, minimum: Decimal, max_rows: int | None, min_row_difference: int
    ) -> SystemForecast:
        candidates, rows = _select_priced(self, minimum, max_rows, min_row_difference)
        return _forecast_priced(self, candidates, rows)


@dataclass(frozen=True)
class _ResultWeights:
    left: list[int]
    right: list[int]
    denominator: int

    def mass(self, indices: npt.NDArray[np.intp]) -> Fraction:
        width = len(self.right)
        return Fraction(
            sum(
                self.left[i // width] * self.right[i % width] for i in indices.tolist()
            ),
            self.denominator,
        )


def forecast_system(
    draw: Draw,
    minimum: Decimal,
    max_rows: int | None = DEFAULT_MAX_ROWS,
    min_row_difference: int = DEFAULT_MIN_ROW_DIFFERENCE,
) -> SystemForecast | None:
    """Select and forecast one System using the same ranked population."""
    _validate_settings(minimum, max_rows, min_row_difference)
    pricing = price_draw(draw)
    return (
        None
        if pricing is None
        else pricing.forecast(minimum, max_rows, min_row_difference)
    )


def _forecast_priced(
    pricing: PricedDraw, candidates: _RankedCandidates, rows: npt.NDArray[np.intp]
) -> SystemForecast:
    sales = pricing.sales
    if not len(rows):
        return SystemForecast(
            System((), len(candidates.ordered)),
            (),
            ExactForecast((), pricing.forecasts, sales),
        )
    neighborhoods = neighborhood_offsets(len(pricing.forecasts), 3)
    weights = _result_weights(pricing.forecasts)
    covered, counts = _tier_hits(
        rows, pricing.result_probability, neighborhoods, len(pricing.tier_values)
    )
    return SystemForecast(
        System(_row_picks(rows, len(pricing.forecasts)), len(candidates.ordered)),
        _system_tier_forecasts(rows, pricing, (covered, counts), sales, weights),
        ExactForecast(tuple(int(i) for i in rows), pricing.forecasts, sales),
        {
            upper: weights.mass(
                np.flatnonzero(
                    np.logical_or.reduce(
                        [
                            covered[13 - tier]
                            for tier in tiers
                            if 13 - tier < len(covered)
                        ],
                        initial=False,
                    )
                )
            )
            for upper, tiers in REPORT_RANGES.items()
        },
    )


def qualifies_profit(profit: Fraction, minimum: Decimal) -> bool:
    """Apply the exact Qualifying Row boundaries."""
    return profit > 0 and profit >= minimum


def select_system(
    draw: Draw,
    minimum: Decimal,
    *,
    max_rows: int | None = DEFAULT_MAX_ROWS,
    min_row_difference: int = DEFAULT_MIN_ROW_DIFFERENCE,
) -> System[SelectedRow] | None:
    """Scan qualifying Rows by descending floating-point profit.

    Only equal computed profits use 1, X, 2 order as a tie-breaker.

    Minimum must be finite and nonnegative. max_rows must be a positive integer
    or None (the default, meaning no limit). min_row_difference must be an
    integer from 1 through 13 inclusive and defaults to 3. Invalid settings
    raise ValueError.

    Stop at max_rows or when the qualifying population is exhausted, respecting
    pairwise Row Difference. qualifying_count describes the entire population
    before selection. Return None if sales, Odds, or svenskaFolket are missing.
    """
    _validate_settings(minimum, max_rows, min_row_difference)
    pricing = price_draw(draw)
    if pricing is None:
        return None
    candidates, indices = _select_priced(pricing, minimum, max_rows, min_row_difference)
    rows = _construct_rows(
        indices,
        pricing.values,
        pricing.forecasts,
        pricing.sales,
        candidates.exact_profits,
    )
    return System(rows, len(candidates.ordered))


def _validate_settings(
    minimum: Decimal, max_rows: int | None, min_row_difference: int
) -> None:
    validate_minimum(minimum)
    validate_max_rows(max_rows)
    validate_min_row_difference(min_row_difference)


def price_draw(draw: Draw) -> PricedDraw | None:
    """Price a Draw once for selection, forecasting and exact Row lookup."""
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    if draw.sales is None or any(
        match.outcome_probability is None or match.svenska_folket is None
        for match in matches
    ):
        return None
    public, probabilities = _selection_inputs(matches)
    result_probability, hits = _accumulate_probabilities(public, probabilities)
    values, tier_values = _price_tiers(result_probability, hits, public, draw.sales)
    forecasts = _zip_forecasts(public, probabilities)
    return PricedDraw(
        result_probability, hits, values, tier_values, forecasts, draw.sales
    )


def _select_priced(
    pricing: PricedDraw, minimum: Decimal, max_rows: int | None, min_row_difference: int
) -> tuple[_RankedCandidates, npt.NDArray[np.intp]]:
    _validate_settings(minimum, max_rows, min_row_difference)
    candidates = _rank_rows(
        pricing.values[0] - 1, minimum, pricing.forecasts, pricing.sales
    )
    indices = ranked_system_rows(
        candidates.ordered, len(pricing.forecasts), max_rows, min_row_difference
    )
    return candidates, indices


def _system_tier_forecasts(
    rows: npt.NDArray[np.intp],
    pricing: PricedDraw,
    hits: tuple[list[npt.NDArray[np.bool_]], list[float]],
    sales: Decimal,
    weights: _ResultWeights,
) -> tuple[TierForecast, ...]:
    tier_values = pricing.tier_values
    covered, counts = hits
    forecasts: list[TierForecast] = []
    for tier in range(10, 14):
        misses = 13 - tier
        if misses >= len(tier_values):
            forecasts.append(TierForecast(tier, Fraction(0), 0.0, 0.0))
            continue
        gross = float(np.sum(tier_values[misses][rows]))
        forecasts.append(
            TierForecast(
                tier,
                weights.mass(np.flatnonzero(covered[misses])),
                counts[misses],
                None if np.isnan(gross) else gross,
            )
        )
    return _exact_forecasts_near_half_cent(forecasts, rows, pricing.forecasts, sales)


def _result_weights(
    forecasts: list[MatchForecast],
) -> _ResultWeights:
    weights = []
    denominator = 1
    for match in forecasts:
        scale = lcm(*(probability.denominator for _, probability in match))
        denominator *= scale
        weights.append([int(probability * scale) for _, probability in match])
    middle = len(weights) // 2
    left = [prod(picks) for picks in product(*weights[:middle])]
    right = [prod(picks) for picks in product(*weights[middle:])]
    return _ResultWeights(left, right, denominator)


def _exact_forecasts_near_half_cent(
    forecasts: list[TierForecast],
    rows: npt.NDArray[np.intp],
    match_forecasts: list[MatchForecast],
    sales: Decimal,
) -> tuple[TierForecast, ...]:
    exact_tiers = {
        forecast.correct
        for forecast in forecasts
        if forecast.gross is not None and _near_half_cent(float(forecast.gross))
    }
    for upper in (13, 12):
        included = [f for f in forecasts if f.correct in REPORT_RANGES[upper]]
        if not all(f.gross is not None for f in included):
            continue
        gross = sum(float(f.gross) for f in included if f.gross is not None)
        if _near_half_cent(gross) or (
            len(rows) > 0 and _near_half_cent(gross / len(rows) * 100)
        ):
            exact_tiers.update(f.correct for f in included)
    return tuple(
        forecast._replace(
            gross=sum(
                (
                    _exact_signature_tier(
                        _row_signature(int(row), match_forecasts),
                        sales,
                        13 - forecast.correct,
                    )
                    for row in rows
                ),
                start=Fraction(0),
            )
        )
        if forecast.correct in exact_tiers
        else forecast
        for forecast in forecasts
    )


def _tier_hits(
    rows: npt.NDArray[np.intp],
    probability: FloatArray,
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]],
    tier_count: int,
) -> tuple[list[npt.NDArray[np.bool_]], list[float]]:
    flat_probability = probability.ravel()
    covered = [np.zeros(flat_probability.size, dtype=bool) for _ in range(tier_count)]
    counts = [0.0] * tier_count
    for row in rows:
        results = neighborhood_results(int(row), neighborhoods[0], probability.ndim)
        for misses, tier_covered in enumerate(covered):
            tier_results = results[neighborhoods[1] == misses]
            tier_covered[tier_results] = True
            counts[misses] += float(np.sum(flat_probability[tier_results]))
    return covered, counts


def _selection_inputs(matches: list[Match]) -> tuple[list[Picks], list[Picks]]:
    public = []
    probabilities: list[Picks] = []
    for match in matches:
        shares = match.svenska_folket
        # price_draw rejects missing inputs before calling this helper.
        assert shares is not None  # noqa: S101  # pragma: no branch
        probability = match.outcome_probability
        assert probability is not None  # noqa: S101  # pragma: no branch
        public.append(
            tuple(Fraction(v) / 100 for v in (shares.one, shares.x, shares.two))
        )
        probabilities.append(probability.exact)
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
    sales: Decimal,
) -> tuple[tuple[FloatArray, FloatArray], list[FloatArray]]:
    gross = np.zeros_like(result_probability)
    full = np.zeros_like(result_probability)
    tiers = []
    for misses in range(min(3, result_probability.ndim) + 1):
        shell = _price_shell(result_probability, hits[misses], public, misses, sales)
        tiers.append(shell.ravel())
        if misses == 0:
            full = shell
        else:
            gross += shell
    return (gross.ravel(), full.ravel()), tiers


def _price_shell(
    result_probability: FloatArray,
    fraction: FloatArray,
    public: list[Picks],
    misses: int,
    sales: Decimal,
) -> FloatArray:
    prize = _tier_prizes(fraction, misses, public)
    pool = tier_pool(13 - misses, sales)
    capped = np.minimum(prize, float(pool)) if pool >= MINIMUM_PRIZE else prize * 0
    weighted = capped * result_probability
    weighted[(fraction == 0) & (result_probability > 0)] = np.nan
    return _shell(weighted, misses)


def _tier_prizes(
    fraction: FloatArray,
    misses: int,
    public: list[Picks],
) -> FloatArray:
    prize = np.zeros_like(fraction)
    np.divide(
        float(PRIZE_FUND_SHARE * TIER_SHARES[13 - misses]),
        fraction,
        out=prize,
        where=fraction > 0,
    )
    _apply_prize_floor(prize, public, misses)
    return prize


def _apply_prize_floor(prize: FloatArray, public: list[Picks], misses: int) -> None:
    # A rounding error at the floor changes an entire payout to zero.
    close = np.isclose(prize, MINIMUM_PRIZE, rtol=1e-12, atol=0)
    prize[prize < MINIMUM_PRIZE] = 0
    for index in np.argwhere(close):
        picks = tuple(index)
        shares = tuple(row[i] for row, i in zip(public, picks, strict=True))
        prize[picks] = float(
            uncapped_tier_prize(_hit_fraction(shares, misses), 13 - misses)
        )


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


def _rank_rows(
    profit: FloatArray,
    minimum: Decimal,
    forecasts: list[MatchForecast],
    sales: Decimal,
) -> _RankedCandidates:
    eligible, exact_profits = _qualify_rows(profit, minimum, forecasts, sales)
    ordered = np.flatnonzero(eligible)
    ordered = ordered[np.argsort(-profit[ordered], kind="stable")]
    return _RankedCandidates(ordered, exact_profits)


def _qualify_rows(
    profit: FloatArray,
    minimum: Decimal,
    forecasts: list[MatchForecast],
    sales: Decimal,
) -> tuple[npt.NDArray[np.bool_], dict[int, Fraction]]:
    exact_profits: dict[int, Fraction] = {}
    eligible = (profit > 0) & (profit >= float(minimum))
    # This window only selects candidates for exact re-evaluation; it does not
    # relax either qualification boundary.
    close = np.isfinite(profit) & (
        np.isclose(profit, 0, rtol=0, atol=_QUALIFICATION_TOLERANCE)
        | np.isclose(profit, float(minimum), rtol=1e-12, atol=1e-12)
    )
    for index in np.flatnonzero(close):
        exact = _exact_profit(int(index), forecasts, sales)
        eligible[index] = qualifies_profit(exact, minimum)
        if eligible[index]:
            exact_profits[int(index)] = exact
    return eligible, exact_profits


def _zip_forecasts(
    public: list[Picks], probabilities: list[Picks]
) -> list[MatchForecast]:
    return [
        tuple(zip(s, p, strict=True))
        for s, p in zip(public, probabilities, strict=True)
    ]


def _exact_profit(
    index: int, forecasts: list[MatchForecast], sales: Decimal
) -> Fraction:
    return _exact_signature_gross(_row_signature(index, forecasts), sales) - 1


def _row_signature(
    index: int, forecasts: list[MatchForecast]
) -> tuple[MatchForecast, ...]:
    # Put the chosen pick first so equivalent Rows share a cached valuation.
    picks = np.unravel_index(index, (3,) * len(forecasts))
    signature = tuple(
        sorted(
            (pairs[pick], *sorted(pairs[i] for i in range(3) if i != pick))
            for pick, pairs in zip(picks, forecasts, strict=True)
        )
    )
    return signature


@lru_cache(maxsize=4096)
def _exact_signature_gross(
    signature: tuple[MatchForecast, ...], sales: Decimal
) -> Fraction:
    # Only finite candidates reach this point: unpriceable Rows are already NaN.
    return sum(
        (
            _exact_signature_tier(signature, sales, misses)
            for misses in range(1, min(3, len(signature)) + 1)
        ),
        start=Fraction(0),
    )


@lru_cache(maxsize=16384)
def _exact_signature_tier(
    signature: tuple[MatchForecast, ...], sales: Decimal, misses: int
) -> Fraction:
    gross = Fraction(0)
    for axes in combinations(range(len(signature)), misses):
        for choices in product((1, 2), repeat=misses):
            result = [match[0] for match in signature]
            for axis, choice in zip(axes, choices, strict=True):
                result[axis] = signature[axis][choice]
            probability = prod((p for _, p in result), start=Fraction(1))
            if probability:
                prize = _exact_prize(tuple(s for s, _ in result), misses, sales)
                gross += probability * prize
    return gross


def _exact_prize(shares: Picks, misses: int, sales: Decimal) -> Fraction:
    return tier_prize(_hit_fraction(shares, misses), 13 - misses, sales)


def _hit_fraction(shares: Picks, misses: int) -> Fraction:
    hits = [Fraction(1)] + [Fraction(0) for _ in range(misses)]
    for share in shares:
        for m in range(misses, -1, -1):
            hits[m] = hits[m] * share + (hits[m - 1] * (1 - share) if m else 0)
    return hits[misses]


def _construct_rows(
    ordered: npt.NDArray[np.intp],
    contributions: tuple[FloatArray, FloatArray],
    forecasts: list[MatchForecast],
    sales: Decimal,
    exact_profits: dict[int, Fraction],
) -> tuple[SelectedRow, ...]:
    gross, full = contributions
    profit = gross - 1
    rows = []
    for index, picks in zip(ordered, _row_picks(ordered, len(forecasts)), strict=True):
        rows.append(
            SelectedRow(
                picks,
                _display_profit(
                    float(profit[index]), int(index), forecasts, sales, exact_profits
                ),
                _display_valuation(
                    float(gross[index] + full[index]), int(index), forecasts, sales
                ),
            )
        )
    return tuple(rows)


def _row_picks(rows: npt.NDArray[np.intp], match_count: int) -> tuple[str, ...]:
    return tuple(
        "".join(
            "1X2"[int(digit)]
            for digit in np.unravel_index(int(row), (3,) * match_count)
        )
        for row in rows
    )


def _display_profit(
    value: float,
    index: int,
    forecasts: list[MatchForecast],
    sales: Decimal,
    exact_profits: dict[int, Fraction],
) -> float | Fraction:
    if index in exact_profits:
        return exact_profits[index]
    return _exact_profit(index, forecasts, sales) if _near_half_cent(value) else value


def _display_valuation(
    value: float, index: int, forecasts: list[MatchForecast], sales: Decimal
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
        probability * _exact_prize(tuple(s for s, _ in result), 0, sales)
        if probability
        else Fraction(0)
    )
    return _exact_profit(index, forecasts, sales) + 1 + full


def _near_half_integer(value: float) -> bool:
    tolerance = 1e-10 + abs(value) * np.finfo(float).eps * 16
    return bool(np.isclose(value % 1, 0.5, rtol=0, atol=tolerance))


def _near_half_cent(value: float) -> bool:
    cents = value * 100
    tolerance = 1e-10 + abs(cents) * np.finfo(float).eps * 16
    return bool(np.isclose(cents % 1, 0.5, rtol=0, atol=tolerance))
