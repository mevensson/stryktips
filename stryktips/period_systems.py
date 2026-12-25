"""Summarize matched System forecasts and historical events over a Period."""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from stryktips.models import Draw
from stryktips.prize_comparison import PrizeComparison
from stryktips.selection_format import format_financials
from stryktips.selection_settings import DEFAULT_MIN_ROW_DIFFERENCE
from stryktips.system_financials import forecast_total, historical_total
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
    observed: int = 0

    def add(self, probability: float | Fraction, observed: bool) -> None:
        self.probability += Fraction(probability)
        self.count += 1
        self.observed += observed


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
            if gross is None or tier.gross is None:
                return
            forecast += Fraction(gross)
            historical += tier.gross
        self.draws += 1
        self.cost += cost
        self.forecast += forecast
        self.historical += historical
        self.inputs.append((exact, tuple(tier.forecast.correct for tier in tiers)))

    def display_forecast(self, cost: Decimal = Decimal(0)) -> Fraction:
        return display_forecast(self.forecast, cost, self.inputs)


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
    matched: dict[int, _Matched] = field(
        default_factory=lambda: {13: _Matched(), 12: _Matched()}
    )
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
            self._add_tier(tier, exact, cost)
            self.omissions.extend(_financial_omissions(tier, prizes))
        for upper, probability in zip((12, 13), range_probabilities, strict=True):
            tiers = [tier for tier in report.tiers if tier.forecast.correct <= upper]
            accumulator = self.ranges[upper]
            accumulator.rows_expected += sum(
                tier.forecast.expected_rows for tier in tiers
            )
            accumulator.rows_observed += sum(len(tier.picks) for tier in tiers)
            accumulator.hit.add(probability, False)
        for upper, matched in self.matched.items():
            matched.add(
                tuple(
                    tier
                    for tier in report.tiers
                    if tier.forecast.correct in range(10, upper + 1)
                ),
                exact,
                cost,
            )

    def _add_tier(self, tier: TierReport, exact: ExactForecast, cost: Decimal) -> None:
        accumulator = self.tiers[tier.forecast.correct]
        accumulator.rows_expected += tier.forecast.expected_rows
        accumulator.rows_observed += len(tier.picks)
        accumulator.hit.add(tier.forecast.hit_probability, bool(tier.picks))
        accumulator.gross.add((tier,), exact, cost)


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

    def format(self, whole_omissions: tuple[str, ...], heading: str = "") -> str:
        reasons_count = self.reasons.copy()
        if whole_omissions:
            reasons_count["not found"] += len(whole_omissions)
        count = self.collected - sum(reasons_count.values())
        reasons = "; ".join(
            f"{reason}: {number}" for reason, number in sorted(reasons_count.items())
        )
        skipped = sum(reasons_count.values())
        maximum = self.max_rows if self.max_rows is not None else "unlimited"
        rows = self.sample.rows
        return "\n".join(
            [
                *(
                    [
                        heading,
                        f"Minimum profit: {self.minimum} kr",
                        f"Minimum Row Difference: {self.min_row_difference}",
                        f"Maximum Rows: {maximum}",
                        f"Systems: {count} / {self.collected} Draws",
                        f"Skipped Draws: {skipped}"
                        + (f" ({reasons})" if reasons else ""),
                        f"Selected Rows: {rows}; total stake: {rows} kr",
                    ]
                    if heading
                    else []
                ),
                *self.skipped,
                *whole_omissions,
                _format_sample("System", self.sample, self.collected),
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


def _format_sample(title: str, sample: _Sample, collected: int) -> str:
    lines = [
        "Correct Hit % Expected Rows Actual Rows",
        *(_format_hit(str(correct), tier) for correct, tier in sample.tiers.items()),
        *(_format_hit(f"10–{upper}", tier) for upper, tier in sample.ranges.items()),
        "Gross: Draws Omitted Forecast (kr) Historical (kr)",
        *(
            _format_gross(correct, tier, collected)
            for correct, tier in sample.tiers.items()
        ),
        *(
            line
            for upper, matched in sample.matched.items()
            for line in _format_matched(upper, matched, collected)
        ),
        *sample.omissions,
    ]
    return "\n".join(lines)


def _format_hit(label: str, tier: _Tier) -> str:
    if not tier.hit.count:
        return f"{label} - - -"
    probability = tier.hit.probability / tier.hit.count
    return (
        f"{label} {float(probability):.1%} "
        f"{tier.rows_expected:.1f} {tier.rows_observed}"
    )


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
            "missing published prize"
            if published is None or published.amount is None
            else "no published winners"
        )
    correct = tier.forecast.correct
    ranges = ", ".join(f"10–{upper}" for upper in (13, 12) if correct <= upper)
    return [
        f"Draw {prizes.draw_number}: {correct} correct omitted from gross and "
        f"{ranges} ({reason})"
        for reason in reasons
    ]


def _format_matched(upper: int, matched: _Matched, collected: int) -> list[str]:
    label = f"10–{upper}"
    lines = [
        f"Matched {label}: {matched.draws} included, "
        f"{collected - matched.draws} omitted"
    ]
    if not matched.draws:
        return lines + [
            f"{kind} {label}: gross -, cost -, net -"
            for kind in ("Forecast", "Historical")
        ]
    cost = matched.cost
    lines.append(
        format_financials(
            f"Forecast {label}",
            forecast_total(matched.display_forecast(cost), cost),
            cost,
        )
    )
    lines.append(
        format_financials(
            f"Historical {label}", historical_total(matched.historical, cost), cost
        )
    )
    return lines


def _format_gross(correct: int, tier: _Tier, collected: int) -> str:
    amounts = (
        f"{tier.gross.display_forecast():.2f} {tier.gross.historical:.2f}"
        if tier.gross.draws
        else "- -"
    )
    return (
        f"Gross {correct}: {tier.gross.draws} {collected - tier.gross.draws} {amounts}"
    )
