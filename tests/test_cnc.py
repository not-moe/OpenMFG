import math

import pytest

from openmfg import cnc


def cut(**changes):
    values = dict(
        diameter_mm=10, teeth=3, cutting_speed_m_min=100 * math.pi, feed_per_tooth_mm=0.05,
        axial_depth_mm=5, radial_depth_mm=4, path_length_mm=750,
    )  # fmt: skip
    return cnc.milling(**{**values, **changes})


def test_speed_round_trip():
    assert cnc.cutting_speed(cnc.spindle_speed(120, 12), 12) == pytest.approx(120)


def test_milling_by_hand():
    result = cut(specific_cutting_force_n_mm2=800)
    assert result.spindle_rpm == pytest.approx(10_000)
    assert result.feed_mm_min == pytest.approx(1500)
    assert result.mrr_cm3_min == pytest.approx(30)
    assert result.cutting_time_min == pytest.approx(0.5)
    assert result.power_kw == pytest.approx(0.4)
    # Power must equal torque times angular speed.
    omega = 2 * math.pi * result.spindle_rpm / 60
    assert result.torque_nm * omega == pytest.approx(400)


def test_spindle_limit_also_reduces_feed():
    result = cut(max_spindle_rpm=5000)
    assert result.spindle_rpm == 5000
    assert result.feed_mm_min == pytest.approx(750)
    assert result.power_kw is None


def test_chip_thinning():
    assert cnc.radial_chip_thinning_feed(0.1, 5, 10) == 0.1
    assert cnc.radial_chip_thinning_feed(0.1, 1, 10) == pytest.approx(0.1 / 0.6)


def test_turning_roughness():
    assert cnc.turning_roughness(0.2, 0.8) == pytest.approx(6.25)


def test_bad_input():
    with pytest.raises(ValueError, match="exceed"):
        cut(radial_depth_mm=11)
    with pytest.raises(ValueError, match="diameter_mm"):
        cnc.spindle_speed(100, 0)
