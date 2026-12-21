"""Exact corrected prediction intervals for independent Match hit counts."""

from bisect import bisect_left
from fractions import Fraction
from itertools import accumulate
from math import ceil


def prediction_interval(
    probabilities: list[Fraction], bin_count: int
) -> tuple[int, int]:
    """Return inclusive hit-count endpoints with Bonferroni-corrected tails."""
    weights, offset = _hit_weights(probabilities)
    cumulative = list(accumulate(weights))
    total = cumulative[-1]
    # Each tail has probability 0.05 / (2k) = 1 / (40k).
    tail_weight = Fraction(total, 40 * bin_count)
    return (
        offset + bisect_left(cumulative, ceil(tail_weight)),
        offset + bisect_left(cumulative, ceil(total - tail_weight)),
    )


def _hit_weights(probabilities: list[Fraction]) -> tuple[list[int], int]:
    # Integer weights share the product of denominators, preserving exact ratios.
    weights = [1]
    # Certain hits shift every count; impossible hits do not affect it.
    offset = sum(probability == 1 for probability in probabilities)
    for probability in probabilities:
        numerator, denominator = probability.numerator, probability.denominator
        if numerator in (0, denominator):
            continue
        weights = _convolve(weights, numerator, denominator)
    return weights, offset


def _convolve(weights: list[int], numerator: int, denominator: int) -> list[int]:
    result = [0] * (len(weights) + 1)
    for hits, weight in enumerate(weights):
        result[hits] += weight * (denominator - numerator)
        result[hits + 1] += weight * numerator
    return result
