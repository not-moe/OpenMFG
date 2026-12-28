"""Import, validate and summarise welding simulation histories.

Data is held in a tidy DataFrame with these columns:

    location         name of the node, sensor or tracking point
    time_s           time in seconds
    temperature_c    temperature in degrees Celsius
    displacement_mm  displacement in millimetres (optional)
"""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ._checks import require_positive

ABSOLUTE_ZERO_C = -273.15

_ALIASES = {
    "location": {"location", "node", "node id", "point", "points", "sensor", "tracking point"},
    "time_s": {"time"},
    "temperature_c": {"temperature", "temp"},
    "displacement_mm": {"displacement", "total displacement", "distortion", "disp"},
}
_NUMERIC = ("time_s", "temperature_c", "displacement_mm")

# unit spelling -> (scale, offset) into the unit named by the column
_UNITS = {
    "time_s": {"s": (1, 0), "sec": (1, 0), "ms": (1e-3, 0), "min": (60, 0)},
    "temperature_c": {
        "c": (1, 0),
        "degc": (1, 0),
        "k": (1, ABSOLUTE_ZERO_C),
        "f": (5 / 9, -160 / 9),
        "degf": (5 / 9, -160 / 9),
    },
    "displacement_mm": {"mm": (1, 0), "m": (1000, 0), "um": (1e-3, 0), "in": (25.4, 0)},
}


class WeldingDataError(ValueError):
    """The file cannot be read as a welding history, or fails validation."""


def _split_header(header: str) -> tuple[str, str | None]:
    """Split a header into a name and a unit.

    Handles 'Temperature [°C]', 'time_s' and Simufact's 'Particle-1 (Temperature - °C)'.
    """
    text = str(header).strip().lstrip("#").strip().lower().replace("â°", "°")
    match = re.fullmatch(r"(.*?)\s*[\[(]\s*(.*?)\s*[\])]", text)
    if match:
        name, unit = match.groups()
        if " - " in unit:
            name, unit = unit.rsplit(" - ", 1)
        unit = unit.replace("°", "").replace("µ", "u").replace("μ", "u").replace(" ", "")
    else:
        name, unit = text, None
        parts = re.split(r"[_\s]+", text)
        known = set().union(*_UNITS.values())
        if len(parts) > 1 and parts[-1] in known:
            name, unit = " ".join(parts[:-1]), parts[-1]
    return re.sub(r"[_\s]+", " ", name).strip(), unit


def _to_standard_unit(values: pd.Series, target: str, unit: str | None) -> pd.Series:
    """Convert to the unit of ``target``. No unit means it is already in that unit."""
    scale, offset = 1, 0
    if unit is not None:
        if unit not in _UNITS[target]:
            raise WeldingDataError(f"unknown unit {unit!r} in column {values.name!r}")
        scale, offset = _UNITS[target][unit]
    # Text that is not a number becomes NaN, which validation then reports.
    return pd.to_numeric(values, errors="coerce") * scale + offset


def load_welding_csv(
    path: str | Path,
    columns: Mapping[str, str] | None = None,
    *,
    sep: str = ",",
    decimal: str = ".",
    validate: bool = True,
) -> pd.DataFrame:
    """Read a welding simulation CSV into the standard columns and units.

    Common headers such as ``Time [s]``, ``Temperature (K)`` and ``Displacement [m]``
    are recognised, and values are converted to s, °C and mm. A header without a
    unit is assumed to be in those units already. The file needs one row per location
    and time; see ``load_wide_csv`` for files with one column per location.

    Use ``columns`` when headers are not recognised. It maps a standard column name
    to the header in the file, e.g. ``{"temperature_c": "TEMP_N42 [K]"}``.
    The unit is still read from the header.
    """
    raw = pd.read_csv(path, sep=sep, decimal=decimal, encoding="utf-8-sig")
    overrides = dict(columns or {})
    for target, source in overrides.items():
        if target not in _ALIASES:
            raise WeldingDataError(f"unknown column {target!r}; expected one of {list(_ALIASES)}")
        if source not in raw.columns:
            raise WeldingDataError(f"column {source!r} is not in the file: {list(raw.columns)}")

    data = pd.DataFrame(index=raw.index)
    for target, aliases in _ALIASES.items():
        if target in overrides:
            matches = [overrides[target]]
        else:
            matches = [c for c in raw.columns if _split_header(c)[0] in aliases]
        if len(matches) > 1:
            raise WeldingDataError(
                f"several columns could be {target}: {matches}; choose one with 'columns'"
            )
        if not matches:
            continue
        values = raw[matches[0]]
        if target in _NUMERIC:
            values = _to_standard_unit(values, target, _split_header(matches[0])[1])
        else:
            values = values.astype("string").str.strip()
        data[target] = values

    missing = [c for c in ("time_s", "temperature_c") if c not in data]
    if missing:
        raise WeldingDataError(f"no column found for {missing}; file has {list(raw.columns)}")
    if "location" not in data:
        data.insert(0, "location", "all")

    if validate:
        _raise_if_invalid(data)
    return data


