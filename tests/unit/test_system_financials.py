"""Financial summaries charge the full System cost to both tier ranges."""

from decimal import Decimal

import pytest

from stryktips.system_financials import (
    FinancialFigures,
    FinancialSummary,
    summarize_financials,
)
from stryktips.system_replay import SystemSettlement, TierSettlement
from stryktips.system_selection import SelectedRow, Selection, TierForecast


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
