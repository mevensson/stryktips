"""Odds probability calculations."""

from decimal import Decimal

from stryktips.models import Odds, OutcomeProbability


def derive_outcome_probability(odds: Odds | None) -> OutcomeProbability | None:
    """Derive Outcome Probability from usable Odds."""
    if odds is None:
        return None
    try:
        home, draw, away = remove_overround(odds.home, odds.draw, odds.away)
    except ValueError:
        return None
    return OutcomeProbability(home=home, draw=draw, away=away)


def remove_overround(
    home_odds: Decimal,
    draw_odds: Decimal,
    away_odds: Decimal,
) -> tuple[Decimal, Decimal, Decimal]:
    """Derive outcome probabilities by removing the bookmaker's overround.

    Converts decimal odds to implied probabilities and normalises so they
    sum to exactly 1.0.

    Raises:
        ValueError: If any odds value is non-positive (e.g. zero for a
            missing field); implied probabilities are undefined for these.
    """
    if min(home_odds, draw_odds, away_odds) <= 0:
        raise ValueError("Odds must be positive")
    implied_home = Decimal(1) / home_odds
    implied_draw = Decimal(1) / draw_odds
    implied_away = Decimal(1) / away_odds
    total = implied_home + implied_draw + implied_away

    return (
        implied_home / total,
        implied_draw / total,
        implied_away / total,
    )
