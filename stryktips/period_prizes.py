"""Aggregate paired prize comparisons over a Period."""

from dataclasses import dataclass
from fractions import Fraction

from requests import RequestException

from stryktips.dependencies import FetchDrawResult
from stryktips.models import Draw
from stryktips.prize_comparison import PrizeComparison, compare_prizes


@dataclass(frozen=True)
class PeriodTier:
    correct: int
    count: int
    estimated: Fraction | None
    published: Fraction | None


@dataclass(frozen=True)
class PeriodPrizes:
    collected: int
    omissions: tuple[str, ...]
    tiers: tuple[PeriodTier, ...]


def aggregate_period_prizes(  # noqa: PLR0915 - Keep aggregation and failure handling together.
    draws: list[Draw], fetch_result: FetchDrawResult
) -> PeriodPrizes:
    """Compare eligible Draws and retain paired amounts independently per tier."""
    comparisons: list[PrizeComparison] = []
    omissions: list[str] = []
    for draw in draws:
        try:
            result = fetch_result(draw.draw_number)
            comparison = compare_prizes(draw, result)
        except RequestException:
            raise
        except ValueError as error:
            omissions.append(f"Draw {draw.draw_number}: {error}")
        else:
            comparisons.append(comparison)
    return PeriodPrizes(
        len(draws),
        tuple(omissions),
        tuple(_aggregate_tier(comparisons, correct) for correct in range(10, 14)),
    )


def _aggregate_tier(comparisons: list[PrizeComparison], correct: int) -> PeriodTier:
    pairs = [
        (tier.estimate, Fraction(tier.published.amount))
        for comparison in comparisons
        for tier in comparison.tiers
        if tier.correct == correct
        and tier.estimate is not None
        and tier.published is not None
        and tier.published.amount is not None
        and tier.published.winners != 0
    ]
    count = len(pairs)
    if not count:
        return PeriodTier(correct, 0, None, None)
    return PeriodTier(
        correct,
        count,
        sum((pair[0] for pair in pairs), Fraction()) / count,
        sum((pair[1] for pair in pairs), Fraction()) / count,
    )
