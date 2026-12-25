"""Historical scoring must be independent of pre-close System forecasts."""

from dataclasses import replace
from decimal import Decimal

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import DrawResult, Odds, PublishedPrize, SvenskaFolket
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main
from tests.unit.report_table import report_table


@pytest.mark.parametrize(("home_score", "prize"), [(1, 0), (1, 100000)])
def test_forecast_weights_both_missed_outcomes_independently_of_history(
    home_score, prize, capsys
):
    dependencies = _historical_draw(home_score, prize)

    run_main(
        dependencies,
        ["check-system", "--draw", "1", "--min-profit", "0", "--max-rows", "1"],
    )
    output = capsys.readouterr().out

    historical_12 = report_table(output)["12"]
    assert (historical_12[3], historical_12[5]) == (
        "1" if home_score else "0",
        f"{prize if home_score else 0:,}".replace(",", " ") + " kr",
    )

    # Condition on Match 1 (probabilities .5/.3/.2, public shares .6/.1/.3).
    # For m misses among the last 12, probability C(12,m)/2**12, public hits
    # are Bin(12-m,.2) + Bin(m,.4) plus the first Match's Bernoulli trial.
    # Expected tier payments: 75.218409, 228.698510, 2095.862993, 46491.622925.
    # At most two misses in the last 12, or three and a correct first pick.
    assert [
        (parts[0], parts[1], parts[4])
        for parts in report_table(output).values()
        if parts[0] in {"10", "11", "12", "13", "10–13"}
    ] == [
        ("10", "2.7%", "75 kr"),
        ("11", "0.7%", "229 kr"),
        ("12", "0.1%", "2 096 kr"),
        ("13", "0.0%", "46 492 kr"),
        ("10–13", "3.5%", "48 891 kr"),
    ]


def _historical_draw(home_score: int, prize: int) -> Dependencies:
    first = make_match(
        home_score=home_score,
        odds=Odds(Decimal(6), Decimal(10), Decimal(15)),
        svenska_folket=SvenskaFolket(Decimal(60), Decimal(10), Decimal(30)),
    )
    rest = [
        make_match(
            event_number=number,
            home_score=0,
            away_score=1,
            odds=Odds(Decimal(4), Decimal(4), Decimal(2)),
            svenska_folket=SvenskaFolket(Decimal(40), Decimal(40), Decimal(20)),
        )
        for number in range(2, 14)
    ]
    result = DrawResult({12: PublishedPrize(Decimal(prize), 1)})
    return replace(
        make_dependencies(
            draws={
                1: replace(
                    make_draw(matches=[*rest, first]), sales=Decimal("1000000000000")
                )
            }
        ),
        fetch_draw_result=lambda number: result,
    )
