#!/usr/bin/env python3
"""XanaxSat orbital simulator.

Generates 1.000+ synthetic objects across LEO/MEO/GEO/HEO, propagates them and
(optionally) publishes positions to NATS — used for load tests of the
catalog/track/fusion/alert pipeline.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "xanaxsat-track"))

from propagator import KeplerianElements, Propagator, propagate_keplerian  # noqa: E402


def random_elements(object_id: str, rng: random.Random, epoch: float) -> KeplerianElements:
    kind = rng.choices(["LEO", "MEO", "GEO", "HEO"], weights=[0.72, 0.15, 0.08, 0.05])[0]
    if kind == "LEO":
        alt = rng.uniform(300, 1800)
        n_rev_day = 86400.0 / (2 * 3.141592653589793 * (6378.137 + alt) ** 1.5 / 398600.4418 ** 0.5)
        ecc = rng.uniform(0.0, 0.02)
        inc = rng.choice([rng.uniform(51, 53), rng.uniform(96, 99), rng.uniform(0, 10)])
    elif kind == "MEO":
        n_rev_day = rng.uniform(1.8, 2.2)
        ecc = rng.uniform(0.0, 0.03)
        inc = rng.uniform(55, 65)
    elif kind == "GEO":
        n_rev_day = 1.0027
        ecc = rng.uniform(0.0, 0.001)
        inc = rng.uniform(0, 0.1)
    else:
        n_rev_day = rng.uniform(0.4, 0.9)
        ecc = rng.uniform(0.3, 0.7)
        inc = rng.uniform(5, 65)
    return KeplerianElements(
        object_id=object_id,
        inclination_deg=inc,
        raan_deg=rng.uniform(0, 360),
        eccentricity=ecc,
        argp_deg=rng.uniform(0, 360),
        mean_anomaly_deg=rng.uniform(0, 360),
        mean_motion_rev_day=n_rev_day,
        epoch_s=epoch,
    )


def generate(n_objects: int, seed: int = 7, epoch: float | None = None):
    rng = random.Random(seed)
    epoch = epoch or time.time()
    return [random_elements(f"SIM-{i:05d}", rng, epoch) for i in range(n_objects)], epoch


def orbit_type_of(el: KeplerianElements) -> str:
    return el.to_orbit_state().orbit_type


def main() -> None:
    ap = argparse.ArgumentParser(description="XanaxSat orbital simulator")
    ap.add_argument("--objects", type=int, default=1200)
    ap.add_argument("--duration", type=float, default=3600.0, help="horizonte em s")
    ap.add_argument("--step", type=float, default=60.0)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--publish", action="store_true", help="publica em NATS")
    ap.add_argument("--nats-url", default="nats://localhost:4222")
    args = ap.parse_args()

    elements, epoch = generate(args.objects, args.seed)
    by_type: dict = {}
    for el in elements:
        by_type[orbit_type_of(el)] = by_type.get(orbit_type_of(el), 0) + 1
    print(f"Objetos gerados: {len(elements)} — distribuição: {by_type}")

    prop = Propagator(use_sgp4=False)
    publisher = _make_publisher(args.publish, args.nats_url)
    t0 = time.time()
    t = 0.0
    while t <= args.duration:
        batch = []
        for el in elements:
            sv = propagate_keplerian(el.to_orbit_state(), t)
            batch.append({
                "object_id": el.object_id,
                "epoch_s": epoch + t,
                "position_km": [round(c, 2) for c in sv.position_km],
                "velocity_kms": [round(c, 4) for c in sv.velocity_kms],
            })
        if publisher:
            publisher(batch)
        else:
            print(f"t={t:7.0f}s primeiro={batch[0]}")
            break
        t += args.step
    print(f"Simulação concluída em {time.time() - t0:.1f}s")


def _make_publisher(enabled: bool, url: str):
    if not enabled:
        return None
    try:
        import asyncio

        import nats
    except Exception:
        print("nats-py não instalado; simulando apenas localmente")
        return None

    state = {"nc": None}

    def publish(batch):
        async def _go():
            if state["nc"] is None:
                state["nc"] = await nats.connect(url)
            await state["nc"].publish(
                "xanaxsat.positions", json.dumps({"positions": batch[:200]}).encode()
            )

        asyncio.get_event_loop().run_until_complete(_go())

    return publish


if __name__ == "__main__":
    main()
