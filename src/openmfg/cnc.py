"""Machining calculations in metric units.

These are first-pass estimates. Check results against tooling supplier data and
the limits of the machine before cutting.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ._checks import require_positive


def spindle_speed(cutting_speed_m_min: float, diameter_mm: float) -> float:
    """Spindle speed in rev/min."""
    require_positive(cutting_speed_m_min=cutting_speed_m_min, diameter_mm=diameter_mm)
    return 1000 * cutting_speed_m_min / (math.pi * diameter_mm)


def cutting_speed(spindle_rpm: float, diameter_mm: float) -> float:
    """Cutting speed in m/min."""
    require_positive(spindle_rpm=spindle_rpm, diameter_mm=diameter_mm)
    return math.pi * diameter_mm * spindle_rpm / 1000


def feed_rate(feed_per_tooth_mm: float, teeth: int, spindle_rpm: float) -> float:
    """Milling table feed in mm/min."""
    require_positive(feed_per_tooth_mm=feed_per_tooth_mm, teeth=teeth, spindle_rpm=spindle_rpm)
    return feed_per_tooth_mm * teeth * spindle_rpm


def radial_chip_thinning_feed(
    chip_thickness_mm: float, radial_depth_mm: float, diameter_mm: float
) -> float:
    """Feed per tooth in mm that gives the target maximum chip thickness.

    Applies to straight-sided cutters. At or above 50% radial engagement there is
    no thinning, so the target itself is returned.
    """
    require_positive(
        chip_thickness_mm=chip_thickness_mm,
        radial_depth_mm=radial_depth_mm,
        diameter_mm=diameter_mm,
    )
    ratio = radial_depth_mm / diameter_mm
    if ratio > 1:
        raise ValueError("radial_depth_mm cannot exceed diameter_mm")
    if ratio >= 0.5:
        return chip_thickness_mm
    return chip_thickness_mm / (2 * math.sqrt(ratio * (1 - ratio)))


def turning_roughness(feed_mm_rev: float, nose_radius_mm: float) -> float:
    """Theoretical peak-to-valley roughness in µm, f² / (8r).

    Geometry only: vibration, tool wear and built-up edge make real surfaces rougher.
    """
    require_positive(feed_mm_rev=feed_mm_rev, nose_radius_mm=nose_radius_mm)
    return 1000 * feed_mm_rev**2 / (8 * nose_radius_mm)


@dataclass(frozen=True)
class MillingResult:
    spindle_rpm: float
    feed_mm_min: float
    mrr_cm3_min: float
    cutting_time_min: float
    power_kw: float | None
    torque_nm: float | None


def milling(
    *,
    diameter_mm: float,
    teeth: int,
    cutting_speed_m_min: float,
    feed_per_tooth_mm: float,
    axial_depth_mm: float,
    radial_depth_mm: float,
    path_length_mm: float,
    specific_cutting_force_n_mm2: float | None = None,
    max_spindle_rpm: float | None = None,
) -> MillingResult:
    """Estimate speed, feed, removal rate, time and power for a milling cut.

    ``path_length_mm`` is the feed path including approach and overtravel; rapid
    moves are not included. Spindle speed is capped at ``max_spindle_rpm``. Power
    and torque are at the cutter, and need a specific cutting force (kc).
    """
    require_positive(
        axial_depth_mm=axial_depth_mm,
        radial_depth_mm=radial_depth_mm,
        path_length_mm=path_length_mm,
    )
    rpm = spindle_speed(cutting_speed_m_min, diameter_mm)
    if radial_depth_mm > diameter_mm:
        raise ValueError("radial_depth_mm cannot exceed diameter_mm")
    if max_spindle_rpm is not None:
        require_positive(max_spindle_rpm=max_spindle_rpm)
        rpm = min(rpm, max_spindle_rpm)
    feed = feed_rate(feed_per_tooth_mm, teeth, rpm)
    mrr = axial_depth_mm * radial_depth_mm * feed / 1000
    power = torque = None
    if specific_cutting_force_n_mm2 is not None:
        require_positive(specific_cutting_force_n_mm2=specific_cutting_force_n_mm2)
        power = mrr * specific_cutting_force_n_mm2 / 60_000
        torque = power * 60_000 / (2 * math.pi * rpm)
    return MillingResult(rpm, feed, mrr, path_length_mm / feed, power, torque)
