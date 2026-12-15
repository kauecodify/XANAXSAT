#!/usr/bin/env python3
"""XanaxSat RF simulator.

Generates synthetic RF scenarios (active satellite emissions, jamming, noise)
and feeds them to the edge classifier — used in lab/HIL and CI tests.
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

EDGE = Path(__file__).resolve().parents[1] / "firmware" / "edge-agent"
sys.path.insert(0, str(EDGE))

from rf_classifier import RfClassifier, SignalFeatures, band_of  # noqa: E402


def scenario(rng: random.Random) -> SignalFeatures:
    kind = rng.choice(["satellite", "jamming", "noise"])
    center = rng.choice([1.6e9, 2.2e9, 4.5e9, 8.2e9, 12.5e9, 20e9])
    if kind == "satellite":
        return SignalFeatures(
            freq_hz=center + rng.uniform(-1e6, 1e6),
            bw_hz=rng.uniform(50e3, 30e6),
            snr_db=rng.uniform(10, 30),
            center_hz=center,
            sample_rate=25e6,
            duty_cycle=rng.uniform(0.2, 0.9),
        )
    if kind == "jamming":
        return SignalFeatures(
            freq_hz=center,
            bw_hz=rng.uniform(12e6, 25e6),
            snr_db=rng.uniform(15, 40),
            center_hz=center,
            sample_rate=25e6,
            duty_cycle=rng.uniform(0.95, 1.0),
            hop_pattern=rng.random() < 0.5,
        )
    return SignalFeatures(
        freq_hz=center,
        bw_hz=rng.uniform(1e3, 5e6),
        snr_db=rng.uniform(-5, 4),
        center_hz=center,
        sample_rate=25e6,
        duty_cycle=rng.uniform(0, 1),
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="XanaxSat RF simulator")
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--rate", type=float, default=2.0, help="eventos por segundo")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    clf = RfClassifier()
    dt = 1.0 / args.rate
    t0 = time.time()
    counts = {"satellite_active": 0, "jamming": 0, "noise": 0, "unknown": 0}
    truth = {"satellite_active": 0, "jamming": 0, "noise": 0}
    while time.time() - t0 < args.duration:
        f = scenario(rng)
        c = clf.classify(f)
        counts[c.label] += 1
        truth["satellite_active" if f.duty_cycle < 0.95 and f.snr_db > 8 else
              ("jamming" if f.duty_cycle >= 0.95 or f.hop_pattern else "noise")] += 1
        print(f"[{time.strftime('%H:%M:%S')}] {band_of(f.freq_hz):>2} "
              f"bw={f.bw_hz/1e6:6.2f}MHz snr={f.snr_db:5.1f}dB -> {c.label} "
              f"({c.confidence:.2f}) mod={clf.modulation_guess(f)}")
        time.sleep(dt)
    print(f"\nResumo: {counts} (eventos gerados: {sum(truth.values())})")


if __name__ == "__main__":
    main()
