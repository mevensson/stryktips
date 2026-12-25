import re
from datetime import date

from stryktips import main
from tests.e2e.report_support import DATEPICKER_URL, DRAW_URL, inject_clock


def test_draw_4883_replays_official_lottery_picks(svenska_spel, capsys):
    draw_url = DRAW_URL.format(n=4883)

    status = main("check-system --draw 4883 --min-profit 0 --max-rows 10".split())
    output = capsys.readouterr().out

    assert status == 0
    assert svenska_spel == [draw_url, f"{draw_url}/result"]
    assert "Skipped    1 Draw  |  no qualifying Rows: 1" in output
    assert (
        "Correct Row profit (10–12)   Min -0.73 kr   Mean -0.73 kr   "
        "Max -0.73 kr   Qualified 0/1" in output
    )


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
    draw_heading, _, draw_report = draw.partition("  |  ")
    period_heading, _, period_report = period.partition("  |  ")
    assert (draw_heading, period_heading) == ("Draw 4900", "Period 4900–4900")
    assert draw_report == period_report
    lines = draw_report.splitlines()
    assert lines[:8] == [
        "Min profit 0.50 kr  |  Min Row Difference 1  |  Max Rows 100",
        "",
        "Systems    1 of 1 Draws  |  100 Rows  |  Stake 100 kr",
        "Skipped    0 Draws",
        "Finances   1 of 1 Systems  |  Stake 100 kr  |  0 estimated prizes",
        "",
        "Correct Row profit (10–12)   Min -0.53 kr   Mean -0.53 kr   "
        "Max -0.53 kr   Qualified 0/1",
        "",
    ]
    table = lines[8:]
    assert table[5] == "-" * len(table[0])
    assert all(len(line) == len(table[0]) for line in table)
    assert [" ".join(line.split()) for line in table[6:]] == [
        "10–11 1.2% 0.0 0 93 kr 0 kr -7 kr -100 kr",
        "10–12 1.2% 0.0 0 244 kr 0 kr +144 kr -100 kr",
        "10–13 1.2% 0.0 0 276 kr 0 kr +176 kr -100 kr",
    ]


def test_draw_4900_replays_every_row_admitted_at_default_difference(
    svenska_spel, capsys
):
    draw_url = DRAW_URL.format(n=4900)

    exit_code = main("check-system --draw 4900 --min-profit 0.50".split())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert svenska_spel == [draw_url, f"{draw_url}/result"]
    # Of 9,998 qualifying Rows, 325 survive pairwise difference 3.
    assert "Systems    1 of 1 Draws  |  325 Rows  |  Stake 325 kr" in output
    assert "Finances   1 of 1 Systems  |  Stake 325 kr" in output
    for span in ("10–11", "10–12", "10–13"):
        total = next(
            line for line in output.splitlines() if line.lstrip().startswith(f"{span} ")
        )
        cells = re.split(r" {2,}", total.strip())
        assert (cells[-3], cells[-1]) == ("0 kr", "-325 kr")
