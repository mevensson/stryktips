"""Financial summaries charge the full System cost to both tier ranges."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Odds, SvenskaFolket
from stryktips.selection_format import format_selection
from stryktips.system_financials import (
    FinancialFigures,
    FinancialSummary,
    summarize_financials,
)
from stryktips.system_replay import SystemSettlement, TierSettlement
from stryktips.system_selection import (
    SelectedRow,
    Selection,
    SystemComparison,
    TierForecast,
    compare_systems,
)
from tests.builders import make_draw, make_match


@pytest.mark.parametrize(
    ("gross_13", "gross_12", "settlement", "expected"),
    [
        (
            0.125,
            0.375,
            SystemSettlement(
                (
                    TierSettlement(13, ("1111111111111",), Decimal("0.125")),
                    TierSettlement(12, ("X111111111111",), Decimal("0.375")),
                ),
                True,
            ),
            FinancialSummary(
                Decimal(2),
                FinancialFigures(0.5, -1.5, -0.75),
                FinancialFigures(0.375, -1.625, -0.8125),
                FinancialFigures(
                    Decimal("0.500"), Decimal("-1.500"), Decimal("-0.750")
                ),
                FinancialFigures(
                    Decimal("0.375"), Decimal("-1.625"), Decimal("-0.8125")
                ),
            ),
        ),
        (
            None,
            4.0,
            SystemSettlement(
                (
                    TierSettlement(13, ("1111111111111",), None),
                    TierSettlement(12, ("X111111111111",), Decimal("4.25")),
                ),
                True,
            ),
            FinancialSummary(
                Decimal(2),
                FinancialFigures(None, None, None),
                FinancialFigures(4.0, 2.0, 1.0),
                FinancialFigures(None, None, None),
                FinancialFigures(Decimal("4.25"), Decimal("2.25"), Decimal("1.125")),
            ),
        ),
        (
            2.0,
            None,
            SystemSettlement(
                (
                    TierSettlement(13, ("1111111111111",), Decimal("2")),
                    TierSettlement(12, ("X111111111111",), None),
                ),
                True,
            ),
            FinancialSummary(
                Decimal(2),
                FinancialFigures(None, None, None),
                FinancialFigures(None, None, None),
                FinancialFigures(None, None, None),
                FinancialFigures(None, None, None),
            ),
        ),
        (
            0.0,
            0.0,
            SystemSettlement((), False),
            FinancialSummary(
                Decimal(2),
                FinancialFigures(0.0, -2.0, -1.0),
                FinancialFigures(0.0, -2.0, -1.0),
                FinancialFigures(Decimal(0), Decimal(-2), Decimal(-1)),
                FinancialFigures(Decimal(0), Decimal(-2), Decimal(-1)),
            ),
        ),
    ],
    ids=["simultaneous-loss", "unknown-13", "unknown-lower", "no-hits"],
)
def test_summarize_financials_reports_both_ranges(
    gross_13, gross_12, settlement, expected
):
    selection = Selection(
        (SelectedRow("1111111111111", 0, 0), SelectedRow("X111111111111", 0, 0)),
        2,
        2,
        (
            TierForecast(10, 0, 0, 0.0),
            TierForecast(11, 0, 0, 0.0),
            TierForecast(12, 0, 0, gross_12),
            TierForecast(13, 0, 0, gross_13),
        ),
    )

    result = summarize_financials(selection, settlement)

    assert result == expected


def test_system_forecast_rounds_exact_half_cent_like_selected_row():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.8"), Decimal(".1"), Decimal(".1")),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(220))
    systems = compare_systems(draw, Decimal(0), 1)
    assert isinstance(systems, SystemComparison)
    assert "Row 1: X 1.14" in format_selection(systems.profit)

    summary = summarize_financials(systems.profit, SystemSettlement((), False))

    # A home result has probability 0.1 and pays the capped 21.45 kr.
    assert (
        f"{summary.forecast_10_12.gross:.2f}",
        f"{summary.forecast_10_12.net:.2f}",
    ) == (
        "2.14",
        "1.14",
    )


def test_system_forecast_return_rounds_exact_half_percentage_point():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.8"), Decimal(".1"), Decimal(".1")),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(211))
    systems = compare_systems(draw, Decimal(0), 1)
    assert isinstance(systems, SystemComparison)

    summary = summarize_financials(systems.profit, SystemSettlement((), False))

    # A home result has probability 0.1 and pays 20.5725 kr; the return is 105.725%.
    assert f"{summary.forecast_10_12.return_on_cost:.2%}" == "105.72%"


def test_unknown_13_forecast_preserves_known_10_to_12_financials():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal(".65"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(200))
    systems = compare_systems(draw, Decimal(0), 2)
    assert isinstance(systems, SystemComparison)
    assert tuple(row.picks for row in systems.profit.rows) == ("X", "2")

    summary = summarize_financials(systems.profit, SystemSettlement((), False))

    assert (summary.forecast_10_13, summary.forecast_10_12) == (
        FinancialFigures(None, None, None),
        FinancialFigures(3.0, 1.0, 0.5),
    )
