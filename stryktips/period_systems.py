"""Summarize matched System forecasts and historical events over a Period."""

from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from stryktips.models import Draw
from stryktips.prediction_interval import prediction_interval
from stryktips.prize_comparison import PrizeComparison
from stryktips.system_report import SettledSystem, settle_system
from stryktips.system_selection import Selection, SystemComparison, compare_systems


@dataclass
class _Event:
    probabilities: list[Fraction] = field(default_factory=list)
    observed: int = 0

    def add(self, probability: float | Fraction, observed: bool) -> None:
        self.probabilities.append(Fraction(probability))
        self.observed += observed


@dataclass
class _Tier:
    rows_expected: float = 0.0
    rows_observed: int = 0
    hit: _Event = field(default_factory=_Event)
    gross_draws: int = 0
    forecast_gross: Fraction = Fraction(0)
    historical_gross: Decimal = Decimal(0)


@dataclass
class _Sample:
    tiers: dict[int, _Tier] = field(
        default_factory=lambda: {correct: _Tier() for correct in range(10, 14)}
    )
    payment: _Event = field(default_factory=_Event)

    def add(self, report: SettledSystem, payment_probability: float | Fraction) -> None:
        for tier in report.tiers:
            accumulator = self.tiers[tier.forecast.correct]
            accumulator.rows_expected += tier.forecast.expected_rows
            accumulator.rows_observed += len(tier.picks)
            accumulator.hit.add(tier.forecast.hit_probability, bool(tier.picks))
            if tier.forecast.gross is not None and tier.gross is not None:
                accumulator.gross_draws += 1
                accumulator.forecast_gross += Fraction(tier.forecast.gross)
                accumulator.historical_gross += tier.gross
        if report.settlement.paid is not None:
            self.payment.add(payment_probability, report.settlement.paid)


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
        self.profit.add(
            settle_system(selection.profit, prizes), selection.profit_probability
        )
        self.greedy.add(
            settle_system(selection.greedy, prizes), selection.greedy_probability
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
                _format_sample("Highest-profit System", self.profit, self.collected),
                _format_sample("Greedy System", self.greedy, self.collected),
            ]
        )


def _format_sample(title: str, sample: _Sample, collected: int) -> str:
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
        "Gross: Draws Omitted Forecast Historical",
        *(
            _format_gross(correct, tier, collected)
            for correct, tier in sample.tiers.items()
        ),
    ]
    return "\n".join(lines)


def _format_gross(correct: int, tier: _Tier, collected: int) -> str:
    amounts = (
        f"{tier.forecast_gross:.2f} {tier.historical_gross:.2f}"
        if tier.gross_draws
        else "- -"
    )
    return (
        f"Gross {correct}: {tier.gross_draws} {collected - tier.gross_draws} {amounts}"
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
