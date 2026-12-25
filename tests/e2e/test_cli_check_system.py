from datetime import date

from stryktips import main
from tests.e2e.report_support import DATEPICKER_URL, DRAW_URL, inject_clock


def test_draw_4883_replays_official_lottery_picks(svenska_spel, capsys):
    draw_url = DRAW_URL.format(n=4883)

    status = main("check-system --draw 4883 --min-profit 0 --max-rows 10".split())
    output = capsys.readouterr().out

    assert status == 0
    assert svenska_spel == [draw_url, f"{draw_url}/result"]
    assert "Skipped Draws: 1 (no qualifying Rows: 1)" in output
    assert (
        "Correct Row Expected Profit from 10–12 (kr): min -0.73; mean -0.73; max -0.73"
        in output
    )
    assert "Correct Rows qualifying: 0 / 1" in output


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
    assert "Financial Systems: 1 / 1; matched stake: 100 kr" in draw_report
    assert (
        "Correct Row Expected Profit from 10–12 (kr): min -0.53; mean -0.53; max -0.53"
        in draw_report
    )
    assert "Correct Rows qualifying: 0 / 1" in draw_report
    assert [
        line.split()[-4:]
        for line in draw_report.splitlines()
        if line.startswith(("10–12 ", "10–13 "))
    ] == [["244", "0", "+144", "-100"], ["276", "0", "+176", "-100"]]
    assert [
        line.split()[-1]
        for line in draw_report.splitlines()
        if line.startswith("10–11 ")
    ] == ["-100"]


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
    assert "Financial Systems: 1 / 1; matched stake: 325 kr" in output
    for span in ("10–12", "10–13"):
        total = next(
            line for line in output.splitlines() if line.startswith(f"{span} ")
        )
        _, historical, _, actual_profit = total.split()[-4:]
        assert (historical, actual_profit) == ("0", "-325")
