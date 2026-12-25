"""Fixed Row regression using Svenska Spel draw/1/stryktipset/draws/4979."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Odds, SvenskaFolket
from stryktips.system_selection import select_system
from tests.builders import make_draw, make_match


def test_draw_4979_caps_both_profit_and_the_13_correct_contribution():
    # Archived startOdds and svenskaFolket, in event order.
    inputs = [
        ("1.52 4.60 6.25", "73 18 9"),
        ("1.50 4.80 6.75", "65 23 12"),
        ("1.27 6.40 12.50", "81 13 6"),
        ("4.10 3.85 1.89", "15 22 63"),
        ("2.45 3.15 3.25", "43 30 27"),
        ("1.61 4.10 6.00", "69 21 10"),
        ("3.05 3.15 2.40", "21 30 49"),
        ("1.67 4.00 4.60", "69 19 12"),
        ("2.12 3.75 3.05", "45 25 30"),
        ("1.82 3.80 3.95", "63 21 16"),
        ("2.80 3.40 2.43", "37 28 35"),
        ("2.35 3.55 2.80", "51 26 23"),
        ("3.30 3.55 2.02", "24 29 47"),
    ]
    matches = [
        make_match(
            event_number=number,
            odds=Odds(*map(Decimal, odds.split())),
            svenska_folket=SvenskaFolket(*map(Decimal, shares.split())),
        )
        for number, (odds, shares) in enumerate(inputs, 1)
    ]
    draw = replace(
        make_draw(draw_number=4979, matches=matches), sales=Decimal(18480906)
    )

    selection = select_system(draw, Decimal(0), max_rows=5000, min_row_difference=1)

    assert selection is not None
    row = next(row for row in selection.rows if row.picks == "22X1221222221")
    assert row.valuation is not None
    assert (row.profit, row.valuation, row.valuation - row.profit - 1) == pytest.approx(
        (0.1573927751, 1.1886546163, 0.0312618412)
    )
