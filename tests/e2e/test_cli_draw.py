from stryktips import main


def test_draw_4900_displays_13_matches(svenska_spel, capsys):
    """fetch --draw 4900 displays the header and all 13 matches."""
    exit_code = main(["fetch", "--draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    header, *matches = captured.out.splitlines()
    assert header == "Stryktipset v. 2025-19 (draw 4900)"
    assert len(matches) == 13
    assert matches[0] == (
        "1. Bournemou - Aston V | 2 | 35% - 24% - 41%"
        " | 2.50 - 3.70 - 2.80 | 39% - 26% - 35%"
    )
