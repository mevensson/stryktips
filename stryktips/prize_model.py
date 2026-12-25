"""Exact tier prize rules shared by comparison and forecasts."""

from decimal import Decimal
from fractions import Fraction

from stryktips.prize_constants import MINIMUM_PRIZE, PRIZE_FUND_SHARE, TIER_SHARES


def tier_pool(correct: int, sales: Decimal | Fraction) -> Fraction:
    return Fraction(sales) * PRIZE_FUND_SHARE * TIER_SHARES[correct]


def tier_prize(fraction: Fraction, correct: int, sales: Decimal) -> Fraction:
    prize = min(uncapped_tier_prize(fraction, correct), tier_pool(correct, sales))
    return apply_prize_floor(prize)


def uncapped_tier_prize(fraction: Fraction, correct: int) -> Fraction:
    prize = PRIZE_FUND_SHARE * TIER_SHARES[correct] / fraction
    return apply_prize_floor(prize)


def apply_prize_floor(prize: Fraction) -> Fraction:
    return prize if prize >= MINIMUM_PRIZE else Fraction(0)
