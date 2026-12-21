"""End-to-end tests for the --week CLI flag."""

from stryktips import main


def test_week_2025_19_finds_draw_4900(svenska_spel, capsys):
    """fetch --week 2025.19 resolves to the draw for ISO week 19 of 2025."""
    exit_code = main(["fetch", "--week", "2025.19"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset v. 2025-19 (draw 4900)" in captured.out
    assert "Bournemou" in captured.out
    assert captured.err == ""


def test_week_2024_52_2_selects_second_draw(svenska_spel, capsys):
    """fetch --week 2024.52.2 resolves to the second draw of ISO week 52 of 2024."""
    exit_code = main(["fetch", "--week", "2024.52.2"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Stryktipset v. 2024-52 (draw 4881)" in captured.out
    assert "West Ham" in captured.out
    assert captured.err == ""


def test_week_2020_15_forward_scans_to_june(svenska_spel, capsys):
    """fetch --week 2020.15 with no draw that week forward-scans from Monday."""
    exit_code = main(["fetch", "--week", "2020.15"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert (
        "Note: No draw found for 2020.15, using 2020-06-20 (draw 4642)" in captured.err
    )
    assert "Stryktips v. 2020-25 (draw 4642)" in captured.out
