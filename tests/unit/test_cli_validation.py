"""CLI argument-validation tests for stryktips.core, exercised through main().

Argument-level validation and its precedence are driven through ``main`` with
the real parser; these tests assert exit codes and stderr.
"""

import pytest

import stryktips.core
from tests.builders import make_dependencies
from tests.cli_harness import run_main


@pytest.mark.parametrize("command", [[], ["fetch"], ["check-odds"]])
def test_main_help_exits_successfully_before_lookup(command, capsys):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(dependencies, [*command, "--help"])
    captured = capsys.readouterr()

    assert (exc.value.code, captured.err, fetched, month_calls) == (0, "", [], [])
    assert "usage:" in captured.out


def test_check_system_help_explains_replay_results(capsys):
    dependencies = make_dependencies()

    with pytest.raises(SystemExit):
        run_main(dependencies, ["check-system", "--help"])
    text = " ".join(capsys.readouterr().out.split()).lower()

    assert all(
        phrase in text
        for phrase in (
            "both selectors",
            "hit %",
            "expected rows",
            "actual rows",
            "each exact tier",
            "10–13",
            "10–12",
            "10–11",
            "includes unpaid hits",
        )
    )


def test_check_system_help_explains_finance_matching(capsys):
    dependencies = make_dependencies()

    with pytest.raises(SystemExit):
        run_main(dependencies, ["check-system", "--help"])
    text = " ".join(capsys.readouterr().out.split()).lower()

    assert all(
        phrase in text
        for phrase in (
            "one sample",
            "known forecast and replay winnings for all four tiers",
            "deduct the full matched stake on each total line",
            "published prizes unchanged",
            "reports zero winners for 13",
            "paying zero below 15 kr",
            "marks affected figures with an asterisk",
        )
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["check-odds", "--start-draw", "4900", "--sigma", "invalid"],
        ["check-odds", "--start-draw", "4900", "--sigma", "0"],
        ["check-odds", "--start-draw", "4900", "--sigma=-1"],
        ["check-odds", "--start-draw", "4900", "--sigma", "NaN"],
        ["check-odds", "--start-draw", "4900", "--sigma", "sNaN"],
        ["check-odds", "--start-draw", "4900", "--sigma", "Infinity"],
        ["check-odds", "--start-draw", "4900", "--sigma=-Infinity"],
    ],
    ids=[
        "invalid-text",
        "zero",
        "negative",
        "nan",
        "signaling-nan",
        "infinity",
        "negative-infinity",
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
    assert "argument --sigma: sigma must be a positive finite decimal" in captured.err


@pytest.mark.parametrize(
    ("argv", "expected_error"),
    [
        (
            ["check-odds", "--start-draw", "4900", "--end-dr", "4901"],
            "unrecognized arguments: --end-dr 4901",
        ),
        (
            ["check-odds", "--start-dr", "4900", "--end-draw", "4900"],
            "--end-draw requires --start-draw",
        ),
        (["fetch"], "one of the arguments --draw --date --week is required"),
        (
            ["check-odds"],
            "one of the arguments --start-draw --start-date --start-week is required",
        ),
        (
            ["fetch", "--draw", "4900", "--da", "2025-05-10"],
            "unrecognized arguments: --da",
        ),
        (
            ["fetch", "--draw", "4900", "--date", "2025-05-10"],
            "argument --date: not allowed with argument --draw",
        ),
        (
            ["check-odds", "--start-draw", "4900", "--start-week", "2025.19"],
            "argument --start-week: not allowed with argument --start-draw",
        ),
        (
            ["check-odds", "--start-draw", "4900", "--draw", "4900"],
            "unrecognized arguments: --draw",
        ),
        (
            ["check-odds", "--start-draw", "4900", "--sig", "2"],
            "unrecognized arguments: --sig",
        ),
        (
            ["check-odds", "--start-draw", "4900", "--sigma"],
            "argument --sigma: expected one argument",
        ),
        (
            ["fetch", "--draw", "4900", "--sigma", "2.0"],
            "unrecognized arguments: --sigma",
        ),
        (
            ["fetch", "--date", "2025-05-10", "--sigma=2.0"],
            "unrecognized arguments: --sigma",
        ),
        (
            ["fetch", "--week", "2025.19", "--sigma", "2.0"],
            "unrecognized arguments: --sigma",
        ),
        (
            [
                "check-odds",
                "--start-draw",
                "4900",
                "--end-date",
                "2025-05-25",
                "--end-week",
                "2025.19",
                "--end-draw",
                "4900",
            ],
            "argument --end-week: not allowed with argument --end-date",
        ),
        (
            [
                "check-odds",
                "--start-draw",
                "4900",
                "--end-week",
                "2025.19",
                "--end-draw",
                "4901",
            ],
            "argument --end-draw: not allowed with argument --end-week",
        ),
        (
            [
                "check-odds",
                "--start-draw",
                "4900",
                "--end-draw",
                "4884",
                "--end-date",
                "2025-05-10",
            ],
            "argument --end-date: not allowed with argument --end-draw",
        ),
    ],
)
def test_main_rejects_invalid_options_before_lookup(argv, expected_error, capsys):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(dependencies, argv)
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, fetched, month_calls) == (2, "", [], [])
    assert "usage:" in captured.err
    assert expected_error in captured.err


def test_main_start_draw_greater_than_end_draw_rejected(capsys):
    """An explicit start greater than the explicit end is a parser error."""
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(
            dependencies, ["check-odds", "--start-draw", "4900", "--end-draw", "4884"]
        )
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, captured.err.splitlines()[-1]) == (
        2,
        "",
        "stryktips.py: error: --start-draw must not be greater than --end-draw",
    )
    assert (fetched, month_calls) == ([], [])


