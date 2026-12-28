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


def test_output_matches_published_downtime_example():
    # https://emboscale.com/blog/production-bottleneck-analysis/ : 27,000 s per day. The
    # press limits the line to 443 units although the weld station has a longer cycle.
    result = production.expected_output(
        {"Load": 48, "Press": 56, "Weld": 58}, {"Load": 0.98, "Press": 0.92, "Weld": 0.99}
    )
    assert result.bottleneck == "Press"
    assert int(result.good_units_per_hour * 7.5) == 443


def test_output_matches_published_scrap_example():
    # "Logistics Systems Design", chapter 13, "Manufacturing Models", pp. 220-221, Georgia
    # Tech: defect rates of 4%, 1% and 3% need inputs of 105,219, 101,010 and 100,000 parts
    # to deliver 97,000. Stations with exactly those capacities must therefore give 97,000.
    # https://www2.isye.gatech.edu/~mgoetsch/cali/Logistics%20Systems%20Design/Full%20Text%20PDF/Manufacturing%20Models.pdf
    inputs = {"M1": 105_219, "M2": 101_010, "M3": 100_000}
    result = production.expected_output(
        {name: 3600 / parts for name, parts in inputs.items()},
        yields={"M1": 0.96, "M2": 0.99, "M3": 0.97},
    )
    assert result.good_units_per_hour == pytest.approx(97_000, abs=1)
    assert result.started_units_per_hour == pytest.approx(105_219, abs=1)


def test_output_with_scrap_by_hand():
    # B runs 60/h but only sees 80% of starts, so it could support 75 starts/h.
    # A limits the line to 72 starts/h, and 72 * 0.8 * 0.5 = 28.8 are good.
    result = production.expected_output({"A": 50, "B": 60}, yields={"A": 0.8, "B": 0.5})
    assert result.bottleneck == "A"
    assert result.started_units_per_hour == pytest.approx(72)
    assert result.good_units_per_hour == pytest.approx(28.8)


def test_output_equals_simple_line_without_losses():
    stations = {"A": 30, "B": 45}
    simple = production.analyze_line(stations).throughput_per_hour
    assert production.expected_output(stations).good_units_per_hour == pytest.approx(simple)


def test_output_rejects_bad_factors():
    with pytest.raises(ValueError, match="unknown"):
        production.expected_output({"A": 1}, {"B": 0.9})
    with pytest.raises(ValueError, match="at most 1"):
        production.expected_output({"A": 1}, yields={"A": 95})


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
