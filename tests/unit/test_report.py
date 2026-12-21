"""Prediction Quality reports across a Period."""

from decimal import Decimal

from stryktips.models import Odds, OutcomeProbability
from stryktips.report import format_aggregate_report
from tests.builders import make_draw, make_match


def test_aggregate_report_selects_five_best_fit_bins_when_precision_falls_short():
    # Arrange
    draw = make_draw(
        matches=[
            make_match(
                home_score=1,
                away_score=0,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.05"),
                    draw=Decimal("0.15"),
                    away=Decimal("0.80"),
                ),
            ),
            make_match(
                home_score=1,
                away_score=0,
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.25"),
                    draw=Decimal("0.35"),
                    away=Decimal("0.40"),
                ),
            ),
        ]
    )

    # Act
    report = format_aggregate_report([draw])

    # Assert
    # The 25% singleton limits Fit to 0.05/sqrt(0.25*0.75) = 0.11547.
    # The two adjacent 35% and 40% predictions share the remaining bin;
    # counts (1, 1, 1, 2, 1) minimize imbalance. Among equally fitting
    # partitions, 8, 20, 30 and 41 are the lexicographically earliest edges.
    lines = report.splitlines()
    rows = [line.split("|") for line in lines if "%" in line and "|" in line]
    assert (
        lines[:4],
        [(row[0].strip(), row[1].strip()) for row in rows],
    ) == (
        [
            "eligible: 2, excluded: 0, predictions: 6",
            "bins: 5, target precision: 2.00σ, achieved precision: 0.12σ",
            "The Period cannot support five bins at the requested precision.",
            "Showing five bins at the best achievable precision.",
        ],
        [
            ("0-8%", "1"),
            ("8-20%", "1"),
            ("20-30%", "1"),
            ("30-41%", "2"),
            ("41-100%", "1"),
        ],
    )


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
    assert result.splitlines()[0] == "eligible: 3, excluded: 1, predictions: 9"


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
    assert _rows(result)[2] == (
        "28-32%",
        "2",
        "30.0%",
        "50.0%",
        "+20.0 pp",
        "+0.82",
        "0.08",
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
    assert _rows(result)[0] == (
        "0-29%",
        "3",
        "25.8%",
        "33.3%",
        "+7.6 pp",
        "+0.30",
        "0.13",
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
    assert _rows(result)[0] == (
        "0-24%",
        "2",
        "22.0%",
        "50.0%",
        "+28.0 pp",
        "+0.96",
        "0.07",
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
    assert result.splitlines()[0] == "eligible: 5, excluded: 2, predictions: 15"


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

    assert result.splitlines()[0] == "eligible: 3, excluded: 3, predictions: 9"


def test_bin_edges_ignore_results_and_draw_and_match_order():
    # Arrange
    probabilities = [
        OutcomeProbability(
            home=Decimal("0.05"), draw=Decimal("0.40"), away=Decimal("0.55")
        ),
        OutcomeProbability(
            home=Decimal("0.10"), draw=Decimal("0.35"), away=Decimal("0.55")
        ),
        OutcomeProbability(
            home=Decimal("0.25"), draw=Decimal("0.35"), away=Decimal("0.40")
        ),
    ]
    home_wins = [
        make_match(home_score=1, away_score=0, outcome_probability=p)
        for p in probabilities
    ]
    away_wins = [
        make_match(home_score=0, away_score=1, outcome_probability=p)
        for p in probabilities
    ]
    first, second = home_wins[:2], home_wins[2:]
    periods = [
        [make_draw(matches=first), make_draw(matches=second)],
        [make_draw(matches=second), make_draw(matches=first)],
        [make_draw(matches=first[::-1]), make_draw(matches=second)],
        [make_draw(matches=away_wins[:2]), make_draw(matches=away_wins[2:])],
    ]

    # Act
    reports = [format_aggregate_report(period) for period in periods]

    # Assert
    assert {tuple(row[0] for row in _rows(report)) for report in reports} == {
        ("0-7%", "7-13%", "13-36%", "36-44%", "44-100%")
    }


def test_bin_selection_prioritizes_fit_then_balance_then_earliest_edges():
    # Arrange
    matches = [
        make_match(
            outcome_probability=OutcomeProbability(
                home=Decimal(home), draw=Decimal(draw), away=Decimal(away)
            )
        )
        for home, draw, away in [
            ("0.05", "0.40", "0.55"),
            ("0.10", "0.35", "0.55"),
            ("0.25", "0.35", "0.40"),
        ]
    ]

    # Act
    report = format_aggregate_report([make_draw(matches=matches)])

    # Assert
    # Counts (1, 1, 3, 2, 2) cost 19; two equally fitting partitions
    # with earlier boundaries cost 23. A cost-17 partition has worse Fit.
    assert [row[:2] for row in _rows(report)] == [
        ("0-7%", "1"),
        ("7-13%", "1"),
        ("13-36%", "3"),
        ("36-44%", "2"),
        ("44-100%", "2"),
    ]


def test_grid_fallback_assigns_edge_and_conserves_predictions_and_hits():
    # Arrange
    match = make_match(
        outcome_probability=OutcomeProbability(
            home=Decimal("0"), draw=Decimal("0.01"), away=Decimal("0.99")
        )
    )

    # Act
    report = format_aggregate_report([make_draw(matches=[match])])

    # Assert
    assert (
        "The probability grid cannot support five populated bins." in report,
        _rows(report),
    ) == (
        True,
        [
            ("0-1%", "1", "0.0%", "100.0%", "+100.0 pp", "N/A", "N/A"),
            ("1-2%", "1", "1.0%", "0.0%", "-1.0 pp", "-0.10", "0.00"),
            ("2-100%", "1", "99.0%", "0.0%", "-99.0 pp", "-9.95", "0.10"),
        ],
    )


def test_zero_variance_with_equal_zero_probabilities_and_certain_outcome():
    # Arrange
    match = make_match(
        outcome_probability=OutcomeProbability(
            home=Decimal("0"), draw=Decimal("0"), away=Decimal("1")
        )
    )

    # Act
    report = format_aggregate_report([make_draw(matches=[match])])

    # Assert
    assert (report.splitlines()[1], _rows(report)) == (
        "bins: 2, target precision: 2.00σ, achieved precision: N/A",
        [
            ("0-1%", "2", "0.0%", "50.0%", "+50.0 pp", "N/A", "N/A"),
            ("1-100%", "1", "100.0%", "0.0%", "-100.0 pp", "N/A", "N/A"),
        ],
    )


def test_all_three_normalized_predictions_in_one_cell_guarantee_one_hit():
    equal_odds = Odds(home=Decimal(3), draw=Decimal(3), away=Decimal(3))
    draw = make_draw(matches=[make_match(odds=equal_odds)])

    report = format_aggregate_report([draw])

    assert _rows(report) == [("0-100%", "3", "33.3%", "33.3%", "+0.0 pp", "N/A", "N/A")]


def test_two_prediction_bin_with_tiny_positive_variance_has_defined_z_and_fit():
    # Arrange
    match = make_match(
        outcome_probability=OutcomeProbability(
            home=Decimal("0.49999999999999999999999999999"),
            draw=Decimal("0.49999999999999999999999999999"),
            away=Decimal("2e-29"),
        )
    )

    # Act
    report = format_aggregate_report([make_draw(matches=[match])])

    # Assert
    row = _rows(report)[-1]
    assert (row[1], row[-2] != "N/A", row[-1] != "N/A") == ("2", True, True)


def _rows(report: str) -> list[tuple[str, ...]]:
    return [
        tuple(field.strip() for field in line.split("|"))
        for line in report.splitlines()
        if "%" in line and "|" in line
    ]
