"""Evaluate and select Rows using result-weighted exact Hamming shells."""

import heapq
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
from stryktips.prize_constants import MINIMUM_PRIZE, PRIZE_FUND_SHARE, TIER_SHARES
from stryktips.prize_model import tier_pool, tier_prize, uncapped_tier_prize

FloatArray = npt.NDArray[np.float64]
type Picks = tuple[Fraction, ...]
type MatchForecast = tuple[tuple[Fraction, Fraction], ...]

_QUALIFICATION_TOLERANCE = 1e-12
_MAX_NEIGHBOR_DIFFERENCE = 4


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
class Selection:
    rows: tuple[SelectedRow, ...]
    qualifying_count: int
    requested: int
    tier_forecasts: tuple[TierForecast, ...] = ()


@dataclass(frozen=True)
class System:
    rows: tuple[SelectedRow, ...]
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
    cost: Decimal,
    inputs: list[tuple[ExactForecast, tuple[int, ...]]],
) -> Fraction:
    """Re-evaluate a combined forecast only near a display rounding boundary."""
    gross = float(forecast)
    if not (
        _near_half_cent(gross) or (cost and _near_half_cent(gross / float(cost) * 100))
    ):
        return forecast
    return sum(
        (exact.tier(correct) for exact, tiers in inputs for correct in tiers),
        Fraction(0),
    )


@dataclass(frozen=True)
class SystemComparison:
    profit: Selection
    greedy: Selection
    profit_probability: Fraction
    greedy_probability: Fraction
    profit_exact: ExactForecast
    greedy_exact: ExactForecast


@dataclass(frozen=True)
class _RankedCandidates:
    ordered: npt.NDArray[np.intp]
    exact_profits: dict[int, Fraction]


@dataclass(frozen=True)
class _PricingAndRanking:
    result_probability: FloatArray
    hits: list[FloatArray]
    values: tuple[FloatArray, FloatArray]
    tier_values: list[FloatArray]
    forecasts: list[MatchForecast]
    candidates: _RankedCandidates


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


@dataclass(frozen=True)
class _GreedyInputs:
    probability: FloatArray
    masks: list[npt.NDArray[np.bool_]]
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]]
    forecasts: list[MatchForecast]
    sales: Decimal
    weights: _ResultWeights


def compare_systems(
    draw: Draw, minimum: Decimal, count: int
) -> SystemComparison | Selection | None:
    """Compare equal-sized Systems using the same qualifying population."""
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    if (
        any(match.outcome_probability is None for match in matches)
        or draw.sales is None
    ):
        return None
    pricing, public = _prepare_forecast(matches, draw.sales, minimum, count)
    if len(pricing.candidates.ordered) < count:
        return Selection((), len(pricing.candidates.ordered), count)
    return _compare_priced_systems(pricing, public, draw.sales, count)


def _compare_priced_systems(
    pricing: _PricingAndRanking, public: list[Picks], sales: Decimal, count: int
) -> SystemComparison:
    masks, bounds = _payout_coverage(pricing, public, sales)
    neighborhoods = _neighborhood_offsets(len(public))
    weights = _result_weights(pricing.forecasts)
    greedy, greedy_covered = _greedy_rows(
        pricing.candidates.ordered,
        bounds.ravel(),
        _GreedyInputs(
            pricing.result_probability.ravel(),
            masks,
            neighborhoods,
            pricing.forecasts,
            sales,
            weights,
        ),
        count,
    )
    profit_indices = pricing.candidates.ordered[:count]
    profit_probability = _system_probability(
        profit_indices,
        pricing.result_probability.ravel(),
        masks,
        neighborhoods,
        weights,
    )
    greedy_probability = weights.mass(np.flatnonzero(greedy_covered))
    return SystemComparison(
        _assemble_system(profit_indices, pricing, sales, neighborhoods, weights),
        _assemble_system(greedy, pricing, sales, neighborhoods, weights),
        profit_probability,
        greedy_probability,
        ExactForecast(tuple(int(i) for i in profit_indices), pricing.forecasts, sales),
        ExactForecast(tuple(int(i) for i in greedy), pricing.forecasts, sales),
    )


