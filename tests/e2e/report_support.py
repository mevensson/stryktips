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

# Literal report expectations for recorded Draws.
DRAWS_4881_TO_4884_REPORT = [
    "eligible: 47, excluded: 0, predictions: 141",
    "bins: 5, target precision: 2.00σ, achieved precision: 0.66σ",
    "The Period cannot support five bins at the requested precision.",
    "Showing five bins at the best achievable precision.",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)"
    " | Corrected 95% PI",
    "0-22%   |          32 |          16.9% |    12.5% |  -4.4 pp | -0.70 |    0.82"
    " | 3.1%–34.4%",
    "22-30%  |          50 |          26.2% |    32.0% |  +5.8 pp | +1.04 |    0.69"
    " | 12.0%–40.0%",
    "30-41%  |          21 |          35.2% |    42.9% |  +7.6 pp | +1.13 |    0.77"
    " | 19.0%–52.4%",
    "41-57%  |          21 |          48.2% |    42.9% |  -5.3 pp | -0.49 |    0.66"
    " | 19.0%–76.2%",
    "57-100% |          17 |          64.7% |    52.9% | -11.8 pp | -1.02 |    0.67"
    " | 35.3%–94.1%",
    "",
    "Weighted mean absolute gap: 6.4 pp",
    "Largest absolute gap: 11.8 pp",
    "Significant bins: 0 of 5",
    "* Observed frequency outside the corrected 95% prediction interval.",
]

DRAW_4900_REPORT = [
    "eligible: 13, excluded: 0, predictions: 39",
    "bins: 5, target precision: 2.00σ, achieved precision: 0.40σ",
    "The Period cannot support five bins at the requested precision.",
    "Showing five bins at the best achievable precision.",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)"
    " | Corrected 95% PI",
    "0-23%   |           8 |          17.5% |    25.0% |  +7.5 pp | +0.59 |    0.43"
    " | 0.0%–50.0%",
    "23-33%  |          15 |          27.6% |    26.7% |  -0.9 pp | -0.09 |    0.45"
    " | 6.7%–53.3%",
    "33-44%  |           9 |          38.1% |    44.4% |  +6.4 pp | +0.50 |    0.40"
    " | 11.1%–66.7%",
    "44-63%  |           6 |          54.0% |    50.0% |  -4.0 pp | -0.20 |    0.44"
    " | 0.0%–100.0%",
    "63-100% |           1 |          79.2% |     0.0% | -79.2 pp | -1.95 |    0.40"
    " | 0.0%–100.0%",
    "",
    "Weighted mean absolute gap: 6.0 pp",
    "Largest absolute gap: 79.2 pp",
    "Significant bins: 0 of 5",
    "* Observed frequency outside the corrected 95% prediction interval.",
]

DRAW_4880_REPORT = [
    "eligible: 13, excluded: 0, predictions: 39",
    "bins: 5, target precision: 2.00σ, achieved precision: 0.40σ",
    "The Period cannot support five bins at the requested precision.",
    "Showing five bins at the best achievable precision.",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)"
    " | Corrected 95% PI",
    "0-14%   |           2 |           6.8% |     0.0% |  -6.8 pp | -0.40 |    0.40"
    " | 0.0%–50.0%",
    "14-28%  |          10 |          23.0% |    30.0% |  +7.0 pp | +0.60 |    0.43"
    " | 0.0%–50.0%",
    "28-38%  |          16 |          31.2% |    31.2% |  +0.0 pp | +0.00 |    0.43"
    " | 12.5%–50.0%",
    "38-57%  |           9 |          45.0% |    44.4% |  -0.6 pp | -0.04 |    0.43"
    " | 11.1%–88.9%",
    "57-100% |           2 |          75.5% |    50.0% | -25.5 pp | -0.87 |    0.63"
    " | 0.0%–100.0%",
    "",
    "Weighted mean absolute gap: 3.6 pp",
    "Largest absolute gap: 25.5 pp",
    "Significant bins: 0 of 5",
    "* Observed frequency outside the corrected 95% prediction interval.",
]

DRAW_4881_REPORT = [
    "eligible: 13, excluded: 0, predictions: 39",
    "bins: 5, target precision: 2.00σ, achieved precision: 0.31σ",
    "The Period cannot support five bins at the requested precision.",
    "Showing five bins at the best achievable precision.",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)"
    " | Corrected 95% PI",
    "0-24%   |          10 |          18.7% |    10.0% |  -8.7 pp | -0.78 |    0.48"
    " | 0.0%–50.0%",
    "24-31%  |          13 |          27.3% |    38.5% | +11.1 pp | +1.08 |    0.32"
    " | 0.0%–53.8%",
    "31-41%  |           6 |          35.7% |    33.3% |  -2.3 pp | -0.21 |    0.42"
    " | 16.7%–50.0%",
    "41-56%  |           6 |          48.3% |    33.3% | -15.0 pp | -0.74 |    0.36"
    " | 0.0%–100.0%",
    "56-100% |           4 |          63.5% |    75.0% | +11.5 pp | +0.48 |    0.31"
    " | 0.0%–100.0%",
    "",
    "Weighted mean absolute gap: 9.8 pp",
    "Largest absolute gap: 15.0 pp",
    "Significant bins: 0 of 5",
    "* Observed frequency outside the corrected 95% prediction interval.",
]

