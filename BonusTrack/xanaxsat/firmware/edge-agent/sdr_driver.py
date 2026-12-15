"""SDR driver abstraction for the XanaxSat edge.

`SimulatedSdr` works without hardware (rf_sim / lab mode). A real driver
(USRP X410 via UHD, ADRV9009 via libad9361, LimeSDR via SoapySDR) implements
the same interface.
"""
from __future__ import annotations

import cmath
import math
import random
from dataclasses import dataclass
from typing import List


@dataclass
class RfDetection:
    freq_hz: float
    bw_hz: float
    snr_db: float
    power_db: float


class SdrDriver:
    center_hz: float = 2_287_500_000.0
    sample_rate: float = 25_000_000.0

    def read_samples(self, n: int) -> List[complex]:
        raise NotImplementedError


class SimulatedSdr(SdrDriver):
    """Generates IQ samples with optional tones + noise (test/lab mode)."""

    def __init__(self, seed: int = 42):
        self.rng = random.Random(seed)
        self.tone_offset_hz = 1_250_000.0
        self.tone_power = 0.8
        self.noise_power = 0.05
        self.sample_rate = 25_000_000.0
        self.center_hz = 2_287_500_000.0

    def read_samples(self, n: int) -> List[complex]:
        out = []
        for i in range(n):
            t = i / self.sample_rate
            signal = self.tone_power * cmath.exp(
                2j * math.pi * self.tone_offset_hz * t
            )
            noise = complex(
                self.rng.gauss(0, math.sqrt(self.noise_power)),
                self.rng.gauss(0, math.sqrt(self.noise_power)),
            )
            out.append(signal + noise)
        return out


class UsrpX410Sdr(SdrDriver):
    """Stub for Ettus USRP X410 (UHD). Requires `uhd` at runtime."""

    def __init__(self, center_hz: float, sample_rate: float, gain_db: float = 40.0):
        self.center_hz = center_hz
        self.sample_rate = sample_rate
        self.gain_db = gain_db
        self._usrp = None

    def open(self) -> None:
        import uhd  # type: ignore

        self._usrp = uhd.usrp.MultiUSRP()
        self._usrp.set_rx_rate(self.sample_rate, 0)
        self._usrp.set_rx_freq(uhd.types.TuneRequest(self.center_hz), 0)
        self._usrp.set_rx_gain(self.gain_db, 0)

    def read_samples(self, n: int) -> List[complex]:
        import numpy as np  # type: ignore

        samples = self._usrp.recv_num_samps(n, self.center_hz, 1.0, 0)
        return [complex(s) for s in np.asarray(samples)]
