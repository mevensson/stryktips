"""Sales affect warnings only, even when a prize exactly exhausts its pool."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Odds, SvenskaFolket
from stryktips.system_selection import select_rows
from tests.builders import make_draw, make_match


def test_payout_of_exactly_the_available_pool_does_not_trigger_a_warning():
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.9936"), Decimal("0.0064"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(15625))

    selection = select_rows(draw, Decimal(0), 1)

    # 1 / .000064 = 15625, so the 12-correct payout is the entire pool.
    assert selection is not None
    assert not selection.rows[0].above_pool


@pytest.mark.parametrize(("sales", "affected"), [(199, True), (200, False)])
def test_qualification_warning_compares_payout_to_known_pool(sales, affected):
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.5"), Decimal("0.5"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(sales))

    selection = select_rows(draw, Decimal("0.50"), 1)

    # The 12-correct payout is .0975 / .005 = 19.50, the pool at sales of 200.
    assert selection is not None
    row = selection.rows[0]
    assert row.above_pool is affected
    assert row.profit == pytest.approx(0.95)