DRAWS_4880_TO_4881_REPORT = [
    "eligible: 26, excluded: 0, predictions: 78",
    "bins: 5, target precision: 2.00σ, achieved precision: 0.51σ",
    "The Period cannot support five bins at the requested precision.",
    "Showing five bins at the best achievable precision.",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)"
    " | Corrected 95% PI",
    "0-23%   |          15 |          17.1% |    20.0% |  +2.9 pp | +0.33 |    0.68"
    " | 0.0%–40.0%",
    "23-31%  |          31 |          27.4% |    29.0% |  +1.6 pp | +0.24 |    0.53"
    " | 9.7%–45.2%",
    "31-40%  |          11 |          35.5% |    27.3% |  -8.2 pp | -1.01 |    0.55"
    " | 9.1%–45.5%",
    "40-57%  |          15 |          46.5% |    46.7% |  +0.2 pp | +0.01 |    0.51"
    " | 13.3%–80.0%",
    "57-100% |           6 |          67.5% |    66.7% |  -0.9 pp | -0.05 |    0.56"
    " | 16.7%–100.0%",
    "",
    "Weighted mean absolute gap: 2.5 pp",
    "Largest absolute gap: 8.2 pp",
    "Significant bins: 0 of 5",
    "* Observed frequency outside the corrected 95% prediction interval.",
]

DRAWS_4881_TO_4883_REPORT = [
    "eligible: 34, excluded: 0, predictions: 102",
    "bins: 5, target precision: 2.00σ, achieved precision: 0.57σ",
    "The Period cannot support five bins at the requested precision.",
    "Showing five bins at the best achievable precision.",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)"
    " | Corrected 95% PI",
    "0-20%   |          20 |          15.5% |    10.0% |  -5.5 pp | -0.71 |    0.60"
    " | 0.0%–35.0%",
    "20-28%  |          32 |          24.1% |    34.4% | +10.3 pp | +1.50 |    0.57"
    " | 6.2%–43.8%",
    "28-41%  |          21 |          32.6% |    38.1% |  +5.5 pp | +0.83 |    0.69"
    " | 14.3%–47.6%",
    "41-56%  |          15 |          48.4% |    33.3% | -15.0 pp | -1.17 |    0.57"
    " | 13.3%–80.0%",
    "56-100% |          14 |          65.1% |    57.1% |  -7.9 pp | -0.63 |    0.72"
    " | 28.6%–92.9%",
    "",
    "Weighted mean absolute gap: 8.7 pp",
    "Largest absolute gap: 15.0 pp",
    "Significant bins: 0 of 5",
    "* Observed frequency outside the corrected 95% prediction interval.",
]

DRAWS_4882_TO_4883_REPORT = [
    "eligible: 21, excluded: 0, predictions: 63",
    "bins: 5, target precision: 2.00σ, achieved precision: 0.49σ",
    "The Period cannot support five bins at the requested precision.",
    "Showing five bins at the best achievable precision.",
    "",
    "Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)"
    " | Corrected 95% PI",
    "0-20%   |          14 |          14.9% |     7.1% |  -7.8 pp | -0.86 |    0.56"
    " | 0.0%–42.9%",
    "20-29%  |          23 |          24.4% |    39.1% | +14.7 pp | +1.80 |    0.54"
    " | 4.3%–47.8%",
    "29-42%  |           9 |          35.6% |    44.4% |  +8.9 pp | +0.80 |    0.58"
    " | 11.1%–55.6%",
    "42-62%  |          12 |          54.2% |    25.0% | -29.2 pp | -2.04 |    0.55"
    " | 16.7%–91.7%",
    "62-100% |           5 |          71.8% |    80.0% |  +8.2 pp | +0.41 |    0.49"
    " | 20.0%–100.0%",
    "",
    "Weighted mean absolute gap: 14.6 pp",
    "Largest absolute gap: 29.2 pp",
    "Significant bins: 0 of 5",
    "* Observed frequency outside the corrected 95% prediction interval.",
]


def inject_clock(today: date) -> None:
    """Fix the clock while keeping the API adapter wired to recorded responses."""
    flexmock(
        stryktips_core,
        create_dependencies=lambda: create_dependencies(clock=lambda: today),
    )
