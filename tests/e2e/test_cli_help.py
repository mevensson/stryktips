import os
import re
import subprocess
import sys


def test_command_help_explains_delayed_terminal_progress():
    help_text = " ".join(_help("fetch").lower().split())

    assert "progress" in help_text
    assert "one second" in help_text
    assert "stderr" in help_text and "terminal" in help_text


def test_top_level_help_describes_all_commands():
    help_text = _help()

    assert "{fetch,check-odds,check-system}" in help_text
    assert re.search(r"fetch\s+Display a single Draw", help_text)
    assert re.search(r"check-odds\s+Report Prediction Quality", help_text)
    assert re.search(r"check-system\s+\w+", help_text)
    assert _options(help_text) == ["--help"]


def test_fetch_help_lists_only_draw_selectors_in_order():
    help_text = _help("fetch")

    assert _options(help_text) == ["--help", "--draw", "--date", "--week"]
    text = " ".join(help_text.split())
    assert "(--draw DRAW | --date DATE | --week WEEK)" in text
    assert "YYYY-MM-DD" in text
    assert "YYYY.WW[.N]" in text
    assert "on or after" in text
    assert "one-based index (default: 1)" in text


def test_check_system_help_explains_draw_replay():
    help_text = _help("check-system")

    assert all(span in help_text for span in ("10–11", "10–12"))
    assert "currentNetSale" in help_text
    assert "positive" in help_text
    text = " ".join(help_text.split()).lower()
    assert "row difference" in text
    assert "default: 3" in text
    assert "unlimited" in text
    assert "official lottery picks" in text
    assert all(
        term in text for term in ("hit %", "expected rows", "actual rows", "10–13")
    )


def test_check_system_help_explains_correct_row_qualification():
    text = " ".join(_help("check-system").split()).lower()

    assert "how many correct rows qualify" in text
    assert "unrounded profit is positive and at least --min-profit" in text


def test_check_system_help_lists_period_bounds_and_default_end():
    help_text = _help("check-system")

    text = " ".join(help_text.split()).lower()
    assert "period" in text
    assert "on or before today" in text
    assert _options(help_text) == [
        "--help",
        "--draw",
        "--date",
        "--week",
        "--start-draw",
        "--start-date",
        "--start-week",
        "--end-draw",
        "--end-date",
        "--end-week",
        "--min-profit",
        "--max-rows",
        "--min-row-difference",
    ]


def test_check_odds_help_lists_bounds_then_precision_target():
    help_text = _help("check-odds")

    assert _options(help_text) == [
        "--help",
        "--start-draw",
        "--start-date",
        "--start-week",
        "--end-draw",
        "--end-date",
        "--end-week",
        "--sigma",
    ]
    text = " ".join(help_text.split())
    assert (
        "(--start-draw START_DRAW | --start-date START_DATE | --start-week START_WEEK)"
        in text
    )
    assert "[--end-draw END_DRAW | --end-date END_DATE | --end-week END_WEEK]" in text


def test_check_odds_help_explains_formats_and_defaults():
    text = " ".join(_help("check-odds").split())

    assert text.count("YYYY-MM-DD") == 2
    assert text.count("YYYY.WW[.N]") == 2
    assert "one-based index (default: 1)" in text
    assert "Sunday" in text
    assert "on or before today" in text
    assert "positive finite decimal" in text.lower()
    assert "standard deviations" in text
    assert "default: 2.0" in text


def _help(*command: str) -> str:
    result = subprocess.run(
        [sys.executable, "stryktips.py", *command, "--help"],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "COLUMNS": "80"},
    )
    assert result.stderr == ""
    assert result.stdout.startswith("usage: stryktips.py")
    return result.stdout


def _options(help_text: str) -> list[str]:
    return re.findall(r"^  (?:-h, )?(--[\w-]+)", help_text, re.MULTILINE)
