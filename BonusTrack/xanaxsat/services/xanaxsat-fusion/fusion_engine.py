"""Multi-sensor fusion engine of xanaxsat-fusion.

Associates RF / radar / optical observations into tracks (angular + range
gating with alpha-beta filter update) and flags orphan observations as
uncatalogued-object candidates.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

GATE_ANGLE_DEG = 5.0
GATE_RANGE_KM = 50.0
MATCH_CATALOG_CONFIDENCE = 0.85
MIN_NEW_OBJECT_OBS = 3
ALPHA = 0.7
BETA = 0.4


@dataclass
class Observation:
    obs_id: str
    sensor_type: str          # sdr | radar | eoir | catalog
    sensor_id: str
    time_s: float
    angle_deg: float          # line-of-sight angle relative to station North/ECI ref
    range_km: Optional[float] = None
    doppler_mps: Optional[float] = None
    quality: float = 0.5      # 0..1 sensor confidence
    object_id: Optional[str] = None
    freq_hz: Optional[float] = None
    snr_db: Optional[float] = None


@dataclass
class Track:
    track_id: str
    angle_deg: float
    range_km: Optional[float]
    angle_rate_deg_s: float = 0.0
    range_rate_kms: float = 0.0
    last_update_s: float = 0.0
    object_id: Optional[str] = None
    confidence: float = 0.3
    sources: set = field(default_factory=set)
    n_obs: int = 0

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "angle_deg": self.angle_deg,
            "range_km": self.range_km,
            "object_id": self.object_id,
            "confidence": round(self.confidence, 3),
            "sources": sorted(self.sources),
            "n_obs": self.n_obs,
        }


class FusionEngine:
    def __init__(self,
                 gate_angle_deg: float = GATE_ANGLE_DEG,
                 gate_range_km: float = GATE_RANGE_KM):
        self.gate_angle_deg = gate_angle_deg
        self.gate_range_km = gate_range_km
        self.tracks: Dict[str, Track] = {}
        self.orphan_pool: Dict[str, List[Observation]] = {}
        self._track_seq = 0

    # -- association ----------------------------------------------------------
    def gate(self, track: Track, obs: Observation) -> float:
        """Returns association score (lower is better) or inf when outside gate."""
        dt = max(0.0, obs.time_s - track.last_update_s)
        pred_angle = track.angle_deg + track.angle_rate_deg_s * dt
        d_ang = abs(_wrap_angle(obs.angle_deg - pred_angle))
        if d_ang > self.gate_angle_deg:
            return float("inf")
        if track.range_km is not None and obs.range_km is not None:
            d_range = abs(obs.range_km - track.range_km)
            if d_range > self.gate_range_km:
                return float("inf")
            return d_ang * 2.0 + d_range / 100.0
        return d_ang * 2.0

    def process(self, obs: Observation) -> Optional[Track]:
        """Associates the observation to a track or pools it as orphan."""
        best_track: Optional[Track] = None
        best_score = float("inf")
        for tr in self.tracks.values():
            score = self.gate(tr, obs)
            if score < best_score:
                best_score = score
                best_track = tr
        if best_track is not None:
            self._update(best_track, obs)
            return best_track
        self._pool_orphan(obs)
        return None

    def _update(self, track: Track, obs: Observation) -> None:
        dt = max(0.0, obs.time_s - track.last_update_s)
        if dt > 0:
            innovation = _wrap_angle(obs.angle_deg - track.angle_deg)
            track.angle_rate_deg_s = (
                BETA * innovation / dt + (1.0 - BETA) * track.angle_rate_deg_s
            )
            track.angle_deg = _wrap_angle(track.angle_deg + ALPHA * innovation)
            if track.range_km is not None and obs.range_km is not None:
                r_innov = obs.range_km - track.range_km
                track.range_rate_kms = (
                    BETA * r_innov / dt + (1.0 - BETA) * track.range_rate_kms
                )
                track.range_km = track.range_km + ALPHA * r_innov
        else:
            track.angle_deg = obs.angle_deg
            if obs.range_km is not None:
                track.range_km = obs.range_km
        track.last_update_s = obs.time_s
        track.n_obs += 1
        track.sources.add(obs.sensor_type)
        if obs.object_id and track.object_id is None:
            track.object_id = obs.object_id
        track.confidence = fuse_confidence(track.confidence, obs.quality, track.n_obs)

    def _pool_orphan(self, obs: Observation) -> None:
        key = f"{round(obs.angle_deg / 5.0)}:{obs.sensor_type}"
        self.orphan_pool.setdefault(key, []).append(obs)

    # -- uncatalogued object flow --------------------------------------------
    def promoted_orphans(self) -> List[List[Observation]]:
        """Orphan groups with >= MIN_NEW_OBJECT_OBS independent observations."""
        promoted = []
        for key, obs_list in list(self.orphan_pool.items()):
            sensors = {o.sensor_id for o in obs_list}
            if len(obs_list) >= MIN_NEW_OBJECT_OBS and len(sensors) >= 1:
                promoted.append(obs_list)
                del self.orphan_pool[key]
        return promoted

    def match_to_catalog(self, group: List[Observation], catalog_lookup) -> Optional[str]:
        """catalog_lookup(obs) -> object_id or None; majority vote wins."""
        votes: Dict[str, int] = {}
        for obs in group:
            oid = catalog_lookup(obs)
            if oid:
                votes[oid] = votes.get(oid, 0) + 1
        if not votes:
            return None
        return max(votes, key=votes.get)

    def create_track(self, group: List[Observation]) -> Track:
        self._track_seq += 1
        first = group[0]
        track = Track(
            track_id=f"trk-{self._track_seq:06d}",
            angle_deg=first.angle_deg,
            range_km=first.range_km,
            last_update_s=first.time_s,
            confidence=0.5,
        )
        for obs in group:
            self._update(track, obs)
        self.tracks[track.track_id] = track
        return track


def fuse_confidence(current: float, obs_quality: float, n_obs: int) -> float:
    """Bayesian-ish confidence fusion saturating at 0.99."""
    w = min(0.9, obs_quality / max(1, n_obs) + 0.3)
    fused = current * (1 - w) + obs_quality * w
    fused += 0.02 * min(1.0, n_obs / 20.0)
    return round(min(0.99, max(0.0, fused)), 4)


def _wrap_angle(a: float) -> float:
    while a > 180.0:
        a -= 360.0
    while a < -180.0:
        a += 360.0
    return a
