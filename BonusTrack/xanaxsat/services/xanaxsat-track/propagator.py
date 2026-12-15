"""Orbital propagation of xanaxsat-track.

Uses `sgp4` when installed (production); otherwise a Keplerian propagator of
reference (stdlib only) sufficient for tests, simulators and degraded mode.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

MU_KM3_S2 = 398600.4418
EARTH_RADIUS_KM = 6378.137


@dataclass
class StateVector:
    position_km: Tuple[float, float, float]
    velocity_kms: Tuple[float, float, float]
    epoch_s: float
    frame: str = "TEME"


@dataclass
class OrbitState:
    """Classical elements at epoch (rad internally where applicable)."""

    a_km: float
    e: float
    i_rad: float
    raan_rad: float
    argp_rad: float
    m0_rad: float
    epoch_s: float
    bstar: float = 0.0

    @property
    def period_s(self) -> float:
        return 2.0 * math.pi * math.sqrt(self.a_km**3 / MU_KM3_S2)

    @property
    def altitude_km(self) -> float:
        return self.a_km - EARTH_RADIUS_KM

    @property
    def orbit_type(self) -> str:
        alt, ecc = self.altitude_km, self.e
        if ecc > 0.25 or alt > 36_100.0:
            return "HEO"
        if alt < 2000.0:
            return "LEO"
        if 35_586.0 <= alt < 36_100.0:
            return "GEO"
        return "MEO"


def orbit_state_from_elements(object_id: str, inclination_deg: float, raan_deg: float,
                              eccentricity: float, argp_deg: float,
                              mean_anomaly_deg: float,
                              mean_motion_rev_day: float, epoch_s: float,
                              bstar: float = 0.0) -> "KeplerianElements":
    return KeplerianElements(
        object_id=object_id,
        inclination_deg=inclination_deg,
        raan_deg=raan_deg,
        eccentricity=eccentricity,
        argp_deg=argp_deg,
        mean_anomaly_deg=mean_anomaly_deg,
        mean_motion_rev_day=mean_motion_rev_day,
        epoch_s=epoch_s,
        bstar=bstar,
    )


@dataclass
class KeplerianElements:
    object_id: str
    inclination_deg: float
    raan_deg: float
    eccentricity: float
    argp_deg: float
    mean_anomaly_deg: float
    mean_motion_rev_day: float
    epoch_s: float
    bstar: float = 0.0

    def to_orbit_state(self) -> OrbitState:
        n_rad_s = self.mean_motion_rev_day * 2.0 * math.pi / 86400.0
        a = (MU_KM3_S2 / n_rad_s**2) ** (1.0 / 3.0)
        return OrbitState(
            a_km=a,
            e=self.eccentricity,
            i_rad=math.radians(self.inclination_deg),
            raan_rad=math.radians(self.raan_deg),
            argp_rad=math.radians(self.argp_deg),
            m0_rad=math.radians(self.mean_anomaly_deg),
            epoch_s=self.epoch_s,
            bstar=self.bstar,
        )


def propagate_keplerian(state, dt_s: float) -> StateVector:
    """Two-body Keplerian propagation from epoch by dt_s seconds."""
    if hasattr(state, "to_orbit_state"):
        state = state.to_orbit_state()
    n = math.sqrt(MU_KM3_S2 / state.a_km**3)
    m = state.m0_rad + n * dt_s
    e_anom = _solve_kepler(m, state.e)
    p = state.a_km * (1.0 - state.e**2)
    nu = 2.0 * math.atan2(math.sqrt(1.0 + state.e) * math.sin(e_anom / 2.0),
                          math.sqrt(1.0 - state.e) * math.cos(e_anom / 2.0))
    r = p / (1.0 + state.e * math.cos(nu))
    x_pf = r * math.cos(nu)
    y_pf = r * math.sin(nu)
    h = math.sqrt(MU_KM3_S2 * p)
    vx_pf = -MU_KM3_S2 / h * math.sin(nu)
    vy_pf = MU_KM3_S2 / h * (state.e + math.cos(nu))

    cO, sO = math.cos(state.raan_rad), math.sin(state.raan_rad)
    cw, sw = math.cos(state.argp_rad), math.sin(state.argp_rad)
    ci, si = math.cos(state.i_rad), math.sin(state.i_rad)

    def to_eci(x: float, y: float) -> Tuple[float, float, float]:
        return (
            (cO * cw - sO * sw * ci) * x + (-cO * sw - sO * cw * ci) * y,
            (sO * cw + cO * sw * ci) * x + (-sO * sw + cO * cw * ci) * y,
            (sw * si) * x + (cw * si) * y,
        )

    px, py, pz = to_eci(x_pf, y_pf)
    vx, vy, vz = to_eci(vx_pf, vy_pf)
    return StateVector(
        position_km=(px, py, pz),
        velocity_kms=(vx, vy, vz),
        epoch_s=state.epoch_s + dt_s,
    )


def _solve_kepler(m: float, e: float, tol: float = 1e-10, max_iter: int = 60) -> float:
    m = m % (2.0 * math.pi)
    e_anom = m if e < 0.8 else math.pi
    for _ in range(max_iter):
        f = e_anom - e * math.sin(e_anom) - m
        fp = 1.0 - e * math.cos(e_anom)
        step = f / fp
        e_anom -= step
        if abs(step) < tol:
            break
    return e_anom


class Propagator:
    """Propagates a batch of objects; prefers sgp4, falls back to Keplerian."""

    def __init__(self, use_sgp4: Optional[bool] = None):
        self._sgp4 = None
        if use_sgp4 is None or use_sgp4:
            try:
                from sgp4.api import Satrec, jday  # type: ignore

                self._sgp4 = (Satrec, jday)
            except Exception:
                self._sgp4 = None

    @property
    def mode(self) -> str:
        return "sgp4" if self._sgp4 else "keplerian"

    def propagate(self, elements: KeplerianElements, dt_s: float) -> StateVector:
        if self._sgp4:
            try:
                return self._propagate_sgp4(elements, dt_s)
            except Exception:
                pass
        return propagate_keplerian(elements.to_orbit_state(), dt_s)

    def _propagate_sgp4(self, elements: KeplerianElements, dt_s: float) -> StateVector:
        Satrec, jday = self._sgp4
        epoch = elements.epoch_s + dt_s
        jd, fr = _unix_to_jday(epoch)
        sat = Satrec.twoline2rv(*_elements_to_tle(elements))
        e, r, v = sat.sgp4(jd, fr)
        if e != 0:
            raise RuntimeError(f"sgp4 error {e}")
        return StateVector(tuple(r), tuple(v), epoch)

    def propagate_positions(self, elements_list: List[KeplerianElements],
                            dt_s: float) -> List[StateVector]:
        return [self.propagate(el, dt_s) for el in elements_list]


def apply_maneuver(elements: KeplerianElements, delta_v_kms: float) -> KeplerianElements:
    """Applies a prograde delta-v as a new semi-major axis (simplified)."""
    import dataclasses

    state = elements.to_orbit_state()
    v_circ = math.sqrt(MU_KM3_S2 / state.a_km)
    a_new = 1.0 / (2.0 / state.a_km - ((v_circ + delta_v_kms) ** 2) / MU_KM3_S2)
    n_new = math.sqrt(MU_KM3_S2 / a_new**3)
    return dataclasses.replace(
        elements, mean_motion_rev_day=n_new * 86400.0 / (2.0 * math.pi)
    )


def angular_distance_deg(a: StateVector, b: StateVector) -> float:
    na = math.sqrt(sum(x * x for x in a.position_km))
    nb = math.sqrt(sum(x * x for x in b.position_km))
    dot = sum(x * y for x, y in zip(a.position_km, b.position_km))
    if na == 0 or nb == 0:
        return 180.0
    cosang = max(-1.0, min(1.0, dot / (na * nb)))
    return math.degrees(math.acos(cosang))


def distance_km(a: StateVector, b: StateVector) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a.position_km, b.position_km)))


def _unix_to_jday(unix_s: float) -> Tuple[float, float]:
    jd = unix_s / 86400.0 + 2440587.5
    return jd, 0.0


def _elements_to_tle(el: KeplerianElements) -> Tuple[str, str]:
    """Builds a minimal TLE pair for sgp4 from our elements."""
    n_rev_day = el.mean_motion_rev_day
    ecc = f"{el.eccentricity:.7f}"[1:]
    inc = f"{el.inclination_deg:8.4f}"
    raan = f"{el.raan_deg:8.4f}"
    argp = f"{el.argp_deg:8.4f}"
    ma = f"{el.mean_anomaly_deg:8.4f}"
    n = f"{n_rev_day:11.8f}"
    epoch_line = "00001.00000000"
    l1 = f"1 00001U 00001A   {epoch_line}  .00000000  00000-0  00000-0 0  9990"
    l2 = f"2 00001 {inc} {raan} {ecc} {argp} {ma} {n}00001000"
    return l1, l2
