"""Select ranked Row indices subject to pairwise Row Difference."""

from collections.abc import Iterator
from itertools import islice

import numpy as np
import numpy.typing as npt

from stryktips.neighborhood import neighborhood_offsets, neighborhood_results

_MAX_NEIGHBOR_DIFFERENCE = 4


def ranked_system_rows(
    ordered: npt.NDArray[np.intp],
    match_count: int,
    max_rows: int | None,
    min_row_difference: int,
) -> npt.NDArray[np.intp]:
    limit = len(ordered) if max_rows is None else min(max_rows, len(ordered))
    if min_row_difference == 1:
        return ordered[:limit]
    if min_row_difference <= _MAX_NEIGHBOR_DIFFERENCE:
        candidates = _select_by_neighbors(ordered, match_count, min_row_difference)
    else:
        candidates = _select_by_filtering(ordered, match_count, min_row_difference)
    return np.fromiter(islice(candidates, limit), dtype=np.intp)


def _select_by_neighbors(
    ordered: npt.NDArray[np.intp], match_count: int, min_row_difference: int
) -> Iterator[np.intp]:
    offsets, _ = neighborhood_offsets(match_count, min_row_difference - 1)
    forbidden = np.zeros(3**match_count, dtype=bool)
    for index in ordered:
        if not forbidden[index]:
            yield index
            forbidden[neighborhood_results(int(index), offsets, match_count)] = True


def _select_by_filtering(
    ordered: npt.NDArray[np.intp], match_count: int, min_row_difference: int
) -> Iterator[np.intp]:
    remaining = ordered
    powers = 3 ** np.arange(match_count)
    while len(remaining):
        index = remaining[0]
        yield index
        remaining = remaining[1:]
        distance = np.zeros(len(remaining), dtype=np.int8)
        for power in powers:
            distance += (remaining // power % 3) != (index // power % 3)
        remaining = remaining[distance >= min_row_difference]
