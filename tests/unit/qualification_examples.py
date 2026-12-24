"""Shared reduced Draws for qualification boundaries and ranking."""

from dataclasses import replace
from decimal import Decimal

from stryktips.models import Draw, Odds, SvenskaFolket
from tests.builders import make_draw, make_match


def exact_minimum_draw() -> Draw:
    # XX, X2, 2X and 22 each have gross 1.50 kr.
    return replace(
        make_draw(
            matches=[
                make_match(
                    odds=Odds(Decimal(2), Decimal(4), Decimal(4)),
                    svenska_folket=SvenskaFolket(Decimal(98), Decimal(1), Decimal(1)),
                ),
                make_match(
                    event_number=2,
                    odds=Odds(Decimal(5), Decimal("2.5"), Decimal("2.5")),
                    svenska_folket=SvenskaFolket(Decimal(74), Decimal(13), Decimal(13)),
                ),
            ]
        ),
        sales=Decimal("1000000000"),
    )


def zero_profit_draw(home_odds: Decimal = Decimal(15)) -> Draw:
    # With default Odds, X and 2 have gross exactly 1 kr.
    return replace(
        make_draw(
            matches=[
                make_match(
                    odds=Odds(home_odds, Decimal("1.25"), Decimal("7.5")),
                    svenska_folket=SvenskaFolket(
                        Decimal("99.35"), Decimal("0.65"), Decimal(0)
                    ),
                )
            ]
        ),
        sales=Decimal("1000000000"),
    )


def close_profits_draw() -> Draw:
    return replace(
        make_draw(
            matches=[
                make_match(
                    event_number=number,
                    odds=Odds(
                        Decimal(2), Decimal("3.99999999999999999999"), Decimal(4)
                    ),
                    svenska_folket=SvenskaFolket(
                        Decimal("99.8"), Decimal(".1"), Decimal(".1")
                    ),
                )
                for number in (1, 2)
            ]
        ),
        sales=Decimal("1000000000"),
    )
