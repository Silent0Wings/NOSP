"""
Idea 45: camera paths as pose lists nosp_structsel can trace.

Nominal paths come from `nosp_swap_scheduler write-path`. The tool has no command that writes a
perturbed run, and the engine must not change, so perturb_path() reproduces
nosp::spatial::PerturbPath (src/spatial/PathPerturber.cpp) with the same mt19937_64 draws, draw order
and PerturbConfig defaults. tests/test_path_poses.py compares it with values the C++ function wrote,
and that file's sha256 is pinned (coherence_policy.PINNED), so a change there re-runs this flow.

A pose here decides only where rays go. Every cost comes from nosp_structsel tracing them (rule 9).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Mapping, Sequence, Tuple

import numpy as np

CSV_HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"
MIN_SPEED = 1e-3         # PathPerturber.cpp kMinSpeed
DEGENERATE_LEN = 1e-9    # PathPerturber.cpp kDegenerateLen
_MASK64 = (1 << 64) - 1


class Mt19937_64:
    """std::mt19937_64. Python has only the 32-bit generator, so PerturbPath's draws need this one."""

    _N, _M = 312, 156

    def __init__(self, seed: int):
        state = [int(seed) & _MASK64]
        for i in range(1, self._N):
            prev = state[-1]
            state.append((6364136223846793005 * (prev ^ (prev >> 62)) + i) & _MASK64)
        self._state = state
        self._next = self._N

    def _refill(self) -> None:
        mt, n, m = self._state, self._N, self._M
        for i in range(n):
            y = (mt[i] & 0xFFFFFFFF80000000) | (mt[(i + 1) % n] & 0x7FFFFFFF)
            mt[i] = mt[(i + m) % n] ^ (y >> 1) ^ (0xB5026F5AA96619E9 if y & 1 else 0)
        self._next = 0

    def __call__(self) -> int:
        if self._next >= self._N:
            self._refill()
        x = self._state[self._next]
        self._next += 1
        x ^= (x >> 29) & 0x5555555555555555
        x ^= (x << 17) & 0x71D67FFFEDA60000
        x ^= (x << 37) & 0xFFF7EEE000000000
        return x ^ (x >> 43)


def _unit(bits: int) -> float:
    return float(bits >> 11) * 2.0 ** -53


def _signed(bits: int) -> float:
    return 2.0 * _unit(bits) - 1.0


@dataclass(frozen=True)
class PathPoses:
    positions: np.ndarray  # (N, 3) float32
    targets: np.ndarray    # (N, 3) float32
    ups: np.ndarray        # (N, 3) float32
    fovy: np.ndarray       # (N,) float32
    azimuth: np.ndarray    # (N,) float32, degrees
    elevation: np.ndarray  # (N,) float32, degrees
    radius: np.ndarray     # (N,) float32

    def __len__(self) -> int:
        return len(self.positions)


def read_path_poses(path: Path) -> PathPoses:
    with open(path, encoding="utf-8") as f:
        rows = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    if not rows or not rows[0].startswith(CSV_HEADER):
        raise ValueError(f"{path}: missing the pose list header")
    if len(rows) < 2:
        raise ValueError(f"{path} holds no poses")
    v = np.array([[float(x) for x in r.split(",")] for r in rows[1:]], np.float64).astype(np.float32)
    return PathPoses(v[:, 1:4], v[:, 4:7], v[:, 7:10], v[:, 10], v[:, 11], v[:, 12], v[:, 13])


def write_poses_csv(path: Path, poses: PathPoses, comment: str) -> None:
    """The format of WritePosesCsv (src/spatial/DatasetProvenance.cpp), with indices 0..N-1."""
    lines = [f"# {comment}", CSV_HEADER]
    table = np.column_stack([poses.positions, poses.targets, poses.ups, poses.fovy, poses.azimuth, poses.elevation, poses.radius])
    for i, row in enumerate(table.astype(np.float64)):
        lines.append(f"{i}," + ",".join(f"{x:.9g}" for x in row))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def mesh_radius_from_nominal(nominal: PathPoses, fit_margin: float) -> float:
    """The bounding radius behind a write-path pose list. The tool prints no radius, and it places
    every pose at OrbitRig::AutoRadius = margin * half diagonal / sin(fovy / 2)."""
    return float(np.median(nominal.radius)) * math.sin(math.radians(float(nominal.fovy[0])) / 2.0) / float(fit_margin)


def concat_runs(runs: Sequence[PathPoses]) -> Tuple[PathPoses, List[int]]:
    """One pose list for one nosp_structsel process, and the run boundaries: run r is rows
    offsets[r]..offsets[r + 1]. A switch is only ever counted inside a run."""
    if not runs:
        raise ValueError("no runs to join")
    offsets = np.concatenate([[0], np.cumsum([len(r) for r in runs])]).astype(np.int64)
    joined = PathPoses(*(np.concatenate([getattr(r, f) for r in runs]) for f in PathPoses.__dataclass_fields__))
    return joined, [int(x) for x in offsets]


# -- PerturbPath ------------------------------------------------------------------------

def _dot(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a * b).sum(axis=-1, keepdims=True)


def _normalize(v: np.ndarray, fallback: np.ndarray) -> np.ndarray:
    length = np.linalg.norm(v, axis=-1, keepdims=True)
    good = length > DEGENERATE_LEN
    return np.where(good, v * (1.0 / np.where(good, length, 1.0)), fallback)


