"""Unit tests for stryktipset API client."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import requests
from flexmock import flexmock

from stryktips.api import DrawNotFoundError, fetch_draw, fetch_draws_by_month
from stryktips.models import DatepickerEntry, Draw, Odds, SvenskaFolket

_API_URL = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/"
_MAY_2025_DATEPICKER_URL = (
    "https://api.spela.svenskaspel.se/draw/1/results/datepicker/"
    "?product=stryktipset&year=2025&month=5"
)
_FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def mock_api_response():
    """Load the real API response for draw 4900."""
    return json.loads((_FIXTURES / "draw_4900.json").read_text())


@pytest.fixture
def stub_draw_4900_request(mock_api_response, mock_response):
    """Stub the API request for draw 4900."""
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}4900",
        timeout=30,
    ).and_return(mock_response(mock_api_response))


def test_fetch_draw_returns_all_13_matches(stub_draw_4900_request):
    """Fetching draw 4900 returns a draw with 13 matches."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    assert len(draw.matches) == 13


def test_fetch_draw_parses_draw_number(stub_draw_4900_request):
    """The API draw number is stored on the Draw."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    assert draw.draw_number == 4900


def test_fetch_draw_parses_draw_comment(stub_draw_4900_request):
    """drawComment from the API response is stored in Draw.draw_comment."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    assert draw.draw_comment == "Stryktipset v. 2025-19"


def test_fetch_draw_parses_reg_close_time(stub_draw_4900_request):
    """regCloseTime from the API response is stored as a datetime."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    close_time = draw.reg_close_time
    assert close_time is not None
    assert close_time.isoformat() == "2025-05-10T15:59:00+02:00"


def test_fetch_draw_parses_start_odds_for_first_match(stub_draw_4900_request):
    """First match's startOdds are parsed into an Odds object."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    assert draw.matches[0].odds == Odds(
        home=Decimal("2.50"),
        draw=Decimal("3.70"),
        away=Decimal("2.80"),
    )


def test_fetch_draw_parses_outcome_probabilities(stub_draw_4900_request):
    """First match's outcome probability is computed from startOdds."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    probabilities = draw.matches[0].outcome_probability
    assert probabilities is not None
    assert (
        probabilities.home,
        probabilities.draw,
        probabilities.away,
    ) == pytest.approx(
        (Decimal("0.3893"), Decimal("0.2631"), Decimal("0.3476")),
        abs=Decimal("0.0001"),
    )


def test_fetch_draw_parses_odds_for_all_matches(stub_draw_4900_request):
    """Every match in the draw has parsed odds."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    for match in draw.matches:
        assert match.odds is not None, f"Match {match.event_number} has no odds"


