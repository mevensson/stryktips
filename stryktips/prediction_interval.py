"""Exact corrected prediction intervals for independent Match hit counts."""

from bisect import bisect_left
from fractions import Fraction
from itertools import accumulate
from math import ceil

from stryktips.hit_counts import hit_weights


def prediction_interval(
    probabilities: list[Fraction], bin_count: int
) -> tuple[int, int]:
    """Return inclusive hit-count endpoints with Bonferroni-corrected tails."""
    weights, offset = hit_weights(probabilities)
    cumulative = list(accumulate(weights))
    total = cumulative[-1]
    # Each tail has probability 0.05 / (2k) = 1 / (40k).
    tail_weight = Fraction(total, 40 * bin_count)
    return (
        offset + bisect_left(cumulative, ceil(tail_weight)),
        offset + bisect_left(cumulative, ceil(total - tail_weight)),
    )