def _read_wide(path: str | Path, target: str, sep: str, decimal: str) -> pd.DataFrame:
    """Reshape a file with one time column and one column per location."""
    raw = pd.read_csv(path, sep=sep, decimal=decimal, encoding="utf-8-sig")
    times = [c for c in raw.columns if _split_header(c)[0] in _ALIASES["time_s"]]
    if len(times) != 1:
        raise WeldingDataError(f"expected one time column, found {times} in {list(raw.columns)}")
    time = _to_standard_unit(raw[times[0]], "time_s", _split_header(times[0])[1])
    frames = []
    for column in raw.columns.drop(times[0]):
        # Only bracketed units count here, so that a point named "Node C" keeps its name.
        bracket = re.fullmatch(r"(.*?)\s*[\[(][^\[(]*[\])]\s*", str(column))
        location = bracket[1] if bracket else str(column).strip()
        unit = _split_header(column)[1] if bracket else None
        values = _to_standard_unit(raw[column], target, unit)
        frames.append(pd.DataFrame({"location": location, "time_s": time, target: values}))
    if not frames:
        raise WeldingDataError("the file has a time column but no location columns")
    names = [frame["location"].iloc[0] for frame in frames if len(frame)]
    if len(set(names)) != len(names):
        raise WeldingDataError(f"location names are repeated: {names}")
    return pd.concat(frames, ignore_index=True)


def load_wide_csv(
    temperature_path: str | Path,
    displacement_path: str | Path | None = None,
    *,
    sep: str = ",",
    decimal: str = ".",
) -> pd.DataFrame:
    """Read files that have one column per location, e.g. ``Time [s],Node 1 [K],Node 2 [K]``.

    Each file holds a single quantity. A displacement file must have the same
    locations and times as the temperature file. Units are read from brackets in the
    headers; a header without brackets is assumed to be in s, °C or mm. Returns the
    same table as ``load_welding_csv``.
    """
    data = _read_wide(temperature_path, "temperature_c", sep, decimal)
    _raise_if_invalid(data)
    if displacement_path is not None:
        other = _read_wide(displacement_path, "displacement_mm", sep, decimal)
        locations = data["location"].unique()
        if set(locations) != set(other["location"]):
            raise WeldingDataError("temperature and displacement files have different locations")
        other = pd.concat(
            [other[other["location"] == name] for name in locations], ignore_index=True
        )
        if len(data) != len(other) or not np.allclose(data["time_s"], other["time_s"]):
            raise WeldingDataError("temperature and displacement files have different times")
        data["displacement_mm"] = other["displacement_mm"]
        _raise_if_invalid(data)
    return data


