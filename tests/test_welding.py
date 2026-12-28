import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from openmfg import welding


def write(tmp_path, text):
    path = tmp_path / "data.csv"
    path.write_text(text, encoding="utf-8")
    return path


def history(times, temps, **extra):
    return pd.DataFrame({"location": "A", "time_s": times, "temperature_c": temps, **extra})


def test_import_converts_units(tmp_path):
    path = write(tmp_path, "Node,Time (ms),Temperature [K],Displacement [m]\n7,500,373.15,0.002\n")
    row = welding.load_welding_csv(path).iloc[0]
    assert row["location"] == "7"
    assert row["time_s"] == pytest.approx(0.5)
    assert row["temperature_c"] == pytest.approx(100)
    assert row["displacement_mm"] == pytest.approx(2)


def test_fahrenheit(tmp_path):
    data = welding.load_welding_csv(write(tmp_path, "time_s,temp_f\n0,32\n1,212\n"))
    assert data["temperature_c"].tolist() == pytest.approx([0, 100])


def test_standard_names_without_location(tmp_path):
    data = welding.load_welding_csv(write(tmp_path, "time_s,temperature_c\n0,20\n1,30\n"))
    assert data["location"].unique().tolist() == ["all"]
    assert "displacement_mm" not in data


def test_european_format(tmp_path):
    path = write(tmp_path, "Time [s];Temperature [°C]\n0,5;20,25\n")
    data = welding.load_welding_csv(path, sep=";", decimal=",")
    assert data.loc[0, "time_s"] == 0.5
    assert data.loc[0, "temperature_c"] == 20.25


def test_column_override_still_reads_unit(tmp_path):
    path = write(tmp_path, "Time,N42 result [K]\n0,273.15\n")
    data = welding.load_welding_csv(path, {"temperature_c": "N42 result [K]"})
    assert data.loc[0, "temperature_c"] == pytest.approx(0)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Time,Pressure\n0,1\n", "no column found"),
        ("Time,Temp,Temperature\n0,1,1\n", "several columns"),
        ("Time [h],Temp\n0,1\n", "unknown unit"),
        ("Time,Temp\n0,20\n1,oops\n", r"data row\(s\) \[2\]"),
        ("Time,Temp\n0,20\n1,\n", "missing or non-numeric"),
        ("Time,Temp\n0,20\n0,21\n", "repeated time"),
        ("Time,Temp\n1,20\n0,21\n", "backwards"),
        ("Time,Temp\n-1,20\n", "negative"),
        ("Time,Temp\n0,-300\n", "absolute zero"),
        ("Time,Temp\n", "no data rows"),
    ],
)
def test_bad_files_are_rejected(tmp_path, text, message):
    with pytest.raises(welding.WeldingDataError, match=message):
        welding.load_welding_csv(write(tmp_path, text))


def test_two_locations_may_share_times():
    data = pd.concat([history([0, 1], [20, 30]), history([0, 1], [20, 30]).assign(location="B")])
    assert welding.validate_history(data) == []


def test_cooling_time_interpolates():
    # Linear cooling at 100 °C/s from 1000 °C: 800 to 500 takes 3 s.
    assert welding.cooling_time([0, 1, 11], [20, 1000, 0]) == pytest.approx(3)


def test_cooling_time_ignores_reheating_above_upper():
    assert welding.cooling_time([0, 1, 2, 3], [1000, 700, 900, 400]) == pytest.approx(0.6)


@pytest.mark.parametrize("temps", [[20, 700, 20], [20, 1000, 600]])
def test_cooling_time_not_available(temps):
    assert math.isnan(welding.cooling_time([0, 1, 2], temps))


def test_summary_keeps_sign_of_largest_displacement():
    data = history([0, 1, 2], [20, 900, 100], displacement_mm=[0, -0.5, 0.1])
    row = welding.summarize(data).loc["A"]
    assert row["peak_temperature_c"] == 900
    assert row["time_of_peak_s"] == 1
    assert row["final_temperature_c"] == 100
    assert row["max_displacement_mm"] == -0.5
    assert row["final_displacement_mm"] == 0.1


def test_heat_input():
    assert welding.heat_input(25, 200, 5, 0.8) == pytest.approx(0.8)
    with pytest.raises(ValueError):
        welding.heat_input(25, 200, 5, 1.2)


