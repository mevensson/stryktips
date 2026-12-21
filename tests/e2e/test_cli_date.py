"""End-to-end tests for the --date CLI flag."""

from stryktips import main
from tests.e2e.report_support import DATEPICKER_URL, DRAW_URL


def test_date_2025_05_10_finds_draw_4900(svenska_spel, capsys):
    """fetch --date 2025-05-10 finds draw 4900 and displays it."""
    exit_code = main(["fetch", "--date", "2025-05-10"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset v. 2025-19 (draw 4900)" in captured.out
    assert "Bournemou" in captured.out
    assert captured.err == ""


def test_date_2020_04_01_forward_scans_to_june(svenska_spel, capsys):
    """fetch --date 2020-04-01 forward-scans through empty months to find draw 4642."""
    exit_code = main(["fetch", "--date", "2020-04-01"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert (
        "Note: No draw found for 2020-04-01, using 2020-06-20 (draw 4642)"
        in captured.err
    )
    assert "Stryktips v. 2020-25 (draw 4642)" in captured.out
    assert svenska_spel == [
        DATEPICKER_URL.format(year=2020, month=4),
        DATEPICKER_URL.format(year=2020, month=5),
        DATEPICKER_URL.format(year=2020, month=6),
        DRAW_URL.format(n=4642),
    ]
