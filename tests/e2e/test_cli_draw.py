import json
from pathlib import Path
from typing import Any

import requests
from flexmock import flexmock

from stryktips import main

_FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_draw_4900_displays_13_matches(mock_response, capsys):  # noqa: PLR0915
    """--draw 4900 displays the header and all 13 matches."""
    draw_data: dict[str, Any] = json.loads((_FIXTURES / "draw_4900.json").read_text())
    flexmock(requests).should_receive("get").with_args(
        "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/4900",
        timeout=30,
    ).and_return(mock_response(draw_data))

    exit_code = main(["--draw", "4900"])
    captured = capsys.readouterr()

    assert exit_code == 0
    lines = captured.out.strip().split("\n")
    assert "Stryktipset v. 2025-19 (draw 4900)" in lines[0]
    assert len(lines) == 14, (
        f"Expected 14 lines (header + 13 matches), got {len(lines)}"
    )
    assert "Bournemou" in captured.out
    assert "Aston V" in captured.out
    assert "2.50" in captured.out
    assert "3.70" in captured.out
    assert "2.80" in captured.out
    assert "39% - 26% - 35%" in captured.out