def test_wide_and_long_files_give_identical_summaries(tmp_path):
    long = tmp_path / "long.csv"
    long.write_text(
        "Location,Time [s],Temperature [K],Displacement [mm]\n"
        "Node 1,0,300,0\nNode 1,1,1300,0.2\nNode 1,2,700,0.1\n"
        "Node C,0,300,0\nNode C,1,900,-0.3\nNode C,2,600,0.2\n"
    )
    temp = tmp_path / "temp.csv"
    temp.write_text("Time [s],Node 1 [K],Node C [K]\n0,300,300\n1,1300,900\n2,700,600\n")
    disp = tmp_path / "disp.csv"
    disp.write_text("Time [ms],Node C,Node 1\n0,0,0\n1000,-0.3,0.2\n2000,0.2,0.1\n")
    pd.testing.assert_frame_equal(
        welding.summarize(welding.load_wide_csv(temp, disp)),
        welding.summarize(welding.load_welding_csv(long)),
        check_index_type=False,
    )


@pytest.mark.parametrize(
    ("temp", "disp", "message"),
    [
        ("Node 1,Node 2\n1,2\n", None, "one time column"),
        ("Time\n1\n", None, "no location columns"),
        ("Time,A [C],A [K]\n0,1,1\n", None, "repeated"),
        ("Time,A [bar]\n0,1\n", None, "unknown unit"),
        ("Time,A\n0,1\n1,x\n", None, "non-numeric"),
        ("Time,A\n0,1\n", "Time,B\n0,1\n", "different locations"),
        ("Time,A\n0,1\n", "Time,A\n1,1\n", "different times"),
    ],
)
def test_bad_wide_files_are_rejected(tmp_path, temp, disp, message):
    temp_path = write(tmp_path, temp)
    disp_path = None
    if disp:
        disp_path = tmp_path / "disp.csv"
        disp_path.write_text(disp)
    with pytest.raises(welding.WeldingDataError, match=message):
        welding.load_wide_csv(temp_path, disp_path)


def curve(time):
    return 25 + 900 * np.exp(-(((time - 20) / 6) ** 2))


def test_comparison_recovers_known_offsets():
    # The simulation starts 7.3 s before the logger and reads 10 °C too hot.
    simulated = np.arange(0, 60, 0.1)
    measured = np.arange(10, 50, 0.25)
    result = welding.compare_histories(
        measured + 7.3, curve(measured), simulated, curve(simulated) + 10
    )
    assert result.time_shift_s == pytest.approx(7.3, abs=0.01)
    assert result.peak_error_c == pytest.approx(10, abs=0.1)
    assert result.rms_error_c == pytest.approx(10, abs=0.1)
    assert result.coverage == 1


def test_comparison_without_alignment():
    result = welding.compare_histories([0, 1, 2], [0, 10, 0], [0, 1, 2], [3, 14, 0], align=False)
    assert result.time_shift_s == 0
    assert result.peak_error_c == 4
    assert result.max_abs_error_c == 4
    assert result.rms_error_c == pytest.approx(math.sqrt(25 / 3))


def test_comparison_rejects_unusable_records():
    with pytest.raises(ValueError, match="overlap"):
        welding.compare_histories([0, 1, 2], [0, 1, 0], [5, 6, 7], [0, 1, 0], align=False)
    with pytest.raises(ValueError, match="cannot align"):
        welding.compare_histories([0, 1, 2], [0, 1, 2], [0, 1, 2], [0, 1, 0])


def test_compare_locations_needs_matching_names():
    data = history([0, 1, 2], [20, 900, 100])
    assert welding.compare_locations(data, data).loc["A", "rms_error_c"] == 0
    with pytest.raises(welding.WeldingDataError, match="not in the simulation"):
        welding.compare_locations(data, data.assign(location="B"))


# Made-up numbers in the layout of a table copied from Simufact Welding particle results.
PROFILE = [
    ["Voltage:", 16, "V", None, None, None],
    [None] * 6,
    [None] * 3 + ["Particle #", "Particle Temperature (degC) ", "Particle Displacement (mm)"],
    [None] * 3 + [1, 100.0, 0.5],
    [None] * 3 + [2, 150.0, -0.9],
    [None] * 3 + [3, 130.0, 0.2],
    [None] * 6,
]


