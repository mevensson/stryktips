"""Summarize matched System forecasts and historical events over a Period."""

from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from stryktips.models import Draw
from stryktips.prediction_interval import prediction_interval
from stryktips.prize_comparison import PrizeComparison
from stryktips.system_report import SystemReport, build_system_report
from stryktips.system_selection import Selection, SystemComparison, compare_systems


@dataclass
class _Sample:
    rows_expected: list[float] = field(default_factory=lambda: [0.0] * 4)
    rows_observed: list[int] = field(default_factory=lambda: [0] * 4)
    probabilities: list[list[Fraction]] = field(
        default_factory=lambda: [[] for _ in range(5)]
    )
    observed: list[int] = field(default_factory=lambda: [0] * 5)

    def add(self, report: SystemReport, payment_probability: float) -> None:
        for i, tier in enumerate(report.tiers):
            self.rows_expected[i] += tier.forecast.expected_rows
            self.rows_observed[i] += len(tier.picks)
            self.probabilities[i].append(Fraction(tier.forecast.hit_probability))
            self.observed[i] += bool(tier.picks)
        if report.settlement.paid is not None:
            self.probabilities[4].append(Fraction(payment_probability))
            self.observed[4] += report.settlement.paid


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
                reason = "missing Odds or sales"
            self.skipped.append(f"Draw {draw.draw_number}: {reason}")
            return
        self.profit.add(
            build_system_report(selection.profit, prizes), selection.profit_probability
        )
        self.greedy.add(
            build_system_report(selection.greedy, prizes), selection.greedy_probability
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
                self._format_sample("Highest-profit System", self.profit),
                self._format_sample("Greedy System", self.greedy),
            ]
        )

    def _format_sample(self, title: str, sample: _Sample) -> str:
        lines = [
            title,
            "Expected Observed",
            *(
                f"Rows {i + 10}: {expected:.6f} {observed}"
                for i, (expected, observed) in enumerate(
                    zip(sample.rows_expected, sample.rows_observed)
                )
            ),
            f"Rows total: {sum(sample.rows_expected):.6f} {sum(sample.rows_observed)}",
            "Event: Expected Observed Draws Omitted 95% interval",
        ]
        for i, probabilities in enumerate(sample.probabilities):
            label = f"Hit {i + 10}" if i < len(sample.rows_expected) else "Any payment"
            if probabilities:
                low, high = prediction_interval(probabilities, bin_count=1)
                lines.append(
                    f"{label}: {float(sum(probabilities)):.6f} {sample.observed[i]} "
                    f"{len(probabilities)} {self.collected - len(probabilities)} "
                    f"[{low}, {high}]"
                )
            else:
                lines.append(f"{label}: - - 0 {self.collected} -")
        return "\n".join(lines)
