"""Argument validation for the check-system command."""

import pytest

from tests.builders import make_dependencies
from tests.cli_harness import run_main


@pytest.mark.parametrize(
    ("arguments", "diagnostic"),
    [
        *[
            (
                [
                    "--start-draw",
                    "4900",
                    "--min-profit",
                    "0",
                    "--max-rows",
                    "1",
                    *extra,
                ],
                error,
            )
            for extra, error in [
                (["--start-week", "2025.19"], "not allowed with argument --start-draw"),
                (["--end-draw", "4901", "--end-week", "2025.19"], "not allowed"),
                (["--end-draw", "4899"], "--start-draw must not be greater"),
                (["--end-week", "2025.19.0"], "argument --end-week"),
                (["--sigma", "2"], "unrecognized arguments: --sigma"),
            ]
        ],
        (
            ["--min-profit", "0", "--max-rows", "1"],
            "one of the arguments --draw --date --week --start-draw "
            "--start-date --start-week is required",
        ),
        (
            [
                "--draw",
                "4900",
                "--date",
                "2025-05-10",
                "--min-profit",
                "0",
                "--max-rows",
                "1",
            ],
            "argument --date: not allowed with argument --draw",
        ),
        (
            [
                "--date",
                "2025-05-10",
                "--week",
                "2025.19",
                "--min-profit",
                "0",
                "--max-rows",
                "1",
            ],
            "argument --week: not allowed with argument --date",
        ),
        (["--draw", "4900", "--max-rows", "1"], "--min-profit"),
        (
            ["--draw", "4900", "--min-profit", "0", "--rows", "1"],
            "unrecognized arguments: --rows",
        ),
        *[
            (
                ["--draw", "4900", "--min-profit", value, "--max-rows", "1"],
                "argument --min-profit",
            )
            for value in ["invalid", "-1", "NaN", "sNaN", "Infinity", "-Infinity"]
        ],
        *[
            (
                ["--draw", "4900", "--min-profit", "0", "--max-rows", value],
                "argument --max-rows",
            )
            for value in ["invalid", "0", "-1", "1.5"]
        ],
        *[
            (
                ["--draw", "4900", "--min-profit", "0", "--min-row-difference", value],
                "argument --min-row-difference",
            )
            for value in ["invalid", "0", "-1", "14", "1.5"]
        ],
        (
            ["--draw", "4900", "--min-profit", "0", "--max-rows", "1", "--sig", "2"],
            "unrecognized arguments: --sig",
        ),
        (
            ["--draw", "4900", "--min-profit", "0", "--max-rows", "1", "--sigma", "2"],
            "unrecognized arguments: --sigma",
        ),
        (
            [
                "--draw",
                "4900",
                "--min-profit",
                "0",
                "--max-rows",
                "1",
                "--start-draw",
                "4899",
            ],
            "argument --start-draw: not allowed with argument --draw",
        ),
        (
            [
                "--draw",
                "4900",
                "--min-profit",
                "0",
                "--max-rows",
                "1",
                "--end-date",
                "2025-05-10",
            ],
            "--end-date requires --start-draw",
        ),
        (["--draw", "4900", "--min-prof", "0", "--max-rows", "1"], "--min-profit"),
        (
            ["--draw", "4900", "--min-profit", "0", "--max-rows", "1", "--ro", "2"],
            "unrecognized arguments: --ro",
        ),
        (
            [
                "--draw",
                "4900",
                "--min-profit",
                "0",
                "--max-rows",
                "1",
                "--da",
                "2025-05-10",
            ],
            "unrecognized arguments: --da",
        ),
    ],
)
def test_check_system_rejects_invalid_arguments_before_lookup(
    arguments, diagnostic, capsys
):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    with pytest.raises(SystemExit) as exc:
        run_main(dependencies, ["check-system", *arguments])
    captured = capsys.readouterr()

    assert (exc.value.code, captured.out, fetched, month_calls) == (2, "", [], [])
    assert "usage:" in captured.err
    assert diagnostic in captured.err


def test_check_system_rejects_malformed_end_date_before_lookup(capsys):
    fetched: list[int] = []
    month_calls: list[tuple[int, int]] = []
    dependencies = make_dependencies(fetched=fetched, month_calls=month_calls)

    exit_code = run_main(
        dependencies,
        [
            "check-system",
            "--start-date",
            "2025-05-01",
            "--end-date",
            "2025-02-31",
            "--min-profit",
            "0",
            "--max-rows",
            "1",
        ],
    )
    captured = capsys.readouterr()

    assert (exit_code, captured.out, captured.err, fetched, month_calls) == (
        1,
        "",
        "Invalid date: 2025-02-31\n",
        [],
        [],
    )