def test_profile_workbook(tmp_path):
    path = tmp_path / "study.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame([["Plots only"]]).to_excel(writer, sheet_name="Plots", header=False)
        for name in ("16 V ", "32 V"):
            pd.DataFrame(PROFILE).to_excel(writer, sheet_name=name, header=False, index=False)
    data = welding.load_profiles(path)
    assert data["run"].unique().tolist() == ["16 V", "32 V"]
    assert data["location"].tolist() == ["1", "2", "3"] * 2
    row = welding.summarize_profiles(data).loc["16 V"]
    assert (row["max_temperature_c"], row["hottest_location"]) == (150, "2")
    assert (row["max_displacement_mm"], row["most_displaced_location"]) == (-0.9, "2")


def test_profile_csv_converts_units(tmp_path):
    path = write(tmp_path, "Node;Temperature [K]\n7;300,15\n")
    data = welding.load_profiles(path, sep=";", decimal=",")
    assert data.loc[0, "temperature_c"] == pytest.approx(27)
    assert "displacement_mm" not in data


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Time,Temp\n0,1\n", "no table"),
        ("Node,Temp\n", "no data rows"),
        ("Node,Temp\n1,x\n", "non-numeric"),
        ("Node,Temp\n1,5\n1,6\n", "unique"),
        ("Node,Temp\n1,-400\n", "absolute zero"),
    ],
)
def test_bad_profiles_are_rejected(tmp_path, text, message):
    with pytest.raises(welding.WeldingDataError, match=message):
        welding.load_profiles(write(tmp_path, text))


def test_spikes():
    assert welding.find_spikes([0, 25, 50, 20, 60, 80, 100]) == [2, 3]
    assert welding.find_spikes([0, 50, 100, 50, 0], threshold=0.6) == []
    assert welding.find_spikes([0, 10, 20, 30]) == []


def test_real_abaqus_report():
    data = welding.load_abaqus_report(Path(__file__).parent / "data/parafem_abaqus_excerpt.rpt")
    # The names are wrapped in the file: "N: 6" above "3_1" is node 63, the cube centre.
    assert data["location"].unique().tolist() == ["Node 63", "Node 125"]
    centre = data[data["location"] == "Node 63"]
    assert len(centre) == 50
    assert centre["time_s"].iloc[1] == pytest.approx(0.01)
    assert centre["temperature_c"].iloc[1] == pytest.approx(199.328781)


def test_abaqus_units_and_missing_values(tmp_path):
    path = tmp_path / "xy.rpt"
    path.write_text(
        "\n      X      TC1      TC2\n\n  0.  300.  NoValue\n  1.  400.  350.\n\n MAXIMUM 1.\n"
    )
    data = welding.load_abaqus_report(path, temperature_unit="K", time_unit="min")
    assert data["location"].tolist() == ["TC1", "TC1", "TC2"]
    assert data["time_s"].tolist() == [0, 60, 60]
    assert data["temperature_c"].iloc[0] == pytest.approx(26.85)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Time,Temp\n0,1\n", "not an Abaqus"),
        ("  X    A\n\n 0. 1. 2.\n", "expected 2 values"),
        ("  X    A\n\n 0. abc\n", "unexpected line"),
        ("  A   B\n  X    A\n\n 0. 1.\n", "wrapped column names"),
        ("  X    A\n\n", "no data rows"),
    ],
)
def test_bad_abaqus_reports_are_rejected(tmp_path, text, message):
    path = tmp_path / "bad.rpt"
    path.write_text(text)
    with pytest.raises(welding.WeldingDataError, match=message):
        welding.load_abaqus_report(path)


# Header lines as written by Simufact Welding path plots; the numbers are made up.
SIMUFACT = "# CSV file produced by Simufact\n# Date of creation: 01.01.2026 12:00:00\n#\n"


def test_simufact_path_plot_files(tmp_path):
    temp, disp = tmp_path / "temperature.csv", tmp_path / "displacement.csv"
    temp.write_text(
        SIMUFACT + "# Particle-1 (Points - -),Particle-1 (Temperature - °C)\n1,80.5\n2,90\n",
        encoding="utf-8",
    )
    disp.write_text(
        SIMUFACT + "# Particle-1 (Points - -),Particle-1 (Total displacement - mm)\n1,.5\n2,.4\n"
    )
    data = welding.load_profiles(temp, disp)
    assert data["location"].tolist() == ["1", "2"]
    assert data["temperature_c"].tolist() == [80.5, 90]
    assert data["displacement_mm"].tolist() == [0.5, 0.4]
    alone = welding.summarize_profiles(welding.load_profiles(disp)).iloc[0]
    assert alone["most_displaced_location"] == "1"
    with pytest.raises(welding.WeldingDataError, match="followed by"):
        welding.load_profiles(disp, temp)
