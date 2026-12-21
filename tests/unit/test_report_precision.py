"""Tests for Prediction Quality report precision targets."""

from decimal import Decimal

from stryktips.models import OutcomeProbability
from stryktips.report import format_aggregate_report
from tests.builders import make_draw, make_match


def test_aggregate_report_accepts_edge_exactly_at_precision_target():
    # Arrange
    draw = make_draw(
        matches=[
            make_match(
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.01"), draw=Decimal("0.10"), away=Decimal("0.89")
                )
            ),
            make_match(
                outcome_probability=OutcomeProbability(
                    home=Decimal("0.04"), draw=Decimal("0.17"), away=Decimal("0.79")
                )
            ),
        ]
    )

    # Act
    report = format_aggregate_report([draw], sigma=Decimal("0.1"))

    # Assert
    # The 10% singleton reaches 0.1σ exactly at the 13% edge: 3 / 30.
    # Moving the edge later makes the 17% singleton fall short.
    lines = report.splitlines()
    edges = [
        line.split("|")[0].strip() for line in lines if "%" in line and "|" in line
    ]
    assert (lines[:3], edges) == (
        [
            "eligible: 2, excluded: 0, predictions: 6",
            "bins: 6, target precision: 0.10σ, achieved precision: 0.10σ",
            "",
        ],
        ["0-2%", "2-6%", "6-13%", "13-21%", "21-84%", "84-100%"],
    )