def _payout_coverage(
    pricing: _PricingAndRanking, public: list[Picks], sales: Decimal
) -> tuple[list[npt.NDArray[np.bool_]], FloatArray]:
    masks = []
    bounds = np.zeros_like(pricing.result_probability)
    for misses in range(min(3, len(public)) + 1):
        prizes = _tier_prizes(pricing.hits[misses], misses, public)
        mask = (prizes > 0) & (tier_pool(13 - misses, sales) >= MINIMUM_PRIZE)
        masks.append(mask.ravel())
        bounds += _shell(pricing.result_probability * mask, misses)
    return masks, bounds


def _assemble_system(
    rows: npt.NDArray[np.intp],
    pricing: _PricingAndRanking,
    sales: Decimal,
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]],
    weights: _ResultWeights,
) -> Selection:
    return Selection(
        _construct_rows(
            rows,
            pricing.values,
            pricing.forecasts,
            sales,
            pricing.candidates.exact_profits,
        ),
        len(pricing.candidates.ordered),
        len(rows),
        _system_tier_forecasts(rows, pricing, neighborhoods, sales, weights),
    )


def select_system(
    draw: Draw,
    minimum: Decimal,
    *,
    max_rows: int | None = None,
    min_row_difference: int = 3,
) -> System | None:
    """Scan qualifying Rows in profit order, respecting pairwise Row Difference.

    Stop at max_rows, if given, or when the qualifying population is exhausted.
    qualifying_count always describes the entire population before selection.
    Return None when the Draw lacks the inputs needed for selection.
    """
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    if draw.sales is None or any(
        match.outcome_probability is None or match.svenska_folket is None
        for match in matches
    ):
        return None
    pricing, _ = _prepare_forecast(matches, draw.sales, minimum, None)
    rows = _construct_rows(
        _ranked_system_rows(
            pricing.candidates.ordered, len(matches), max_rows, min_row_difference
        ),
        pricing.values,
        pricing.forecasts,
        draw.sales,
        pricing.candidates.exact_profits,
    )
    return System(rows, len(pricing.candidates.ordered))


def _ranked_system_rows(
    ordered: npt.NDArray[np.intp],
    match_count: int,
    max_rows: int | None,
    min_row_difference: int,
) -> npt.NDArray[np.intp]:
    if min_row_difference == 1:
        return ordered[:max_rows]
    if max_rows is not None and max_rows <= 0:
        return ordered[:0]
    if min_row_difference <= _MAX_NEIGHBOR_DIFFERENCE:
        return _select_by_neighbors(ordered, match_count, max_rows, min_row_difference)
    return _select_by_filtering(ordered, match_count, max_rows, min_row_difference)


def _select_by_neighbors(  # noqa: PLR0915
    ordered: npt.NDArray[np.intp],
    match_count: int,
    max_rows: int | None,
    min_row_difference: int,
) -> npt.NDArray[np.intp]:
    offsets, distances = _neighborhood_offsets(match_count)
    nearby = (offsets[distances < min_row_difference], distances)
    forbidden = np.zeros(3**match_count, dtype=bool)
    selected = []
    for index in ordered:
        if forbidden[index]:
            continue
        selected.append(index)
        if max_rows is not None and len(selected) >= max_rows:
            break
        neighbors = _neighborhood_results(int(index), nearby, match_count)
        forbidden[neighbors] = True
    return np.asarray(selected, dtype=np.intp)


