"""Significance when the displayed frequencies lose precision."""

from decimal import Decimal

from stryktips.models import OutcomeProbability
from stryktips.report import format_aggregate_report
from tests.builders import make_draw, make_match


def test_one_hit_above_zero_is_marked_even_when_both_display_as_zero_percent():
    certain = make_match(
        home_score=0,
        away_score=1,
        outcome_probability=OutcomeProbability(Decimal(0), Decimal(0), Decimal(1)),
    )
    upset = make_match(
        home_score=1,
        away_score=0,
        outcome_probability=OutcomeProbability(
            Decimal("0.0001"), Decimal("0.0001"), Decimal("0.9998")
        ),
    )
    draw = make_draw(matches=[certain] * 1000 + [upset])

    report = format_aggregate_report([draw])

    # One hit in 2,002 predictions rounds to 0.0%. The chance of that hit
    # is .0002, below the corrected upper tail of .0125 for two bins.
    low = next(line for line in report.splitlines() if line.startswith("0-"))
    fields = low.split("|")
    assert (fields[3].strip(), fields[-1].strip()) == ("0.0%", "0.0%–0.0% *")
