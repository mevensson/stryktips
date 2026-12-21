"""Unit tests for report probability bucket assignment."""

from decimal import Decimal

import pytest

from stryktips.models import Odds, OutcomeProbability
from stryktips.report import (
    bucket_index,
    format_aggregate_report,
)
from tests.builders import make_draw, make_match


@pytest.mark.parametrize(
    ("probability", "expected"),
    [
        (Decimal("0.0"), 0),
        (Decimal("0.49"), 4),
        (Decimal("0.50"), 5),
        (Decimal("0.75"), 7),
        (Decimal("0.99"), 9),
    ],
)
def test_bucket_index_assigns_to_low_high_decade_bucket(probability, expected):
    """Probability maps to the decade bucket containing it via [low, high)."""
    # Act
    result = bucket_index(probability)

    # Assert
    assert result == expected


def test_bucket_index_clamps_upper_bound_to_bucket_nine():
    """Probability 1.0 clamps into the top bucket rather than bucket 10."""
    # Act
    result = bucket_index(Decimal("1.0"))

    # Assert
    assert result == 9


def test_single_draw_aggregate_report_marks_eligible_and_excluded():
    """Eligible matches fill buckets and played-but-odds-less matches are excluded."""
    # Arrange
    home_win = make_match(
        home_score=3,
        away_score=1,
        odds=Odds(home=Decimal("2.0"), draw=Decimal("3.4"), away=Decimal("3.6")),
        outcome_probability=OutcomeProbability(
            home=Decimal("0.75"), draw=Decimal("0.20"), away=Decimal("0.05")
        ),
    )
    away_win = make_match(
        home_score=0,
        away_score=2,
        odds=Odds(home=Decimal("3.0"), draw=Decimal("3.2"), away=Decimal("2.4")),
        outcome_probability=OutcomeProbability(
            home=Decimal("0.65"), draw=Decimal("0.20"), away=Decimal("0.15")
        ),
    )
    draw_match = make_match(
        home_score=1,
        away_score=1,
        odds=Odds(home=Decimal("2.6"), draw=Decimal("3.1"), away=Decimal("2.8")),
        outcome_probability=OutcomeProbability(
            home=Decimal("0.20"), draw=Decimal("0.55"), away=Decimal("0.25")
        ),
    )
    odds_less = make_match(
        home_score=1, away_score=0, odds=None, outcome_probability=None
    )
    unplayed = make_match(
        home_score=None, away_score=None, odds=None, outcome_probability=None
    )

    # Act
    result = format_aggregate_report(
        [make_draw(matches=[home_win, away_win, draw_match, odds_less, unplayed])]
    )

    # Assert
    assert (
        result
        == """eligible: 3, excluded: 1, predictions: 9

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)
0-10%   |           1 |           5.0% |     0.0% |  -5.0 pp | -0.23 |    0.23
10-20%  |           1 |          15.0% |   100.0% | +85.0 pp | +2.38 |    0.14
20-30%  |           4 |          21.2% |     0.0% | -21.2 pp | -1.13 |    0.07
50-60%  |           1 |          55.0% |   100.0% | +45.0 pp | +0.90 |    0.10
60-70%  |           1 |          65.0% |     0.0% | -65.0 pp | -1.36 |    0.10
70-80%  |           1 |          75.0% |   100.0% | +25.0 pp | +0.58 |    0.12

Weighted mean absolute gap: 34.4 pp
Largest absolute gap: 85.0 pp"""
    )