@pytest.mark.parametrize(
    ("argv", "expected_command"),
    [
        ([], None),
        (["unknown"], None),
        (["--he"], None),
        (["--draw", "4900"], "fetch"),
        (["--draw=4900"], "fetch"),
        (["--date", "2025-05-10"], "fetch"),
        (["--date=2025-05-10"], "fetch"),
        (["--week", "2025.19"], "fetch"),
        (["--week=2025.19.2"], "fetch"),
        (["--start-draw", "4881"], "check-odds"),
        (["--start-date=2025-05-10"], "check-odds"),
        (["--start-week", "2025.19.2"], "check-odds"),
        (["--end-draw", "4900", "--start-draw", "4881"], "check-odds"),
        (
            ["--sigma=1.5", "--end-date", "2025-05-25", "--start-date=2025-05-10"],
            "check-odds",
        ),
        (
            ["--end-week=2025.20.2", "--start-week", "2025.19", "--sigma", "2"],
            "check-odds",
        ),
        (["--start-draw=4881", "--end-draw=4900", "--sigma=2"], "check-odds"),
        (["--start-date", "2025-05-10", "--sigma", "2"], "check-odds"),
        (["--start-week=2025.19", "--end-date=2025-05-25"], "check-odds"),
        (["--draw", "4900", "--date", "2025-05-10"], None),
        (["--draw", "4900", "--start-draw", "4881"], None),
        (["--start-draw", "4881", "--start-date", "2025-05-10"], None),
        (
            [
                "--start-draw",
                "4881",
                "--end-date",
                "2025-05-25",
                "--end-week",
                "2025.20",
            ],
            None,
        ),
        (["--draw", "4900", "--sigma", "2"], None),
        (["--dr", "4900"], None),
        (["--start-dr", "4881"], None),
        (["--start-draw", "4881", "--sig", "2"], None),
        (["--end-draw", "4900"], None),
        (["--sigma", "2"], None),
        (["--draw"], None),
        (["--start-draw", "4881", "--sigma"], None),
        (["--draw", "invalid"], None),
        (["--date", "2025-02-30"], None),
        (["--week", "2025.53"], None),
        (["--start-date", "invalid"], None),
        (["--start-week", "2025.54"], None),
        (["--start-draw", "4881", "--end-date", "invalid"], None),
        (["--start-draw", "4881", "--end-week", "2025.54"], None),
        (["--start-draw", "4881", "--sigma", "0"], None),
        (["--start-draw", "4881", "--sigma", "NaN"], None),
        (["--start-draw", "4900", "--end-draw", "4881"], None),
    ],
)
def test_main_requires_known_command_before_lookup(argv, expected_command, capsys):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(dependencies, argv)
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, fetched, month_calls) == (2, "", [], [])
    assert "usage: stryktips.py [-h] {fetch,check-odds,check-system}" in " ".join(
        captured.err.split()
    )
    final_error = captured.err.splitlines()[-1]
    assert (
        "insert '" not in final_error
        if expected_command is None
        else f"insert '{expected_command}' before the options" in final_error
    )


@pytest.mark.parametrize(
    ("argv", "diagnostic"),
    [
        (
            ["fetch", "--draw", "invalid"],
            "argument --draw: invalid int value: 'invalid'",
        ),
        (["fetch", "--week", "abc"], "argument --week: Invalid week: abc"),
        (
            ["check-odds", "--start-draw", "abc"],
            "argument --start-draw: invalid int value: 'abc'",
        ),
        (
            ["check-odds", "--start-draw", "abc", "--end-draw", "4900"],
            "argument --start-draw: invalid int value: 'abc'",
        ),
        (
            ["check-odds", "--start-draw", "4900", "--end-draw", "abc"],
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
        ["fetch", "--week", "abc"],
        ["check-odds", "--start-week", "abc", "--end-draw", "4900"],
        ["check-odds", "--start-draw", "4900", "--end-week", "abc"],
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
        stryktips.core.main(["fetch", selector, value, bound, "4900"])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert bound in captured.err.splitlines()[-1]


@pytest.mark.parametrize(
    ("flag", "value"),
    [("--end-draw", "4900"), ("--end-date", "2025-05-10"), ("--end-week", "2025.19")],
)
def test_main_end_without_start_rejected(flag, value, capsys):
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main(["check-odds", flag, value])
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
        run_main(
            dependencies, ["check-odds", "--start-draw", "4880", "--end-week", value]
        )
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, captured.err.splitlines()[-1]) == (
        2,
        "",
        f"stryktips.py check-odds: error: argument --end-week: Invalid week: {value}",
    )
    assert "Warning:" not in captured.err
    assert (fetched, month_calls, diagnostics) == ([], [], [])


def test_main_end_without_start_precedes_malformed_end_value(capsys):
    """--end-draw without a start rejects before the malformed value is parsed."""
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main(["check-odds", "--end-draw", "abc"])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert "--end-draw requires --start-draw" in captured.err
    assert "invalid int value" not in captured.err


def test_main_end_without_start_precedes_help(capsys):
    """--end-draw without a start rejects before --help can print usage."""
    with pytest.raises(SystemExit) as exc:
        stryktips.core.main(["check-odds", "--end-draw", "4900", "--help"])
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
        stryktips.core.main(["check-odds", flag])
    captured = capsys.readouterr()

    assert exc.value.code == 2
    assert "requires --start-draw" in captured.err
