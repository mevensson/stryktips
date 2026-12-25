"""Score-based commands do not look up official lottery picks."""

from datetime import date
from decimal import Decimal

import pytest

from stryktips.dependencies import Dependencies
from stryktips.models import DatepickerEntry, Odds
from tests.builders import make_dependencies, make_draw, make_match
from tests.cli_harness import run_main


def test_fetch_displays_only_full_time_results(score_dependencies, capsys):
    status = run_main(score_dependencies, ["fetch", "--draw", "4900"])
    captured = capsys.readouterr()

    displayed = [line.split(" | ")[1] for line in captured.out.splitlines()[1:]]
    assert (status, captured.err, displayed) == (0, "", ["2", "?"])


def test_prediction_quality_uses_only_full_time_results(score_dependencies, capsys):
    status = run_main(
        score_dependencies,
        "check-odds --start-draw 4900 --end-draw 4900 --sigma 0.01".split(),
    )
    captured = capsys.readouterr()

    lines = captured.out.splitlines()
    observed = [line.split(" | ")[3].strip() for line in lines if line[:1].isdigit()]
    assert (status, captured.err, lines[0], observed) == (
        0,
        "",
        "eligible: 1, excluded: 0, predictions: 3",
        ["100.0%", "0.0%", "0.0%"],
    )


@pytest.fixture
def score_dependencies() -> Dependencies:
    day = date(2025, 5, 10)
    odds = Odds(Decimal(2), Decimal(4), Decimal(8))
    draw = make_draw(
        draw_number=4900,
        matches=[
            make_match(home_score=0, away_score=1, odds=odds),
            make_match(event_number=2, home_score=None, away_score=None, odds=odds),
        ],
    )
    return make_dependencies(
        {(2025, 5): [DatepickerEntry(day, 4900)]}, draws={4900: draw}, today=day
    )
