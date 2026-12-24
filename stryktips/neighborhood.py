"""Ternary Row neighborhoods up to a given Row Difference."""

from itertools import combinations, product

import numpy as np
import numpy.typing as npt


def neighborhood_offsets(
    n: int, radius: int
) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]]:
    offsets = []
    distances = []
    for distance in range(min(radius, n) + 1):
        for axes in combinations(range(n), distance):
            for choices in product((1, 2), repeat=distance):
                digits = [0] * n
                for axis, choice in zip(axes, choices, strict=True):
                    digits[axis] = choice
                offsets.append(digits)
                distances.append(distance)
    return np.asarray(offsets, dtype=np.intp), np.asarray(distances, dtype=np.intp)


def neighborhood_results(
    index: int,
    offsets: npt.NDArray[np.intp],
    n: int,
) -> npt.NDArray[np.intp]:
    digits = np.asarray(np.unravel_index(index, (3,) * n))
    return ((offsets + digits) % 3) @ (3 ** np.arange(n - 1, -1, -1))
