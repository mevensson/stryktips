"""Tests for Prediction Quality report precision targets."""

from decimal import Decimal, localcontext

import pytest

from stryktips.models import Match, Odds, OutcomeProbability
from stryktips.report import format_aggregate_report
from tests.builders import make_draw, make_match


def test_aggregate_report_explains_grid_limit_and_missed_precision():
    # Arrange
    draw = make_draw(matches=[make_match()])

    # Act
    report = format_aggregate_report([draw])

    # Assert
    assert report.splitlines()[:5] == [
        "eligible: 1, excluded: 0, predictions: 3",
        "bins: 2, target precision: 2.00σ, achieved precision: 0.32σ",
        "The probability grid cannot support five populated bins.",
        "Showing the maximum number of bins falls short of the requested precision.",
        "",
    ]


@pytest.mark.parametrize(
    ("sigma", "shortfall"),
    [
        (Decimal("0.98"), []),
        (
            Decimal("0.98000000000000000000000000000001"),
            [
                "Showing the maximum number of bins falls short "
                "of the requested precision."
            ],
        ),
    ],
)
def test_aggregate_report_distinguishes_exact_fit_from_precision_shortfall(
    sigma, shortfall
):
    # Arrange
    odds = Odds(home=Decimal("1.40"), draw=Decimal("5.60"), away=Decimal("5.60"))
    draw = make_draw(matches=[make_match(odds=odds) for _ in range(2)])

    # Act
    report = format_aggregate_report([draw], sigma=sigma)

    # Assert
    assert report.splitlines()[: 4 + len(shortfall)] == [
        "eligible: 2, excluded: 0, predictions: 6",
        "bins: 2, target precision: 0.98σ, achieved precision: 0.98σ",
        "The probability grid cannot support five populated bins.",
        *shortfall,
        "",
    ]


def test_aggregate_report_accepts_edge_exactly_at_precision_target():
    # Arrange
    draw = make_draw(matches=_six_cell_sample())

    # Act
    report = format_aggregate_report([draw], sigma=Decimal("0.1"))

    # Assert
    # The 10% singleton reaches 0.1σ exactly at the 13% edge: 3 / 30.
    # Moving the edge later makes the 17% singleton fall short.
    lines = report.splitlines()
    edges = [
        line.split("|")[0].strip()
        for line in lines
        if "%" in line.split("|")[0] and "|" in line
    ]
    assert (lines[:3], edges) == (
        [
            "eligible: 2, excluded: 0, predictions: 6",
            "bins: 6, target precision: 0.10σ, achieved precision: 0.10σ",
            "",
        ],
        ["0-2%", "2-6%", "6-13%", "13-21%", "21-84%", "84-100%"],
    )


def test_default_target_uses_unrounded_fit_to_choose_the_finest_partition():
    # Six singleton cells have weakest Fit 0.1σ per pair of Matches.
    # At 399 pairs 0.1√399 rounds to 2.00 but misses the target.
    samples = [make_draw(matches=_six_cell_sample() * n) for n in (399, 400)]

    reports = [format_aggregate_report([draw]) for draw in samples]

    assert [report.splitlines()[1:3] for report in reports] == [
        ["bins: 5, target precision: 2.00σ, achieved precision: 2.01σ", ""],
        ["bins: 6, target precision: 2.00σ, achieved precision: 2.00σ", ""],
    ]


def test_hit_assignment_keeps_the_exact_13_percent_edge_at_low_decimal_precision():
    matches = _six_cell_sample()
    for match in matches:
        match.home_score = match.away_score = 1  # 10% and 17% draws
    draw = make_draw(matches=matches)

    with localcontext(prec=1):
        report = format_aggregate_report([draw], sigma=Decimal("0.1"))

    assert [
        line.split("|")[0].strip()
        for line in report.splitlines()
        if "|" in line and line.split("|")[3].strip() == "100.0%"
    ] == ["6-13%", "13-21%"]


def _six_cell_sample() -> list[Match]:
    return [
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
