import math
import time

from propagator import (
    KeplerianElements,
    Propagator,
    angular_distance_deg,
    apply_maneuver,
    distance_km,
    propagate_keplerian,
)

EPOCH = 1767225600.0  # 2026-01-01T00:00:00Z


def leo_elements():
    return KeplerianElements(
        object_id="NORAD-44874",
        inclination_deg=97.94,
        raan_deg=120.0,
        eccentricity=0.0015,
        argp_deg=200.0,
        mean_anomaly_deg=0.0,
        mean_motion_rev_day=14.8,
        epoch_s=EPOCH,
    )


def test_orbit_state_type_and_period():
    state = leo_elements().to_orbit_state()
    assert state.orbit_type == "LEO"
    expected_period = 86400.0 / 14.8
    assert abs(state.period_s - expected_period) / expected_period < 1e-3


def test_propagation_preserves_radius():
    state = leo_elements().to_orbit_state()
    for dt in (0.0, 600.0, 1800.0, 3600.0):
        sv = propagate_keplerian(state, dt)
        r = math.sqrt(sum(c * c for c in sv.position_km))
        assert abs(r - state.a_km) < 30.0


def test_geostationary_altitude():
    geo = KeplerianElements(
        object_id="GEO-1", inclination_deg=0.05, raan_deg=0.0, eccentricity=0.0001,
        argp_deg=0.0, mean_anomaly_deg=0.0, mean_motion_rev_day=1.0027, epoch_s=EPOCH,
    )
    state = geo.to_orbit_state()
    assert state.orbit_type == "GEO"
    assert 35_500.0 < state.altitude_km < 36_100.0


def test_position_changes_over_time():
    state = leo_elements().to_orbit_state()
    p0 = propagate_keplerian(state, 0.0).position_km
    p1 = propagate_keplerian(state, 1800.0).position_km
    assert distance_km(
        type("S", (), {"position_km": p0, "velocity_kms": (0, 0, 0), "epoch_s": 0})(),
        type("S", (), {"position_km": p1, "velocity_kms": (0, 0, 0), "epoch_s": 0})(),
    ) > 1000.0


def test_velocity_magnitude_circular():
    state = leo_elements().to_orbit_state()
    sv = propagate_keplerian(state, 0.0)
    v = math.sqrt(sum(c * c for c in sv.velocity_kms))
    assert 7.0 < v < 7.8


def test_angular_distance_symmetry():
    state = leo_elements().to_orbit_state()
    a = propagate_keplerian(state, 0.0)
    b = propagate_keplerian(state, 900.0)
    assert abs(angular_distance_deg(a, b) - angular_distance_deg(b, a)) < 1e-9
    assert 0.0 <= angular_distance_deg(a, b) <= 180.0


def test_apply_maneuver_raises_semi_major_axis():
    el = leo_elements()
    new_el = apply_maneuver(el, delta_v_kms=0.05)
    assert new_el.mean_motion_rev_day < el.mean_motion_rev_day
    assert new_el.to_orbit_state().altitude_km > el.to_orbit_state().altitude_km


def test_propagator_mode_and_batch():
    prop = Propagator(use_sgp4=False)
    assert prop.mode == "keplerian"
    els = [leo_elements(), leo_elements()]
    states = prop.propagate_positions(els, 120.0)
    assert len(states) == 2
    assert all(s.epoch_s == EPOCH + 120.0 for s in states)


def test_sgp4_optional():
    prop = Propagator()
    assert prop.mode in ("keplerian", "sgp4")
    sv = prop.propagate(leo_elements(), 60.0)
    r = math.sqrt(sum(c * c for c in sv.position_km))
    assert 6500.0 < r < 7200.0
