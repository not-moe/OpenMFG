"""Engineering plots and Markdown reports.

Plot functions return a Matplotlib Figure and never open a window. Save one with
``fig.savefig("plot.png")``.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure

from .production import LineResult, analyze_line
from .welding import summarize

# A fixed order of colours that stay distinct with common colour vision deficiencies.
COLORS = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647",
)  # fmt: skip
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def _figure(title: str, xlabel: str, ylabel: str, size=(8, 4.5)):
    fig = Figure(figsize=size, dpi=150, layout="constrained", facecolor="white")
    ax = fig.add_subplot()
    ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="bold", pad=12)
    ax.set_xlabel(xlabel, color=MUTED)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(AXIS)
    ax.tick_params(colors=MUTED, length=0)
    ax.set_axisbelow(True)
    return fig, ax


def _plot_history(data: pd.DataFrame, column: str, title: str, ylabel: str) -> Figure:
    if column not in data:
        raise ValueError(f"data has no {column} column")
    groups = list(data.groupby("location", sort=False))
    if len(groups) > len(COLORS):
        raise ValueError(f"at most {len(COLORS)} locations fit on one plot, got {len(groups)}")
    fig, ax = _figure(title, "Time (s)", ylabel)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    for color, (location, group) in zip(COLORS, groups, strict=False):
        ax.plot(group["time_s"], group[column], color=color, linewidth=2, label=str(location))
    ax.margins(x=0)
    if len(groups) > 1:
        ax.legend(frameon=False, labelcolor=INK)
    return fig


def plot_temperature(data: pd.DataFrame, title: str = "Temperature history") -> Figure:
    """Plot temperature against time, one line per location."""
    return _plot_history(data, "temperature_c", title, "Temperature (°C)")


def plot_displacement(data: pd.DataFrame, title: str = "Displacement history") -> Figure:
    """Plot displacement against time, one line per location."""
    return _plot_history(data, "displacement_mm", title, "Displacement (mm)")


def plot_line_balance(
    station_times_s: Mapping[str, float], takt_s: float | None = None, title: str = "Line balance"
) -> Figure:
    """Plot station cycle times in line order, with takt time as a reference line."""
    result = analyze_line(station_times_s, takt_s)
    names = list(station_times_s)
    fig, ax = _figure(title, "Cycle time (s)", "", size=(8, 1.6 + 0.45 * len(names)))
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    bars = ax.barh(range(len(names)), list(station_times_s.values()), height=0.6, color=COLORS[0])
    ax.set_yticks(range(len(names)), names, color=INK)
    ax.invert_yaxis()
    labels = [
        f"{value:.1f}" + (" (bottleneck)" if name == result.bottleneck else "")
        for name, value in station_times_s.items()
    ]
    ax.bar_label(bars, labels, padding=5, color=INK, fontsize=9)
    ax.set_xlim(0, 1.25 * max(result.cycle_time_s, takt_s or 0))
    if takt_s is not None:
        ax.axvline(takt_s, color=INK, linewidth=1.5, linestyle="--", zorder=0.5)
        ax.annotate(
            f"Takt {takt_s:.1f} s", (takt_s, 1), xycoords=("data", "axes fraction"),
            xytext=(0, 3), textcoords="offset points", ha="center", color=INK, fontsize=9,
        )  # fmt: skip
    return fig


def _markdown_table(table: pd.DataFrame) -> str:
    def cell(value) -> str:
        if isinstance(value, float):
            return (
                "n/a" if pd.isna(value) else f"{value:.3g}" if abs(value) < 10 else f"{value:.1f}"
            )
        return str(value).replace("|", "\\|")

    flat = table.reset_index()
    lines = ["| " + " | ".join(map(str, flat.columns)) + " |", "|" + "---|" * len(flat.columns)]
    lines += [
        "| " + " | ".join(cell(v) for v in row) + " |" for row in flat.itertuples(index=False)
    ]
    return "\n".join(lines)


def write_welding_report(data: pd.DataFrame, folder: str | Path) -> Path:
    """Write ``report.md``, ``summary.csv`` and plots to a folder. Returns the report path."""
    summary = summarize(data)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    summary.to_csv(folder / "summary.csv")
    plot_temperature(data).savefig(folder / "temperature.png")
    lines = ["# Welding analysis", "", _markdown_table(summary), ""]
    lines += ["`t85_s` is the cooling time from 800 to 500 °C.", ""]
    lines += ["![Temperature history](temperature.png)", ""]
    if "displacement_mm" in data:
        plot_displacement(data).savefig(folder / "displacement.png")
        lines += ["![Displacement history](displacement.png)", ""]
    report = folder / "report.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    return report


def write_line_report(
    station_times_s: Mapping[str, float], folder: str | Path, takt_s: float | None = None
) -> tuple[Path, LineResult]:
    """Write ``report.md`` and a line balance plot. Returns the report path and result."""
    result = analyze_line(station_times_s, takt_s)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    plot_line_balance(station_times_s, takt_s).savefig(folder / "line_balance.png")
    lines = [
        "# Line analysis",
        "",
        f"- Bottleneck: {result.bottleneck} ({result.cycle_time_s:.1f} s)",
        f"- Maximum throughput: {result.throughput_per_hour:.1f} units/h",
        f"- Balance efficiency: {result.balance_efficiency:.1%}",
    ]
    if takt_s is not None:
        lines.append(f"- Takt time: {takt_s:.1f} s ({'met' if result.meets_takt else 'not met'})")
        lines.append(f"- Theoretical minimum stations: {result.minimum_stations}")
    lines += ["", "![Line balance](line_balance.png)", ""]
    report = folder / "report.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    return report, result