def _smooth_knots(knots: np.ndarray, u: np.ndarray, block_len: float, blocks: int) -> np.ndarray:
    b = np.minimum(blocks - 1, (u / block_len).astype(np.int64))
    s = np.clip(u / block_len - b, 0.0, 1.0)
    w = s * s * (3.0 - 2.0 * s)
    return knots[b] + (knots[b + 1] - knots[b]) * w


def perturb_path(nominal: PathPoses, mesh_radius: float, seed: int, cfg: Mapping[str, float]) -> PathPoses:
    """nosp::spatial::PerturbPath: one seeded re-timed run with a smooth lateral offset and a smooth
    look jitter. Same seed, same poses. Doubles inside and floats out, as in the C++."""
    count = len(nominal)
    if count < 2:
        raise ValueError("a perturbed run needs at least 2 nominal poses")
    last = float(count - 1)
    blocks = max(1, int(cfg["speed_blocks"]))
    block_len = last / blocks

    # Fixed draw order: speed per block, then lateral (x, y) per knot, then jitter per knot.
    rng = Mt19937_64(seed)
    speed_min, speed_max = float(np.float32(cfg["speed_min"])), float(np.float32(cfg["speed_max"]))
    speed = [speed_min + (speed_max - speed_min) * _unit(rng()) for _ in range(blocks)]
    lateral = np.array([[_signed(rng()), _signed(rng())] for _ in range(blocks + 1)], np.float64)
    jitter = np.array([_signed(rng()) for _ in range(blocks + 1)], np.float64)
    lateral_bound = max(0.0, float(np.float32(mesh_radius)) * float(np.float32(cfg["lateral_max"])))
    jitter_bound = max(0.0, float(np.float32(cfg["look_jitter_deg"])) * (math.pi / 180.0))

    times = []
    u = 0.0
    while u < last:
        s = speed[min(blocks - 1, int(u / block_len))]
        times.append(u)
        u += s if s >= MIN_SPEED else MIN_SPEED
    times.append(last)  # a run always ends at the last nominal frame's place, perturbed like the rest
    t = np.array(times, np.float64)

    # InterpolateNominal
    frame = np.minimum(count - 2, t.astype(np.int64))
    a = (t - frame)[:, None]
    pos0, pos1 = nominal.positions[frame].astype(np.float64), nominal.positions[frame + 1].astype(np.float64)
    tgt0, tgt1 = nominal.targets[frame].astype(np.float64), nominal.targets[frame + 1].astype(np.float64)
    up0 = _normalize(nominal.ups[frame].astype(np.float64), np.array([0.0, 1.0, 0.0]))
    up1 = _normalize(nominal.ups[frame + 1].astype(np.float64), up0)
    position = pos0 + (pos1 - pos0) * a
    target = tgt0 + (tgt1 - tgt0) * a
    up = _normalize(up0 + (up1 - up0) * a, up0)

    # The frame perpendicular to the view direction, with PerturbPath's two fallback axes.
    view = target - position
    direction = _normalize(view, np.array([0.0, 0.0, -1.0]))
    e1 = np.cross(direction, up)
    for axis in ([1.0, 0.0, 0.0], [0.0, 0.0, 1.0]):
        bad = ~(np.linalg.norm(e1, axis=1, keepdims=True) > DEGENERATE_LEN)
        e1 = np.where(bad, np.cross(direction, np.array(axis)), e1)
    e1 = _normalize(e1, np.array([1.0, 0.0, 0.0]))
    e2 = np.cross(direction, e1)

    ox = _smooth_knots(lateral[:, 0], t, block_len, blocks) * lateral_bound
    oy = _smooth_knots(lateral[:, 1], t, block_len, blocks) * lateral_bound
    mag = np.sqrt(ox * ox + oy * oy)
    over = mag > lateral_bound
    shrink = np.where(over, lateral_bound / np.where(over, mag, 1.0), 1.0)
    eye = position + (e1 * (ox * shrink)[:, None] + e2 * (oy * shrink)[:, None])

    # Rodrigues rotation of the view vector about e1.
    theta = np.clip(_smooth_knots(jitter, t, block_len, blocks) * jitter_bound, -jitter_bound, jitter_bound)[:, None]
    cos, sin = np.cos(theta), np.sin(theta)
    rotated = view * cos + np.cross(e1, view) * sin + e1 * (_dot(e1, view) * (1.0 - cos))
    look = eye + rotated

    # MakePose reads the metadata back from the float pose.
    eye_f, look_f = eye.astype(np.float32), look.astype(np.float32)
    offset = eye_f.astype(np.float64) - look_f.astype(np.float64)
    radius = np.linalg.norm(offset, axis=1)
    azimuth = np.arctan2(offset[:, 2], offset[:, 0])
    azimuth = np.where(azimuth < 0.0, azimuth + 2.0 * math.pi, azimuth)
    elevation = np.where(radius > 0.0, np.arcsin(np.clip(offset[:, 1] / np.where(radius > 0.0, radius, 1.0), -1.0, 1.0)), 0.0)
    return PathPoses(eye_f, look_f, up.astype(np.float32), nominal.fovy[frame], np.degrees(azimuth).astype(np.float32),
                     np.degrees(elevation).astype(np.float32), radius.astype(np.float32))
