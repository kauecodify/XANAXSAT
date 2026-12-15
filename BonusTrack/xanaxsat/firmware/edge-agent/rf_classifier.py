"""RF classifier of the XanaxSat edge.

Rule/statistics-based classifier that works without a trained model:
distinguishes active satellite emissions from jamming, noise and unknown
signals using spectral features. Trained models (services/xanaxsat-ai/models)
replace it when available.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

BANDS = [
    ("L", 1.0e9, 2.0e9),
    ("S", 2.0e9, 4.0e9),
    ("C", 4.0e9, 8.0e9),
    ("X", 8.0e9, 12.0e9),
    ("Ku", 12.0e9, 18.0e9),
    ("Ka", 18.0e9, 40.0e9),
]


@dataclass
class SignalFeatures:
    freq_hz: float
    bw_hz: float
    snr_db: float
    center_hz: float
    sample_rate: float
    duty_cycle: float = 0.5
    dwell_s: float = 0.0
    hop_pattern: bool = False
    extra: dict = field(default_factory=dict)


@dataclass
class Classification:
    label: str
    confidence: float
    scores: dict


def band_of(freq_hz: float) -> str:
    for name, lo, hi in BANDS:
        if lo <= freq_hz < hi:
            return name
    return "UNK"


class RfClassifier:
    """Threshold/score classifier over spectral features.

    Heuristics:
    - Jamming: very wide bandwidth relative to Nyquist, high power, low
      structure, or hopping over the protected band.
    - Active satellite: narrowband/moderate emission, stable, good SNR.
    - Noise: low SNR.
    """

    def __init__(self,
                 sat_bw_min_hz: float = 1e3,
                 sat_bw_max_hz: float = 60e6,
                 sat_snr_min_db: float = 8.0,
                 jam_bw_ratio: float = 0.4):
        self.sat_bw_min_hz = sat_bw_min_hz
        self.sat_bw_max_hz = sat_bw_max_hz
        self.sat_snr_min_db = sat_snr_min_db
        self.jam_bw_ratio = jam_bw_ratio

    def classify(self, f: SignalFeatures) -> Classification:
        nyquist = f.sample_rate / 2.0
        bw_ratio = f.bw_hz / nyquist if nyquist > 0 else 1.0
        scores = {"satellite_active": 0.0, "jamming": 0.0, "noise": 0.0, "unknown": 0.0}

        if f.snr_db < 5.0:
            scores["noise"] += 3.0
        elif f.snr_db < self.sat_snr_min_db:
            scores["noise"] += 1.0
            scores["unknown"] += 1.0
        else:
            scores["satellite_active"] += 2.0

        if bw_ratio > self.jam_bw_ratio:
            scores["jamming"] += 3.0
        elif self.sat_bw_min_hz <= f.bw_hz <= self.sat_bw_max_hz:
            scores["satellite_active"] += 2.0
        elif f.bw_hz > self.sat_bw_max_hz:
            scores["jamming"] += 1.5
        else:
            scores["unknown"] += 1.0

        if f.hop_pattern:
            scores["jamming"] += 2.0
        if f.duty_cycle >= 0.95 and f.snr_db > self.sat_snr_min_db:
            scores["jamming"] += 0.5
        if 0.1 < f.duty_cycle < 0.95 and f.snr_db > self.sat_snr_min_db:
            scores["satellite_active"] += 1.0
        if abs(f.freq_hz - f.center_hz) < nyquist * 0.01:
            scores["satellite_active"] += 0.5

        label = max(scores, key=lambda k: scores[k])
        total = sum(scores.values()) or 1.0
        best = scores[label]
        confidence = min(0.99, 0.4 + 0.6 * best / total)
        return Classification(label=label, confidence=round(confidence, 3), scores=scores)

    def modulation_guess(self, f: SignalFeatures) -> str:
        """Very coarse spectral modulation guess for the fingerprint field."""
        nyquist = f.sample_rate / 2.0
        bw_ratio = f.bw_hz / nyquist if nyquist > 0 else 1.0
        if bw_ratio < 0.001:
            return "cw"
        if bw_ratio < 0.01:
            return "bpsk"
        if bw_ratio < 0.05:
            return "qpsk"
        if bw_ratio < 0.15:
            return "8psk"
        return "ofdm/wideband"

    def band(self, f: SignalFeatures) -> str:
        return band_of(f.freq_hz)
