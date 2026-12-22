"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Draw, Odds, SvenskaFolket
from stryktips.selection_format import format_selection
from stryktips.system_selection import select_rows
from tests.builders import make_draw, make_match


def test_exact_minimum_qualifies_and_above_pool_contribution_is_flagged():
    draw = replace(_draw(), sales=Decimal(10))

    report = format_selection(select_rows(draw, Decimal("0.50"), 2))

    # Missing 1 pays .0975 / .0065 = 15 kr with probability .1.
    # Only X has a priceable 13-correct fraction (.0065).
    assert report.splitlines()[1:3] == [
        "Row 1: X 0.50 33.50 *",
        "Row 2: 2 0.50 N/A *",
    ]


@pytest.mark.parametrize(
    ("minimum", "count", "available"), [("0.51", 1, 0), ("0", 3, 2)]
)
def test_no_smaller_system_or_credit_for_13(minimum, count, available):
    draw = _draw()

    report = format_selection(select_rows(draw, Decimal(minimum), count))

    assert report == (
        f"System unavailable: {available} qualifying Rows; {count} requested."
    )


def test_unpriceable_11_correct_prevents_qualification_despite_12_correct_profit():
    first = make_match(
        odds=Odds(Decimal("1.25"), Decimal(10), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    match = make_match(
        event_number=2,
        svenska_folket=SvenskaFolket(Decimal(100), Decimal(0), Decimal(0)),
    )

    selection = select_rows(make_draw(matches=[first, match]), Decimal(0), 1)

    assert selection is not None
    assert selection.qualifying_count == 1


def test_selection_requires_public_shares_even_when_odds_are_available():
    draw = make_draw(matches=[make_match(svenska_folket=None)])

    with pytest.raises(ValueError, match="public shares"):
        select_rows(draw, Decimal(0), 1)


def _draw() -> Draw:
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    return make_draw(matches=[match])
