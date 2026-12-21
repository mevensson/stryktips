"""Unit tests for report probability bucket assignment."""

from decimal import Decimal

from stryktips.models import Draw, Odds, OutcomeProbability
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
    assert _statistics_match(result, [make_draw(matches=[match_a, match_b])])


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
    assert _statistics_match(result, [draw])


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
    assert _statistics_match(result, [draw])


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


def _statistics_match(report: str, draws: list[Draw]) -> bool:  # noqa: PLR0915
    """Check statistics from the reported ranges, independently of bin selection."""
    matches = [match for draw in draws for match in draw.matches]
    rows = [
        line.split("|") for line in report.splitlines() if "%" in line and "|" in line
    ]
    gaps: list[tuple[Decimal, int]] = []
    for row in rows:
        low, high = (
            Decimal(part) / 100 for part in row[0].strip().rstrip("%").split("-")
        )
        total = Decimal(0)
        observed = count = 0
        variance = Decimal(0)
        for match in matches:
            probabilities = match.outcome_probability
            assert probabilities is not None
            assert match.home_score is not None and match.away_score is not None
            winner = (
                0
                if match.home_score > match.away_score
                else 2
                if match.home_score < match.away_score
                else 1
            )
            values = (probabilities.home, probabilities.draw, probabilities.away)
            selected = [
                (i, p)
                for i, p in enumerate(values)
                if low <= p < high or (high == 1 and p == 1)
            ]
            q = sum((p for _, p in selected), Decimal(0))
            total += q
            count += len(selected)
            observed += sum(i == winner for i, _ in selected)
            variance += q * (1 - q)
        mean = total * 100 / count
        frequency = Decimal(observed) * 100 / count
        gap = (observed - total) * 100 / count
        gaps.append((gap, count))
        if variance:
            z = f"{(observed - total) / variance.sqrt():+.2f}"
            distance = min(total - low * count, high * count - total)
            fit = f"{distance / variance.sqrt():.2f}"
        else:
            z = fit = "N/A"
        expected = [
            str(count),
            f"{mean:.1f}%",
            f"{frequency:.1f}%",
            f"{gap:+.1f} pp",
            z,
            fit,
        ]
        if [field.strip() for field in row[1:]] != expected:
            return False
    weighted = sum(abs(gap) * count for gap, count in gaps) / sum(
        count for _, count in gaps
    )
    largest = max(abs(gap) for gap, _ in gaps)
    return report.splitlines()[-2:] == [
        f"Weighted mean absolute gap: {weighted:.1f} pp",
        f"Largest absolute gap: {largest:.1f} pp",
    ]
