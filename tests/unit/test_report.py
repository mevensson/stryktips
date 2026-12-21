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
    rows = _rows(report)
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
    draw = make_draw(
        matches=[
            make_match(),
            make_match(odds=None),
            make_match(home_score=None, away_score=None),
            make_match(home_score=None, away_score=None, odds=None),
        ]
    )

    result = format_aggregate_report([draw])

    assert result.splitlines()[0] == "eligible: 1, excluded: 1, predictions: 3"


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
    assert _rows(result)[2][:7] == (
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
    assert _rows(result)[0][:7] == (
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
    assert _rows(result)[0][:7] == (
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
    assert [line for line in result.splitlines() if "absolute gap:" in line] == [
        "Weighted mean absolute gap: 53.4 pp",
        "Largest absolute gap: 80.0 pp",
    ]


def test_format_aggregate_report_pools_predictions_and_hits_across_draws():
    draws = [
        make_draw(matches=[make_match(home_score=home, away_score=away)])
        for home, away in [(1, 0), (0, 0), (0, 1)]
    ]

    result = format_aggregate_report(draws)

    # Two hits among six 25% predictions, one among three 50% predictions.
    assert [row[1:4] for row in _rows(result)] == [
        ("6", "25.0%", "33.3%"),
        ("3", "50.0%", "33.3%"),
    ]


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
        [row[:7] for row in _rows(report)],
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
    assert (report.splitlines()[1], [row[:7] for row in _rows(report)]) == (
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

    assert _rows(report) == [
        ("0-100%", "3", "33.3%", "33.3%", "+0.0 pp", "N/A", "N/A", "33.3%–33.3%")
    ]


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
    assert (row[1], row[5] != "N/A", row[6] != "N/A") == ("2", True, True)


def test_aggregate_report_prints_corrected_intervals_for_shared_match_predictions():
    # Arrange
    probabilities = OutcomeProbability(
        home=Decimal("0.05"), draw=Decimal("0.05"), away=Decimal("0.90")
    )
    draw = make_draw(
        matches=[
            make_match(home_score=1, away_score=0, outcome_probability=probabilities),
            make_match(home_score=0, away_score=1, outcome_probability=probabilities),
        ]
    )

    # Act
    report = format_aggregate_report([draw])

    # Assert
    # Per Match, the two low-probability outcomes are mutually exclusive.
    # Across two Matches, low-bin hit counts 0, 1, 2 have probabilities
    # .81, .18, .01; high-bin counts have probabilities .01, .18, .81.
    # Two bins give corrected tail probability .05 / (2 * 2) = .0125.
    assert (
        next(line for line in report.splitlines() if line.startswith("Range"))
        .split("|")[-1]
        .strip(),
        [row[-1] for row in _rows(report)],
    ) == ("Corrected 95% PI", ["0.0%–25.0%", "50.0%–100.0%"])


def test_aggregate_report_marks_only_counts_outside_inclusive_intervals():
    # Arrange
    unlikely = OutcomeProbability(Decimal("0.02"), Decimal("0.02"), Decimal("0.96"))
    certain = OutcomeProbability(Decimal("0"), Decimal("0"), Decimal("1"))
    draw = make_draw(
        matches=[
            make_match(home_score=1, away_score=0, outcome_probability=unlikely),
            make_match(home_score=1, away_score=0, outcome_probability=unlikely),
            make_match(home_score=0, away_score=1, outcome_probability=certain),
        ]
    )

    # Act
    report = format_aggregate_report([draw])

    # Assert
    # For each unlikely Match the low bin has hit probability .04. Across
    # two Matches P(2) = .0016, below the corrected tail .05 / 8 = .00625.
    # Thus low counts 0–1 and high counts 1–2 are the inclusive intervals.
    # The certain bins lie exactly on both of their identical endpoints.
    assert ([row[-1] for row in _rows(report)], report.splitlines()[-2:]) == (
        ["0.0%–0.0%", "0.0%–25.0% *", "50.0%–100.0% *", "100.0%–100.0%"],
        [
            "Significant bins: 2 of 4",
            "* Observed frequency outside the corrected 95% prediction interval.",
        ],
    )


def test_one_hit_above_zero_is_marked_even_when_both_display_as_zero_percent():
    certain = make_match(
        home_score=0,
        away_score=1,
        outcome_probability=OutcomeProbability(Decimal(0), Decimal(0), Decimal(1)),
    )
    upset = make_match(
        home_score=1,
        away_score=0,
        outcome_probability=OutcomeProbability(
            Decimal("0.0001"), Decimal("0.0001"), Decimal("0.9998")
        ),
    )
    draw = make_draw(matches=[certain] * 1000 + [upset])

    report = format_aggregate_report([draw])

    # One hit in 2,002 predictions rounds to 0.0%. The chance of that hit
    # is .0002, below the corrected upper tail of .0125 for two bins.
    low = _rows(report)[0]
    assert (low[3], low[-1]) == ("0.0%", "0.0%–0.0% *")


def test_interval_uses_unequal_match_probabilities_in_the_same_bin():
    matches = [
        make_match(
            home_score=0,
            away_score=1,
            outcome_probability=OutcomeProbability(p, p, 1 - 2 * p),
        )
        for p in (Decimal("0.0424"), Decimal("0.049"))
    ]

    report = format_aggregate_report([make_draw(matches=matches)])

    # Both Matches hit the low bin with probability
    # .0848 × .098 = .0083104, below 1/120. Averaging gives .0914² > 1/120.
    assert _rows(report)[0][-1] == "0.0%–25.0%"


def test_interval_includes_the_first_count_reaching_each_exact_tail_threshold():
    p = Decimal("0.00625")
    match = make_match(
        home_score=0,
        away_score=1,
        outcome_probability=OutcomeProbability(p, p, 1 - 2 * p),
    )

    report = format_aggregate_report([make_draw(matches=[match])])

    # P(0 hits) equals the upper threshold .9875 in the first bin and
    # the lower threshold .0125 in the second. Both quantiles select zero.
    assert [row[-1] for row in _rows(report)] == ["0.0%–0.0%", "0.0%–100.0%"]


def test_extra_displayed_bins_change_the_correction_for_the_same_predictions():
    matches = [
        make_match(
            home_score=0,
            away_score=1,
            outcome_probability=OutcomeProbability(p, p, 1 - 2 * p),
        )
        for p in (Decimal("0.05"), Decimal("0.05"), Decimal(0))
    ]

    two = format_aggregate_report([make_draw(matches=matches[:2])])
    four = format_aggregate_report([make_draw(matches=matches)])

    # Two hits have probability .01, between the .0125 and .00625 tails.
    assert (_rows(two)[0][-1], _rows(four)[1][-1]) == ("0.0%–25.0%", "0.0%–50.0%")


def _rows(report: str) -> list[tuple[str, ...]]:
    return [
        tuple(field.strip() for field in line.split("|"))
        for line in report.splitlines()
        if "%" in line.split("|")[0] and "|" in line
    ]
