"""Import, validate and summarise welding simulation histories.

Data is held in a tidy DataFrame with these columns:

    location         name of the node, sensor or tracking point
    time_s           time in seconds
    temperature_c    temperature in degrees Celsius
    displacement_mm  displacement in millimetres (optional)
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd

from ._checks import require_positive

ABSOLUTE_ZERO_C = -273.15

_ALIASES = {
    "location": {"location", "node", "node id", "point", "sensor", "tracking point"},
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
    """Split 'Temperature [°C]' or 'time_s' into a name and a unit."""
    text = str(header).strip().lower()
    match = re.fullmatch(r"(.*?)\s*[\[(]\s*(.*?)\s*[\])]", text)
    if match:
        name, unit = match.groups()
        unit = unit.replace("°", "").replace("µ", "u").replace("μ", "u").replace(" ", "")
    else:
        name, unit = text, None
        parts = re.split(r"[_\s]+", text)
        known = set().union(*_UNITS.values())
        if len(parts) > 1 and parts[-1] in known:
            name, unit = " ".join(parts[:-1]), parts[-1]
    return re.sub(r"[_\s]+", " ", name).strip(), unit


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
    unit is assumed to be in those units already.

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
            unit = _split_header(matches[0])[1]
            scale, offset = 1, 0
            if unit is not None:
                if unit not in _UNITS[target]:
                    raise WeldingDataError(f"unknown unit {unit!r} in column {matches[0]!r}")
                scale, offset = _UNITS[target][unit]
            # Text that is not a number becomes NaN, which validation then reports.
            values = pd.to_numeric(values, errors="coerce") * scale + offset
        else:
            values = values.astype("string").str.strip()
        data[target] = values

    missing = [c for c in ("time_s", "temperature_c") if c not in data]
    if missing:
        raise WeldingDataError(f"no column found for {missing}; file has {list(raw.columns)}")
    if "location" not in data:
        data.insert(0, "location", "all")

    if validate:
        problems = validate_history(data)
        if problems:
            raise WeldingDataError("invalid welding data:\n- " + "\n- ".join(problems))
    return data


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
    problems = validate_history(data)
    if problems:
        raise WeldingDataError("invalid welding data:\n- " + "\n- ".join(problems))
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


def heat_input(
    voltage_v: float, current_a: float, travel_speed_mm_s: float, efficiency: float = 1.0
) -> float:
    """Arc welding heat input in kJ/mm: efficiency * V * I / (1000 * speed)."""
    require_positive(voltage_v=voltage_v, current_a=current_a, travel_speed_mm_s=travel_speed_mm_s)
    if not 0 < efficiency <= 1:
        raise ValueError("efficiency must be above 0 and at most 1")
    return efficiency * voltage_v * current_a / (1000 * travel_speed_mm_s)
