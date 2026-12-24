from datetime import date

from stryktips import main
from tests.e2e.report_support import DATEPICKER_URL, DRAW_URL, inject_clock


def test_period_replays_one_capped_system_for_draw_4900(svenska_spel, capsys):
    inject_clock(date(2025, 5, 10))
    draw_url = DRAW_URL.format(n=4900)
    args = (
        "check-system --start-draw 4900 --end-draw 4900 "
        "--min-profit 0.50 --max-rows 100 --min-row-difference 1"
    )

    exit_code = main(args.split())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert svenska_spel == [
        DATEPICKER_URL.format(year=2025, month=5),
        draw_url,
        f"{draw_url}/result",
    ]
    assert "Draws collected: 1" in output
    assert [
        line.split()[:4] for line in output.splitlines() if line.strip()[:1].isdigit()
    ] == [
        ["10", "1", "110", "136"],
        ["11", "1", "506", "625"],
        ["12", "1", "10,935", "12,876"],
        ["13", "1", "1,241,598", "1,119,407"],
    ]
    _assert_profit_ranked_period(output)


def _assert_profit_ranked_period(output: str) -> None:
    # Difference 1 selects the first 100 qualifying Rows in profit order.
    assert output.count("Any payment:") == 1
    assert "Forecast 10–13: gross 275.97 kr" in output
    assert "Forecast 10–12: gross 244.47 kr" in output
    for span in ("10–13", "10–12"):
        assert f"Matched {span}: 1 included, 0 omitted" in output
        assert f"Historical {span}: gross 0.00 kr, cost 100.00 kr" in output


def test_draw_4900_replays_every_row_admitted_at_default_difference(
    svenska_spel, capsys
):
    draw_url = DRAW_URL.format(n=4900)

    exit_code = main("check-system --draw 4900 --min-profit 0.50".split())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert svenska_spel == [draw_url, f"{draw_url}/result"]
    assert "Draw 4900\nResult: 22X222X1X121X" in output
    assert [
        line.split()
        for line in output.partition("System Payout Probability:")[0].splitlines()
        if line.strip()[:1].isdigit()
    ] == [
        ["10", "110", "136", "25,703"],
        ["11", "506", "625", "2,684"],
        ["12", "10,935", "12,876", "163"],
        ["13", "1,241,598", "1,119,407", "5"],
    ]
    _assert_uncapped_replay(output)


def _assert_uncapped_replay(output: str) -> None:
    # Of 9,998 qualifying Rows, 325 survive pairwise difference 3.
    assert output.count("System Payout Probability:") == 1
    assert "\nRow 1:" not in output
    assert "Any payment: no" in output
    for span in ("10–13", "10–12"):
        assert (
            f"Historical {span}: gross 0.00 kr, cost 325.00 kr, net -325.00 kr"
            in output
        )