def _select_by_filtering(  # noqa: PLR0915
    ordered: npt.NDArray[np.intp],
    match_count: int,
    max_rows: int | None,
    min_row_difference: int,
) -> npt.NDArray[np.intp]:
    remaining = ordered
    selected = []
    powers = 3 ** np.arange(match_count)
    while len(remaining):
        index = remaining[0]
        selected.append(index)
        if max_rows is not None and len(selected) >= max_rows:
            break
        remaining = remaining[1:]
        distance = np.zeros(len(remaining), dtype=np.int8)
        for power in powers:
            distance += (remaining // power % 3) != (index // power % 3)
        remaining = remaining[distance >= min_row_difference]
    return np.asarray(selected, dtype=np.intp)


def select_rows(draw: Draw, minimum: Decimal, count: int) -> Selection | None:
    """Rank in 1, X, 2 order; missing Odds prevent selection."""
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    if any(match.outcome_probability is None for match in matches):
        return None
    if draw.sales is None:
        _selection_inputs(matches)
        return None
    pricing, _ = _prepare_forecast(matches, draw.sales, minimum, count)
    if len(pricing.candidates.ordered) < count:
        return Selection((), len(pricing.candidates.ordered), count)
    return Selection(
        _construct_rows(
            pricing.candidates.ordered[:count],
            pricing.values,
            pricing.forecasts,
            draw.sales,
            pricing.candidates.exact_profits,
        ),
        len(pricing.candidates.ordered),
        count,
    )


def _prepare_forecast(
    matches: list[Match],
    sales: Decimal,
    minimum: Decimal,
    count: int | None,
) -> tuple[_PricingAndRanking, list[Picks]]:
    # A None count ranks the full population; otherwise only the requested
    # prefix needs exact tie resolution.
    public, probabilities = _selection_inputs(matches)
    result_probability, hits = _accumulate_probabilities(public, probabilities)
    values, tier_values = _price_tiers(result_probability, hits, public, sales)
    forecasts = _zip_forecasts(public, probabilities)
    ordered = _rank_exact_rows(values[0] - 1, minimum, forecasts, count, sales)
    return (
        _PricingAndRanking(
            result_probability, hits, values, tier_values, forecasts, ordered
        ),
        public,
    )


def _system_tier_forecasts(
    rows: npt.NDArray[np.intp],
    pricing: _PricingAndRanking,
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]],
    sales: Decimal,
    weights: _ResultWeights,
) -> tuple[TierForecast, ...]:
    probability = pricing.result_probability
    tier_values = pricing.tier_values
    covered, counts = _tier_hits(rows, probability, neighborhoods, len(tier_values))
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
    for lower, upper in ((10, 13), (10, 12)):
        included = [f for f in forecasts if lower <= f.correct <= upper]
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
        results = _neighborhood_results(int(row), neighborhoods, probability.ndim)
        for misses, tier_covered in enumerate(covered):
            tier_results = results[neighborhoods[1] == misses]
            tier_covered[tier_results] = True
            counts[misses] += float(np.sum(flat_probability[tier_results]))
    return covered, counts


def _neighborhood_offsets(n: int) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]]:
    offsets = []
    distances = []
    for distance in range(min(3, n) + 1):
        for axes in combinations(range(n), distance):
            for choices in product((1, 2), repeat=distance):
                digits = [0] * n
                for axis, choice in zip(axes, choices, strict=True):
                    digits[axis] = choice
                offsets.append(digits)
                distances.append(distance)
    return np.asarray(offsets, dtype=np.intp), np.asarray(distances, dtype=np.intp)


def _paying_results(
    index: int,
    masks: list[npt.NDArray[np.bool_]],
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]],
    n: int,
) -> npt.NDArray[np.intp]:
    distances = neighborhoods[1]
    indices = _neighborhood_results(index, neighborhoods, n)
    paying = np.zeros(len(indices), dtype=bool)
    for distance, mask in enumerate(masks):
        positions = distances == distance
        paying[positions] = mask[indices[positions]]
    return indices[paying]


def _neighborhood_results(
    index: int,
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]],
    n: int,
) -> npt.NDArray[np.intp]:
    offsets, _ = neighborhoods
    digits = np.asarray(np.unravel_index(index, (3,) * n))
    return ((offsets + digits) % 3) @ (3 ** np.arange(n - 1, -1, -1))


def _system_probability(
    indices: npt.NDArray[np.intp],
    probability: FloatArray,
    masks: list[npt.NDArray[np.bool_]],
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]],
    weights: _ResultWeights,
) -> Fraction:
    covered = np.zeros(len(probability), dtype=bool)
    for index in indices:
        covered[
            _paying_results(int(index), masks, neighborhoods, neighborhoods[0].shape[1])
        ] = True
    return weights.mass(np.flatnonzero(covered))


def _greedy_rows(
    ordered: npt.NDArray[np.intp],
    bounds: FloatArray,
    inputs: _GreedyInputs,
    count: int,
) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.bool_]]:
    heap = [(-float(bounds[i]), int(i), -1) for i in ordered]
    heapq.heapify(heap)
    covered = np.zeros(len(inputs.probability), dtype=bool)
    selected = []
    for round_number in range(count):
        winner = _next_greedy_row(heap, round_number, covered, inputs)
        selected.append(winner)
        covered[
            _paying_results(
                winner, inputs.masks, inputs.neighborhoods, len(inputs.forecasts)
            )
        ] = True
    return np.asarray(selected, dtype=np.intp), covered


