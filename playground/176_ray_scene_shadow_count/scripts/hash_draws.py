"""Idea 176: hash-seeded draws for every random number the count uses (no np.random anywhere).

Each stream is keyed by the SHA-256 of "label:seed". The draws are the SplitMix64 mix of key + counter * gamma,
computed on whole numpy arrays. The same label and seed give the same numbers on every run and every numpy
version. Vectorised on purpose: the bootstrap needs about 10^9 draws, too many for one SHA-256 call each.
"""
from __future__ import annotations

import hashlib

import numpy as np

_GAMMA = np.uint64(0x9E3779B97F4A7C15)
_M1 = np.uint64(0xBF58476D1CE4E5B9)
_M2 = np.uint64(0x94D049BB133111EB)
_S30, _S27, _S31, _S11 = np.uint64(30), np.uint64(27), np.uint64(31), np.uint64(11)


def _mix(z: np.ndarray) -> np.ndarray:
    z = (z ^ (z >> _S30)) * _M1
    z = (z ^ (z >> _S27)) * _M2
    return z ^ (z >> _S31)


class HashStream:
    """Draws from one stream: call order fixes the numbers, so every caller keeps its own stream."""

    def __init__(self, label: str, seed: int):
        raw = hashlib.sha256(f"{label}:{int(seed)}".encode("ascii")).digest()
        self.key = np.uint64(int.from_bytes(raw[:8], "big"))
        self.counter = 0

    def _words(self, n: int) -> np.ndarray:
        idx = np.arange(self.counter, self.counter + n, dtype=np.uint64)
        self.counter += n
        return _mix(self.key + idx * _GAMMA)

    def uniform(self, size: int, low: float = 0.0, high: float = 1.0) -> np.ndarray:
        """size floats in (low, high), 53 bits each."""
        u = ((self._words(size) >> _S11).astype(np.float64) + 0.5) * 2.0 ** -53
        return low + (high - low) * u

    def integers(self, low: int, high: int, size: int) -> np.ndarray:
        """size integers in [low, high)."""
        span = np.uint64(high - low)
        return low + (self._words(size) % span).astype(np.int64)

    def shuffled(self, arr: np.ndarray) -> np.ndarray:
        """A copy of arr in a random order (sort by one draw per row)."""
        order = np.argsort(self.uniform(len(arr)), kind="stable")
        return arr[order]
