"""CLI argument-validation tests for stryktips.core, exercised through main().

Argument-level validation and its precedence are driven through ``main`` with
the real parser; these tests assert exit codes and stderr.
"""

from unittest.mock import Mock

import pytest

import stryktips.core
from tests.builders import make_dependencies
from tests.cli_harness import run_main


@pytest.mark.parametrize(
    "argv",
    [
        ["--start-draw", "4900", "--sig", "2"],
        ["--start-draw", "4900", "--sigma"],
        ["--start-draw", "4900", "--sigma", "invalid"],
        ["--start-draw", "4900", "--sigma", "0"],
        ["--start-draw", "4900", "--sigma=-1"],
        ["--start-draw", "4900", "--sigma", "NaN"],
        ["--start-draw", "4900", "--sigma", "sNaN"],
        ["--start-draw", "4900", "--sigma", "Infinity"],
        ["--start-draw", "4900", "--sigma=-Infinity"],
        ["--draw", "4900", "--sigma", "2.0"],
        ["--date", "2025-05-10", "--sigma=2.0"],
        ["--week", "2025.19", "--sigma", "2.0"],
    ],
    ids=[
        "abbreviated",
        "missing",
        "invalid-text",
        "zero",
        "negative",
        "nan",
        "signaling-nan",
        "infinity",
        "negative-infinity",
        "draw",
        "date-equals",
        "week",
    ],
)
def test_main_rejects_invalid_sigma_before_lookup(argv, capsys):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(dependencies, argv)
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, fetched, month_calls) == (2, "", [], [])
    assert "usage:" in captured.err
    assert "error:" in captured.err


@pytest.mark.parametrize(
    ("argv", "expected_error"),
    [
        (
            ["--draw", "4900", "--end-dr", "4901"],
            "unrecognized arguments: --end-dr 4901",
        ),
        (
            ["--start-dr", "4900", "--end-draw", "4900"],
            "--end-draw requires --start-draw",
        ),
    ],
    ids=["abbreviated-end", "abbreviated-start"],
)
def test_main_rejects_abbreviated_bounds_without_api_calls(
    argv, expected_error, capsys, monkeypatch
):
    fetch_draw, fetch_month_entries = (
        Mock(side_effect=SystemExit(2)) for _ in range(2)
    )
    monkeypatch.setattr(stryktips.core, "api_fetch_draw", fetch_draw)
    monkeypatch.setattr(stryktips.core, "api_fetch_month_entries", fetch_month_entries)

    with pytest.raises(SystemExit) as exc:
        stryktips.core.main(argv)
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert expected_error in captured.err
    fetch_draw.assert_not_called()
    fetch_month_entries.assert_not_called()


@pytest.mark.parametrize(
    "extra_args",
    [[], ["--end-date", "2025-05-10"]],
    ids=["numeric-end", "numeric-end-shadowed-by-date"],
)
def test_main_start_draw_greater_than_end_draw_rejected(extra_args, capsys):
    """An explicit start greater than the explicit end is a parser error."""
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(
            dependencies, ["--start-draw", "4900", "--end-draw", "4884", *extra_args]
        )
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, captured.err.splitlines()[-1]) == (
        2,
        "",
        "stryktips.py: error: --start-draw must not be greater than --end-draw",
    )
    assert (fetched, month_calls) == ([], [])


def test_main_without_args_lists_required_selectors(capsys):
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main([])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert all(
        flag in captured.err for flag in ("--draw", "--start-draw", "--end-draw")
    )


@pytest.mark.parametrize(
    ("argv", "diagnostic"),
    [
        (["--draw", "invalid"], "argument --draw: invalid int value: 'invalid'"),
        (["--week", "abc"], "argument --week: Invalid week: abc"),
        (["--start-draw", "abc"], "argument --start-draw: invalid int value: 'abc'"),
        (
            ["--start-draw", "abc", "--end-draw", "4900"],
            "argument --start-draw: invalid int value: 'abc'",
        ),
        (
            ["--start-draw", "4900", "--end-draw", "abc"],
            "argument --end-draw: invalid int value: 'abc'",
        ),
    ],
)
def test_main_rejects_malformed_draw_or_week(argv, diagnostic, capsys):
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main(argv)
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert "usage:" in captured.err
    assert diagnostic in captured.err


@pytest.mark.parametrize(
    "argv",
    [
        ["--week", "abc"],
        ["--start-week", "abc", "--end-draw", "4900"],
        ["--start-draw", "4900", "--end-week", "abc"],
    ],
)
def test_main_rejects_malformed_week_before_lookup(argv, capsys):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(dependencies, argv)
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, fetched, month_calls) == (2, "", [], [])
    assert "Invalid week: abc" in captured.err


@pytest.mark.parametrize(
    ("selector", "value"),
    [("--draw", "4900"), ("--date", "2025-05-10"), ("--week", "2025.19")],
)
@pytest.mark.parametrize("bound", ["--start-draw", "--end-draw"])
def test_main_rejects_display_selector_with_report_bound(
    selector, value, bound, capsys
):
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main([selector, value, bound, "4900"])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert bound in captured.err.splitlines()[-1]


@pytest.mark.parametrize(
    ("flag", "value"),
    [("--end-draw", "4900"), ("--end-date", "2025-05-10"), ("--end-week", "2025.19")],
)
def test_main_end_without_start_rejected(flag, value, capsys):
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main([flag, value])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert f"{flag} requires --start-draw" in captured.err


@pytest.mark.parametrize(
    "value",
    [
        "2025-20",
        "2025.xx",
        "2025",
        "2025.20.1.2",
        "2025.0",
        "2025.54",
        "2025.53",
        "2025.20.0",
        "2025.20.-1",
    ],
)
def test_main_rejects_invalid_end_week_before_resolution(value, capsys):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    diagnostics: list[str] = []
    dependencies = make_dependencies(
        fetched=fetched, month_calls=month_calls, diagnostics=diagnostics
    )

    with pytest.raises(SystemExit) as exc:
        run_main(dependencies, ["--start-draw", "4880", "--end-week", value])
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, captured.err.splitlines()[-1]) == (
        2,
        "",
        f"stryktips.py: error: argument --end-week: Invalid week: {value}",
    )
    assert "Warning:" not in captured.err
    assert (fetched, month_calls, diagnostics) == ([], [], [])


def test_main_end_without_start_precedes_malformed_end_value(capsys):
    """--end-draw without a start rejects before the malformed value is parsed."""
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main(["--end-draw", "abc"])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert "--end-draw requires --start-draw" in captured.err
    assert "invalid int value" not in captured.err


def test_main_end_without_start_precedes_help(capsys):
    """--end-draw without a start rejects before --help can print usage."""
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main(["--end-draw", "4900", "--help"])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert "--end-draw requires --start-draw" in captured.err
    assert captured.out == ""


@pytest.mark.parametrize(
    "flag",
    ["--end-draw=4900", "--end-date=2025-05-10", "--end-week=2025.19"],
    ids=["draw", "date", "week"],
)
def test_main_end_without_start_detected_in_equals_form(flag, capsys):
    """An --end-* flag in equals form still requires a --start-* bound."""
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main([flag])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert "requires --start-draw" in captured.err
