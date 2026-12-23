"""Summarize matched System forecasts and historical events over a Period."""

from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import cast

from stryktips.models import Draw
from stryktips.prediction_interval import prediction_interval
from stryktips.prize_comparison import PrizeComparison
from stryktips.selection_format import format_financials
from stryktips.system_financials import forecast_total, historical_total
from stryktips.system_report import SettledSystem, TierReport, settle_system
from stryktips.system_selection import (
    MatchForecast,
    Selection,
    SystemComparison,
    _exact_signature_tier,
    _near_half_cent,
    _row_signature,
    _selection_inputs,
    _zip_forecasts,
    compare_systems,
)


@dataclass
class _ExactForecast:
    rows: tuple[int, ...]
    matches: list[MatchForecast]
    sales: Decimal
    totals: dict[int, Fraction] = field(default_factory=dict)

    def tier(self, correct: int) -> Fraction:
        if correct not in self.totals:
            self.totals[correct] = sum(
                (
                    _exact_signature_tier(
                        _row_signature(row, self.matches), self.sales, 13 - correct
                    )
                    for row in self.rows
                ),
                Fraction(0),
            )
        return self.totals[correct]


@dataclass
class _Event:
    probabilities: list[Fraction] = field(default_factory=list)
    observed: int = 0

    def add(self, probability: float | Fraction, observed: bool) -> None:
        self.probabilities.append(Fraction(probability))
        self.observed += observed


@dataclass
class _Matched:
    draws: int = 0
    forecast: Fraction = Fraction(0)
    historical: Decimal = Decimal(0)
    inputs: list[tuple[_ExactForecast, tuple[tuple[int, float | Fraction], ...]]] = (
        field(default_factory=list)
    )

    def add(self, tiers: tuple[TierReport, ...], exact: _ExactForecast) -> None:
        if any(tier.forecast.gross is None or tier.gross is None for tier in tiers):
            return
        amounts = tuple(
            (tier.forecast.correct, cast(float | Fraction, tier.forecast.gross))
            for tier in tiers
        )
        self.draws += 1
        self.forecast += sum((Fraction(gross) for _, gross in amounts), Fraction(0))
        self.historical += sum(
            (cast(Decimal, tier.gross) for tier in tiers), Decimal(0)
        )
        self.inputs.append((exact, amounts))

    def display_forecast(self, cost: Decimal = Decimal(0)) -> Fraction:
        gross = float(self.forecast)
        if not (
            _near_half_cent(gross)
            or (cost and _near_half_cent(gross / float(cost) * 100))
        ):
            return self.forecast
        return sum(
            (
                gross if isinstance(gross, Fraction) else exact.tier(correct)
                for exact, tiers in self.inputs
                for correct, gross in tiers
            ),
            Fraction(0),
        )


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
    payment: _Event = field(default_factory=_Event)
    matched: dict[int, _Matched] = field(
        default_factory=lambda: {13: _Matched(), 12: _Matched()}
    )
    omissions: list[str] = field(default_factory=list)

    def add(
        self,
        report: SettledSystem,
        payment_probability: float | Fraction,
        prizes: PrizeComparison,
        exact: _ExactForecast,
    ) -> None:
        for tier in report.tiers:
            self._add_tier(tier, exact)
            self.omissions.extend(_financial_omissions(tier, prizes))
        if report.settlement.paid is not None:
            self.payment.add(payment_probability, report.settlement.paid)
        for upper, matched in self.matched.items():
            matched.add(
                tuple(
                    tier
                    for tier in report.tiers
                    if tier.forecast.correct in range(10, upper + 1)
                ),
                exact,
            )

    def _add_tier(self, tier: TierReport, exact: _ExactForecast) -> None:
        accumulator = self.tiers[tier.forecast.correct]
        accumulator.rows_expected += tier.forecast.expected_rows
        accumulator.rows_observed += len(tier.picks)
        accumulator.hit.add(tier.forecast.hit_probability, bool(tier.picks))
        accumulator.gross.add((tier,), exact)


