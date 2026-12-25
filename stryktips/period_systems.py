"""Summarize matched System forecasts and historical events over a Period."""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from stryktips.models import Draw
from stryktips.prize_comparison import PrizeComparison
from stryktips.selection_settings import DEFAULT_MIN_ROW_DIFFERENCE
from stryktips.system_report import (
    SettledSystem,
    TierReport,
    classify_forecast,
    settle_system,
)
from stryktips.system_selection import (
    ExactForecast,
    SystemForecast,
    display_forecast,
    forecast_system,
)


@dataclass
class _Event:
    probability: Fraction = Fraction(0)
    count: int = 0

    def add(self, probability: float | Fraction) -> None:
        self.probability += Fraction(probability)
        self.count += 1


@dataclass
class _Matched:
    draws: int = 0
    forecast: Fraction = Fraction(0)
    historical: Decimal = Decimal(0)
    inputs: list[tuple[ExactForecast, tuple[int, ...]]] = field(default_factory=list)
    cost: Decimal = Decimal(0)

    def add(  # noqa: PLR0915
        self, tiers: tuple[TierReport, ...], exact: ExactForecast, cost: Decimal
    ) -> None:
        forecast = Fraction(0)
        historical = Decimal(0)
        for tier in tiers:
            gross = tier.forecast.gross
            # The caller only adds Systems with complete financial data.
            assert gross is not None and tier.gross is not None  # noqa: S101  # pragma: no branch
            forecast += Fraction(gross)
            historical += tier.gross
        self.draws += 1
        self.cost += cost
        self.forecast += forecast
        self.historical += historical
        self.inputs.append((exact, tuple(tier.forecast.correct for tier in tiers)))

    def display_forecast(self) -> Fraction:
        return display_forecast(self.forecast, self.inputs)


@dataclass
class _Tier:
    rows_expected: float = 0.0
    rows_observed: int = 0
    hit: _Event = field(default_factory=_Event)
    gross: _Matched = field(default_factory=_Matched)


@dataclass
class _Sample:
    tiers: dict[int, _Tier] = field(
        default_factory=lambda: {correct: _Tier() for correct in range(10, 14)}
    )
    financial_systems: int = 0
    matched_stake: Decimal = Decimal(0)
    omissions: list[str] = field(default_factory=list)
    ranges: dict[int, _Tier] = field(default_factory=lambda: {12: _Tier(), 13: _Tier()})
    rows: int = 0

    def add(  # noqa: PLR0913, PLR0915
        self,
        report: SettledSystem,
        prizes: PrizeComparison,
        exact: ExactForecast,
        cost: Decimal,
        range_probabilities: tuple[Fraction, Fraction],
    ) -> None:
        self.rows += int(cost)
        for tier in report.tiers:
            self._add_tier(tier)
            self.omissions.extend(_financial_omissions(tier, prizes))
        for upper, probability in zip((12, 13), range_probabilities, strict=True):
            tiers = [tier for tier in report.tiers if tier.forecast.correct <= upper]
            accumulator = self.ranges[upper]
            accumulator.rows_expected += sum(
                tier.forecast.expected_rows for tier in tiers
            )
            accumulator.rows_observed += sum(len(tier.picks) for tier in tiers)
            accumulator.hit.add(probability)
        if all(
            tier.forecast.gross is not None and tier.gross is not None
            for tier in report.tiers
        ):
            self.financial_systems += 1
            self.matched_stake += cost
            for tier in report.tiers:
                self.tiers[tier.forecast.correct].gross.add((tier,), exact, cost)
            for upper, accumulator in self.ranges.items():
                accumulator.gross.add(
                    tuple(
                        tier for tier in report.tiers if tier.forecast.correct <= upper
                    ),
                    exact,
                    cost,
                )

    def _add_tier(self, tier: TierReport) -> None:
        accumulator = self.tiers[tier.forecast.correct]
        accumulator.rows_expected += tier.forecast.expected_rows
        accumulator.rows_observed += len(tier.picks)
        accumulator.hit.add(tier.forecast.hit_probability)


