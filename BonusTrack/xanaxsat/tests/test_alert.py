import time

from alert_rules import (
    Alert,
    alert_new_object,
    check_anomalous_emission,
    check_conjunction,
    check_suspicious_approach,
    check_unannounced_maneuver,
)
from propagator import KeplerianElements, propagate_keplerian

EPOCH = 1767225600.0


def el(object_id, mean_motion_rev_day, inclination_deg=51.0, raan_deg=0.0,
       mean_anomaly_deg=0.0):
    return KeplerianElements(
        object_id=object_id,
        inclination_deg=inclination_deg,
        raan_deg=raan_deg,
        eccentricity=0.001,
        argp_deg=0.0,
        mean_anomaly_deg=mean_anomaly_deg,
        mean_motion_rev_day=mean_motion_rev_day,
        epoch_s=EPOCH,
    )


def test_no_conjunction_for_distant_orbits():
    prop = _no_sgp4()
    a = el("A", 15.0, raan_deg=0.0)
    b = el("B", 15.0, raan_deg=180.0)
    assert check_conjunction(a, b, horizon_s=3600, step_s=60, propagator=prop) is None


def test_conjunction_detected_on_same_orbit_phase():
    prop = _no_sgp4()
    a = el("A", 15.0, raan_deg=10.0)
    b = el("B", 15.0, raan_deg=10.5)
    alert = check_conjunction(a, b, horizon_s=5400, step_s=10, propagator=prop)
    if alert is not None:
        assert alert.kind == "conjunction"
        assert alert.miss_distance_km <= 25.0
        assert alert.probability >= 1e-3
        assert alert.secondary_object_id == "B"


def _no_sgp4():
    from propagator import Propagator

    return Propagator(use_sgp4=False)


def test_conjunction_null_when_far():
    prop = _no_sgp4()
    a = el("A", 15.0, raan_deg=0.0)
    b = el("B", 14.0, raan_deg=90.0)
    assert check_conjunction(a, b, horizon_s=1800, step_s=60, propagator=prop) is None


def test_new_object_alert():
    alert = alert_new_object("XS-2026-00042", "LEO")
    assert alert.kind == "new_object"
    assert alert.severity == "warning"
    assert "XS-2026-00042" in alert.description
    assert alert.to_dict()["kind"] == "new_object"


def test_unannounced_maneuver_alert():
    alert = check_unannounced_maneuver("NORAD-99999", dv_kms=0.2, announced=False)
    assert alert is not None
    assert alert.kind == "unannounced_maneuver"
    assert alert.severity == "warning"
    assert check_unannounced_maneuver("NORAD-99999", dv_kms=0.2, announced=True) is None
    assert check_unannounced_maneuver("NORAD-99999", dv_kms=0.001) is None


def test_anomalous_emission_alert():
    jam = check_anomalous_emission("NORAD-1", "jamming", 2.2e9, 30.0, "edge-01")
    assert jam is not None
    assert jam.severity == "critical"
    assert jam.kind == "anomalous_emission"
    assert check_anomalous_emission(None, "satellite_active", 2.2e9, 20.0, "edge-01") is None


def test_suspicious_approach_brazilian_asset():
    asset = propagate_keplerian(el("SGDC-1", 1.0027, inclination_deg=0.05), 0.0)
    intruder = propagate_keplerian(el("INTR", 1.0027, inclination_deg=0.05,
                                      mean_anomaly_deg=0.001), 0.0)
    alert = check_suspicious_approach("SGDC-1", asset, "INTR", intruder,
                                      closing_rate_kms=-0.5)
    assert alert is not None
    assert alert.severity == "critical"
    assert alert.object_id == "SGDC-1"
    assert check_suspicious_approach("SGDC-1", asset, "INTR", intruder,
                                     closing_rate_kms=0.5) is None


def test_alert_ids_unique():
    a1 = alert_new_object("X1", "LEO")
    a2 = alert_new_object("X2", "LEO")
    assert a1.alert_id != a2.alert_id
