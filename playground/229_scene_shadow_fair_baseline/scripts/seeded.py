"""
Idea 166: a seeded stream for the layout and the camera paths: each draw is the SHA-256 of its key (seed and a
counter), as idea 163's path draws are. The same seed gives the same numbers on every run and every numpy version.
Copied into idea 229 from idea 169's scripts/seeded.py (no import from idea 169 at run time).
"""
from __future__ import annotations

import hashlib
from typing import List, MutableSequence, Sequence, TypeVar

T = TypeVar("T")


class SeededStream:
    def __init__(self, seed: int, label: str = "166"):
        self.seed = int(seed)
        self.label = label
        self.counter = 0

    def _next(self) -> int:
        """The next 64 bits of the stream (one SHA-256 draw per call)."""
        raw = hashlib.sha256(f"{self.label}:{self.seed}:{self.counter}".encode("ascii")).digest()
        self.counter += 1
        return int.from_bytes(raw[:8], "big")

    def uniform(self, low: float = 0.0, high: float = 1.0) -> float:
        """A float in (low, high): the top 64 bits of a SHA-256 draw, mid-point rounded."""
        u = (self._next() + 0.5) / 2.0 ** 64
        return low + (high - low) * u

    def permutation(self, n: int) -> List[int]:
        """A seeded permutation of 0 to n - 1."""
        out = list(range(n))
        self.shuffle(out)
        return out

    def shuffle(self, items: MutableSequence[T]) -> None:
        """Fisher-Yates; the index is taken from a draw in [0, i]."""
        for i in range(len(items) - 1, 0, -1):
            j = min(i, int(self.uniform() * (i + 1)))
            items[i], items[j] = items[j], items[i]

    def choice(self, items: Sequence[T]) -> T:
        """One seeded item of a sequence."""
        return items[min(len(items) - 1, int(self.uniform() * len(items)))]
