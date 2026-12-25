"""API client for fetching Stryktipset data."""

from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import requests

from stryktips.models import (
    DatepickerEntry,
    Draw,
    DrawResult,
    Match,
    MatchOutcome,
    Odds,
    PublishedPrize,
    SvenskaFolket,
)
from stryktips.odds import derive_outcome_probability

_RESULT_TYPE_FULLTIME = 2
_NOT_FOUND = 404
_MIN_PARTICIPANTS = 2
_API_DRAWS = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws"
_API_DATEPICKER = "https://api.spela.svenskaspel.se/draw/1/results/datepicker"
_MATCH_OUTCOMES = {outcome.value: outcome for outcome in MatchOutcome}


class DrawNotFoundError(requests.RequestException):
    """Raised when a requested draw is absent (HTTP 404)."""


def fetch_draw(draw_number: int) -> Draw:
    """Fetch Stryktipset draw data for a specific draw.

    Args:
        draw_number: The draw number to fetch.

    Returns:
        A Draw containing parsed match data.
    """
    response = _request_draw(draw_number)
    draw_data = _extract_draw_data(response, draw_number)
    return _parse_draw(draw_data)


def fetch_draw_result(draw_number: int) -> DrawResult:
    """Fetch published prize tiers and lottery-decided events for a Draw."""
    response = requests.get(f"{_API_DRAWS}/{draw_number}/result", timeout=30)
    response.raise_for_status()
    data = response.json().get("result")
    if data is None:
        raise ValueError(f"Result for Draw {draw_number} is unavailable")
    lottery_picks = {
        event["eventNumber"]: _MATCH_OUTCOMES.get(event.get("outcome"))
        for event in data.get("events") or []
        if event.get("cancelled")
    }
    return DrawResult(
        prizes={
            13 - tier["winDiv"]: PublishedPrize(
                amount=_optional_decimal(tier.get("amount")),
                winners=tier.get("winners"),
            )
            for tier in data.get("distribution") or []
        },
        lottery_event_numbers=frozenset(lottery_picks),
        lottery_picks=lottery_picks,
    )


def fetch_draws_by_month(year: int, month: int) -> list[DatepickerEntry]:
    """Fetch datepicker entries for a given month.

    Args:
        year: The year to query.
        month: The month to query (1-12).

    Returns:
        A list of DatepickerEntry for draws in that month.
    """
    response = _request_datepicker_month(year, month)
    entries = _extract_datepicker_data(response)
    return [_parse_datepicker_entry(entry) for entry in entries]


def _request_draw(draw_number: int) -> requests.Response:
    url = f"{_API_DRAWS}/{draw_number}"
    return requests.get(url, timeout=30)


def _extract_draw_data(response: requests.Response, draw_number: int) -> dict[str, Any]:
    if response.status_code == _NOT_FOUND:
        raise DrawNotFoundError(f"Draw {draw_number} not found")
    response.raise_for_status()

    draw_data: dict[str, Any] | None = response.json().get("draw", {})
    if draw_data is None:
        raise DrawNotFoundError(f"Draw {draw_number} not found")
    return draw_data


def _parse_draw(draw_data: dict[str, Any]) -> Draw:
    matches = [_parse_match(event) for event in draw_data.get("drawEvents", [])]
    return Draw(
        draw_number=draw_data.get("drawNumber", 0),
        matches=matches,
        draw_comment=draw_data.get("drawComment"),
        reg_close_time=_parse_datetime(draw_data.get("regCloseTime")),
        sales=_optional_decimal(draw_data.get("currentNetSale")),
    )


def _request_datepicker_month(year: int, month: int) -> requests.Response:
    url = f"{_API_DATEPICKER}/?product=stryktipset&year={year}&month={month}"
    return requests.get(url, timeout=30)


def _extract_datepicker_data(response: requests.Response) -> list[dict[str, Any]]:
    if response.status_code == _NOT_FOUND:
        return []
    response.raise_for_status()

    data = response.json()
    entries: list[dict[str, Any]] = (
        data.get("resultDates") or data.get("datepicker") or []
    )
    return entries


def _parse_datepicker_entry(entry: dict[str, Any]) -> DatepickerEntry:
    raw_date = entry["date"]
    if "T" in raw_date:
        raw_date = raw_date.split("T")[0]
    return DatepickerEntry(
        date=date.fromisoformat(raw_date),
        draw_number=entry["drawNumber"],
    )


def _parse_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def _parse_match(event: dict[str, Any]) -> Match:
    match = event["match"]
    home_team, away_team = _parse_participants(match)
    home_score, away_score = _parse_scores(match)
    svenska_folket = _parse_svenska_folket(event)
    odds = _parse_odds(event)
    outcome_probability = derive_outcome_probability(odds)

    return Match(
        event_number=event["eventNumber"],
        home_team=home_team,
        away_team=away_team,
        home_score=home_score,
        away_score=away_score,
        svenska_folket=svenska_folket,
        odds=odds,
        outcome_probability=outcome_probability,
    )


def _parse_participants(match: dict[str, Any]) -> tuple[str, str]:
    participants = match.get("participants") or []
    if len(participants) < _MIN_PARTICIPANTS:
        msg = "Match is missing home/away participants"
        raise ValueError(msg)
    return participants[0]["mediumName"], participants[1]["mediumName"]


def _parse_scores(match: dict[str, Any]) -> tuple[int | None, int | None]:
    for r in match.get("result", []):
        if r["type"] == _RESULT_TYPE_FULLTIME:
            return int(r["home"]), int(r["away"])
    return None, None


def _parse_svenska_folket(event: dict[str, Any]) -> SvenskaFolket | None:
    sf = event.get("svenskaFolket")
    if sf and all(sf.get(key) is not None for key in ("one", "x", "two")):
        one, x, two = _parse_three_decimal(sf)
        return SvenskaFolket(one=one, x=x, two=two)
    return None


def _parse_odds(event: dict[str, Any]) -> Odds | None:
    start_odds = event.get("startOdds")
    if start_odds:
        home, draw, away = _parse_three_decimal(start_odds)
        return Odds(home=home, draw=draw, away=away)
    return None


def _parse_three_decimal(source: Mapping[str, Any]) -> tuple[Decimal, Decimal, Decimal]:
    """Parse the one/x/two decimal fields shared by odds and svenskaFolket."""
    return (
        _parse_swedish_decimal(source.get("one", "0")),
        _parse_swedish_decimal(source.get("x", "0")),
        _parse_swedish_decimal(source.get("two", "0")),
    )


def _parse_swedish_decimal(value: object) -> Decimal:
    if value is None:
        return Decimal(0)
    return Decimal(str(value).replace(",", "."))


def _optional_decimal(value: object) -> Decimal | None:
    return None if value is None else _parse_swedish_decimal(value)
