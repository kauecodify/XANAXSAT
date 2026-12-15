"""xanaxsat-catalog — orbital catalog service (FastAPI)."""
from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from catalog_db import CatalogDB, SpaceObject, OrbitalElements

CATALOG_DB_URL = os.environ.get("XANAXSAT_PG_DSN", "postgresql://xanaxsat:xanaxsat@postgres:5432/xanaxsat")

app = FastAPI(title="xanaxsat-catalog", version="0.1.0")
db = CatalogDB()


class TleIngest(BaseModel):
    name: str
    line1: str
    line2: str
    country: str = "unknown"


class ObjectIn(BaseModel):
    name: str
    inclination_deg: float
    raan_deg: float = 0.0
    eccentricity: float = 0.0
    argp_deg: float = 0.0
    mean_anomaly_deg: float = 0.0
    mean_motion_rev_day: float
    epoch: Optional[float] = None


@app.get("/healthz")
def healthz():
    return {"ok": True, "objects": db.count()}


@app.post("/v1/catalog/tle")
def ingest_tle(body: TleIngest):
    obj = db.ingest_tle(body.name, body.line1, body.line2, body.country)
    _publish("xanaxsat.catalog", {"action": "upsert", "object": obj.to_dict()})
    return obj.to_dict()


@app.post("/v1/catalog/objects")
def create_object(body: ObjectIn):
    el = OrbitalElements(
        object_id="pending",
        name=body.name,
        inclination_deg=body.inclination_deg,
        raan_deg=body.raan_deg,
        eccentricity=body.eccentricity,
        argp_deg=body.argp_deg,
        mean_anomaly_deg=body.mean_anomaly_deg,
        mean_motion_rev_day=body.mean_motion_rev_day,
        epoch=body.epoch or 0.0,
    )
    obj = db.create_uncatalogued(el, source="api")
    _publish("xanaxsat.catalog", {"action": "upsert", "object": obj.to_dict()})
    return obj.to_dict()


@app.get("/v1/catalog/objects")
def list_objects(orbit_type: Optional[str] = Query(None),
                 status: Optional[str] = Query(None),
                 limit: int = Query(100, le=1000),
                 offset: int = 0):
    objs = db.query(orbit_type=orbit_type, status=status, limit=limit, offset=offset)
    return {"total": db.count(), "objects": [o.to_dict() for o in objs]}


@app.get("/v1/catalog/objects/{object_id}")
def get_object(object_id: str):
    obj = db.get(object_id)
    if obj is None:
        raise HTTPException(404, "object not found")
    return obj.to_dict()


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
