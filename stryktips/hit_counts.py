"""Exact independent hit-count distributions."""

from fractions import Fraction


def hit_weights(probabilities: list[Fraction]) -> tuple[list[int], int]:
    """Return integer weights and the certain-hit offset."""
    weights = [1]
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
