"""Cycle time, takt time, line balance and OEE calculations."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ._checks import require_positive


def takt_time(available_time_s: float, demand_units: float) -> float:
    """Seconds available per unit to meet demand."""
    require_positive(available_time_s=available_time_s, demand_units=demand_units)
    return available_time_s / demand_units


def throughput_per_hour(cycle_time_s: float) -> float:
    """Units per hour at a given cycle time, with no downtime or scrap."""
    require_positive(cycle_time_s=cycle_time_s)
    return 3600 / cycle_time_s


@dataclass(frozen=True)
class LineResult:
    """Steady-state performance of a serial line with one unit per station."""

    bottleneck: str
    cycle_time_s: float
    work_content_s: float
    throughput_per_hour: float
    balance_efficiency: float
    takt_time_s: float | None = None
    minimum_stations: int | None = None

    @property
    def meets_takt(self) -> bool | None:
        """Whether the line keeps up with demand, or None if no takt was given."""
        return None if self.takt_time_s is None else self.cycle_time_s <= self.takt_time_s


def analyze_line(station_times_s: Mapping[str, float], takt_s: float | None = None) -> LineResult:
    """Analyse a serial line from the cycle time of each station.

    The slowest station sets the line cycle time. Balance efficiency is total work
    divided by (stations * line cycle time). Buffers, downtime, scrap and
    variability are not modelled, so throughput is an upper limit.
    """
    if not station_times_s:
        raise ValueError("at least one station is required")
    for name, value in station_times_s.items():
        require_positive(**{f"cycle time of {name}": value})
    if takt_s is not None:
        require_positive(takt_s=takt_s)
    bottleneck = max(station_times_s, key=lambda name: station_times_s[name])
    cycle = float(station_times_s[bottleneck])
    work = float(sum(station_times_s.values()))
    return LineResult(
        bottleneck=bottleneck,
        cycle_time_s=cycle,
        work_content_s=work,
        throughput_per_hour=throughput_per_hour(cycle),
        balance_efficiency=work / (len(station_times_s) * cycle),
        takt_time_s=takt_s,
        minimum_stations=None if takt_s is None else math.ceil(work / takt_s - 1e-9),
    )


def load_cycle_times(path: str | Path) -> pd.DataFrame:
    """Read stopwatch observations from a CSV with ``station`` and ``cycle_time_s``."""
    data = pd.read_csv(path, encoding="utf-8-sig")
    missing = {"station", "cycle_time_s"} - set(data.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    data["cycle_time_s"] = pd.to_numeric(data["cycle_time_s"], errors="coerce")
    bad = data["station"].isna() | ~data["cycle_time_s"].between(0, math.inf, inclusive="neither")
    if data.empty or bad.any():
        raise ValueError(f"no data, or {int(bad.sum())} row(s) without a station and positive time")
    return data


def summarize_cycle_times(data: pd.DataFrame) -> pd.DataFrame:
    """Observation count, mean, sample standard deviation and range per station."""
    grouped = data.groupby("station", sort=False)["cycle_time_s"]
    return grouped.agg(["count", "mean", "std", "min", "max"])


@dataclass(frozen=True)
class OEEResult:
    """Overall equipment effectiveness and its three factors, as fractions."""

    availability: float
    performance: float
    quality: float

    @property
    def oee(self) -> float:
        return self.availability * self.performance * self.quality


def oee(
    planned_time_s: float,
    downtime_s: float,
    ideal_cycle_time_s: float,
    total_units: int,
    good_units: int,
) -> OEEResult:
    """Calculate OEE from shift data.

    Performance above 1 raises an error, because it means the ideal cycle time is
    set too slow or the counts are wrong.
    """
    require_positive(
        planned_time_s=planned_time_s,
        ideal_cycle_time_s=ideal_cycle_time_s,
        total_units=total_units,
    )
    if not 0 <= downtime_s < planned_time_s:
        raise ValueError("downtime_s must be at least 0 and less than planned_time_s")
    if not 0 <= good_units <= total_units:
        raise ValueError("good_units must be between 0 and total_units")
    run_time = planned_time_s - downtime_s
    performance = ideal_cycle_time_s * total_units / run_time
    if performance > 1 + 1e-9:
        raise ValueError(f"performance is {performance:.1%}; check ideal cycle time and counts")
    return OEEResult(run_time / planned_time_s, performance, good_units / total_units)