def _next_greedy_row(
    heap: list[tuple[float, int, int]],
    round_number: int,
    covered: npt.NDArray[np.bool_],
    inputs: _GreedyInputs,
) -> int:
    contenders = _greedy_contenders(heap, round_number, covered, inputs)
    # Close floating-point gains require exact arithmetic before tie breaks.
    if len(contenders) == 1:
        winner = contenders[0][1]
    else:
        winner = max(
            (index for _, index in contenders),
            key=lambda i: (
                _exact_gain(
                    i, covered, inputs.masks, inputs.neighborhoods, inputs.weights
                ),
                _exact_profit(i, inputs.forecasts, inputs.sales),
                -i,
            ),
        )
    for gain, index in contenders:
        if index != winner:
            heapq.heappush(heap, (-gain, index, round_number))
    return winner


def _greedy_contenders(  # noqa: PLR0915
    heap: list[tuple[float, int, int]],
    round_number: int,
    covered: npt.NDArray[np.bool_],
    inputs: _GreedyInputs,
) -> list[tuple[float, int]]:
    contenders = []
    best = -1.0
    while heap:
        negative, index, stamp = heapq.heappop(heap)
        bound = -negative
        if (
            best >= 0
            and bound < best
            and not np.isclose(bound, best, rtol=1e-12, atol=1e-18)
        ):
            heapq.heappush(heap, (negative, index, stamp))
            break
        if stamp != round_number:
            results = _paying_results(
                index, inputs.masks, inputs.neighborhoods, len(inputs.forecasts)
            )
            gain = float(np.sum(inputs.probability[results[~covered[results]]]))
            heapq.heappush(heap, (-gain, index, round_number))
            continue
        best = max(best, bound)
        contenders.append((bound, index))
    return contenders


def _exact_gain(
    index: int,
    covered: npt.NDArray[np.bool_],
    masks: list[npt.NDArray[np.bool_]],
    neighborhoods: tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]],
    weights: _ResultWeights,
) -> Fraction:
    results = _paying_results(index, masks, neighborhoods, neighborhoods[0].shape[1])
    return weights.mass(results[~covered[results]])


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


def _rank_exact_rows(
    profit: FloatArray,
    minimum: Decimal,
    forecasts: list[MatchForecast],
    count: int | None,
    sales: Decimal,
) -> _RankedCandidates:
    eligible, exact_profits = _qualify_rows(profit, minimum, forecasts, sales)
    ordered = np.flatnonzero(eligible)
    if count is not None and len(ordered) < count:
        return _RankedCandidates(ordered, exact_profits)
    ordered = ordered[np.argsort(-profit[ordered], kind="stable")]
    _resolve_close_ranks(
        ordered, profit, forecasts, len(ordered) if count is None else count, sales
    )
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
        eligible[index] = exact > 0 and exact >= minimum
        profit[index] = float(exact)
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


def _resolve_close_ranks(
    ordered: npt.NDArray[np.intp],
    profit: FloatArray,
    forecasts: list[MatchForecast],
    count: int,
    sales: Decimal,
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
            ordered[start:end] = _exact_order(ordered[start:end], forecasts, sales)


def _exact_order(
    indices: npt.NDArray[np.intp], forecasts: list[MatchForecast], sales: Decimal
) -> npt.NDArray[np.intp]:
    match_codes = _match_codes(forecasts)
    digits = np.array(np.unravel_index(indices, (3,) * len(forecasts))).T
    signatures = np.sort(match_codes[np.arange(len(forecasts)), digits], axis=1)
    _, representatives, groups = np.unique(
        signatures, axis=0, return_index=True, return_inverse=True
    )
    exact = [_exact_profit(int(indices[i]), forecasts, sales) for i in representatives]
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
    for index in ordered:
        picks = "".join(
            "1X2"[int(digit)]
            for digit in np.unravel_index(int(index), (3,) * len(forecasts))
        )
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


def _near_half_cent(value: float) -> bool:
    cents = value * 100
    tolerance = 1e-10 + abs(cents) * np.finfo(float).eps * 16
    return bool(np.isclose(cents % 1, 0.5, rtol=0, atol=tolerance))
