"""Unit tests for odds probability calculations."""

from decimal import Decimal
from fractions import Fraction

import pytest

from stryktips import odds
from stryktips.models import Odds, OutcomeProbability
from stryktips.odds import remove_overround
from stryktips.partition import select_partition


def test_derive_outcome_probability_removes_overround_and_maps_outcomes():
    # Arrange
    match_odds = Odds(home=Decimal("1.25"), draw=Decimal("4"), away=Decimal("5"))

    # Act
    probability = odds.derive_outcome_probability(match_odds)

    # Assert
    assert probability == OutcomeProbability(
        home=Decimal("0.64"), draw=Decimal("0.20"), away=Decimal("0.16")
    )


def test_proportional_odds_produce_equal_probabilities_in_the_same_bins():
    # Arrange
    odds_values = [
        Odds(home=Decimal("3"), draw=Decimal("6"), away=Decimal("6")),
        Odds(home=Decimal("2"), draw=Decimal("4"), away=Decimal("4")),
    ]

    # Act
    probabilities = [odds.derive_outcome_probability(value) for value in odds_values]
    assert all(probability is not None for probability in probabilities)
    forecasts = [
        probability for probability in probabilities if probability is not None
    ]
    bins, _ = select_partition(forecasts, Decimal("2"))

    # Assert
    expected = OutcomeProbability(
        home=Decimal("0.5"), draw=Decimal("0.25"), away=Decimal("0.25")
    )
    assert (probabilities, [(item.edges, item.count) for item in bins]) == (
        [expected, expected],
        [((0, 33), 4), ((33, 100), 2)],
    )


@pytest.mark.parametrize(
    ("home_odds", "draw_odds", "away_odds"),
    [
        (Decimal("2.50"), Decimal("3.70"), Decimal("2.80")),
        (Decimal("1.10"), Decimal("8.00"), Decimal("15.00")),
        (Decimal("3.00"), Decimal("3.00"), Decimal("3.00")),
    ],
    ids=["balanced", "heavy-favourite", "equal"],
)
def test_remove_overround_normalizes_probabilities_to_one(
    home_odds, draw_odds, away_odds
):
    """Removing the overround yields probabilities summing to 1.0."""
    # Act
    probabilities = remove_overround(home_odds, draw_odds, away_odds)

    # Assert
    assert sum(probabilities) == pytest.approx(Decimal("1.0000"), abs=Decimal("0.0001"))


def test_remove_overround_computes_known_probabilities():
    """Odds 2.50-3.70-2.80 produce the expected normalized probabilities."""
    # Act
    probabilities = remove_overround(
        Decimal("2.50"),
        Decimal("3.70"),
        Decimal("2.80"),
    )

    # Assert
    assert probabilities == pytest.approx(
        (Decimal("0.3893"), Decimal("0.2631"), Decimal("0.3476")),
        abs=Decimal("0.0001"),
    )


def test_remove_overround_preserves_exact_complementarity_for_draw_4880():
    # Act
    home, draw, away = remove_overround(
        Decimal("1.13"), Decimal("10.50"), Decimal("23")
    )

    # Assert
    assert Fraction(home) == 1 - Fraction(draw) - Fraction(away)


def test_remove_overround_gives_equal_thirds_for_equal_odds():
    """Equal odds (3.00 each) produce exactly equal probabilities of 1/3."""
    # Act
    probabilities = remove_overround(
        Decimal("3.00"),
        Decimal("3.00"),
        Decimal("3.00"),
    )

    # Assert
    third = Decimal(1) / Decimal(3)
    assert probabilities == (third, third, third)


def test_remove_overround_gives_favourite_near_certain_probability():
    """Heavy favourite odds produce a near-certain home probability."""
    # Act
    home_probability, _, _ = remove_overround(
        Decimal("1.10"),
        Decimal("8.00"),
        Decimal("15.00"),
    )

    # Assert
    assert home_probability > Decimal("0.8")


@pytest.mark.parametrize(
    ("home_odds", "draw_odds", "away_odds"),
    [
        (Decimal("0"), Decimal("3.70"), Decimal("2.80")),
        (Decimal("2.50"), Decimal("3.70"), Decimal("0")),
        (Decimal("-1.00"), Decimal("3.70"), Decimal("2.80")),
        (Decimal("2.50"), Decimal("-3.70"), Decimal("2.80")),
    ],
    ids=["home-zero", "away-zero", "home-negative", "draw-negative"],
)
def test_remove_overround_rejects_non_positive_odds(home_odds, draw_odds, away_odds):
    """Zero or negative odds (e.g. a missing field parsed as 0) raise ValueError."""
    # Act / Assert
    with pytest.raises(ValueError, match="Odds must be positive"):
        remove_overround(home_odds, draw_odds, away_odds)
