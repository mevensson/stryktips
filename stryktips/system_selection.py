"""Evaluate and select Rows using result-weighted exact Hamming shells."""

from dataclasses import dataclass
from decimal import Decimal

import numpy as np
import numpy.typing as npt

from stryktips.models import Draw
from stryktips.prize_constants import MINIMUM_PRIZE, PRIZE_FUND_SHARE, TIER_SHARES

FloatArray = npt.NDArray[np.float64]


@dataclass(frozen=True)
class SelectedRow:
    picks: str
    profit: float
    valuation: float | None
    above_pool: bool


@dataclass(frozen=True)
class Selection:
    rows: tuple[SelectedRow, ...]
    qualifying_count: int
    requested: int


def evaluate_rows(  # noqa: PLR0915 (the vectorized recurrence is kept together)
    public: list[tuple[float, float, float]],
    probabilities: list[tuple[float, float, float]],
    sales: float | None = None,
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Return 10–12 gross, 13 gross and above-pool 10–12 contributions.

    Arrays follow lexicographic 1, X, 2 order. NaN marks an unavailable
    contribution when a positive-probability result has a zero hit fraction.
    This boundary also accepts fewer Matches for small model examples.
    """
    n = len(public)
    shape = (3,) * n
    result_probability = np.ones(shape)
    hits = [np.ones(shape)] + [np.zeros(shape) for _ in range(3)]
    for axis, (shares, probs) in enumerate(zip(public, probabilities, strict=True)):
        axis_shape = [1] * n
        axis_shape[axis] = 3
        share = np.asarray(shares).reshape(axis_shape)
        result_probability *= np.asarray(probs).reshape(axis_shape)
        for misses in range(3, -1, -1):
            hits[misses] = hits[misses] * share + (
                hits[misses - 1] * (1 - share) if misses else 0
            )

    gross = np.zeros(shape)
    full = np.zeros(shape)
    above = np.zeros(shape)
    for misses in range(min(3, n) + 1):
        correct = 13 - misses
        fraction = hits[misses]
        prize = np.zeros(shape)
        np.divide(
            float(PRIZE_FUND_SHARE * TIER_SHARES[correct]),
            fraction,
            out=prize,
            where=fraction > 0,
        )
        prize[prize < MINIMUM_PRIZE] = 0
        unavailable = (fraction == 0) & (result_probability > 0)
        weighted = prize * result_probability
        shell = _shell(weighted, misses)
        missing = _shell(unavailable.astype(float), misses) > 0
        shell[missing] = np.nan
        if misses == 0:
            full = shell
        else:
            gross += shell
            if sales is not None:
                pool = sales * float(PRIZE_FUND_SHARE * TIER_SHARES[correct])
                above += _shell(np.where(prize > pool, weighted, 0), misses)
    return gross.ravel(), full.ravel(), above.ravel()


def _shell(values: FloatArray, distance: int) -> FloatArray:
    shells = [values.copy()] + [np.zeros_like(values) for _ in range(distance)]
    for axis in range(values.ndim):
        for d in range(distance, 0, -1):
            previous = shells[d - 1]
            # Positive sums avoid cancellation when one pick dominates.
            shells[d] += np.take(previous, [1, 2, 0], axis=axis)
            shells[d] += np.take(previous, [2, 0, 1], axis=axis)
    return shells[distance]


def select_rows(draw: Draw, minimum: Decimal, count: int) -> Selection | None:  # noqa: PLR0915 (selection pipeline)
    """Select qualifying Rows, or return None if outcome probabilities are missing."""
    matches = sorted(draw.matches, key=lambda match: match.event_number)
    if any(match.outcome_probability is None for match in matches):
        return None
    public = []
    probabilities = []
    for match in matches:
        if match.svenska_folket is None or match.outcome_probability is None:
            raise ValueError(
                "System selection requires public shares and probabilities"
            )
        shares = match.svenska_folket
        public.append(
            (float(shares.one / 100), float(shares.x / 100), float(shares.two / 100))
        )
        exact = match.outcome_probability.exact
        probabilities.append((float(exact[0]), float(exact[1]), float(exact[2])))
    gross, full, above = evaluate_rows(
        public, probabilities, float(draw.sales) if draw.sales is not None else None
    )
    profit = gross - 1
    eligible = np.flatnonzero((profit > 0) & (profit >= float(minimum)))
    ordered = eligible[np.argsort(-profit[eligible], kind="stable")]
    rows = []
    for index in ordered[:count]:
        picks = "".join(
            "1X2"[int(digit)]
            for digit in np.unravel_index(int(index), (3,) * len(matches))
        )
        valuation = gross[index] + full[index]
        rows.append(
            SelectedRow(
                picks,
                float(profit[index]),
                None if np.isnan(valuation) else float(valuation),
                bool(
                    above[index] > 0
                    and (
                        profit[index] - above[index] <= 0
                        or profit[index] - above[index] < float(minimum)
                    )
                ),
            )
        )
    return Selection(tuple(rows), len(eligible), count)


def format_selection(selection: Selection | None) -> str:
    """Render selection without changing its requested size or threshold."""
    if selection is None:
        return "System unavailable: missing usable Odds."
    if selection.qualifying_count < selection.requested:
        return (
            f"System unavailable: {selection.qualifying_count} qualifying Rows; "
            f"{selection.requested} requested."
        )
    lines = ["Selected Rows: expected profit from 10–12 (kr), RowValuation (kr)"]
    for number, row in enumerate(selection.rows, 1):
        valuation = "N/A" if row.valuation is None else f"{row.valuation:.2f}"
        lines.append(
            f"Row {number}: {row.picks} {row.profit:.2f} {valuation}"
            + (" *" if row.above_pool else "")
        )
    if any(row.above_pool for row in selection.rows):
        lines.append(
            "* Qualification depends on estimates above the available tier pool; "
            "not capped."
        )
    return "\n".join(lines)