def test_fetch_draw_derives_probabilities_for_all_matches(stub_draw_4900_request):
    """Every match in the draw has a derived outcome probability."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    for match in draw.matches:
        assert match.outcome_probability is not None, (
            f"Match {match.event_number} has no outcome probability"
        )


def test_fetch_draw_parses_svenska_folket_as_decimal(stub_draw_4900_request):
    """svenskaFolket percentages are parsed into Decimal values."""
    # Act
    draw = fetch_draw(4900)

    # Assert
    assert draw.matches[0].svenska_folket == SvenskaFolket(
        one=Decimal("35"),
        x=Decimal("24"),
        two=Decimal("41"),
    )


def test_fetch_draw_handles_empty_response(mock_response):
    """Empty events list yields a draw with zero matches."""
    # Arrange
    empty: dict[str, Any] = {"draw": {"drawEvents": []}}
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}99999",
        timeout=30,
    ).and_return(mock_response(empty))

    # Act
    draw = fetch_draw(99999)

    # Assert
    assert draw.matches == []


@pytest.mark.parametrize(
    ("away_odds", "parsed_away_odds"),
    [("0", Decimal("0")), (None, Decimal("0")), ("-1.25", Decimal("-1.25"))],
    ids=["zero", "null", "negative"],
)
def test_fetch_draw_keeps_unusable_odds_without_deriving_probability(
    mock_response, away_odds, parsed_away_odds
):
    # Arrange
    response: dict[str, Any] = {
        "draw": {
            "drawEvents": [
                {
                    "eventNumber": 1,
                    "match": {
                        "participants": [
                            {"mediumName": "Home"},
                            {"mediumName": "Away"},
                        ],
                        "result": [{"type": 2, "home": 1, "away": 0}],
                    },
                    "startOdds": {"one": "2.50", "x": "3.70", "two": away_odds},
                },
            ]
        }
    }
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}5001",
        timeout=30,
    ).and_return(mock_response(response))

    # Act
    draw = fetch_draw(5001)

    # Assert
    match = draw.matches[0]
    assert match.odds == Odds(
        home=Decimal("2.50"),
        draw=Decimal("3.70"),
        away=parsed_away_odds,
    )
    assert match.outcome_probability is None


def test_fetch_draw_leaves_scores_unset_without_full_time_result(
    mock_api_response, mock_response
):
    event = mock_api_response["draw"]["drawEvents"][0]
    event["match"]["result"] = [{"type": 1, "home": 1, "away": 0}]
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}4900", timeout=30
    ).and_return(mock_response(mock_api_response))

    match = fetch_draw(4900).matches[0]

    assert (match.home_score, match.away_score) == (None, None)


def test_fetch_draw_leaves_odds_and_probability_unset_without_start_odds(
    mock_api_response, mock_response
):
    mock_api_response["draw"]["drawEvents"][0].pop("startOdds")
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}4900", timeout=30
    ).and_return(mock_response(mock_api_response))

    match = fetch_draw(4900).matches[0]

    assert (match.odds, match.outcome_probability) == (None, None)


@pytest.mark.parametrize(
    "participants",
    [
        [],
        [{"mediumName": "Home"}],
    ],
    ids=["no-participants", "one-participant"],
)
def test_fetch_draw_raises_on_missing_participants(mock_response, participants):
    """A match without home/away participants raises ValueError."""
    # Arrange
    bad_event: dict[str, Any] = {
        "draw": {
            "drawEvents": [
                {"eventNumber": 1, "match": {"participants": participants}},
            ]
        }
    }
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}5000",
        timeout=30,
    ).and_return(mock_response(bad_event))

    # Act / Assert
    with pytest.raises(ValueError, match="participants"):
        fetch_draw(5000)


def test_fetch_draw_raises_draw_not_found_on_404():
    """A 404 response raises DrawNotFoundError."""
    # Arrange
    response = requests.Response()
    response.status_code = 404
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}4900",
        timeout=30,
    ).and_return(response)

    # Act / Assert
    with pytest.raises(DrawNotFoundError):
        fetch_draw(4900)


def test_fetch_draw_raises_draw_not_found_on_null_draw(mock_response):
    """A 200 response with a null draw raises DrawNotFoundError."""
    # Arrange
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}4971",
        timeout=30,
    ).and_return(mock_response({"draw": None, "error": {"code": 404}}))

    # Act / Assert
    with pytest.raises(DrawNotFoundError):
        fetch_draw(4971)


@pytest.mark.parametrize("status_code", [403, 500])
def test_fetch_draw_propagates_other_http_errors(status_code):
    # Arrange
    response = requests.Response()
    response.status_code = status_code
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}4900", timeout=30
    ).and_return(response)

    # Act
    with pytest.raises(requests.HTTPError) as error:
        fetch_draw(4900)

    # Assert
    assert error.value.response is response


def test_fetch_draw_uses_defaults_when_draw_key_is_absent(mock_response):
    # Arrange
    flexmock(requests).should_receive("get").with_args(
        f"{_API_URL}4900", timeout=30
    ).and_return(mock_response({}))

    # Act
    draw = fetch_draw(4900)

    # Assert
    assert draw == Draw(draw_number=0, matches=[])


def test_fetch_draws_by_month_returns_parsed_entries(mock_response):
    """fetch_draws_by_month returns DatepickerEntry list from the API."""
    # Arrange
    api_response = {
        "datepicker": [
            {"date": "2025-05-05", "drawNumber": 4898},
            {"date": "2025-05-10T00:00:00+02:00", "drawNumber": 4900},
        ]
    }
    flexmock(requests).should_receive("get").with_args(
        _MAY_2025_DATEPICKER_URL,
        timeout=30,
    ).and_return(mock_response(api_response))

    # Act
    entries = fetch_draws_by_month(2025, 5)

    # Assert
    assert entries == [
        DatepickerEntry(date=date(2025, 5, 5), draw_number=4898),
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
    ]


def test_fetch_draws_by_month_returns_empty_on_404(mock_response):
    """fetch_draws_by_month returns [] when the API answers 404."""
    # Arrange
    flexmock(requests).should_receive("get").with_args(
        _MAY_2025_DATEPICKER_URL,
        timeout=30,
    ).and_return(mock_response({}, status_code=404))

    # Act
    entries = fetch_draws_by_month(2025, 5)

    # Assert
    assert entries == []


@pytest.mark.parametrize("status_code", [403, 500])
def test_fetch_draws_by_month_propagates_other_http_errors(status_code):
    # Arrange
    response = requests.Response()
    response.status_code = status_code
    flexmock(requests).should_receive("get").with_args(
        _MAY_2025_DATEPICKER_URL, timeout=30
    ).and_return(response)

    # Act
    with pytest.raises(requests.HTTPError) as error:
        fetch_draws_by_month(2025, 5)

    # Assert
    assert error.value.response is response


@pytest.mark.parametrize(
    ("result_dates", "expected"),
    [
        (
            [{"date": "2025-05-10", "drawNumber": 4900}],
            DatepickerEntry(date=date(2025, 5, 10), draw_number=4900),
        ),
        ([], DatepickerEntry(date=date(2025, 5, 5), draw_number=4898)),
    ],
    ids=["prefer-result-dates", "fall-back-to-datepicker"],
)
def test_fetch_draws_by_month_selects_entry_source(
    mock_response, result_dates, expected
):
    # Arrange
    api_response = {
        "resultDates": result_dates,
        "datepicker": [{"date": "2025-05-05", "drawNumber": 4898}],
    }
    flexmock(requests).should_receive("get").with_args(
        _MAY_2025_DATEPICKER_URL, timeout=30
    ).and_return(mock_response(api_response))

    # Act
    entries = fetch_draws_by_month(2025, 5)

    # Assert
    assert entries == [expected]
