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


def test_turn_and_drill_commands(capsys):
    args = "turn --diameter 50 --vc 120 --feed 0.2 --ap 3 --length 100 --kc 3100"
    assert cli.main(args.split()) == 0
    assert "3.72 kW" in capsys.readouterr().out
    assert cli.main("drill --diameter 15 --vc 50 --feed 0.15 --depth 30".split()) == 0
    assert "0.19 min" in capsys.readouterr().out


def test_wide_and_compare_commands(tmp_path, capsys):
    path = tmp_path / "wide.csv"
    path.write_text("Time [s],Node 1\n0,20\n1,900\n2,100\n")
    assert cli.main(["weld", str(path), "--wide"]) == 0
    assert "900.00" in capsys.readouterr().out
    assert cli.main(["compare", str(path), str(path), "--wide"]) == 0
    assert "rms_error_c" in capsys.readouterr().out
    assert cli.main(["weld", str(path), "--displacement", str(path)]) == 1
    assert "--wide" in capsys.readouterr().err


def test_profile_command(tmp_path, capsys):
    path = tmp_path / "profile.csv"
    path.write_text("Node,Temp\n1,20\n2,100\n3,40\n4,90\n5,95\n")
    assert cli.main(["profile", str(path)]) == 0
    out = capsys.readouterr().out
    assert "2, 3" in out
    assert "copying mistakes" in out


def test_abaqus_report_commands(capsys):
    path = str(Path(__file__).parent / "data" / "parafem_abaqus_excerpt.rpt")
    assert cli.main(["weld", path]) == 0
    assert "Node 63" in capsys.readouterr().out
    assert cli.main(["compare", path, path, "--no-align"]) == 0
