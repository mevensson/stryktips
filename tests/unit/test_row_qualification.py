"""Reduced examples with all omitted Matches certain hits."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.models import Draw, Odds, SvenskaFolket
from stryktips.selection_format import format_selection
from stryktips.system_selection import select_rows
from tests.builders import make_draw, make_match


# For result 11, the public 11-correct fraction is .0052 and the prize is
# exactly 15 kr. Rows XX, X2, 2X and 22 each have gross 1.50 kr.
# In the one-Match example, X and 2 have gross exactly 1 kr.
@pytest.mark.parametrize(
    ("matches", "minimum", "expected_count"),
    [
        (
            [
                make_match(
                    odds=Odds(Decimal(2), Decimal(4), Decimal(4)),
                    svenska_folket=SvenskaFolket(Decimal(98), Decimal(1), Decimal(1)),
                ),
                make_match(
                    event_number=2,
                    odds=Odds(Decimal(5), Decimal("2.5"), Decimal("2.5")),
                    svenska_folket=SvenskaFolket(Decimal(74), Decimal(13), Decimal(13)),
                ),
            ],
            "0.50",
            4,
        ),
        (
            [
                make_match(
                    odds=Odds(Decimal(2), Decimal(4), Decimal(4)),
                    svenska_folket=SvenskaFolket(Decimal(98), Decimal(1), Decimal(1)),
                ),
                make_match(
                    event_number=2,
                    odds=Odds(Decimal(5), Decimal("2.5"), Decimal("2.5")),
                    svenska_folket=SvenskaFolket(Decimal(74), Decimal(13), Decimal(13)),
                ),
            ],
            "0.50000000000000000001",
            0,
        ),
        (
            [
                make_match(
                    odds=Odds(Decimal(15), Decimal("1.25"), Decimal("7.5")),
                    svenska_folket=SvenskaFolket(
                        Decimal("99.35"), Decimal("0.65"), Decimal(0)
                    ),
                )
            ],
            "0",
            0,
        ),
    ],
)
def test_qualification_requires_positive_profit_at_least_minimum(
    matches, minimum, expected_count
):
    draw = replace(make_draw(matches=matches), sales=Decimal("1000000000"))

    selection = select_rows(draw, Decimal(minimum), 1)

    assert selection is not None
    assert selection.qualifying_count == expected_count


def test_distinct_exact_profits_with_identical_float_values_rank_by_profit():
    matches = [
        make_match(
            event_number=number,
            odds=Odds(Decimal(2), Decimal("3.99999999999999999999"), Decimal(4)),
            svenska_folket=SvenskaFolket(Decimal("99.8"), Decimal(".1"), Decimal(".1")),
        )
        for number in (1, 2)
    ]

    draw = replace(make_draw(matches=matches), sales=Decimal("1000000000"))
    selection = select_rows(draw, Decimal(0), 1)

    # X is slightly more likely than 2. Both have the same public share.
    # For 22, the paying 11-correct results include 1X and X1 instead of 12
    # and 21. The paying 12-correct results X2 and 2X have the same weights.
    assert selection is not None
    assert selection.rows[0].picks == "22"


def test_full_valuation_rounds_the_exact_half_cent_including_13():
    # Probabilities 800/8000, 6403/8000 and 797/8000.
    odds = Odds(Decimal(6403 * 797), Decimal(800 * 797), Decimal(800 * 6403))
    match = make_match(
        odds=odds,
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )

    draw = replace(make_draw(matches=[match]), sales=Decimal("1000000000"))
    report = format_selection(select_rows(draw, Decimal(0), 1))

    # 1.50 for 12 plus 40 * 6403/8000 for 13 is exactly 33.515.
    assert "Row 1: X 0.50 33.52" in report


def test_13_only_cap_displays_exact_half_even_valuation_and_qualification_legend():
    match = make_match(
        odds=Odds(Decimal(455), Decimal(56), Decimal(520)),
        svenska_folket=SvenskaFolket(
            Decimal("99.35"), Decimal("0.000001"), Decimal("0.649999")
        ),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal(5000052))

    report = format_selection(select_rows(draw, Decimal("0.50"), 1))

    assert report == (
        "Selected Rows: expected profit from 10–12 (kr), RowValuation (kr)\n"
        "Row 1: X 0.50 1056262.48 *\n"
        "* Payments capped at the available tier pool for 10–12 may affect "
        "qualification; a cap for 13 alone cannot."
    )


def test_cap_below_floor_prevents_qualification():
    draw = replace(_draw(), sales=Decimal(10))

    report = format_selection(select_rows(draw, Decimal("0.50"), 2))

    # The 12-correct pool is .975 kr, below the 15 kr floor.
    assert report == "System unavailable: 0 qualifying Rows; 2 requested."


def test_unpriceable_13_correct_is_displayed_as_na():
    draw = _draw()

    report = format_selection(select_rows(draw, Decimal("0.50"), 2))

    assert report.splitlines()[1:3] == [
        "Row 1: X 0.50 33.50",
        "Row 2: 2 0.50 N/A",
    ]


def test_exact_half_cent_profit_at_minimum_displays_rounded_up():
    match = make_match(
        odds=Odds(Decimal(2797), Decimal(406), Decimal(406)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    draw = replace(make_draw(matches=[match]), sales=Decimal("1000000000"))

    report = format_selection(select_rows(draw, Decimal("0.015"), 1))

    # A home result has probability 203/3000 and pays 15 kr for 12 hits.
    assert report.splitlines()[1].startswith("Row 1: X 0.02 ")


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

    draw = replace(make_draw(matches=[first, match]), sales=Decimal("1000000000"))
    selection = select_rows(draw, Decimal(0), 1)

    assert selection is not None
    assert selection.qualifying_count == 1
    assert [row.picks for row in selection.rows] == ["X1"]


def test_selection_requires_public_shares_even_when_odds_are_available():
    draw = make_draw(matches=[make_match(svenska_folket=None)])

    with pytest.raises(ValueError, match="public shares"):
        select_rows(draw, Decimal(0), 1)


def test_tied_single_one_rows_are_ranked_in_1x2_order():
    shares = SvenskaFolket(Decimal(70), Decimal(15), Decimal(15))
    draw = replace(
        make_draw(
            matches=[
                make_match(event_number=number, svenska_folket=shares)
                for number in range(1, 14)
            ]
        ),
        sales=Decimal("1000000000"),
    )

    selection = select_rows(draw, Decimal(0), 8193)

    assert selection is not None
    assert next(row.picks for row in selection.rows if row.picks.count("1") == 1) == (
        "1XXXXXXXXXXXX"
    )


def _draw() -> Draw:
    match = make_match(
        odds=Odds(Decimal(10), Decimal("1.25"), Decimal(10)),
        svenska_folket=SvenskaFolket(Decimal("99.35"), Decimal("0.65"), Decimal(0)),
    )
    return replace(make_draw(matches=[match]), sales=Decimal("1000000000"))