class PeriodSystems:
    """Collect only aggregate counts and event probabilities, not selected Rows."""

    def __init__(self, minimum: Decimal, count: int, collected: int) -> None:
        self.minimum = minimum
        self.count = count
        self.collected = collected
        self.profit = _Sample()
        self.greedy = _Sample()
        self.skipped: list[str] = []

    def add(self, draw: Draw, prizes: PrizeComparison) -> None:
        selection = compare_systems(draw, self.minimum, self.count)
        if not isinstance(selection, SystemComparison):
            if isinstance(selection, Selection):
                reason = (
                    f"only {selection.qualifying_count} qualifying Rows "
                    f"(requested {self.count})"
                )
            else:
                reason = "missing sales" if draw.sales is None else "missing Odds"
            self.skipped.append(f"Draw {draw.draw_number}: {reason}")
            return
        self._add_comparison(draw, prizes, selection)

    def _add_comparison(
        self, draw: Draw, prizes: PrizeComparison, selection: SystemComparison
    ) -> None:
        matches = sorted(draw.matches, key=lambda match: match.event_number)
        public, probabilities = _selection_inputs(matches)
        forecasts = _zip_forecasts(public, probabilities)
        sales = cast(Decimal, draw.sales)
        self.profit.add(
            settle_system(selection.profit, prizes),
            selection.profit_probability,
            prizes,
            _exact_input(selection.profit, forecasts, sales),
        )
        self.greedy.add(
            settle_system(selection.greedy, prizes),
            selection.greedy_probability,
            prizes,
            _exact_input(selection.greedy, forecasts, sales),
        )

    def format(self, whole_omissions: tuple[str, ...]) -> str:
        skipped = [*whole_omissions, *self.skipped]
        return "\n".join(
            [
                f"System Draws skipped: {len(skipped)}",
                *skipped,
                "Expected counts sum System probabilities; 95% Poisson-binomial "
                "intervals assume independent Draws.",
                "Sparse outcomes can yield intervals such as [0, 0]. "
                "Unknown payments are omitted; confirmed zeros are unpaid.",
                _format_sample(
                    "Highest-profit System", self.profit, self.collected, self.count
                ),
                _format_sample(
                    "Greedy System", self.greedy, self.collected, self.count
                ),
            ]
        )


def _exact_input(
    selection: Selection, forecasts: list[MatchForecast], sales: Decimal
) -> _ExactForecast:
    rows = []
    for row in selection.rows:
        index = 0
        for pick in row.picks:
            index = index * 3 + "1X2".index(pick)
        rows.append(index)
    return _ExactForecast(tuple(rows), forecasts, sales)


def _format_sample(title: str, sample: _Sample, collected: int, count: int) -> str:
    lines = [
        title,
        "Expected Observed",
        *(
            f"Rows {correct}: {tier.rows_expected:.6f} {tier.rows_observed}"
            for correct, tier in sample.tiers.items()
        ),
        f"Rows total: {sum(t.rows_expected for t in sample.tiers.values()):.6f} "
        f"{sum(t.rows_observed for t in sample.tiers.values())}",
        "Event: Expected Observed Draws Omitted 95% interval",
        *(
            _format_event(f"Hit {correct}", tier.hit, collected)
            for correct, tier in sample.tiers.items()
        ),
        _format_event("Any payment", sample.payment, collected),
        "Gross: Draws Omitted Forecast (kr) Historical (kr)",
        *(
            _format_gross(correct, tier, collected)
            for correct, tier in sample.tiers.items()
        ),
        *(
            line
            for upper, matched in sample.matched.items()
            for line in _format_matched(upper, matched, collected, count)
        ),
        *sample.omissions,
    ]
    return "\n".join(lines)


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


def _format_matched(
    upper: int, matched: _Matched, collected: int, count: int
) -> list[str]:
    label = f"10–{upper}"
    lines = [
        f"Matched {label}: {matched.draws} included, "
        f"{collected - matched.draws} omitted"
    ]
    if not matched.draws:
        return lines + [
            f"{kind} {label}: gross -, cost -, net -, return -"
            for kind in ("Forecast", "Historical")
        ]
    cost = Decimal(count * matched.draws)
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


def _format_event(label: str, event: _Event, collected: int) -> str:
    if not event.probabilities:
        return f"{label}: - - 0 {collected} -"
    low, high = prediction_interval(event.probabilities, bin_count=1)
    return (
        f"{label}: {float(sum(event.probabilities)):.6f} {event.observed} "
        f"{len(event.probabilities)} {collected - len(event.probabilities)} "
        f"[{low}, {high}]"
    )