def load_abaqus_report(
    path: str | Path, *, temperature_unit: str = "c", time_unit: str = "s"
) -> pd.DataFrame:
    """Read nodal temperature histories from an Abaqus X-Y report (``.rpt``).

    Abaqus files carry no units, so give them if the model was not in °C and seconds:
    ``temperature_unit`` can be c, k or f, and ``time_unit`` s, ms or min. Every column in
    the report must be a temperature. Returns the same table as ``load_welding_csv``,
    with nodes named like ``Node 63``.
    """
    lines = Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    x_line = next((i for i, line in enumerate(lines) if line.split()[:1] == ["X"]), None)
    if x_line is None:
        raise WeldingDataError(f"{Path(path).name} is not an Abaqus X-Y report")

    # Long names are wrapped over several lines, the last of which holds the X.
    first = x_line
    while first > 0 and lines[first - 1].strip():
        first -= 1
    pieces: list[str] = []
    for line in lines[first : x_line + 1]:
        cells = re.split(r"\s{2,}", line.strip())
        cells = cells[1:] if cells[0] == "X" else cells
        if pieces and len(cells) != len(pieces):
            raise WeldingDataError("cannot match the wrapped column names in the report")
        pieces = [a + b for a, b in zip(pieces, cells, strict=True)] if pieces else cells
    nodes = [re.search(r"\bN: (\d+)", name) for name in pieces]
    names = [f"Node {node[1]}" if node else name for node, name in zip(nodes, pieces, strict=True)]
    if len(set(names)) != len(names):
        names = pieces  # the same node number in two parts

    rows = []
    for line in lines[x_line + 1 :]:
        cells = line.split()
        if not cells:
            if rows:
                break  # a summary block follows the table
            continue
        try:
            row = [float("nan") if cell == "NoValue" else float(cell) for cell in cells]
        except ValueError:
            raise WeldingDataError(f"unexpected line in the table: {line.strip()!r}") from None
        if len(row) != len(names) + 1:
            raise WeldingDataError(f"expected {len(names) + 1} values: {line.strip()!r}")
        rows.append(row)
    table = pd.DataFrame(rows, columns=["time", *names], dtype=float)
    time = _to_standard_unit(table["time"], "time_s", time_unit.lower())
    frames = []
    for name in names:
        values = _to_standard_unit(table[name], "temperature_c", temperature_unit.lower())
        frame = pd.DataFrame({"location": name, "time_s": time, "temperature_c": values})
        frames.append(frame.dropna())  # NoValue: this curve has no point at that time
    data = pd.concat(frames, ignore_index=True)
    _raise_if_invalid(data)
    return data


def load_profiles(
    path: str | Path,
    displacement_path: str | Path | None = None,
    *,
    sep: str = ",",
    decimal: str = ".",
) -> pd.DataFrame:
    """Read temperature and displacement by position at one moment, without a time column.

    Reads CSV files exported from Simufact Welding path plots, with headers such as
    ``# Particle-1 (Points - -)`` and ``Particle-1 (Temperature - °C)``, and tables typed
    by hand with headers such as ``Particle #`` and ``Particle Temperature (degC)``.
    Simufact writes one quantity per file, so the displacement file can be given as well.
    Rows and columns before the table are skipped. An Excel workbook may hold one
    table per sheet, which suits a study of one parameter; sheets without a table are
    ignored. Reading Excel needs ``pip install openmfg[excel]``.

    Returns the columns ``run`` (sheet or file name), ``location`` and whichever of
    ``temperature_c`` and ``displacement_mm`` are present.
    """
    data = _read_profiles(Path(path), sep, decimal)
    if displacement_path is None:
        return data
    other = _read_profiles(Path(displacement_path), sep, decimal)
    if "displacement_mm" in data or "displacement_mm" not in other:
        raise WeldingDataError("expected a temperature file followed by a displacement file")
    if data["run"].nunique() > 1 or other["run"].nunique() > 1:
        raise WeldingDataError("a separate displacement file needs a single run in each file")
    if set(data["location"]) != set(other["location"]):
        raise WeldingDataError("temperature and displacement files have different locations")
    return data.merge(other[["location", "displacement_mm"]], on="location")


