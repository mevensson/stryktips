"""Summarize matched System forecasts and historical events over a Period."""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from stryktips.models import Draw
from stryktips.prize_comparison import PrizeComparison
from stryktips.prize_constants import MINIMUM_PRIZE, PRIZE_FUND_SHARE, TIER_SHARES
from stryktips.report_ranges import REPORT_RANGES
from stryktips.selection_settings import (
    DEFAULT_MIN_ROW_DIFFERENCE,
    validate_max_rows,
    validate_min_row_difference,
    validate_minimum,
)
from stryktips.system_report import (
    PrizeEstimate,
    SettledSystem,
    TierReport,
    settle_system,
)
from stryktips.system_selection import (
    ExactForecast,
    SystemForecast,
    display_forecast,
    price_draw,
    qualifies_profit,
)

_TOP_TIER = 13


@dataclass
class _Event:
    probability: Fraction = Fraction(0)
    count: int = 0

    def add(self, probability: float | Fraction) -> None:
        self.probability += Fraction(probability)
        self.count += 1


@dataclass
class _FinancialSample:
    draws: int = 0
    cost: Decimal = Decimal(0)
    forecasts: dict[int, Fraction] = field(default_factory=dict)
    historical: dict[int, Decimal] = field(default_factory=dict)
    inputs: list[ExactForecast] = field(default_factory=list)
    estimated: bool = False

    def add(
        self, tiers: tuple[TierReport, ...], exact: ExactForecast, cost: Decimal
    ) -> None:
        self.draws += 1
        self.cost += cost
        self.inputs.append(exact)
        self.estimated |= any(tier.estimate is not None for tier in tiers)
        for tier in tiers:
            gross = tier.forecast.gross
            # Only Systems with complete financial data are added.
            assert gross is not None and tier.gross is not None  # noqa: S101  # pragma: no branch
            correct = tier.forecast.correct
            self.forecasts[correct] = self.forecasts.get(
                correct, Fraction(0)
            ) + Fraction(gross)
            self.historical[correct] = (
                self.historical.get(correct, Decimal(0)) + tier.gross
            )

    def values(self, corrects: tuple[int, ...]) -> tuple[Fraction, Decimal]:
        forecast = sum((self.forecasts[correct] for correct in corrects), Fraction(0))
        historical = sum((self.historical[correct] for correct in corrects), Decimal(0))
        return display_forecast(
            forecast, [(exact, corrects) for exact in self.inputs]
        ), historical


@dataclass(frozen=True)
class CorrectRowObservation:
    profit: Fraction
    qualifies: bool


@dataclass
class _CorrectRowSample:
    count: int = 0
    qualifying: int = 0
    total: Fraction = Fraction(0)
    minimum: Fraction | None = None
    maximum: Fraction | None = None

    def add(self, observation: CorrectRowObservation) -> None:
        profit = observation.profit
        self.count += 1
        self.qualifying += int(observation.qualifies)
        self.total += profit
        self.minimum = profit if self.minimum is None else min(self.minimum, profit)
        self.maximum = profit if self.maximum is None else max(self.maximum, profit)


@dataclass
class _Tier:
    rows_expected: float = 0.0
    rows_observed: int = 0
    hit: _Event = field(default_factory=_Event)


