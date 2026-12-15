"""Alert rules of xanaxsat-alert.

Pure functions over tracks/positions/catalog producing typed alerts:
conjunction, suspicious approach of Brazilian assets, new object, unannounced
maneuver and anomalous RF emission.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from propagator import Propagator, KeplerianElements, distance_km, angular_distance_deg

CONJUNCTION_MISS_KM = 25.0
CONJUNCTION_PROB_THRESHOLD = 1e-3
SUSPICIOUS_APPROACH_KM = 100.0
MANEUVER_DV_KMS = 0.05
EMISSION_ANOMALY_LABELS = ("jamming", "spoofing")

BRAZIL_ASSETS = {
    "SGDC-1", "SGDC-2", "CBERS-4A", "CBERS-6", "AMAZONIA-1",
}


@dataclass
class Alert:
    alert_id: str
    kind: str
    severity: str
    object_id: Optional[str]
    secondary_object_id: Optional[str] = None
    tca: Optional[float] = None
    miss_distance_km: Optional[float] = None
    probability: Optional[float] = None
    description: str = ""
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        d = {
            "alert_id": self.alert_id,
            "kind": self.kind,
            "severity": self.severity,
            "object_id": self.object_id,
            "created_at": self.created_at,
            "description": self.description,
        }
        for k in ("secondary_object_id", "tca", "miss_distance_km", "probability"):
            if getattr(self, k) is not None:
                d[k] = getattr(self, k)
        return d


_seq = 0


def _next_alert_id() -> str:
    global _seq
    _seq += 1
    return f"alr-{int(time.time())}-{_seq:06d}"


# -- 1. Conjunction ------------------------------------------------------------
def check_conjunction(el_a: KeplerianElements, el_b: KeplerianElements,
                      horizon_s: float = 3600.0, step_s: float = 30.0,
                      propagator: Optional[Propagator] = None) -> Optional[Alert]:
    """Samples both orbits over the horizon and reports the closest approach."""
    prop = propagator or Propagator(use_sgp4=False)
    best = (float("inf"), None)
    t = 0.0
    while t <= horizon_s:
        sa = prop.propagate(el_a, t)
        sb = prop.propagate(el_b, t)
        d = distance_km(sa, sb)
        if d < best[0]:
            best = (d, t)
        t += step_s
    miss, tca = best
    if miss > CONJUNCTION_MISS_KM:
        return None
    prob = _conjunction_probability(miss)
    if prob < CONJUNCTION_PROB_THRESHOLD:
        return None
    severity = "critical" if miss < 5.0 else "warning"
    return Alert(
        alert_id=_next_alert_id(),
        kind="conjunction",
        severity=severity,
        object_id=el_a.object_id,
        secondary_object_id=el_b.object_id,
        tca=time.time() + tca,
        miss_distance_km=round(miss, 3),
        probability=prob,
        description=f"Conjunção a {miss:.1f} km em TCA +{tca:.0f}s",
    )


def _conjunction_probability(miss_km: float, hard_radius_km: float = 0.05,
                             soft_km: float = 10.0) -> float:
    """Toy covariance-free probability model (production uses covariance propagation)."""
    return min(1.0, hard_radius_km / max(miss_km, hard_radius_km) * math.exp(-miss_km / soft_km))


# -- 2. Suspicious approach of a Brazilian asset -------------------------------
def check_suspicious_approach(asset_id: str, asset_state, intruder_id: str,
                              intruder_state, closing_rate_kms: float) -> Optional[Alert]:
    d = distance_km(asset_state, intruder_state)
    if d > SUSPICIOUS_APPROACH_KM or closing_rate_kms >= 0:
        return None
    severity = "critical" if asset_id in BRAZIL_ASSETS else "warning"
    return Alert(
        alert_id=_next_alert_id(),
        kind="suspicious_approach",
        severity=severity,
        object_id=asset_id,
        secondary_object_id=intruder_id,
        miss_distance_km=round(d, 3),
        description=(
            f"{intruder_id} aproxima-se de {asset_id} a {-closing_rate_kms:.3f} km/s "
            f"(distância {d:.1f} km)"
        ),
    )


# -- 3. New object -------------------------------------------------------------
def alert_new_object(object_id: str, orbit_type: str) -> Alert:
    return Alert(
        alert_id=_next_alert_id(),
        kind="new_object",
        severity="warning",
        object_id=object_id,
        description=f"Novo objeto não catalogado ({orbit_type}): {object_id}",
    )


# -- 4. Unannounced maneuver ---------------------------------------------------
def check_unannounced_maneuver(object_id: str, dv_kms: float,
                               announced: bool = False,
                               is_foreign: bool = True) -> Optional[Alert]:
    if abs(dv_kms) < MANEUVER_DV_KMS or announced:
        return None
    return Alert(
        alert_id=_next_alert_id(),
        kind="unannounced_maneuver",
        severity="warning" if is_foreign else "info",
        object_id=object_id,
        description=(
            f"Manobra não anunciada de {object_id}: delta-v {dv_kms:+.4f} km/s"
        ),
    )


# -- 5. Anomalous emission -----------------------------------------------------
def check_anomalous_emission(object_id: Optional[str], label: str,
                             freq_hz: float, snr_db: float,
                             sensor_id: str) -> Optional[Alert]:
    if label not in EMISSION_ANOMALY_LABELS:
        return None
    return Alert(
        alert_id=_next_alert_id(),
        kind="anomalous_emission",
        severity="critical" if label == "jamming" else "warning",
        object_id=object_id,
        description=(
            f"Emissão anômala ({label}) em {freq_hz/1e9:.3f} GHz, "
            f"SNR {snr_db:.1f} dB, sensor {sensor_id}"
        ),
    )