def _read_profiles(path: Path, sep: str, decimal: str) -> pd.DataFrame:
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object)
        tables = {name.strip(): sheet.values.tolist() for name, sheet in sheets.items()}
    else:
        with open(path, encoding="utf-8-sig", newline="") as file:
            tables = {path.stem: list(csv.reader(file, delimiter=sep))}
    frames = []
    for run, rows in tables.items():
        table = _find_profile(rows, decimal)
        if table is not None:
            table.insert(0, "run", run)
            frames.append(table)
    if not frames:
        raise WeldingDataError(f"no table with location and result columns in {path.name}")
    return pd.concat(frames, ignore_index=True)


def _find_profile(rows: list[list], decimal: str) -> pd.DataFrame | None:
    """Find the header row of a profile table and return the rows under it."""

    def blank(cell) -> bool:
        return cell is None or cell != cell or not str(cell).strip()

    body_start = 0
    for row in rows:
        body_start += 1
        found = {}
        for position, cell in enumerate(row):
            if blank(cell):
                continue
            name, unit = _split_header(cell)
            if name in ("particle", "particle #"):
                name = "location"
            name = name.removeprefix("particle ")
            for target in ("location", "temperature_c", "displacement_mm"):
                if name in _ALIASES[target] and target not in found:
                    found[target] = (position, unit, str(cell))
        if "location" in found and len(found) > 1:
            break
    else:
        return None

    body = []
    for row in rows[body_start:]:
        cells = [row[p] if p < len(row) else None for p, _, _ in found.values()]
        if all(blank(cell) for cell in cells):
            break  # the table ends at the first empty row
        body.append(cells)
    table = pd.DataFrame(body, columns=list(found), dtype=object)
    if table.empty:
        raise WeldingDataError("the profile table has no data rows")
    for target, (_, unit, header) in found.items():
        if target == "location":
            table[target] = [None if blank(c) else str(c).strip() for c in table[target]]
            continue
        values = table[target].map(
            lambda c: c.replace(decimal, ".") if isinstance(c, str) and decimal != "." else c
        )
        table[target] = _to_standard_unit(values.rename(header), target, unit).astype(float)
        if not np.isfinite(table[target]).all():
            raise WeldingDataError(f"missing or non-numeric values in column {header!r}")
    if table["location"].isna().any() or table["location"].duplicated().any():
        raise WeldingDataError("profile locations must be present and unique")
    if "temperature_c" in table and (table["temperature_c"] < ABSOLUTE_ZERO_C).any():
        raise WeldingDataError("temperatures below absolute zero; check the units")
    return table


def find_spikes(values, threshold: float = 0.1) -> list[int]:
    """Positions of single points that stand apart from both neighbours.

    A point is reported when it lies on the same side of both neighbours and differs
    from each by more than ``threshold`` times the range of the data. A spike can be a
    copying mistake or a real local effect, so check it against the simulation. The end
    points are not checked.
    """
    data = np.asarray(values, dtype=float)
    if data.size < 3:
        return []
    limit = threshold * np.ptp(data)
    before, after = data[1:-1] - data[:-2], data[1:-1] - data[2:]
    hit = (before * after > 0) & (np.minimum(abs(before), abs(after)) > limit)
    return [int(i) for i in np.flatnonzero(hit) + 1]


def summarize_profiles(data: pd.DataFrame) -> pd.DataFrame:
    """Highest temperature and largest displacement of each run, with their locations."""
    rows = {}
    for run, group in data.groupby("run", sort=False):
        row = rows[run] = {"locations": len(group)}
        if "temperature_c" in group and group["temperature_c"].notna().any():
            hottest = group.loc[group["temperature_c"].idxmax()]
            spikes = group["location"].iloc[find_spikes(group["temperature_c"])]
            row["max_temperature_c"] = hottest["temperature_c"]
            row["hottest_location"] = hottest["location"]
            row["temperature_spikes"] = ", ".join(spikes)
        if "displacement_mm" in group and group["displacement_mm"].notna().any():
            largest = group.loc[group["displacement_mm"].abs().idxmax()]
            row["max_displacement_mm"] = largest["displacement_mm"]
            row["most_displaced_location"] = largest["location"]
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("run")


