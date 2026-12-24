"""Unit tests for the stryktips argument parser."""

from decimal import Decimal

import pytest

from stryktips import create_parser


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ([], (Decimal("0"), None, 3)),
        (["--max-rows", "1", "--min-row-difference", "1"], (Decimal("0"), 1, 1)),
        (["--min-row-difference", "13"], (Decimal("0"), None, 13)),
    ],
)
def test_check_system_parses_selection_settings(options, expected):
    parser = create_parser()

    args = parser.parse_args(
        ["check-system", "--draw", "4900", "--min-profit", "0", *options]
    )

    assert (args.min_profit, args.max_rows, args.min_row_difference) == expected


@pytest.mark.parametrize(
    ("argv", "command"),
    [
        (["fetch", "--draw", "4900"], "fetch"),
        (["check-odds", "--start-draw", "4900"], "check-odds"),
    ],
)
def test_create_parser_exposes_explicit_command(argv, command):
    parser = create_parser()

    args = parser.parse_args(argv)

    assert args.command == command


def test_create_parser_uses_program_name():
    """The parser identifies the CLI as stryktips.py."""
    # Act
    parser = create_parser()

    # Assert
    assert parser.prog == "stryktips.py"


def test_create_parser_help_includes_description():
    parser = create_parser()

    help_text = parser.format_help()

    assert "Stryktips command line interface." in help_text


@pytest.mark.parametrize("argv", [[], ["fetch"], ["check-odds"], ["check-system"]])
def test_create_parser_help_explains_progress(argv, capsys):
    parser = create_parser()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args([*argv, "--help"])

    captured = capsys.readouterr()
    help_text = " ".join(captured.out.lower().split())
    assert exc.value.code == 0
    assert captured.err == ""
    assert (
        "after one second, progress appears on terminal stderr only: "
        "a spinner for unknown totals and a progress bar for known totals."
    ) in help_text


def test_create_parser_accepts_integer_draw():
    """fetch --draw parses multi-digit integers without loss."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(["fetch", "--draw", "4900"])

    # Assert
    assert args.draw == 4900


def test_create_parser_requires_command():
    parser = create_parser()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args([])

    assert exc.value.code == 2


def test_create_parser_has_date_argument():
    """fetch --date parses to a string date value."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(["fetch", "--date", "2025-05-10"])

    # Assert
    assert args.date == "2025-05-10"


def test_create_parser_has_week_argument():
    """fetch --week parses to a string week value."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(["fetch", "--week", "2025.19"])

    # Assert
    assert args.week == "2025.19"


@pytest.mark.parametrize(
    ("argv", "attribute"),
    [
        (["fetch", "--week", "02025.001.002"], "week"),
        (
            ["check-odds", "--start-week", "02025.001.002", "--end-draw", "4900"],
            "start_week",
        ),
        (
            ["check-odds", "--start-draw", "4900", "--end-week", "02025.001.002"],
            "end_week",
        ),
    ],
)
def test_create_parser_preserves_raw_week_as_plain_string(argv, attribute):
    parser = create_parser()

    args = parser.parse_args(argv)

    value = getattr(args, attribute)
    assert type(value) is str and value == "02025.001.002"


def test_create_parser_accepts_last_iso_week_even_when_sunday_overflows():
    parser = create_parser()

    args = parser.parse_args(["fetch", "--week", "9999.52"])

    assert args.week == "9999.52"


@pytest.mark.parametrize(
    "argv",
    [
        ["fetch", "--week", "abc"],
        ["fetch", "--week", "2025"],
        ["fetch", "--week", "2025.99"],
        ["fetch", "--week", "2025.19.0"],
        ["check-odds", "--start-week", "abc", "--end-draw", "4900"],
        ["check-odds", "--start-draw", "4900", "--end-week", "abc"],
    ],
    ids=[
        "draw-week-non-numeric",
        "draw-week-no-index",
        "draw-week-invalid-week-number",
        "draw-week-zero-index",
        "start-week-invalid",
        "end-week-invalid",
    ],
)
def test_create_parser_rejects_invalid_week(argv):
    """--week, --start-week, and --end-week reject malformed values."""
    # Arrange
    parser = create_parser()

    # Act / Assert
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(argv)

    assert exc.value.code == 2


@pytest.mark.parametrize(
    "argv",
    [
        ["fetch", "--draw", "4900", "--date", "2025-05-10"],
        ["check-odds", "--start-date", "2025-05-10", "--start-draw", "4900"],
        ["check-odds", "--start-week", "2025.19", "--start-draw", "4900"],
    ],
    ids=["draw-with-date", "start-date-with-start-draw", "start-week-with-start-draw"],
)
def test_create_parser_rejects_conflicting_bounds(argv, capsys):
    """Combining mutually exclusive bound flags exits with an error."""
    # Arrange
    parser = create_parser()

    # Act / Assert
    with pytest.raises(SystemExit):
        parser.parse_args(argv)
    captured = capsys.readouterr()

    # Assert
    assert "not allowed with" in captured.err


def test_create_parser_accepts_start_draw_and_end_draw_together():
    """check-odds --start-draw and --end-draw parse together into a report range."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(
        ["check-odds", "--start-draw", "4900", "--end-draw", "4900"]
    )

    # Assert
    assert args.start_draw == 4900
    assert args.end_draw == 4900


def test_create_parser_accepts_start_date_and_end_draw_together():
    """check-odds --start-date and --end-draw parse together into a report range."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(
        ["check-odds", "--start-date", "2025-05-10", "--end-draw", "4900"]
    )

    # Assert
    assert args.start_date == "2025-05-10"
    assert args.end_draw == 4900


def test_create_parser_accepts_start_draw_and_end_date_together():
    """check-odds --start-draw and --end-date parse together into a report range."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(
        ["check-odds", "--start-draw", "4900", "--end-date", "2025-05-10"]
    )

    # Assert
    assert args.start_draw == 4900
    assert args.end_date == "2025-05-10"


def test_create_parser_accepts_start_week_and_end_draw_together():
    """check-odds --start-week and --end-draw parse together into a report range."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(
        ["check-odds", "--start-week", "2025.19", "--end-draw", "4900"]
    )

    # Assert
    assert args.start_week == "2025.19"
    assert args.end_draw == 4900


def test_create_parser_accepts_start_draw_and_end_week_together():
    """check-odds --start-draw and --end-week parse together into a report range."""
    # Arrange
    parser = create_parser()

    # Act
    args = parser.parse_args(
        ["check-odds", "--start-draw", "4900", "--end-week", "2025.19"]
    )

    # Assert
    assert args.start_draw == 4900
    assert args.end_week == "2025.19"


def test_create_parser_preserves_bound_values_in_equals_form():
    parser = create_parser()

    args = parser.parse_args(
        ["check-odds", "--start-draw=4900", "--end-week=02025.001.002"]
    )

    assert (args.start_draw, args.end_week) == (4900, "02025.001.002")


@pytest.mark.parametrize(
    ("first_flag", "second_flag"),
    [
        ("--start-draw", "--end-draw"),
        ("--start-date", "--end-date"),
        ("--start-week", "--end-week"),
    ],
    ids=["draw-bounds", "date-bounds", "week-bounds"],
)
def test_create_parser_help_lists_report_bounds(first_flag, second_flag, capsys):
    """Help text documents both flags of each report bound pair."""
    # Arrange
    parser = create_parser()

    # Act
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["check-odds", "--help"])
    help_text = capsys.readouterr().out

    # Assert
    assert exc.value.code == 0
    assert first_flag in help_text
    assert second_flag in help_text
