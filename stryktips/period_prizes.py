"""Aggregate paired prize comparisons over a Period."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from requests import RequestException

from stryktips.dependencies import FetchDrawResult
from stryktips.models import Draw
from stryktips.prize_comparison import PrizeComparison, TierComparison, compare_prizes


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
    reasons: tuple[tuple[tuple[str, int], ...], ...]
    confirmed_zeros: tuple[int, ...]


def aggregate_period_prizes(  # noqa: PLR0915 - Keep aggregation and failure handling together.
    draws: list[Draw],
    fetch_result: FetchDrawResult,
    *,
    on_comparison: Callable[[Draw, PrizeComparison], None] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> PeriodPrizes:
    """Compare eligible Draws and retain paired amounts independently per tier."""
    comparisons: list[tuple[Draw, PrizeComparison]] = []
    omissions: list[str] = []
    for completed, draw in enumerate(draws, 1):
        try:
            result = fetch_result(draw.draw_number)
            comparison = compare_prizes(draw, result)
        except RequestException:
            raise
        except ValueError as error:
            message = str(error)
            prefix = f"Draw {draw.draw_number}"
            omissions.append(
                message if message.startswith(prefix) else f"{prefix}: {message}"
            )
        else:
            comparisons.append((draw, comparison))
            if on_comparison is not None:
                on_comparison(draw, comparison)
        if on_progress is not None:
            on_progress(completed, len(draws))
    summaries = tuple(
        _tier_summary(comparisons, correct, len(omissions)) for correct in range(10, 14)
    )
    return PeriodPrizes(
        len(draws),
        tuple(omissions),
        tuple(summary[0] for summary in summaries),
        tuple(summary[1] for summary in summaries),
        tuple(summary[2] for summary in summaries),
    )


def _tier_summary(  # noqa: PLR0915 - Keep paired samples and their omissions together.
    comparisons: list[tuple[Draw, PrizeComparison]], correct: int, whole_draws: int
) -> tuple[PeriodTier, tuple[tuple[str, int], ...], int]:
    reasons: Counter[str] = Counter()
    if whole_draws:
        reasons["whole Draws"] = whole_draws
    pairs: list[tuple[Fraction, Fraction]] = []
    for draw, comparison in comparisons:
        tier = next(tier for tier in comparison.tiers if tier.correct == correct)
        if (
            tier.estimate is not None
            and tier.published is not None
            and tier.published.amount is not None
            and tier.published.winners != 0
        ):
            pairs.append((tier.estimate, Fraction(tier.published.amount)))
        else:
            reasons[_omission_reason(draw, tier)] += 1
    count = len(pairs)
    aggregate = (
        PeriodTier(correct, 0, None, None)
        if not count
        else PeriodTier(
            correct,
            count,
            sum((pair[0] for pair in pairs), Fraction()) / count,
            sum((pair[1] for pair in pairs), Fraction()) / count,
        )
    )
    order = (
        "whole Draws",
        "missing sales",
        "zero hit fraction",
        "missing published prize",
        "no published winners",
    )
    return (
        aggregate,
        tuple((reason, reasons[reason]) for reason in order if reasons[reason]),
        sum(published == 0 for _, published in pairs),
    )


def _omission_reason(draw: Draw, tier: TierComparison) -> str:
    if draw.sales is None:
        return "missing sales"
    if tier.estimate is None:
        return "zero hit fraction"
    if tier.published is None or tier.published.amount is None:
        return "missing published prize"
    return "no published winners"
