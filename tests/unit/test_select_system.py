"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Odds, SvenskaFolket
from stryktips.system_selection import select_system
from tests.builders import make_draw, make_match


@pytest.mark.parametrize(
    ("draw", "minimum", "expected"),
    [
        pytest.param(
            replace(
                make_draw(
                    matches=[
                        make_match(
                            odds=Odds(Decimal(2), Decimal(4), Decimal(4)),
                            svenska_folket=SvenskaFolket(
                                Decimal(98), Decimal(1), Decimal(1)
                            ),
                        ),
                        make_match(
                            event_number=2,
                            odds=Odds(Decimal(5), Decimal("2.5"), Decimal("2.5")),
                            svenska_folket=SvenskaFolket(
                                Decimal(74), Decimal(13), Decimal(13)
                            ),
                        ),
                    ]
                ),
                sales=Decimal("1000000000"),
            ),
            Decimal("0.50"),
            ["XX", "X2", "2X", "22"],
            id="exact-minimum-and-ties",
        ),
        pytest.param(
            replace(
                make_draw(
                    matches=[
                        make_match(
                            odds=Odds(Decimal(15), Decimal("1.25"), Decimal("7.5")),
                            svenska_folket=SvenskaFolket(
                                Decimal("99.35"), Decimal("0.65"), Decimal(0)
                            ),
                        )
                    ]
                ),
                sales=Decimal("1000000000"),
            ),
            Decimal(0),
            [],
            id="zero-profit-does-not-qualify",
        ),
        pytest.param(
            replace(
                make_draw(
                    matches=[
                        make_match(
                            event_number=number,
                            odds=Odds(
                                Decimal(2),
                                Decimal("3.99999999999999999999"),
                                Decimal(4),
                            ),
                            svenska_folket=SvenskaFolket(
                                Decimal("99.8"), Decimal(".1"), Decimal(".1")
                            ),
                        )
                        for number in (1, 2)
                    ]
                ),
                sales=Decimal("1000000000"),
            ),
            Decimal(0),
            ["22", "X2", "2X", "XX", "1X", "X1", "12", "21"],
            id="close-profits-and-stable-ties",
        ),
        pytest.param(
            replace(
                make_draw(matches=[make_match(odds=None)]),
                sales=Decimal("1000000000"),
            ),
            Decimal(0),
            None,
            id="missing-odds",
        ),
        pytest.param(
            make_draw(matches=[make_match()]),
            Decimal(0),
            None,
            id="missing-sales",
        ),
    ],
)
def test_select_system_returns_all_qualifying_rows_in_profit_order(
    draw, minimum, expected
):
    selection = select_system(draw, minimum, min_row_difference=1)

    assert (None if selection is None else [row.picks for row in selection.rows]) == (
        expected
    )
