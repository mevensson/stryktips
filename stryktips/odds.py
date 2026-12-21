"""Odds probability calculations."""

from decimal import Decimal, localcontext
from fractions import Fraction
from typing import cast

from stryktips.models import Odds, OutcomeProbability


def derive_outcome_probability(odds: Odds | None) -> OutcomeProbability | None:
    """Derive Outcome Probability from usable Odds."""
    if odds is None:
        return None
    try:
        exact = _normalise(odds.home, odds.draw, odds.away)
    except ValueError:
        return None
    home, draw, away = _round_probabilities(exact)
    return OutcomeProbability(home=home, draw=draw, away=away, _exact=exact)


def remove_overround(
    home_odds: Decimal,
    draw_odds: Decimal,
    away_odds: Decimal,
) -> tuple[Decimal, Decimal, Decimal]:
    """Derive outcome probabilities by removing the bookmaker's overround.

    Normalises implied probabilities exactly before rounding to the current
    Decimal precision. A unique inexact largest probability absorbs any residual.

    Raises:
        ValueError: If any odds value is non-positive (e.g. zero for a
            missing field); implied probabilities are undefined for these.
    """
    return _round_probabilities(_normalise(home_odds, draw_odds, away_odds))


def _normalise(
    home_odds: Decimal, draw_odds: Decimal, away_odds: Decimal
) -> tuple[Fraction, Fraction, Fraction]:
    if min(home_odds, draw_odds, away_odds) <= 0:
        raise ValueError("Odds must be positive")
    implied_home = 1 / Fraction(home_odds)
    implied_draw = 1 / Fraction(draw_odds)
    implied_away = 1 / Fraction(away_odds)
    total = implied_home + implied_draw + implied_away

    return implied_home / total, implied_draw / total, implied_away / total


def _round_probabilities(
    exact: tuple[Fraction, Fraction, Fraction],
) -> tuple[Decimal, Decimal, Decimal]:
    rounded = [_to_decimal(value) for value in exact]
    largest = max(exact)
    index = exact.index(largest)
    if exact.count(largest) == 1 and Fraction(rounded[index]) != largest:
        others = [value for i, value in enumerate(rounded) if i != index]
        with localcontext() as context:
            context.prec = max(
                context.prec,
                *(1 - cast(int, value.as_tuple().exponent) for value in others),
            )
            complement = Decimal(1) - sum(others)
        rounded[index] = complement
    return rounded[0], rounded[1], rounded[2]


def _to_decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)