def test_single_draw_aggregate_report_prints_count_mean_observed_gap():
    """Each bucket row prints count, mean%, observed% and gap in percentage points."""
    # Arrange
    match_a = make_match(
        home_score=2,
        away_score=0,
        odds=None,
        outcome_probability=OutcomeProbability(
            home=Decimal("0.15"), draw=Decimal("0.25"), away=Decimal("0.60")
        ),
    )
    match_b = make_match(
        home_score=1,
        away_score=1,
        odds=None,
        outcome_probability=OutcomeProbability(
            home=Decimal("0.30"), draw=Decimal("0.30"), away=Decimal("0.40")
        ),
    )

    # Act
    result = format_aggregate_report([make_draw(matches=[match_a, match_b])])

    # Assert
    assert (
        result
        == """eligible: 2, excluded: 0, predictions: 6

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)
10-20%  |           1 |          15.0% |   100.0% | +85.0 pp | +2.38 |    0.14
20-30%  |           1 |          25.0% |     0.0% | -25.0 pp | -0.58 |    0.12
30-40%  |           2 |          30.0% |    50.0% | +20.0 pp | +0.82 |    0.00
40-50%  |           1 |          40.0% |     0.0% | -40.0 pp | -0.82 |    0.00
60-70%  |           1 |          60.0% |     0.0% | -60.0 pp | -1.22 |    0.00

Weighted mean absolute gap: 41.7 pp
Largest absolute gap: 85.0 pp"""
    )


def test_single_draw_aggregate_report_with_only_unplayed_matches_is_empty():
    """Unplayed matches are ignored, leaving a zero summary and no buckets."""
    # Arrange
    unplayed = make_match(
        home_score=None, away_score=None, odds=None, outcome_probability=None
    )

    # Act
    result = format_aggregate_report([make_draw(matches=[unplayed])])

    # Assert
    assert result == "eligible: 0, excluded: 0, predictions: 0"


def test_format_aggregate_report_with_no_draws_prints_zero_summary_only():
    # Act
    result = format_aggregate_report([])

    # Assert
    assert result == "eligible: 0, excluded: 0, predictions: 0"


def test_format_aggregate_report_with_only_excluded_matches_prints_summary_only():
    # Arrange
    draw = make_draw(matches=[make_match(odds=None)])

    # Act
    result = format_aggregate_report([draw])

    # Assert
    assert result == "eligible: 0, excluded: 1, predictions: 0"


def test_format_aggregate_report_rounds_gap_from_unrounded_percentages():
    # Arrange
    probabilities = OutcomeProbability(
        home=Decimal("0.2576"), draw=Decimal("0.3424"), away=Decimal("0.4000")
    )
    draw = make_draw(
        matches=[
            make_match(home_score=1, away_score=0, outcome_probability=probabilities),
            make_match(home_score=1, away_score=1, outcome_probability=probabilities),
            make_match(home_score=0, away_score=1, outcome_probability=probabilities),
        ]
    )

    # Act
    result = format_aggregate_report([draw])

    # Assert
    assert (
        result
        == """eligible: 3, excluded: 0, predictions: 9

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)
20-30%  |           3 |          25.8% |    33.3% |  +7.6 pp | +0.30 |    0.17
30-40%  |           3 |          34.2% |    33.3% |  -0.9 pp | -0.03 |    0.15
40-50%  |           3 |          40.0% |    33.3% |  -6.7 pp | -0.24 |    0.00

Weighted mean absolute gap: 5.0 pp
Largest absolute gap: 7.6 pp"""
    )


def test_format_aggregate_report_uses_match_aware_variance_and_unrounded_values():
    # Arrange
    draw = make_draw(
        matches=[
            make_match(
                home_score=1,
                away_score=0,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.2881"),
                    draw=Decimal("0.2154"),
                    away=Decimal("0.4965"),
                ),
            ),
            make_match(
                home_score=1,
                away_score=0,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.2237"),
                    draw=Decimal("0.3650"),
                    away=Decimal("0.4113"),
                ),
            ),
        ]
    )

    # Act
    result = format_aggregate_report([draw])

    # Assert
    assert result == (
        "eligible: 2, excluded: 0, predictions: 6\n"
        "\nRange   | Predictions | Mean predicted | Observed | Gap      |"
        "     Z | Fit (σ)\n"
        "20-30%  |           3 |          24.2% |    66.7% | +42.4 pp"
        " | +1.96 |    0.20\n"
        "30-40%  |           1 |          36.5% |     0.0% | -36.5 pp"
        " | -0.76 |    0.07\n"
        "40-50%  |           2 |          45.4% |     0.0% | -45.4 pp"
        " | -1.29 |    0.13\n"
        "\nWeighted mean absolute gap: 42.4 pp\n"
        "Largest absolute gap: 45.4 pp"
    )


