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
    "eligible: 47, excluded: 0",
    "0-10: 1 | 8% | 100% | 92%",
    "10-20: 24 | 16% | 8% | -8%",
    "20-30: 57 | 26% | 30% | 4%",
    "30-40: 19 | 35% | 37% | 2%",
    "40-50: 14 | 44% | 50% | 6%",
    "50-60: 14 | 55% | 36% | -19%",
    "60-70: 9 | 65% | 67% | 2%",
    "70-80: 3 | 74% | 67% | -7%",
]

DRAW_4900_REPORT = [
    "eligible: 13, excluded: 0, predictions: 39",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap",
    "0-10%   |           1 |           7.8% |     0.0% |  -7.8 pp",
    "10-20%  |           4 |          16.8% |    25.0% |  +8.2 pp",
    "20-30%  |          15 |          25.5% |    33.3% |  +7.8 pp",
    "30-40%  |          10 |          35.6% |    30.0% |  -5.6 pp",
    "40-50%  |           3 |          42.3% |    33.3% |  -8.9 pp",
    "50-60%  |           5 |          56.0% |    60.0% |  +4.0 pp",
    "70-80%  |           1 |          79.2% |     0.0% | -79.2 pp",
    "",
    "Weighted mean absolute gap: 8.7 pp",
    "Largest absolute gap: 79.2 pp",
]

DRAW_4880_REPORT = [
    "eligible: 13, excluded: 0",
    "0-10: 2 | 7% | 0% | -7%",
    "10-20: 1 | 15% | 100% | 85%",
    "20-30: 18 | 26% | 22% | -4%",
    "30-40: 8 | 35% | 38% | 3%",
    "40-50: 6 | 43% | 50% | 7%",
    "50-60: 2 | 54% | 50% | -4%",
    "60-70: 1 | 65% | 0% | -65%",
    "80-90: 1 | 86% | 100% | 14%",
]

DRAW_4881_REPORT = [
    "eligible: 13, excluded: 0",
    "10-20: 6 | 17% | 17% | 0%",
    "20-30: 16 | 26% | 31% | 5%",
    "30-40: 6 | 34% | 17% | -17%",
    "40-50: 4 | 43% | 25% | -18%",
    "50-60: 3 | 53% | 67% | 14%",
    "60-70: 4 | 64% | 75% | 11%",
]

DRAWS_4880_TO_4881_REPORT = [
    "eligible: 26, excluded: 0",
    "0-10: 2 | 7% | 0% | -7%",
    "10-20: 7 | 16% | 29% | 13%",
    "20-30: 34 | 26% | 26% | 0%",
    "30-40: 14 | 34% | 29% | -5%",
    "40-50: 10 | 43% | 40% | -3%",
    "50-60: 5 | 53% | 60% | 7%",
    "60-70: 5 | 64% | 60% | -4%",
    "80-90: 1 | 86% | 100% | 14%",
]


def inject_clock(today: date) -> None:
    """Fix the clock while keeping the API adapter wired to recorded responses."""
    flexmock(
        stryktips_core,
        create_dependencies=lambda: create_dependencies(clock=lambda: today),
    )
