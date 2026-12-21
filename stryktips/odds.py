"""Odds probability calculations."""

from decimal import Decimal
from fractions import Fraction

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

    Normalises implied probabilities exactly before rounding each result to
    the current Decimal precision.

    Raises:
        ValueError: If any odds value is non-positive (e.g. zero for a
            missing field); implied probabilities are undefined for these.
    """
    if min(home_odds, draw_odds, away_odds) <= 0:
        raise ValueError("Odds must be positive")
    implied_home = 1 / Fraction(home_odds)
    implied_draw = 1 / Fraction(draw_odds)
    implied_away = 1 / Fraction(away_odds)
    total = implied_home + implied_draw + implied_away

    return (
        _to_decimal(implied_home / total),
        _to_decimal(implied_draw / total),
        _to_decimal(implied_away / total),
    )


def _to_decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)
