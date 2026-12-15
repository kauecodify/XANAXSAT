"""xanaxsat-track — orbital propagation service (FastAPI)."""
from __future__ import annotations

import os
import time
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from propagator import (
    Propagator,
    KeplerianElements,
    StateVector,
    apply_maneuver,
    distance_km,
    angular_distance_deg,
)

app = FastAPI(title="xanaxsat-track", version="0.1.0")
prop = Propagator()


class ElementsIn(BaseModel):
    object_id: str
    inclination_deg: float
    raan_deg: float = 0.0
    eccentricity: float = 0.0
    argp_deg: float = 0.0
    mean_anomaly_deg: float = 0.0
    mean_motion_rev_day: float
    epoch_s: Optional[float] = None


class ManeuverIn(ElementsIn):
    delta_v_kms: float


@app.get("/healthz")
def healthz():
    return {"ok": True, "mode": prop.mode}


@app.post("/v1/track/propagate")
def propagate(body: ElementsIn, dt_s: float = 60.0):
    el = _to_elements(body)
    sv = prop.propagate(el, dt_s)
    return _state_dict(body.object_id, sv)


@app.post("/v1/track/positions")
def positions(body: ElementsIn, horizon_s: float = 3600.0, step_s: float = 60.0):
    el = _to_elements(body)
    out = []
    t = 0.0
    while t <= horizon_s:
        sv = prop.propagate(el, t)
        out.append(_state_dict(body.object_id, sv))
        t += step_s
    return {"object_id": body.object_id, "mode": prop.mode, "positions": out}


@app.post("/v1/track/maneuver")
def maneuver(body: ManeuverIn):
    el = _to_elements(body)
    el = apply_maneuver(el, body.delta_v_kms)
    return {"object_id": el.object_id, "mean_motion_rev_day": el.mean_motion_rev_day,
            "orbit_type": el.to_orbit_state().orbit_type}


@app.post("/v1/track/conjunction-scan")
def conjunction_scan(a: ElementsIn, b: ElementsIn,
                     horizon_s: float = 3600.0, step_s: float = 30.0):
    el_a, el_b = _to_elements(a), _to_elements(b)
    best = (float("inf"), 0.0)
    t = 0.0
    while t <= horizon_s:
        d = distance_km(prop.propagate(el_a, t), prop.propagate(el_b, t))
        if d < best[0]:
            best = (d, t)
        t += step_s
    return {"min_distance_km": round(best[0], 3), "tca_s": best[1], "mode": prop.mode}


def _to_elements(body: ElementsIn) -> KeplerianElements:
    return KeplerianElements(
        object_id=body.object_id,
        inclination_deg=body.inclination_deg,
        raan_deg=body.raan_deg,
        eccentricity=body.eccentricity,
        argp_deg=body.argp_deg,
        mean_anomaly_deg=body.mean_anomaly_deg,
        mean_motion_rev_day=body.mean_motion_rev_day,
        epoch_s=body.epoch_s if body.epoch_s is not None else time.time(),
    )


def _state_dict(object_id: str, sv: StateVector) -> dict:
    return {
        "object_id": object_id,
        "epoch_s": sv.epoch_s,
        "frame": sv.frame,
        "position_km": list(sv.position_km),
        "velocity_kms": list(sv.velocity_kms),
    }