def test_format_aggregate_report_summarizes_unrounded_absolute_gaps():
    # Arrange
    draw = make_draw(
        matches=[
            make_match(
                home_score=0,
                away_score=1,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.80038"),
                    draw=Decimal("0.09981"),
                    away=Decimal("0.09981"),
                ),
            )
        ]
    )

    # Act
    result = format_aggregate_report([draw])

    # Assert
    assert result.splitlines()[-2:] == [
        "Weighted mean absolute gap: 53.4 pp",
        "Largest absolute gap: 80.0 pp",
    ]


def test_format_aggregate_report_sums_buckets_and_counts_across_draws():
    """Aggregate sums eligible/excluded and merges probability buckets across draws."""
    # Arrange
    draw_one = make_draw(
        matches=[
            make_match(
                home_score=3,
                away_score=1,
                odds=None,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.75"), draw=Decimal("0.20"), away=Decimal("0.05")
                ),
            ),
            make_match(
                home_score=1,
                away_score=1,
                odds=None,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.20"), draw=Decimal("0.55"), away=Decimal("0.25")
                ),
            ),
            make_match(home_score=1, away_score=0, odds=None, outcome_probability=None),
        ]
    )
    draw_two = make_draw(
        matches=[
            make_match(
                home_score=0,
                away_score=2,
                odds=None,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.45"), draw=Decimal("0.25"), away=Decimal("0.30")
                ),
            ),
            make_match(
                home_score=2,
                away_score=0,
                odds=None,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.15"), draw=Decimal("0.35"), away=Decimal("0.50")
                ),
            ),
            make_match(
                home_score=1,
                away_score=1,
                odds=None,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.20"), draw=Decimal("0.55"), away=Decimal("0.25")
                ),
            ),
            make_match(home_score=1, away_score=0, odds=None, outcome_probability=None),
        ]
    )

    # Act
    result = format_aggregate_report([draw_one, draw_two])

    # Assert
    assert (
        result
        == """eligible: 5, excluded: 2, predictions: 15

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)
0-10%   |           1 |           5.0% |     0.0% |  -5.0 pp | -0.23 |    0.23
10-20%  |           1 |          15.0% |   100.0% | +85.0 pp | +2.38 |    0.14
20-30%  |           6 |          22.5% |     0.0% | -22.5 pp | -1.47 |    0.16
30-40%  |           2 |          32.5% |    50.0% | +17.5 pp | +0.53 |    0.08
40-50%  |           1 |          45.0% |     0.0% | -45.0 pp | -0.90 |    0.10
50-60%  |           3 |          53.3% |    66.7% | +13.3 pp | +0.46 |    0.12
70-80%  |           1 |          75.0% |   100.0% | +25.0 pp | +0.58 |    0.12

Weighted mean absolute gap: 24.7 pp
Largest absolute gap: 85.0 pp"""
    )


def test_format_aggregate_report_merges_normalized_odds_across_draws():
    """Include every Draw's played match and exclude each odds-less match."""
    odds_less = make_match(event_number=2, odds=None)
    home_win_even_odds = make_match(
        odds=Odds(home=Decimal("3"), draw=Decimal("3"), away=Decimal("3"))
    )
    home_win_default_odds = make_match()
    away_win = make_match(
        home_score=0,
        away_score=1,
        odds=Odds(home=Decimal("10"), draw=Decimal("10"), away=Decimal("1.25")),
    )
    draws = [
        make_draw(matches=[match, odds_less])
        for match in (home_win_even_odds, home_win_default_odds, away_win)
    ]

    result = format_aggregate_report(draws)

    assert (
        result
        == """eligible: 3, excluded: 3, predictions: 9

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ)
10-20%  |           2 |          10.0% |     0.0% | -10.0 pp | -0.50 |    0.00
20-30%  |           2 |          25.0% |     0.0% | -25.0 pp | -1.00 |    0.20
30-40%  |           3 |          33.3% |    33.3% |  +0.0 pp |   N/A |     N/A
50-60%  |           1 |          50.0% |   100.0% | +50.0 pp | +1.00 |    0.00
80-90%  |           1 |          80.0% |   100.0% | +20.0 pp | +0.50 |    0.00

Weighted mean absolute gap: 15.6 pp
Largest absolute gap: 50.0 pp"""
    )