@dataclass
class _Sample:
    tiers: dict[int, _Tier] = field(
        default_factory=lambda: {correct: _Tier() for correct in range(10, 14)}
    )
    financial: _FinancialSample = field(default_factory=_FinancialSample)
    omissions: list[tuple[int, int, str]] = field(default_factory=list)
    estimates: list[tuple[int, PrizeEstimate]] = field(default_factory=list)
    ranges: dict[int, _Tier] = field(
        default_factory=lambda: {upper: _Tier() for upper in REPORT_RANGES}
    )
    rows: int = 0

    def add(
        self, draw_number: int, forecast: SystemForecast, report: SettledSystem
    ) -> None:
        cost = Decimal(len(forecast.system.rows))
        self.rows += int(cost)
        for tier in report.tiers:
            self._add_tier(tier)
            self._add_omissions(draw_number, tier)
            if tier.estimate is not None:
                self.estimates.append((draw_number, tier.estimate))
        self._add_ranges(report, forecast)
        if all(
            tier.forecast.gross is not None and tier.gross is not None
            for tier in report.tiers
        ):
            self.financial.add(report.tiers, forecast.exact, cost)

    def _add_omissions(self, draw_number: int, tier: TierReport) -> None:
        if tier.forecast.gross is None:
            self.omissions.append(
                (draw_number, tier.forecast.correct, "unknown forecast")
            )
        if tier.unresolved_reason is not None:
            self.omissions.append(
                (draw_number, tier.forecast.correct, tier.unresolved_reason)
            )

    def _add_ranges(self, report: SettledSystem, forecast: SystemForecast) -> None:
        for upper, included in REPORT_RANGES.items():
            probability = forecast.range_probabilities[upper]
            tiers = [tier for tier in report.tiers if tier.forecast.correct in included]
            accumulator = self.ranges[upper]
            accumulator.rows_expected += sum(
                tier.forecast.expected_rows for tier in tiers
            )
            accumulator.rows_observed += sum(len(tier.picks) for tier in tiers)
            accumulator.hit.add(probability)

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
        self.correct_rows = _CorrectRowSample()

    def skip(self, reason: str, detail: str = "") -> None:
        self.reasons[reason] += 1
        if detail:
            self.skipped.append(detail)

    def add(self, draw: Draw, prizes: PrizeComparison) -> None:
        observation, forecast, report = replay_draw(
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
        if observation is not None:
            self.correct_rows.add(observation)
        if not forecast.system.rows:
            self.skip("no qualifying Rows")
            return
        assert report is not None  # noqa: S101  # pragma: no branch
        self.sample.add(prizes.draw_number, forecast, report)

    def format(self, heading: str) -> str:
        count = self.collected - sum(self.reasons.values())
        reasons = "; ".join(
            f"{reason}: {_group(number)}"
            for reason, number in sorted(self.reasons.items())
        )
        skipped = sum(self.reasons.values())
        maximum = _group(self.max_rows) if self.max_rows is not None else "unlimited"
        rows = self.sample.rows
        financial = self.sample.financial
        estimates = len(self.sample.estimates)
        return "\n".join(
            [
                f"{heading}  |  Min profit {_group(self.minimum)} kr  |  "
                f"Min Row Difference {self.min_row_difference}  |  Max Rows {maximum}",
                "",
                f"Systems    {_group(count)} of {_group(self.collected)} Draws  |  "
                f"{_group(rows)} Rows  |  Stake {_group(rows)} kr",
                f"Skipped    {_group(skipped)} Draw{'s' if skipped != 1 else ''}"
                + (f"  |  {reasons}" if reasons else ""),
                f"Finances   {_group(financial.draws)} of {_group(count)} Systems  |  "
                f"Stake {_group(financial.cost)} kr  |  {_group(estimates)} "
                f"estimated prize{'s' if estimates != 1 else ''}",
                "",
                self._format_correct_rows(),
                "",
                *self.skipped,
                _format_sample(self.sample),
            ]
        )

    def _format_correct_rows(self) -> str:
        sample = self.correct_rows
        if sample.count:
            assert sample.minimum is not None and sample.maximum is not None  # noqa: S101  # pragma: no branch
            values = tuple(
                f"{_group(value, '+,.2f')} kr"
                for value in (
                    sample.minimum,
                    sample.total / sample.count,
                    sample.maximum,
                )
            )
        else:
            values = ("-", "-", "-")
        return (
            f"Correct Row profit (10–12)   Min {values[0]}   Mean {values[1]}   "
            f"Max {values[2]}   Qualified {_group(sample.qualifying)}/"
            f"{_group(sample.count)}"
        )


def replay_draw(
    draw: Draw,
    prizes: PrizeComparison,
    minimum: Decimal,
    max_rows: int | None,
    min_row_difference: int,
) -> tuple[
    CorrectRowObservation | None,
    SystemForecast | Literal["unavailable"],
    SettledSystem | None,
]:
    """Forecast and settle a single Draw independently of Period aggregation."""
    validate_minimum(minimum)
    validate_max_rows(max_rows)
    validate_min_row_difference(min_row_difference)
    pricing = price_draw(draw)
    if pricing is None:
        return None, "unavailable", None
    profit = pricing.exact_profit(prizes.outcome)
    observation = (
        CorrectRowObservation(profit, qualifies_profit(profit, minimum))
        if profit is not None
        else None
    )
    forecast = pricing.forecast(minimum, max_rows, min_row_difference)
    if not forecast.system.rows:
        return observation, forecast, None
    return observation, forecast, settle_system(forecast, prizes, draw.sales)


def _format_sample(sample: _Sample) -> str:
    header = (
        "Correct",
        "Hit %",
        "Expected Rows",
        "Actual Rows",
        "Forecast",
        "Historical",
        "Forecast profit",
        "Actual profit",
    )
    exact_rows = [
        _format_tier(str(correct), tier, sample.financial, (correct,))
        for correct, tier in sample.tiers.items()
    ]
    total_rows = [
        _format_tier(
            f"10–{upper}",
            sample.ranges[upper],
            sample.financial,
            tuple(included),
            total=True,
        )
        for upper, included in REPORT_RANGES.items()
    ]
    table = _align_table(header, exact_rows, total_rows)
    notes = _format_notes(sample)
    return "\n".join([table, *(["", *notes] if notes else [])])


def _align_table(
    header: tuple[str, ...],
    exact_rows: list[tuple[str, ...]],
    total_rows: list[tuple[str, ...]],
) -> str:
    widths = [
        max(len(cell) for cell in column)
        for column in zip(header, *exact_rows, *total_rows, strict=True)
    ]

    def line(cells: tuple[str, ...]) -> str:
        return "   ".join(
            cell.rjust(width) for cell, width in zip(cells, widths, strict=True)
        )

    table = [
        line(header),
        *(line(row) for row in exact_rows),
        "-" * (sum(widths) + 3 * (len(widths) - 1)),
        *(line(row) for row in total_rows),
    ]
    return "\n".join(table)


def _format_notes(sample: _Sample) -> list[str]:
    return [
        *(
            f"Draw {draw_number}: {correct} correct ({reason})"
            for draw_number, correct, reason in sample.omissions
        ),
        *(
            _estimate_note(draw_number, estimate)
            for draw_number, estimate in sample.estimates
        ),
    ]


def _group(value: int | float | Decimal | Fraction, spec: str = ",") -> str:
    return format(value, spec).replace(",", " ")


def _money(value: int, *, signed: bool = False) -> str:
    return f"{_group(value, '+,' if signed else ',')} kr"


def _format_tier(
    label: str,
    tier: _Tier,
    financial: _FinancialSample,
    corrects: tuple[int, ...],
    *,
    total: bool = False,
) -> tuple[str, ...]:
    if tier.hit.count:
        probability = tier.hit.probability / tier.hit.count
        hits = (
            f"{probability:.1%}",
            _group(tier.rows_expected, ",.1f"),
            _group(tier.rows_observed),
        )
    else:
        hits = ("-", "-", "-")
    if not financial.draws:
        return (label, *hits, "-", "-", "-", "-")
    forecast, historical = financial.values(corrects)
    marker = "*" if financial.estimated and _TOP_TIER in corrects else ""
    profits = (
        (
            _money(round(forecast - Fraction(financial.cost)), signed=True),
            _money(round(historical - financial.cost), signed=True) + marker,
        )
        if total
        else ("-", "-")
    )
    return (
        label,
        *hits,
        _money(round(forecast)),
        _money(round(historical)) + marker,
        *profits,
    )


def _estimate_note(draw_number: int, estimate: PrizeEstimate) -> str:
    sales = f"{estimate.sales:,f}".replace(",", " ")
    pool = f"{estimate.pool:,f}".replace(",", " ")
    if estimate.payout == 0:
        result = f"{pool} kr modeled pool, below the {MINIMUM_PRIZE} kr floor; 0 kr"
    else:
        result = f"{pool} kr"
    return (
        f"* Draw {draw_number}: zero published 13-correct winners; "
        f"sales {sales} kr × {PRIZE_FUND_SHARE:.0%} × "
        f"{TIER_SHARES[13]:.0%} = {result} "
        "estimated sole-winner prize. "
        "Excludes jackpot, guarantee and redistribution."
    )
