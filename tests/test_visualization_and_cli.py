from pathlib import Path

import pytest

from openmfg import cli, visualization, welding

DATA = Path(__file__).parents[1] / "examples" / "data"
WELD = DATA / "welding_synthetic.csv"
TIMES = DATA / "cycle_times_synthetic.csv"


def test_temperature_plot_has_one_line_per_location():
    fig = visualization.plot_temperature(welding.load_welding_csv(WELD))
    ax = fig.axes[0]
    assert len(ax.lines) == 3
    assert len(ax.get_legend().get_texts()) == 3


def test_plot_refuses_too_many_locations():
    data = welding.load_welding_csv(WELD).head(9).copy()
    data["location"] = [str(i) for i in range(9)]
    with pytest.raises(ValueError, match="at most 8"):
        visualization.plot_temperature(data)


def test_weld_command_writes_report(tmp_path, capsys):
    assert cli.main(["weld", str(WELD), "--out", str(tmp_path)]) == 0
    assert "peak_temperature_c" in capsys.readouterr().out
    names = {p.name for p in tmp_path.iterdir()}
    assert names == {"report.md", "summary.csv", "temperature.png", "displacement.png"}


def test_line_command(tmp_path, capsys):
    assert cli.main(["line", str(TIMES), "--takt", "55", "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Weld" in out
    assert "Meets takt:          no" in out
    assert (tmp_path / "line_balance.png").exists()


def test_mill_command(capsys):
    args = "mill --diameter 10 --teeth 3 --vc 300 --fz 0.05 --ap 5 --ae 4 --length 500 --kc 800"
    assert cli.main(args.split()) == 0
    assert "9549 rev/min" in capsys.readouterr().out


def test_errors_are_short_messages(capsys):
    assert cli.main(["weld", "missing.csv"]) == 1
    assert capsys.readouterr().err.startswith("openmfg: error:")
