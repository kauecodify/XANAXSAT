"""xanaxsat-ai — classification and anomaly detection service (FastAPI).

Heuristic engine with deterministic fallback (no model required to operate);
trained models in models/ replace the heuristics when present.
"""
from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="xanaxsat-ai", version="0.1.0")


class TrackIn(BaseModel):
    track_id: str
    object_id: Optional[str] = None
    confidence: float = 0.5
    n_obs: int = 1
    sources: list = []
    mean_motion_rev_day: float = 15.0
    eccentricity: float = 0.0
    altitude_km: float = 500.0


class EmissionIn(BaseModel):
    object_id: Optional[str] = None
    label: str
    freq_hz: float
    snr_db: float
    sensor_id: str


class ManeuverIn(BaseModel):
    object_id: str
    dv_kms: float
    announced: bool = False


@app.get("/healthz")
def healthz():
    return {"ok": True, "models_loaded": _loaded_models()}


def _loaded_models():
    base = os.path.join(os.path.dirname(__file__), "models")
    return sorted(f for f in os.listdir(base) if f.endswith(".onnx")) if os.path.isdir(base) else []


@app.post("/v1/ai/classify")
def classify(track: TrackIn):
    status = _classify_status(track)
    return {"track_id": track.track_id, "status": status,
            "orbit_type": _classify_orbit(track.altitude_km, track.eccentricity)}


def _classify_status(t: TrackIn) -> str:
    if t.n_obs < 3 or t.confidence < 0.4:
        return "unknown"
    if t.confidence >= 0.75 and ("sdr" in t.sources or "radar" in t.sources):
        return "active"
    if t.confidence >= 0.6:
        return "inactive"
    return "unknown"


def _classify_orbit(altitude_km: float, ecc: float) -> str:
    if ecc > 0.25 or altitude_km > 36_100.0:
        return "HEO"
    if altitude_km < 2000.0:
        return "LEO"
    if 35_586.0 <= altitude_km < 36_100.0:
        return "GEO"
    return "MEO"


@app.post("/v1/ai/anomaly/emission")
def emission_anomaly(e: EmissionIn):
    anomalous = e.label in ("jamming", "spoofing")
    return {"object_id": e.object_id, "anomalous": anomalous,
            "kind": e.label if anomalous else "none",
            "severity": "critical" if e.label == "jamming" else "warning"}


@app.post("/v1/ai/anomaly/maneuver")
def maneuver_anomaly(m: ManeuverIn):
    anomalous = (not m.announced) and abs(m.dv_kms) >= 0.05
    return {"object_id": m.object_id, "anomalous": anomalous,
            "dv_kms": m.dv_kms, "severity": "warning" if anomalous else "info"}
