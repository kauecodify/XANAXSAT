"""xanaxsat-fusion — multi-sensor fusion service (FastAPI)."""
from __future__ import annotations

import os
import time
from typing import List, Optional

from fastapi import FastAPI
from pydantic import BaseModel

from fusion_engine import FusionEngine, Observation, Track

app = FastAPI(title="xanaxsat-fusion", version="0.1.0")
engine = FusionEngine()


class ObsIn(BaseModel):
    obs_id: str
    sensor_type: str
    sensor_id: str
    time_s: Optional[float] = None
    angle_deg: float
    range_km: Optional[float] = None
    doppler_mps: Optional[float] = None
    quality: float = 0.5
    object_id: Optional[str] = None
    freq_hz: Optional[float] = None
    snr_db: Optional[float] = None


@app.get("/healthz")
def healthz():
    return {"ok": True, "tracks": len(engine.tracks), "orphans": len(engine.orphan_pool)}


@app.post("/v1/fusion/observations")
def submit(obs: ObsIn):
    observation = Observation(
        obs_id=obs.obs_id,
        sensor_type=obs.sensor_type,
        sensor_id=obs.sensor_id,
        time_s=obs.time_s if obs.time_s is not None else time.time(),
        angle_deg=obs.angle_deg,
        range_km=obs.range_km,
        doppler_mps=obs.doppler_mps,
        quality=obs.quality,
        object_id=obs.object_id,
        freq_hz=obs.freq_hz,
        snr_db=obs.snr_db,
    )
    track = engine.process(observation)
    return {"matched": track is not None, "track": track.to_dict() if track else None}


@app.get("/v1/fusion/tracks")
def tracks():
    return {"tracks": [t.to_dict() for t in engine.tracks.values()]}


@app.post("/v1/fusion/promote-orphans")
def promote():
    groups = engine.promoted_orphans()
    out = []
    for g in groups:
        track = engine.create_track(g)
        out.append(track.to_dict())
    return {"new_tracks": out}