class PeriodSystems:
    """Collect aggregate statistics and compact exact forecast inputs for a Period."""

    def __init__(
        self,
        minimum: Decimal,
        max_rows: int | None,
        collected: int,
        min_row_difference: int = DEFAULT_MIN_ROW_DIFFERENCE,
    ) -> None:
        self.minimum = minimum
        self.max_rows = max_rows
        self.collected = collected
        self.min_row_difference = min_row_difference
        self.sample = _Sample()
        self.skipped: list[str] = []
        self.reasons: Counter[str] = Counter()

    def skip(self, reason: str, detail: str = "") -> None:
        self.reasons[reason] += 1
        if detail:
            self.skipped.append(detail)

    def add(self, draw: Draw, prizes: PrizeComparison) -> None:
        forecast, report = replay_draw(
            draw, prizes, self.minimum, self.max_rows, self.min_row_difference
        )
        if forecast == "unavailable":
            reason = (
                "missing sales"
                if draw.sales is None
                else "missing Odds"
                if any(m.outcome_probability is None for m in draw.matches)
                else "missing public shares"
            )
            self.skip(reason)
            return
        if forecast == "no qualifying Rows":
            self.skip("no qualifying Rows")
            return
        assert report is not None  # noqa: S101  # pragma: no branch
        self.sample.add(
            report,
            prizes,
            forecast.exact,
            Decimal(len(forecast.system.rows)),
            forecast.range_probabilities,
        )

    def format(self, heading: str) -> str:
        count = self.collected - sum(self.reasons.values())
        reasons = "; ".join(
            f"{reason}: {number}" for reason, number in sorted(self.reasons.items())
        )
        skipped = sum(self.reasons.values())
        maximum = self.max_rows if self.max_rows is not None else "unlimited"
        rows = self.sample.rows
        return "\n".join(
            [
                heading,
                f"Minimum profit: {self.minimum} kr",
                f"Minimum Row Difference: {self.min_row_difference}",
                f"Maximum Rows: {maximum}",
                f"Systems: {count} / {self.collected} Draws",
                f"Skipped Draws: {skipped}" + (f" ({reasons})" if reasons else ""),
                f"Selected Rows: {rows}; total stake: {rows} kr",
                *self.skipped,
                _format_sample(self.sample, count),
            ]
        )


def replay_draw(
    draw: Draw,
    prizes: PrizeComparison,
    minimum: Decimal,
    max_rows: int | None,
    min_row_difference: int,
) -> tuple[
    SystemForecast | Literal["unavailable", "no qualifying Rows"],
    SettledSystem | None,
]:
    """Forecast and settle a single Draw independently of Period aggregation."""
    forecast = classify_forecast(
        forecast_system(draw, minimum, max_rows, min_row_difference)
    )
    if isinstance(forecast, str):
        return forecast, None
    return forecast, settle_system(forecast, prizes)


def _format_sample(sample: _Sample, replayed: int) -> str:
    lines = [
        f"Financial Systems: {sample.financial_systems} / {replayed}; "
        f"matched stake: {sample.matched_stake} kr",
        "Correct Hit % Expected Rows Actual Rows Forecast Historical "
        "Forecast profit Actual profit",
        *(_format_tier(str(correct), tier) for correct, tier in sample.tiers.items()),
        *(
            _format_tier(f"10–{upper}", tier, total=True)
            for upper, tier in sample.ranges.items()
        ),
        *sample.omissions,
    ]
    return "\n".join(lines)


def _format_tier(label: str, tier: _Tier, *, total: bool = False) -> str:
    if tier.hit.count:
        probability = tier.hit.probability / tier.hit.count
        hits = f"{probability:.1%} {tier.rows_expected:.1f} {tier.rows_observed}"
    else:
        hits = "- - -"
    matched = tier.gross
    if not matched.draws:
        return f"{label} {hits} - - - -"
    forecast = matched.display_forecast()
    historical = matched.historical
    profits = (
        f"{round(forecast - Fraction(matched.cost)):+d} "
        f"{round(historical - matched.cost):+d}"
        if total
        else "- -"
    )
    return f"{label} {hits} {round(forecast)} {round(historical)} {profits}"


def _financial_omissions(tier: TierReport, prizes: PrizeComparison) -> list[str]:
    reasons = []
    if tier.forecast.gross is None:
        reasons.append("unknown forecast")
    if tier.gross is None:
        published = next(
            item.published
            for item in prizes.tiers
            if item.correct == tier.forecast.correct
        )
        reasons.append(
            "no published winners"
            if published is not None and published.winners == 0
            else "missing published prize"
        )
    return [
        f"Draw {prizes.draw_number}: {tier.forecast.correct} correct ({reason})"
        for reason in reasons
    ]
