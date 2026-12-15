"""Orbital catalog core of xanaxsat-catalog.

Pure-Python (stdlib only) catalog of orbiting objects: public TLE/GP ingestion,
own uncatalogued objects, classification and queries. Persistence adapters
(PostgreSQL/Redis) live in main.py.
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

ORBIT_TYPES = ("LEO", "MEO", "GEO", "HEO")
STATUSES = ("active", "inactive", "unknown", "debris", "uncatalogued")


def classify_orbit(alt_km: float) -> str:
    if alt_km < 2000.0:
        return "LEO"
    if alt_km < 35_586.0:
        return "MEO"
    if 35_586.0 <= alt_km < 36_000.0:
        return "GEO"
    if alt_km < 36_000.0:
        return "GEO"
    return "HEO"


@dataclass
class OrbitalElements:
    """Simplified elements from a TLE (km, degrees, minutes->rad handled by propagator)."""

    object_id: str
    name: str = ""
    inclination_deg: float = 0.0
    raan_deg: float = 0.0
    eccentricity: float = 0.0
    argp_deg: float = 0.0
    mean_anomaly_deg: float = 0.0
    mean_motion_rev_day: float = 15.0
    epoch: float = field(default_factory=time.time)
    bstar: float = 0.0

    @property
    def semi_major_axis_km(self) -> float:
        mu = 398600.4418
        n_rad_s = self.mean_motion_rev_day * 2.0 * math.pi / 86400.0
        return (mu / n_rad_s**2) ** (1.0 / 3.0)

    @property
    def altitude_km(self) -> float:
        return self.semi_major_axis_km - 6378.137

    @property
    def orbit_type(self) -> str:
        alt = self.altitude_km
        ecc = self.eccentricity
        if ecc > 0.25 or alt > 36_000.0:
            return "HEO"
        if alt < 2000.0:
            return "LEO"
        if 35_586.0 <= alt < 36_100.0:
            return "GEO"
        return "MEO"


@dataclass
class SpaceObject:
    object_id: str
    name: str
    elements: OrbitalElements
    status: str = "unknown"
    country: str = "unknown"
    orbit_type: str = "LEO"
    source: str = "public_tle"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    uncatalogued: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        d["elements"] = asdict(self.elements)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "SpaceObject":
        el = OrbitalElements(**d["elements"])
        d = {k: v for k, v in d.items() if k != "elements"}
        return cls(elements=el, **d)


class CatalogDB:
    """In-memory catalog; replaced by PostgreSQL in production (same API)."""

    def __init__(self):
        self._objects: Dict[str, SpaceObject] = {}
        self._uncat_seq = 0

    # -- public TLE ingestion -------------------------------------------------
    def ingest_tle(self, name: str, line1: str, line2: str,
                   country: str = "unknown", epoch: Optional[float] = None) -> SpaceObject:
        el = parse_tle(name, line1, line2, epoch)
        obj = self._objects.get(el.object_id)
        if obj:
            obj.elements = el
            obj.name = name
            obj.country = country
            obj.updated_at = time.time()
            return obj
        obj = SpaceObject(
            object_id=el.object_id,
            name=name,
            elements=el,
            orbit_type=el.orbit_type,
            source="public_tle",
            country=country,
        )
        self._objects[obj.object_id] = obj
        return obj

    # -- own objects ----------------------------------------------------------
    def create_uncatalogued(self, elements: OrbitalElements,
                            source: str = "xanaxsat") -> SpaceObject:
        self._uncat_seq += 1
        year = time.gmtime().tm_year
        object_id = f"XS-{year}-{self._uncat_seq:05d}"
        obj = SpaceObject(
            object_id=object_id,
            name=f"Uncatalogued {object_id}",
            elements=elements,
            status="uncatalogued",
            orbit_type=elements.orbit_type,
            source=source,
            uncatalogued=True,
        )
        self._objects[object_id] = obj
        return obj

    def upsert(self, obj: SpaceObject) -> SpaceObject:
        obj.updated_at = time.time()
        self._objects[obj.object_id] = obj
        return obj

    # -- queries --------------------------------------------------------------
    def get(self, object_id: str) -> Optional[SpaceObject]:
        return self._objects.get(object_id)

    def query(self, orbit_type: Optional[str] = None, status: Optional[str] = None,
              limit: int = 100, offset: int = 0) -> List[SpaceObject]:
        out = [
            o for o in self._objects.values()
            if (orbit_type is None or o.orbit_type == orbit_type)
            and (status is None or o.status == status)
        ]
        out.sort(key=lambda o: o.object_id)
        return out[offset:offset + limit]

    def count(self) -> int:
        return len(self._objects)

    def nearest(self, alt_km: float, inclination_deg: float,
                max_alt_delta_km: float = 500.0,
                max_inc_delta_deg: float = 10.0) -> Optional[SpaceObject]:
        """Correlates an observation with the closest catalogued object."""
        best: Optional[SpaceObject] = None
        best_score = float("inf")
        for o in self._objects.values():
            d_alt = abs(o.elements.altitude_km - alt_km)
            d_inc = abs(o.elements.inclination_deg - inclination_deg)
            if d_alt <= max_alt_delta_km and d_inc <= max_inc_delta_deg:
                score = d_alt + d_inc * 100.0
                if score < best_score:
                    best_score = score
                    best = o
        return best

    def update_elements_from_observation(self, object_id: str,
                                         alt_km: float, inclination_deg: float,
                                         mean_motion_rev_day: float) -> SpaceObject:
        obj = self._objects[object_id]
        el = obj.elements
        el.mean_motion_rev_day = mean_motion_rev_day
        el.inclination_deg = inclination_deg
        obj.orbit_type = el.orbit_type
        obj.updated_at = time.time()
        return obj


def parse_tle(name: str, line1: str, line2: str,
              epoch: Optional[float] = None) -> OrbitalElements:
    """Parses a two-line TLE (norad id, inclination, RAAN, ecc, argp, M, n)."""
    norad = line1[2:7].strip()
    epoch_year = int(line1[18:20])
    epoch_day = float(line1[20:32])
    e_year = 2000 + epoch_year if epoch_year < 57 else 1900 + epoch_year
    epoch_ts = epoch if epoch is not None else _tle_epoch_to_ts(e_year, epoch_day)
    bstar_field = line1[53:61].strip() if len(line1) >= 61 else ""
    bstar = _parse_tle_exponential(bstar_field)
    return OrbitalElements(
        object_id=f"NORAD-{norad}",
        name=name,
        epoch=epoch_ts,
        inclination_deg=float(line2[8:16]),
        raan_deg=float(line2[17:25]),
        eccentricity=float("0." + line2[26:33].strip()),
        argp_deg=float(line2[34:42]),
        mean_anomaly_deg=float(line2[43:51]),
        mean_motion_rev_day=float(line2[52:63]),
        bstar=bstar,
    )


def _tle_epoch_to_ts(year: int, day_of_year: float) -> float:
    import calendar

    ts = calendar.timegm((year, 1, 1, 0, 0, 0))
    return ts + (day_of_year - 1.0) * 86400.0


def _parse_tle_exponential(field: str) -> float:
    """Parses TLE exponential notation (e.g. '50000-4' -> 5.0e-5)."""
    if not field or set(field) <= {"0", "-", "+", " "}:
        return 0.0
    try:
        exp = int(field[5:].replace(" ", "") or "0")
        mantissa = float("0." + field[:5].strip("+- "))
        sign = -1.0 if field.startswith("-") else 1.0
        return sign * mantissa * (10.0 ** exp)
    except (ValueError, IndexError):
        return 0.0
