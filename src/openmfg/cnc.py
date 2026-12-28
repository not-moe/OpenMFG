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
class CuttingResult:
    """Estimates for one cut. Power and torque are at the cutter, before drive losses."""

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
) -> CuttingResult:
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
    rpm = _limited_speed(cutting_speed_m_min, diameter_mm, max_spindle_rpm)
    if radial_depth_mm > diameter_mm:
        raise ValueError("radial_depth_mm cannot exceed diameter_mm")
    feed = feed_rate(feed_per_tooth_mm, teeth, rpm)
    mrr = axial_depth_mm * radial_depth_mm * feed / 1000
    return _result(rpm, feed, mrr, path_length_mm, specific_cutting_force_n_mm2)


def turning(
    *,
    diameter_mm: float,
    cutting_speed_m_min: float,
    feed_mm_rev: float,
    depth_of_cut_mm: float,
    length_mm: float,
    specific_cutting_force_n_mm2: float | None = None,
    max_spindle_rpm: float | None = None,
) -> CuttingResult:
    """Estimate one longitudinal turning pass at constant spindle speed.

    ``diameter_mm`` is the diameter at which the cutting speed applies, and removal
    rate uses the usual approximation of speed * depth * feed. ``length_mm`` includes
    approach and overtravel.
    """
    require_positive(feed_mm_rev=feed_mm_rev, depth_of_cut_mm=depth_of_cut_mm, length_mm=length_mm)
    if depth_of_cut_mm > diameter_mm / 2:
        raise ValueError("depth_of_cut_mm cannot exceed the radius")
    rpm = _limited_speed(cutting_speed_m_min, diameter_mm, max_spindle_rpm)
    mrr = cutting_speed(rpm, diameter_mm) * depth_of_cut_mm * feed_mm_rev
    return _result(rpm, feed_mm_rev * rpm, mrr, length_mm, specific_cutting_force_n_mm2)


def drilling(
    *,
    diameter_mm: float,
    cutting_speed_m_min: float,
    feed_mm_rev: float,
    depth_mm: float,
    holes: int = 1,
    specific_cutting_force_n_mm2: float | None = None,
    max_spindle_rpm: float | None = None,
) -> CuttingResult:
    """Estimate drilling into solid material.

    ``feed_mm_rev`` is for the whole drill, not per lip. ``depth_mm`` is the feed
    distance per hole, so add the drill point and breakthrough if they matter. Time
    is cutting time for all holes, without pecking, retracts or positioning.
    """
    require_positive(feed_mm_rev=feed_mm_rev, depth_mm=depth_mm, holes=holes)
    rpm = _limited_speed(cutting_speed_m_min, diameter_mm, max_spindle_rpm)
    feed = feed_mm_rev * rpm
    mrr = math.pi * diameter_mm**2 / 4 * feed / 1000
    return _result(rpm, feed, mrr, depth_mm * holes, specific_cutting_force_n_mm2)


def _limited_speed(speed_m_min: float, diameter_mm: float, max_rpm: float | None) -> float:
    rpm = spindle_speed(speed_m_min, diameter_mm)
    if max_rpm is None:
        return rpm
    require_positive(max_spindle_rpm=max_rpm)
    return min(rpm, max_rpm)


def _result(
    rpm: float, feed: float, mrr: float, distance_mm: float, kc: float | None
) -> CuttingResult:
    power = torque = None
    if kc is not None:
        require_positive(specific_cutting_force_n_mm2=kc)
        power = mrr * kc / 60_000
        torque = power * 60_000 / (2 * math.pi * rpm)
    return CuttingResult(rpm, feed, mrr, distance_mm / feed, power, torque)