def _raise_if_invalid(data: pd.DataFrame) -> None:
    problems = validate_history(data)
    if problems:
        raise WeldingDataError("invalid welding data:\n- " + "\n- ".join(problems))


def validate_history(data: pd.DataFrame) -> list[str]:
    """Return a description of each problem found. An empty list means valid."""
    missing = [c for c in ("location", "time_s", "temperature_c") if c not in data]
    if missing:
        return [f"missing columns: {missing}"]
    if data.empty:
        return ["there are no data rows"]

    problems = []
    if data["location"].isna().any():
        problems.append(f"location: {int(data['location'].isna().sum())} blank value(s)")
    for column in _NUMERIC:
        if column in data:
            bad = ~np.isfinite(data[column].to_numpy(dtype=float))
            if bad.any():
                rows = [int(i) for i in np.flatnonzero(bad)[:5] + 1]
                problems.append(
                    f"{column}: {int(bad.sum())} missing or non-numeric value(s), "
                    f"first at data row(s) {rows}"
                )
    if (data["time_s"] < 0).any():
        problems.append("time_s: negative times")
    if (data["temperature_c"] < ABSOLUTE_ZERO_C).any():
        problems.append("temperature_c: values below absolute zero; check the units")
    for location, group in data.groupby("location", sort=False):
        steps = group["time_s"].diff().dropna()
        if (steps == 0).any():
            problems.append(f"{location}: repeated time values")
        if (steps < 0).any():
            problems.append(f"{location}: time goes backwards")
    return problems


def cooling_time(time_s, temperature_c, upper_c: float = 800.0, lower_c: float = 500.0) -> float:
    """Time to cool from ``upper_c`` to ``lower_c`` after the peak, in seconds.

    The defaults give t8/5, widely used to judge heat-affected-zone microstructure
    in steels. Crossings are linearly interpolated. Returns NaN if the peak is below
    ``upper_c`` or the record ends before ``lower_c`` is reached.
    """
    if lower_c >= upper_c:
        raise ValueError("lower_c must be below upper_c")
    time = np.asarray(time_s, dtype=float)
    temp = np.asarray(temperature_c, dtype=float)
    if time.shape != temp.shape or time.ndim != 1 or time.size == 0:
        raise ValueError("time and temperature must be 1-D, non-empty and the same length")
    peak = int(np.argmax(temp))
    time, temp = time[peak:], temp[peak:]
    if temp[0] < upper_c:
        return float("nan")

    below = np.flatnonzero(temp <= lower_c)
    if below.size == 0:
        return float("nan")
    end = int(below[0])
    # Last sample at or above upper_c, so that brief reheating is not counted twice.
    start = int(np.flatnonzero(temp[:end] >= upper_c)[-1])

    def crossing(i: int, level: float) -> float:
        fraction = (temp[i] - level) / (temp[i] - temp[i + 1])
        return time[i] + fraction * (time[i + 1] - time[i])

    return float(crossing(end - 1, lower_c) - crossing(start, upper_c))


def summarize(data: pd.DataFrame) -> pd.DataFrame:
    """Peak, final and cooling values for each location, indexed by location."""
    _raise_if_invalid(data)
    rows = []
    for location, group in data.groupby("location", sort=False):
        peak = group.loc[group["temperature_c"].idxmax()]
        final = group.iloc[-1]
        row = {
            "location": location,
            "peak_temperature_c": peak["temperature_c"],
            "time_of_peak_s": peak["time_s"],
            "final_time_s": final["time_s"],
            "final_temperature_c": final["temperature_c"],
            "t85_s": cooling_time(group["time_s"], group["temperature_c"]),
        }
        if "displacement_mm" in data:
            # Largest magnitude, sign kept, because a component can be negative.
            largest = group["displacement_mm"].abs().idxmax()
            row["max_displacement_mm"] = group.loc[largest, "displacement_mm"]
            row["final_displacement_mm"] = final["displacement_mm"]
        rows.append(row)
    return pd.DataFrame(rows).set_index("location")


