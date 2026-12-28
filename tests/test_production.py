import pytest

from openmfg import production


def test_takt_and_throughput():
    assert production.takt_time(27_000, 450) == 60
    assert production.throughput_per_hour(60) == 60


def test_line_analysis():
    result = production.analyze_line({"A": 30, "B": 60, "C": 45}, takt_s=50)
    assert result.bottleneck == "B"
    assert result.throughput_per_hour == 60
    assert result.balance_efficiency == pytest.approx(0.75)
    assert result.minimum_stations == 3
    assert result.meets_takt is False


def test_line_without_takt():
    assert production.analyze_line({"A": 10}).meets_takt is None


@pytest.mark.parametrize("stations", [{}, {"A": 0}, {"A": float("nan")}])
def test_line_rejects_bad_input(stations):
    with pytest.raises(ValueError):
        production.analyze_line(stations)


def test_oee():
    # 480 min shift, 60 min down, 1 min ideal cycle, 378 made, 360 good.
    result = production.oee(28_800, 3_600, 60, 378, 360)
    assert result.availability == pytest.approx(0.875)
    assert result.performance == pytest.approx(0.9)
    assert result.oee == pytest.approx(0.75)


def test_oee_rejects_impossible_data():
    with pytest.raises(ValueError, match="performance"):
        production.oee(3600, 0, 60, 61, 61)
    with pytest.raises(ValueError, match="good_units"):
        production.oee(3600, 0, 60, 50, 51)


def test_cycle_time_file(tmp_path):
    path = tmp_path / "times.csv"
    path.write_text("station,cycle_time_s\nA,10\nA,12\nB,20\n")
    summary = production.summarize_cycle_times(production.load_cycle_times(path))
    assert summary.loc["A", "mean"] == 11
    assert summary.loc["B", "count"] == 1
    path.write_text("station,cycle_time_s\nA,-1\n")
    with pytest.raises(ValueError):
        production.load_cycle_times(path)
