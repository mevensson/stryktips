"""Request URLs, recorded report expectations, and clock setup for e2e tests."""

from datetime import date

from flexmock import flexmock

import stryktips.core as stryktips_core
from stryktips.core import create_dependencies

DRAW_URL = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/{n}"
DATEPICKER_URL = (
    "https://api.spela.svenskaspel.se/draw/1/results/datepicker/"
    "?product=stryktipset&year={year}&month={month}"
)

# Literal expectations shared by tests selecting the same fixture draws.
DRAWS_4881_TO_4884_REPORT = [
    "eligible: 47, excluded: 0, predictions: 141",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap",
    "0-10%   |           1 |           7.9% |   100.0% | +92.1 pp",
    "10-20%  |          24 |          16.1% |     8.3% |  -7.8 pp",
    "20-30%  |          57 |          25.5% |    29.8% |  +4.3 pp",
    "30-40%  |          19 |          34.7% |    36.8% |  +2.2 pp",
    "40-50%  |          14 |          43.9% |    50.0% |  +6.1 pp",
    "50-60%  |          14 |          55.2% |    35.7% | -19.5 pp",
    "60-70%  |           9 |          64.7% |    66.7% |  +2.0 pp",
    "70-80%  |           3 |          74.4% |    66.7% |  -7.8 pp",
    "",
    "Weighted mean absolute gap: 6.9 pp",
    "Largest absolute gap: 92.1 pp",
]

DRAW_4900_REPORT = [
    "eligible: 13, excluded: 0, predictions: 39",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)",
    "0-10%   |           1 |           7.8% |     0.0% |  -7.8 pp | -0.29 |    0.08",
    "10-20%  |           4 |          16.8% |    25.0% |  +8.2 pp | +0.44 |    0.17",
    "20-30%  |          15 |          25.5% |    33.3% |  +7.8 pp | +0.75 |    0.43",
    "30-40%  |          10 |          35.6% |    30.0% |  -5.6 pp | -0.51 |    0.39",
    "40-50%  |           3 |          42.3% |    33.3% |  -8.9 pp | -0.31 |    0.08",
    "50-60%  |           5 |          56.0% |    60.0% |  +4.0 pp | +0.18 |    0.18",
    "70-80%  |           1 |          79.2% |     0.0% | -79.2 pp | -1.95 |    0.02",
    "",
    "Weighted mean absolute gap: 8.7 pp",
    "Largest absolute gap: 79.2 pp",
]

DRAW_4880_REPORT = [
    "eligible: 13, excluded: 0, predictions: 39",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap",
    "0-10%   |           2 |           6.8% |     0.0% |  -6.8 pp",
    "10-20%  |           1 |          15.2% |   100.0% | +84.8 pp",
    "20-30%  |          18 |          26.5% |    22.2% |  -4.2 pp",
    "30-40%  |           8 |          34.6% |    37.5% |  +2.9 pp",
    "40-50%  |           6 |          43.3% |    50.0% |  +6.7 pp",
    "50-60%  |           2 |          53.7% |    50.0% |  -3.7 pp",
    "60-70%  |           1 |          64.6% |     0.0% | -64.6 pp",
    "80-90%  |           1 |          86.4% |   100.0% | +13.6 pp",
    "",
    "Weighted mean absolute gap: 8.3 pp",
    "Largest absolute gap: 84.8 pp",
]

DRAW_4881_REPORT = [
    "eligible: 13, excluded: 0, predictions: 39",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap",
    "10-20%  |           6 |          16.7% |    16.7% |  -0.0 pp",
    "20-30%  |          16 |          25.7% |    31.2% |  +5.6 pp",
    "30-40%  |           6 |          34.0% |    16.7% | -17.3 pp",
    "40-50%  |           4 |          43.2% |    25.0% | -18.2 pp",
    "50-60%  |           3 |          52.6% |    66.7% | +14.0 pp",
    "60-70%  |           4 |          63.5% |    75.0% | +11.5 pp",
    "",
    "Weighted mean absolute gap: 9.1 pp",
    "Largest absolute gap: 18.2 pp",
]

DRAWS_4880_TO_4881_REPORT = [
    "eligible: 26, excluded: 0, predictions: 78",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap",
    "0-10%   |           2 |           6.8% |     0.0% |  -6.8 pp",
    "10-20%  |           7 |          16.5% |    28.6% | +12.1 pp",
    "20-30%  |          34 |          26.1% |    26.5% |  +0.4 pp",
    "30-40%  |          14 |          34.4% |    28.6% |  -5.8 pp",
    "40-50%  |          10 |          43.2% |    40.0% |  -3.2 pp",
    "50-60%  |           5 |          53.0% |    60.0% |  +7.0 pp",
    "60-70%  |           5 |          63.8% |    60.0% |  -3.8 pp",
    "80-90%  |           1 |          86.4% |   100.0% | +13.6 pp",
    "",
    "Weighted mean absolute gap: 3.7 pp",
    "Largest absolute gap: 13.6 pp",
]


def inject_clock(today: date) -> None:
    """Fix the clock while keeping the API adapter wired to recorded responses."""
    flexmock(
        stryktips_core,
        create_dependencies=lambda: create_dependencies(clock=lambda: today),
    )
