"""FPGA interface: control plane for the RF pipeline on the edge FPGA
(RFSoC / Versal AI Edge / CertusPro-NX). Exposes FFT, peak detection and AoA
estimation matching the RTL in firmware/fpga/sdr_pipeline.v.
"""
from __future__ import annotations

import cmath
import math
from typing import Dict, List

# Register map (mirrors sdr_pipeline.v)
REG_MAP = {
    "CTRL": 0x00,
    "STATUS": 0x04,
    "CENTER_HZ": 0x08,
    "SAMPLE_RATE": 0x0C,
    "FFT_SIZE": 0x10,
    "THRESHOLD_DB": 0x14,
    "PEAK_COUNT": 0x18,
    "DMA_ADDR": 0x1C,
}


class FpgaInterface:
    def __init__(self, fft_size: int = 1024, threshold_db: float = 12.0):
        self.regs: Dict[str, int] = {name: 0 for name in REG_MAP}
        self.fft_size = fft_size
        self.threshold_db = threshold_db
        self.enabled = False
        self.window = [0.5 - 0.5 * math.cos(2 * math.pi * i / (fft_size - 1))
                       for i in range(fft_size)]

    def write_reg(self, addr: int, value: int) -> None:
        name = next(k for k, v in REG_MAP.items() if v == addr)
        self.regs[name] = value
        if name == "FFT_SIZE":
            self.fft_size = value
        if name == "THRESHOLD_DB":
            self.threshold_db = value / 10.0
        if name == "CTRL":
            self.enabled = bool(value & 1)

    def read_reg(self, addr: int) -> int:
        name = next(k for k, v in REG_MAP.items() if v == addr)
        if name == "PEAK_COUNT":
            return self._last_peak_count
        return self.regs[name]

    def configure(self, center_hz: float, sample_rate: float,
                  fft_size: int = 1024, threshold_db: float = 12.0) -> None:
        self.fft_size = fft_size
        self.threshold_db = threshold_db
        self.window = [0.5 - 0.5 * math.cos(2 * math.pi * i / (fft_size - 1))
                       for i in range(fft_size)]
        self.write_reg(REG_MAP["CENTER_HZ"], int(center_hz))
        self.write_reg(REG_MAP["SAMPLE_RATE"], int(sample_rate))
        self.write_reg(REG_MAP["FFT_SIZE"], fft_size)
        self.write_reg(REG_MAP["THRESHOLD_DB"], int(threshold_db * 10))
        self.write_reg(REG_MAP["CTRL"], 1)

    def fft(self, samples: List[complex]) -> List[float]:
        """Radix-2 Cooley-Tukey FFT magnitude spectrum in dB (windowed)."""
        n = len(samples)
        if n & (n - 1):
            raise ValueError("fft_size must be a power of two")
        buf = [samples[i] * self.window[i] for i in range(n)]
        self._fft_inplace(buf)
        mags = [abs(v) for v in buf]
        max_mag = max(mags) or 1.0
        return [20.0 * math.log10(m / max_mag + 1e-12) for m in mags]

    def _fft_inplace(self, buf: List[complex]) -> None:
        n = len(buf)
        # bit reversal
        j = 0
        for i in range(1, n):
            bit = n >> 1
            while j & bit:
                j ^= bit
                bit >>= 1
            j ^= bit
            if i < j:
                buf[i], buf[j] = buf[j], buf[i]
        length = 2
        while length <= n:
            ang = -2 * math.pi / length
            wlen = complex(math.cos(ang), math.sin(ang))
            for start in range(0, n, length):
                w = 1 + 0j
                for k in range(length // 2):
                    u = buf[start + k]
                    v = buf[start + k + length // 2] * w
                    buf[start + k] = u + v
                    buf[start + k + length // 2] = u - v
                    w *= wlen
            length <<= 1

    def detect_peaks(self, spectrum_db: List[float]) -> List[Dict]:
        """Finds spectral peaks above threshold; mirrors the RTL peak detector."""
        n = len(spectrum_db)
        noise_floor = sorted(spectrum_db)[n // 2]
        center = float(self.regs.get("CENTER_HZ") or 0.0)
        rate = float(self.regs.get("SAMPLE_RATE") or 0.0)
        bin_hz = rate / n if n else 1.0
        peaks = []
        for i in range(1, n - 1):
            if (spectrum_db[i] > spectrum_db[i - 1]
                    and spectrum_db[i] >= spectrum_db[i + 1]
                    and spectrum_db[i] - noise_floor > self.threshold_db):
                peaks.append({
                    "bin": i,
                    "freq_hz": center - rate / 2.0 + i * bin_hz,
                    "bw_hz": self._estimate_bw(spectrum_db, i) * bin_hz,
                    "snr_db": spectrum_db[i] - noise_floor,
                    "power_db": spectrum_db[i],
                })
        peaks.sort(key=lambda p: -p["snr_db"])
        self._last_peak_count = len(peaks)
        return peaks[:8]

    def _estimate_bw(self, spectrum_db: List[float], peak_bin: int) -> float:
        level = spectrum_db[peak_bin] - 3.0
        lo = peak_bin
        while lo > 0 and spectrum_db[lo] > level:
            lo -= 1
        hi = peak_bin
        while hi < len(spectrum_db) - 1 and spectrum_db[hi] > level:
            hi += 1
        return float(hi - lo)

    def estimate_aoa(self, samples: List[complex]) -> Dict[str, float]:
        """Placeholder interferometric AoA; real implementation uses the
        phased-array channel phases from the FPGA."""
        return {"az": 0.0, "el": 0.0}
