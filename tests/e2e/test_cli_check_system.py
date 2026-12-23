from datetime import date

from stryktips import main
from tests.e2e.report_support import DATEPICKER_URL, DRAW_URL, inject_clock


def test_check_system_compares_period_prizes_for_draw_4900(svenska_spel, capsys):
    inject_clock(date(2025, 5, 10))
    draw_url = DRAW_URL.format(n=4900)
    args = "check-system --start-draw 4900 --end-draw 4900 --min-profit 0.50 --rows 3"

    exit_code = main(args.split())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert svenska_spel == [
        DATEPICKER_URL.format(year=2025, month=5),
        draw_url,
        f"{draw_url}/result",
    ]
    assert "Draws collected: 1" in output
    # Exact tier, paired Draws, mean estimated and published kr per Row.
    assert [
        line.split()[:4] for line in output.splitlines() if line.strip()[:1].isdigit()
    ] == [
        ["10", "1", "110", "136"],
        ["11", "1", "506", "625"],
        ["12", "1", "10,935", "12,876"],
        ["13", "1", "1,241,598", "1,119,407"],
    ]


def test_period_counts_two_greedy_hits_as_one_paying_draw(svenska_spel, capsys):
    inject_clock(date(2025, 5, 10))
    args = "check-system --start-draw 4900 --end-draw 4900 --min-profit 0.50 --rows 100"

    exit_code = main(args.split())
    output = capsys.readouterr().out

    assert exit_code == 0
    profit, greedy = output.split("Greedy System")
    assert "Highest-profit System" in profit
    # The two 10-correct Rows in the detailed replay pay in the same Draw.
    # For one Draw, only the greedy payment probability exceeds 2.5%.
    _assert_period_counts(profit, rows="0", draws="0", interval="[0, 0]")
    _assert_period_counts(greedy, rows="2", draws="1", interval="[0, 1]")


def test_period_compares_matched_finances_for_draw_4900(svenska_spel, capsys):
    inject_clock(date(2025, 5, 10))
    args = "check-system --start-draw 4900 --end-draw 4900 --min-profit 0.50 --rows 100"

    exit_code = main(args.split())
    output = capsys.readouterr().out

    assert exit_code == 0
    profit, greedy = output.split("Greedy System")
    _assert_forecasts(profit, greedy)
    _assert_period_samples(profit, greedy)
    _assert_historical_finances(profit, greedy)


def _assert_period_samples(profit: str, greedy: str) -> None:
    for system, gross in ((profit, "0.00"), (greedy, "272.00")):
        draws, omitted, _, historical = (
            system.split("Gross 10:")[1].splitlines()[0].split()
        )
        assert (draws, omitted, historical) == ("1", "0", gross)
        for span in ("10–13", "10–12"):
            assert f"Matched {span}: 1 included, 0 omitted" in system


def _assert_period_counts(system: str, rows: str, draws: str, interval: str) -> None:
    assert "95%" in system
    for label, observed in (
        ("Rows 10:", rows),
        ("Rows total:", rows),
        ("Hit 10:", draws),
        ("Any payment:", draws),
    ):
        assert system.split(label)[1].split()[1] == observed
    assert system.split("Any payment:")[1].splitlines()[0].endswith(interval)


def test_check_system_compares_equal_budgets_for_draw_4900(svenska_spel, capsys):
    args = ["check-system", "--draw", "4900", "--min-profit", "0.50", "--rows", "3"]

    exit_code = main(args)
    output = capsys.readouterr().out

    assert exit_code == 0
    profit, greedy = output.split("Greedy System")
    assert "Highest-profit System" in profit
    # Enumerating up to three misses per Row gives 6,307 distinct paying
    # results with total probability 0.0008873510923.
    assert "System Payout Probability: 0.09%" in profit
    assert "no guarantee of a global optimum" in greedy
    for system in (profit, greedy):
        assert "System Payout Probability:" in system
        assert system.count("\nRow ") == 3


def test_check_system_ranks_requested_rows_for_draw_4900(svenska_spel, capsys):
    args = ["check-system", "--draw", "4900", "--min-profit", "0.50", "--rows", "3"]

    exit_code = main(args)
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "cap" not in output.lower()
    profit = output.partition("Greedy System")[0]
    rows = [line.split() for line in profit.splitlines() if line.startswith("Row ")]
    # Independently sum the results with one, two or three changed picks
    # for each Row, then add the exact result for the full valuation.
    assert rows == [
        ["Row", "1:", "12X2222122122", "1.80", "3.17"],
        ["Row", "2:", "12X2X22122122", "1.72", "2.98"],
        ["Row", "3:", "12XX22212X122", "1.69", "2.88"],
    ]


def test_check_system_compares_draw_4900_prizes(svenska_spel, capsys):
    draw_url = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/4900"
    args = ["check-system", "--draw", "4900", "--min-profit", "0.50", "--rows", "100"]

    exit_code = main(args)
    output = capsys.readouterr().out

    assert exit_code == 0
    assert svenska_spel == [draw_url, f"{draw_url}/result"]
    assert "Draw 4900\nResult: 22X222X1X121X" in output
    assert output.count("\nRow ") == 200
    _assert_prize_table(output.partition("Highest-profit System")[0])
    _assert_replay(output)


def _assert_prize_table(table: str) -> None:
    assert [
        line.split() for line in table.splitlines() if line.strip()[:1].isdigit()
    ] == [
        ["10", "110", "136", "25,703"],
        ["11", "506", "625", "2,684"],
        ["12", "10,935", "12,876", "163"],
        ["13", "1,241,598", "1,119,407", "5"],
    ]


def _assert_replay(output: str) -> None:
    profit, greedy = output.split("Greedy System")
    for system in (profit, greedy):
        _assert_tier_report(system)
    _assert_forecasts(profit, greedy)
    # Comparing all 13 picks against 22X222X1X121X gives two greedy hits
    # worth 136 kr each, and none among the highest-profit Rows.
    assert "Any payment: no" in profit
    assert "Any payment: yes" in greedy
    assert "10 correct: X2X222X12111X 22X222X121112" in greedy
    _assert_historical_finances(profit, greedy)


def _assert_historical_finances(profit: str, greedy: str) -> None:
    for span in ("10–13", "10–12"):
        assert (
            f"Historical {span}: gross 0.00 kr, cost 100.00 kr, "
            "net -100.00 kr, return -100.00%" in profit
        )
        assert (
            f"Historical {span}: gross 272.00 kr, cost 100.00 kr, "
            "net 172.00 kr, return 172.00%" in greedy
        )


def _assert_tier_report(system: str) -> None:
    assert "Hit probability" in system
    assert "Expected Rows" in system
    assert "Actual Rows" in system
    assert "Expected gross" in system
    assert "Actual gross" in system
    for tier in range(10, 14):
        assert f"{tier} correct" in system


def _assert_forecasts(profit: str, greedy: str) -> None:
    # Independently enumerate up to three misses per selected Row, weighting
    # each result's capped prize before summing (no per-Row rounding).
    assert "Forecast 10–13: gross 275.97 kr" in profit
    assert "Forecast 10–12: gross 244.47 kr" in profit
    assert "Forecast 10–13: gross 419.50 kr" in greedy
    assert "Forecast 10–12: gross 153.00 kr" in greedy
