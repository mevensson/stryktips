from stryktips import main


def test_check_system_compares_draw_4900_prizes(svenska_spel, capsys):
    draw_url = "https://api.spela.svenskaspel.se/draw/1/stryktipset/draws/4900"
    args = ["check-system", "--draw", "4900", "--min-profit", "0.50", "--rows", "100"]

    exit_code = main(args)
    output = capsys.readouterr().out

    assert exit_code == 0
    assert svenska_spel == [draw_url, f"{draw_url}/result"]
    assert "Draw 4900" in output
    assert "22X222X1X121X" in output
    assert [
        line.split() for line in output.splitlines() if line.strip()[:1].isdigit()
    ] == [
        ["10", "110", "136", "25,703"],
        ["11", "506", "625", "2,684"],
        ["12", "10,935", "12,876", "163"],
        ["13", "1,241,598", "1,119,407", "5"],
    ]
