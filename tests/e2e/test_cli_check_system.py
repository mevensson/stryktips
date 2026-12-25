from datetime import date

from stryktips import main
from tests.e2e.report_support import DATEPICKER_URL, DRAW_URL, inject_clock


def test_draw_and_one_draw_period_share_the_capped_replay(svenska_spel, capsys):  # noqa: PLR0915 - compare two CLI journeys
    inject_clock(date(2025, 5, 10))
    draw_url = DRAW_URL.format(n=4900)
    settings = "--min-profit 0.50 --max-rows 100 --min-row-difference 1"

    draw_status = main(f"check-system --draw 4900 {settings}".split())
    draw = capsys.readouterr().out
    period_status = main(
        f"check-system --start-draw 4900 --end-draw 4900 {settings}".split()
    )
    period = capsys.readouterr().out

    assert (draw_status, period_status) == (0, 0)
    assert svenska_spel == [
        draw_url,
        f"{draw_url}/result",
        DATEPICKER_URL.format(year=2025, month=5),
        draw_url,
        f"{draw_url}/result",
    ]
    draw_heading, _, draw_report = draw.partition("\n")
    period_heading, _, period_report = period.partition("\n")
    assert (draw_heading, period_heading) == ("Draw 4900", "Period 4900–4900")
    assert draw_report == period_report
    assert "Selected Rows: 100; total stake: 100 kr" in draw_report
    assert "Forecast 10–13: gross 275.97 kr" in draw_report
    assert "Forecast 10–12: gross 244.47 kr" in draw_report


def test_draw_4900_replays_every_row_admitted_at_default_difference(
    svenska_spel, capsys
):
    draw_url = DRAW_URL.format(n=4900)

    exit_code = main("check-system --draw 4900 --min-profit 0.50".split())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert svenska_spel == [draw_url, f"{draw_url}/result"]
    # Of 9,998 qualifying Rows, 325 survive pairwise difference 3.
    assert "Selected Rows: 325; total stake: 325 kr" in output
    for span in ("10–13", "10–12"):
        assert (
            f"Historical {span}: gross 0.00 kr, cost 325 kr, net -325.00 kr" in output
        )
