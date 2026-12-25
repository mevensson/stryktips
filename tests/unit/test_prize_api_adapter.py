"""Prize-comparison API data through the production dependency seam."""

import json
from decimal import Decimal
from typing import Any

import pytest
import requests

from stryktips.core import create_dependencies
from stryktips.dependencies import Dependencies
from stryktips.models import DrawResult, MatchOutcome, PublishedPrize, SvenskaFolket

_DRAW_URL = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/4900"


def _draw_payload(sales: dict[str, Any], shares: dict[str, Any]) -> dict[str, Any]:
    return {
        "draw": {
            "drawNumber": 4900,
            **sales,
            "drawEvents": [
                {
                    "eventNumber": 1,
                    "svenskaFolket": shares,
                    "match": {
                        "participants": [
                            {"mediumName": "Home"},
                            {"mediumName": "Away"},
                        ],
                        "result": [{"type": 2, "home": 1, "away": 0}],
                    },
                }
            ],
        }
    }


@pytest.mark.parametrize(
    ("endpoint", "payload", "status", "expected", "error"),
    [
        (
            "draw",
            _draw_payload(
                {"currentNetSale": "21527062,00"}, {"one": "35", "x": "24", "two": "41"}
            ),
            200,
            (
                Decimal("21527062.00"),
                SvenskaFolket(Decimal(35), Decimal(24), Decimal(41)),
            ),
            None,
        ),
        (
            "draw",
            _draw_payload({}, {"one": "0", "x": "25", "two": "75"}),
            200,
            (None, SvenskaFolket(Decimal(0), Decimal(25), Decimal(75))),
            None,
        ),
        (
            "draw",
            _draw_payload({"currentNetSale": None}, {"one": "35", "two": "41"}),
            200,
            (None, None),
            None,
        ),
        (
            "draw",
            _draw_payload(
                {"currentNetSale": "0,00"}, {"one": "35", "x": None, "two": "41"}
            ),
            200,
            (Decimal("0"), None),
            None,
        ),
        (
            "result",
            {
                "result": {
                    "distribution": [
                        {"winDiv": 3, "amount": "136,00", "winners": 25703},
                        {"winDiv": 1, "amount": "0,00", "winners": 0},
                        {"winDiv": 0, "amount": "1241,50"},
                        {"winDiv": 2, "winners": 42},
                    ],
                    "events": [
                        {"eventNumber": 4, "cancelled": True},
                        {"eventNumber": 5, "cancelled": False},
                    ],
                }
            },
            200,
            DrawResult(
                prizes={
                    10: PublishedPrize(Decimal("136.00"), 25703),
                    11: PublishedPrize(None, 42),
                    12: PublishedPrize(Decimal("0.00"), 0),
                    13: PublishedPrize(Decimal("1241.50"), None),
                },
                lottery_picks={4: None},
            ),
            None,
        ),
        (
            "result",
            {"result": None},
            200,
            None,
            (ValueError, requests.RequestException),
        ),
        ("result", {"error": "server error"}, 500, None, requests.HTTPError),
    ],
    ids=[
        "draw-sales-and-shares",
        "missing-sales-and-zero-share",
        "missing-share-field",
        "null-share-and-zero-sales",
        "result-prizes-and-lottery",
        "null-result",
        "result-http-error",
    ],
)
def test_comparison_adapter_preserves_prize_data_and_unavailability(  # noqa: PLR0913 (case data and expected outcome)
    endpoint, payload, status, expected, error, monkeypatch
):
    calls = _stub_http(monkeypatch, payload, status)
    dependencies = create_dependencies()

    if error is not None:
        with pytest.raises(error):
            _fetch(dependencies, endpoint)
        actual = None
    else:
        actual = _fetch(dependencies, endpoint)

    assert (actual, calls) == (
        expected,
        [(f"{_DRAW_URL}{'/result' if endpoint == 'result' else ''}", 30)],
    )


def test_result_adapter_retains_published_lottery_picks(monkeypatch):
    payload = {
        "result": {
            "distribution": [{"winDiv": 0, "amount": "1241,50", "winners": 3}],
            "events": [
                {"eventNumber": 1, "cancelled": True, "outcome": "1"},
                {"eventNumber": 2, "cancelled": True, "outcome": "X"},
                {"eventNumber": 3, "cancelled": True, "outcome": "2"},
                {"eventNumber": 4, "cancelled": True},
                {"eventNumber": 5, "cancelled": False, "outcome": "1"},
            ],
        }
    }
    _stub_http(monkeypatch, payload, 200)
    dependencies = create_dependencies()

    result = dependencies.fetch_draw_result(4900)

    assert (result.prizes, result.lottery_picks) == (
        {13: PublishedPrize(Decimal("1241.50"), 3)},
        {
            1: MatchOutcome.HOME,
            2: MatchOutcome.DRAW,
            3: MatchOutcome.AWAY,
            4: None,
        },
    )


def test_draw_result_equality_includes_lottery_picks():
    assert DrawResult(prizes={}, lottery_picks={1: None}) != DrawResult(
        prizes={}, lottery_picks={1: MatchOutcome.HOME}
    )
    assert DrawResult(prizes={}) != DrawResult(prizes={}, lottery_picks={1: None})


def _stub_http(
    monkeypatch: pytest.MonkeyPatch, payload: dict[str, Any], status: int
) -> list[tuple[str, int]]:
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(payload).encode()
    calls: list[tuple[str, int]] = []

    def get(url: str, *, timeout: int) -> requests.Response:
        calls.append((url, timeout))
        return response

    monkeypatch.setattr(requests, "get", get)
    return calls


def _fetch(dependencies: Dependencies, endpoint: str) -> object:
    if endpoint == "draw":
        draw = dependencies.fetch_draw(4900)
        return draw.sales, draw.matches[0].svenska_folket
    return dependencies.fetch_draw_result(4900)
