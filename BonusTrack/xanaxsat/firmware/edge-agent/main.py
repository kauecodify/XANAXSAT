"""XanaxSat edge agent.

Reads the SDR (real or simulated), classifies RF emissions with the on-edge
classifier, packages XanaxSat observations and publishes them to NATS (or to a
local DTN cache when the link is down).
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from rf_classifier import RfClassifier, SignalFeatures
from sdr_driver import SdrDriver, SimulatedSdr, UsrpX410Sdr
from fpga_interface import FpgaInterface

SCHEMA = "xanaxsat.observation.v1"


@dataclass
class Sovereignty:
    classification: str = "NACIONAL"
    geo_fence: list = field(default_factory=lambda: ["BR"])
    no_foreign_route: bool = True


@dataclass
class Envelope:
    schema: str
    msg_id: str
    sensor_id: str
    sensor_type: str
    source_time: str
    publish_time: str
    priority: str
    sovereignty: dict
    signature: dict
    payload: dict

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))


def _utcnow_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class DtnCache:
    """Local cache used when the uplink to BRLIA is down (degraded mode)."""

    def __init__(self, path: str = os.environ.get("XANAXSAT_DTN_CACHE", "/tmp/xanaxsat/dtn-cache.jsonl")):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def store(self, envelope_json: str) -> None:
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(envelope_json + "\n")

    def drain(self) -> list:
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as fh:
            lines = [ln.strip() for ln in fh if ln.strip()]
        os.remove(self.path)
        return lines


class NatsPublisher:
    """Publishes to NATS. Uses nats-py when available; degrades to DTN cache."""

    def __init__(self, url: str, cache: DtnCache):
        self.url = url
        self.cache = cache
        self._connected = False
        self._nc = None
        try:
            import asyncio
            import nats

            self._nats_mod = nats
            self._asyncio = asyncio
        except Exception:
            self._nats_mod = None

    def publish(self, topic: str, envelope: Envelope) -> str:
        if self._nats_mod is None:
            self.cache.store(envelope.to_json())
            return "dtn"
        try:
            self._asyncio.get_event_loop().run_until_complete(
                self._publish_async(topic, envelope)
            )
            return "nats"
        except Exception:
            self._connected = False
            self.cache.store(envelope.to_json())
            return "dtn"

    async def _publish_async(self, topic: str, envelope: Envelope) -> None:
        if not self._connected:
            self._nc = await self._nats_mod.connect(self.url)
            self._connected = True
        await self._nc.publish(topic, envelope.to_json().encode())

    def drain(self, topic: str) -> int:
        sent = 0
        for line in self.cache.drain():
            try:
                if self._nats_mod is not None and self._connected:
                    self._asyncio.get_event_loop().run_until_complete(
                        self._publish_raw(topic, line)
                    )
                    sent += 1
            except Exception:
                self.cache.store(line)
        return sent

    async def _publish_raw(self, topic: str, raw: str) -> None:
        await self._nc.publish(topic, raw.encode())


class EdgeAgent:
    def __init__(
        self,
        sensor_id: str = "edge-pilot-sdr-01",
        nats_url: str = "nats://nats:4222",
        sim_mode: bool = False,
        station: Optional[dict] = None,
    ):
        self.sensor_id = sensor_id
        self.classifier = RfClassifier()
        self.fpga = FpgaInterface()
        self.driver: SdrDriver = SimulatedSdr() if sim_mode else UsrpX410Sdr(
            center_hz=2_287_500_000.0, sample_rate=25_000_000.0
        )
        self.publisher = NatsPublisher(nats_url, DtnCache())
        self.station = station or {"lat_deg": -2.59, "lon_deg": -44.22, "alt_m": 50}

    def build_envelope(self, detection: dict, features: SignalFeatures,
                       band: str, modulation: str, label: str) -> Envelope:
        now = _utcnow_iso()
        msg_id = "obs-" + hashlib.sha256(
            (now + self.sensor_id + str(detection)).encode()
        ).hexdigest()[:16]
        priority = "critical" if label == "jamming" else (
            "elevated" if label == "satellite_active" else "normal"
        )
        payload = {
            "object_id": None,
            "rf": {
                "freq_hz": detection["freq_hz"],
                "band": band,
                "bw_hz": detection["bw_hz"],
                "snr_db": round(detection["snr_db"], 2),
                "modulation": modulation,
                "aoa_deg": detection.get("aoa_deg"),
            },
            "station": self.station,
        }
        return Envelope(
            schema=SCHEMA,
            msg_id=msg_id,
            sensor_id=self.sensor_id,
            sensor_type="sdr",
            source_time=now,
            publish_time=now,
            priority=priority,
            sovereignty=asdict(Sovereignty()),
            signature={"alg": "DILITHIUM3", "key_id": f"{self.sensor_id}.stub", "value": "stub"},
            payload=payload,
        )

    def run_once(self) -> Optional[Envelope]:
        """One acquisition + classification + publish cycle."""
        self.fpga.configure(center_hz=self.driver.center_hz, sample_rate=self.driver.sample_rate)
        iq = self.driver.read_samples(self.fpga.fft_size)
        spectrum = self.fpga.fft(iq)
        detections = self.fpga.detect_peaks(spectrum)
        if not detections:
            return None
        det = detections[0]
        features = SignalFeatures(
            freq_hz=det["freq_hz"],
            bw_hz=det["bw_hz"],
            snr_db=det["snr_db"],
            center_hz=self.driver.center_hz,
            sample_rate=self.driver.sample_rate,
        )
        result = self.classifier.classify(features)
        det["aoa_deg"] = self.fpga.estimate_aoa(iq)
        envelope = self.build_envelope(
            det, features, self.classifier.band(features),
            self.classifier.modulation_guess(features), result.label
        )
        envelope.payload["rf"]["classification"] = result.label
        route = self.publisher.publish("xanaxsat.observations", envelope)
        envelope.payload["_route"] = route
        return envelope


def main() -> None:
    sim = os.environ.get("XANAXSAT_SIM", "1") == "1"
    agent = EdgeAgent(sim_mode=sim)
    interval = float(os.environ.get("XANAXSAT_INTERVAL_S", "1.0"))
    while True:
        try:
            agent.run_once()
        except KeyboardInterrupt:
            break
        except Exception:
            time.sleep(1.0)
        time.sleep(interval)


if __name__ == "__main__":
    main()
