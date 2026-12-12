"""End-to-end tests for the --date CLI flag."""

import json
from pathlib import Path
from typing import Any

import requests
from flexmock import flexmock

from stryktips import main

_FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_date_2025_05_10_finds_draw_4900(mock_response, capsys):  # noqa: PLR0915
    """--date 2025-05-10 finds draw 4900 and displays it."""
    datepicker_data = json.loads((_FIXTURES / "datepicker_2025_05.json").read_text())
    draw_data = json.loads((_FIXTURES / "draw_4900.json").read_text())

    flexmock(requests).should_receive("get").with_args(
        "https://api.spela.svenskaspel.se/draw/1/results/datepicker/"
        "?product=stryktipset&year=2025&month=5",
        timeout=30,
    ).and_return(mock_response(datepicker_data))

    flexmock(requests).should_receive("get").with_args(
        "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/4900",
        timeout=30,
    ).and_return(mock_response(draw_data))

    exit_code = main(["--date", "2025-05-10"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset v. 2025-19 (draw 4900)" in captured.out
    assert "Bournemou" in captured.out
    assert captured.err == ""


def test_date_2020_04_01_forward_scans_to_june(mock_response, capsys):  # noqa: PLR0915
    """--date 2020-04-01 forward-scans through empty months to find draw 4642."""
    empty_data: dict[str, list[Any]] = {"resultDates": []}
    for month in [4, 5]:
        flexmock(requests).should_receive("get").with_args(
            "https://api.spela.svenskaspel.se/draw/1/results/datepicker/"
            f"?product=stryktipset&year=2020&month={month}",
            timeout=30,
        ).and_return(mock_response(empty_data))

    june_data = json.loads((_FIXTURES / "datepicker_2020_06.json").read_text())
    flexmock(requests).should_receive("get").with_args(
        "https://api.spela.svenskaspel.se/draw/1/results/datepicker/"
        "?product=stryktipset&year=2020&month=6",
        timeout=30,
    ).and_return(mock_response(june_data))

    draw_data = json.loads((_FIXTURES / "draw_4642.json").read_text())
    flexmock(requests).should_receive("get").with_args(
        "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/4642",
        timeout=30,
    ).and_return(mock_response(draw_data))

    exit_code = main(["--date", "2020-04-01"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert (
        "Note: No draw found for 2020-04-01, using 2020-06-20 (draw 4642)"
        in captured.err
    )
    assert "Stryktips v. 2020-25 (draw 4642)" in captured.out
