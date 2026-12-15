"""xanaxsat-alert — alert generation service (FastAPI)."""
from __future__ import annotations

import os
import time
from typing import Optional

from fastapi import FastAPI
from pydantic import BaseModel

from alert_rules import (
    Alert,
    alert_new_object,
    check_anomalous_emission,
    check_suspicious_approach,
    check_unannounced_maneuver,
)
from propagator import KeplerianElements, Propagator

app = FastAPI(title="xanaxsat-alert", version="0.1.0")
alerts: list = []


class ObjectIn(BaseModel):
    object_id: str
    inclination_deg: float
    raan_deg: float = 0.0
    eccentricity: float = 0.0
    argp_deg: float = 0.0
    mean_anomaly_deg: float = 0.0
    mean_motion_rev_day: float
    epoch_s: Optional[float] = None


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
    is_foreign: bool = True


@app.get("/healthz")
def healthz():
    return {"ok": True, "alerts": len(alerts)}


@app.post("/v1/alerts/conjunction")
def conjunction(a: ObjectIn, b: ObjectIn, horizon_s: float = 3600.0):
    el_a = _to_elements(a)
    el_b = _to_elements(b)
    alert = _check_conj(el_a, el_b, horizon_s)
    if alert:
        _register(alert)
    return {"alert": alert.to_dict() if alert else None}


def _check_conj(el_a, el_b, horizon_s):
    from alert_rules import check_conjunction

    return check_conjunction(el_a, el_b, horizon_s=horizon_s,
                             propagator=Propagator(use_sgp4=False))


@app.post("/v1/alerts/new-object")
def new_object(object_id: str, orbit_type: str = "LEO"):
    alert = alert_new_object(object_id, orbit_type)
    _register(alert)
    return {"alert": alert.to_dict()}


@app.post("/v1/alerts/anomalous-emission")
def anomalous_emission(e: EmissionIn):
    alert = check_anomalous_emission(e.object_id, e.label, e.freq_hz, e.snr_db, e.sensor_id)
    if alert:
        _register(alert)
    return {"alert": alert.to_dict() if alert else None}


@app.post("/v1/alerts/unannounced-maneuver")
def unannounced_maneuver(m: ManeuverIn):
    alert = check_unannounced_maneuver(m.object_id, m.dv_kms, m.announced, m.is_foreign)
    if alert:
        _register(alert)
    return {"alert": alert.to_dict() if alert else None}


@app.get("/v1/alerts")
def list_alerts(kind: Optional[str] = None, severity: Optional[str] = None):
    out = [a.to_dict() for a in alerts
           if (kind is None or a.kind == kind)
           and (severity is None or a.severity == severity)]
    return {"alerts": out}


def _to_elements(o: ObjectIn) -> KeplerianElements:
    return KeplerianElements(
        object_id=o.object_id,
        inclination_deg=o.inclination_deg,
        raan_deg=o.raan_deg,
        eccentricity=o.eccentricity,
        argp_deg=o.argp_deg,
        mean_anomaly_deg=o.mean_anomaly_deg,
        mean_motion_rev_day=o.mean_motion_rev_day,
        epoch_s=o.epoch_s if o.epoch_s is not None else time.time(),
    )


def _register(alert: Alert) -> None:
    alerts.append(alert)
    _publish("xanaxsat.alerts", alert.to_dict())


def _publish(topic: str, payload: dict) -> None:
    try:
        import asyncio
        import json

        import nats

        async def _go():
            nc = await nats.connect(os.environ.get("XANAXSAT_NATS_URL", "nats://nats:4222"))
            await nc.publish(topic, json.dumps(payload).encode())
            await nc.flush()

        asyncio.get_event_loop().run_until_complete(_go())
    except Exception:
        pass
