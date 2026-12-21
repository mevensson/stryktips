"""Shared prize model parameters."""

from fractions import Fraction

MINIMUM_PRIZE = 15
PRIZE_FUND_SHARE = Fraction(65, 100)
TIER_SHARES = {
    10: Fraction(25, 100),
    11: Fraction(12, 100),
    12: Fraction(15, 100),
    13: Fraction(40, 100),
}
