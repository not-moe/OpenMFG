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


def test_turning_matches_published_power():
    # Mitsubishi Materials, "Cutting Power for Turning": 3 mm deep, 0.2 mm/rev, 120 m/min,
    # kc 3100 MPa and 80% machine efficiency need 4.65 kW at the motor.
    # https://www.mmc-carbide.com/sea/technical_information/formula/tec_turning_cutting_power_formula
    result = cnc.turning(
        diameter_mm=50, cutting_speed_m_min=120, feed_mm_rev=0.2, depth_of_cut_mm=3,
        length_mm=100, specific_cutting_force_n_mm2=3100,
    )  # fmt: skip
    assert result.power_kw / 0.8 == pytest.approx(4.65)


def test_turning_matches_published_time():
    # Mitsubishi Materials, "Formulas for Cutting": 100 mm at 1000 rev/min and 0.2 mm/rev
    # feeds at 200 mm/min, so it takes 0.5 min.
    # https://mitsubishicarbide.net/contents/mmus/enus/html/product/technical_information/information/formula1.html
    result = cnc.turning(
        diameter_mm=50, cutting_speed_m_min=500, feed_mm_rev=0.2, depth_of_cut_mm=1,
        length_mm=100, max_spindle_rpm=1000,
    )  # fmt: skip
    assert result.feed_mm_min == pytest.approx(200)
    assert result.cutting_time_min == pytest.approx(0.5)


def test_drilling_matches_published_time():
    # Mitsubishi Materials, "Formulae for Drilling": 15 mm drill, 30 mm deep, 50 m/min,
    # 0.15 mm/rev takes 0.188 min.
    # https://mitsubishicarbide.net/contents/mhg/pl/html/product/technical_information/information/formula3.html
    hole = dict(diameter_mm=15, cutting_speed_m_min=50, feed_mm_rev=0.15, depth_mm=30)
    assert cnc.drilling(**hole).cutting_time_min == pytest.approx(0.188, abs=0.001)
    five = cnc.drilling(**hole, holes=5)
    assert five.cutting_time_min == pytest.approx(5 * cnc.drilling(**hole).cutting_time_min)


def test_drilling_power_by_hand():
    # Checked by hand, not against a published example: P = f * vc * D * kc / 240000.
    result = cnc.drilling(
        diameter_mm=10, cutting_speed_m_min=80, feed_mm_rev=0.2, depth_mm=20,
        specific_cutting_force_n_mm2=2400,
    )  # fmt: skip
    assert result.power_kw == pytest.approx(1.6)


def test_turning_depth_is_limited_by_radius():
    with pytest.raises(ValueError, match="radius"):
        cnc.turning(
            diameter_mm=10, cutting_speed_m_min=100, feed_mm_rev=0.1, depth_of_cut_mm=6, length_mm=5
        )