@dataclass(frozen=True)
class Comparison:
    """Difference between two temperature histories, as simulated minus measured."""

    time_shift_s: float
    peak_error_c: float
    rms_error_c: float
    max_abs_error_c: float
    points: int
    coverage: float


def _peak_time(time: np.ndarray, temp: np.ndarray) -> float:
    """Time of the peak, refined with a parabola through the three samples around it."""
    i = int(np.argmax(temp))
    if i == 0 or i == len(temp) - 1:
        raise ValueError("cannot align: a record starts or ends at its peak temperature")
    x, y = time[i - 1 : i + 2] - time[i], temp[i - 1 : i + 2]
    a, b, _ = np.polyfit(x, y, 2)
    return float(time[i] - b / (2 * a)) if a < 0 else float(time[i])


def compare_histories(
    measured_time_s,
    measured_temperature_c,
    simulated_time_s,
    simulated_temperature_c,
    *,
    align: bool = True,
) -> Comparison:
    """Compare a simulated temperature history with a thermocouple measurement.

    With ``align``, the simulation is shifted in time so that the two peaks coincide,
    because a data logger and a solver rarely start together. ``time_shift_s`` is the
    shift added to simulated times. Alignment hides a real timing error, so turn it
    off when both records share a clock.

    The simulation is linearly interpolated to the measured times where the records
    overlap. ``coverage`` is the fraction of measured points used. ``peak_error_c``
    compares the highest sample of each full record.
    """
    arrays = [
        np.asarray(values, dtype=float)
        for values in (
            measured_time_s, measured_temperature_c, simulated_time_s, simulated_temperature_c,
        )
    ]  # fmt: skip
    m_time, m_temp, s_time, s_temp = arrays
    for time, temp in ((m_time, m_temp), (s_time, s_temp)):
        if time.ndim != 1 or time.shape != temp.shape or time.size < 3:
            raise ValueError("each record needs at least 3 times with matching temperatures")
        if not (np.isfinite(time).all() and np.isfinite(temp).all()):
            raise ValueError("records must not contain missing values")
        if (np.diff(time) <= 0).any():
            raise ValueError("times must increase")
    shift = _peak_time(m_time, m_temp) - _peak_time(s_time, s_temp) if align else 0.0
    shifted = s_time + shift
    used = (m_time >= shifted[0]) & (m_time <= shifted[-1])
    if not used.any():
        raise ValueError("the records do not overlap in time")
    error = np.interp(m_time[used], shifted, s_temp) - m_temp[used]
    return Comparison(
        time_shift_s=shift,
        peak_error_c=float(s_temp.max() - m_temp.max()),
        rms_error_c=float(np.sqrt(np.mean(error**2))),
        max_abs_error_c=float(np.abs(error).max()),
        points=int(used.sum()),
        coverage=float(used.mean()),
    )


def compare_locations(
    measured: pd.DataFrame, simulated: pd.DataFrame, *, align: bool = True
) -> pd.DataFrame:
    """Run ``compare_histories`` for every location in the measured table."""
    _raise_if_invalid(measured)
    _raise_if_invalid(simulated)
    missing = set(measured["location"]) - set(simulated["location"])
    if missing:
        raise WeldingDataError(f"measured locations not in the simulation: {sorted(missing)}")
    rows = {}
    for location, group in measured.groupby("location", sort=False):
        other = simulated[simulated["location"] == location]
        result = compare_histories(
            group["time_s"], group["temperature_c"], other["time_s"], other["temperature_c"],
            align=align,
        )  # fmt: skip
        rows[location] = vars(result)
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("location")


def heat_input(
    voltage_v: float, current_a: float, travel_speed_mm_s: float, efficiency: float = 1.0
) -> float:
    """Arc welding heat input in kJ/mm: efficiency * V * I / (1000 * speed)."""
    require_positive(voltage_v=voltage_v, current_a=current_a, travel_speed_mm_s=travel_speed_mm_s)
    if not 0 < efficiency <= 1:
        raise ValueError("efficiency must be above 0 and at most 1")
    return efficiency * voltage_v * current_a / (1000 * travel_speed_mm_s)
