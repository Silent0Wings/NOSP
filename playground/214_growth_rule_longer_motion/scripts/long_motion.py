"""Idea 214 - the two motion kinds of the longer-motion measurement (numpy only; nothing is run by this file).

drift:   the slab of idea 118's construction (the same draws, in the same order) moves along its own direction at a constant
         speed and never returns: the displacement grows with the frame index. The speed is winner 205's first frame step
         (shift * extent * 2 pi / reference_frames, reference_frames = 32), independent of the frame count of the run.
         Frame 0 is the input boxes.
growing: idea 205's sine motion (idea 118's split_motion_paths: a turn and a shift, both sine-shaped) repeated in cycles of
         cycle_frames frames (32, as in idea 205). With 400 frames that is 12 full cycles and a last partial one. The
         amplitude grows linearly per full cycle from 1x in the first cycle to amplitude_last (3x) in the last full cycle;
         a partial cycle keeps that last amplitude. Every cycle starts and ends at the input boxes.

Path p is seeded with seed + p, as idea 118 does (the flow passes motion_seed + path_id_offset as the seed). The file layout is
the tool's: an int32 header (paths, frames, groups), then float32 boxes in (path, frame, group, 6) order, written one path at a
time (a chunk of one path).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import numpy as np

BOX_FLOATS = 6
HEADER_BYTES = 3 * 4
MOTION_KINDS = ("drift", "growing")


def _rotation(axis: np.ndarray, theta: float) -> np.ndarray:
    """Rodrigues' rotation matrix about a unit axis (idea 118's formula)."""
    kx = np.array([[0.0, -axis[2], axis[1]], [axis[2], 0.0, -axis[0]], [-axis[1], axis[0], 0.0]])
    return np.eye(3) + np.sin(theta) * kx + (1.0 - np.cos(theta)) * (kx @ kx)


def split_path_slab(boxes0: Any, seed: int, slab_share: float) -> Dict[str, Any]:
    """The per-path draws of idea 118's split_motion_paths, in its order: axis, slab start, turn axis, move direction, phase.
    ValueError for an empty scene or a share outside (0, 1]."""
    b = np.asarray(boxes0, np.float64).reshape(-1, BOX_FLOATS)
    groups = int(b.shape[0])
    if groups < 1 or not (0.0 < slab_share <= 1.0):
        raise ValueError("groups must be at least 1 and slab_share in (0, 1]")
    cen = 0.5 * (b[:, :3] + b[:, 3:])
    extent = float((b[:, 3:].max(axis=0) - b[:, :3].min(axis=0)).max())
    count = max(1, int(round(slab_share * groups)))
    rng = np.random.default_rng(int(seed))
    axis = int(rng.integers(3))
    order = np.argsort(cen[:, axis], kind="stable")
    start = int(rng.integers(0, groups - count + 1))
    moving = np.zeros(groups, bool)
    moving[order[start:start + count]] = True
    pivot = cen[moving].mean(axis=0)
    turn_axis = rng.normal(size=3)
    turn_axis /= np.linalg.norm(turn_axis)
    move_dir = rng.normal(size=3)
    move_dir /= np.linalg.norm(move_dir)
    phase = float(rng.uniform(0.0, 2.0 * np.pi))
    return {"b": b, "moving": moving, "pivot": pivot, "turn_axis": turn_axis, "move_dir": move_dir,
            "phase": phase, "extent": extent}


def drift_path(boxes0: Any, frames: int, seed: int, slab_share: float = 0.25, shift: float = 0.1,
               reference_frames: int = 32) -> np.ndarray:
    """(frames, G, 6) float64. The moving slab is translated by step * f * move_dir at frame f, where step =
    shift * extent * 2 pi / reference_frames is winner 205's first frame step (32 frames), the same for every frame count.
    Frame 0 is the input boxes exactly."""
    if frames < 1:
        raise ValueError("frames must be at least 1")
    if reference_frames < 1:
        raise ValueError("reference_frames must be at least 1")
    s = split_path_slab(boxes0, seed, slab_share)
    b, moving = s["b"], s["moving"]
    step =shift * s["extent"] * 2.0 * np.pi / reference_frames
    lo, hi = b[moving, :3], b[moving, 3:]
    out = np.empty((frames, b.shape[0], BOX_FLOATS), np.float64)
    for f in range(frames):
        frame = b.copy()
        off = step * f * s["move_dir"]
        frame[moving, :3] = lo + off
        frame[moving, 3:] = hi + off
        out[f] = frame
    return out


def cycle_amplitudes(frames: int, cycle_frames: int, amplitude_last: float) -> List[float]:
    """The amplitude multiplier of each cycle (full cycles, then a partial one if frames is not a multiple). Full cycle c
    has 1 + (amplitude_last - 1) * c / (full - 1): 1x in the first, amplitude_last in the last full cycle. A partial cycle
    keeps the last full cycle's amplitude. ValueError unless there are at least two full cycles."""
    full = int(frames) // int(cycle_frames)
    if int(cycle_frames) < 2 or full < 2:
        raise ValueError("growing motion needs cycle_frames of at least 2 and at least two full cycles of frames")
    total = -(-int(frames) // int(cycle_frames))  # ceiling: the partial cycle counts
    return [1.0 + (float(amplitude_last) - 1.0) * min(c, full - 1) / (full - 1) for c in range(total)]


def growing_path(boxes0: Any, frames: int, seed: int, slab_share: float = 0.25, turn: float = 0.6, shift: float = 0.1,
                 cycle_frames: int = 32, amplitude_last: float = 3.0) -> np.ndarray:
    """(frames, G, 6) float64: idea 205's sine motion in cycles of cycle_frames frames, the amplitude growing per cycle (see
    cycle_amplitudes). Frame 0 and the first frame of every cycle are the input boxes."""
    cycle_frames = int(cycle_frames)
    if cycle_frames < 2 or frames < 2 * cycle_frames:
        raise ValueError("frames must hold at least two full cycles of cycle_frames (at least 2 frames each)")
    amps = cycle_amplitudes(frames, cycle_frames, amplitude_last)
    s = split_path_slab(boxes0, seed, slab_share)
    b, moving, pivot, extent = s["b"], s["moving"], s["pivot"], s["extent"]
    lo, hi = b[moving, :3], b[moving, 3:]
    corners = np.stack([np.stack([(hi if (k >> a) & 1 else lo)[:, a] for a in range(3)], axis=-1)
                        for k in range(8)], axis=1)  # (M, 8, 3)
    out = np.empty((frames, b.shape[0], BOX_FLOATS), np.float64)
    for f in range(frames):
        c, u = divmod(f, cycle_frames)
        if u == 0:
            out[f] = b  # a cycle starts (and ends) at rest: the input boxes
            continue
        m = amps[c]
        x = 2.0 * np.pi * u / cycle_frames
        rot = _rotation(s["turn_axis"], turn * m * np.sin(x))
        offset = shift * extent * m * (np.sin(x + s["phase"]) - np.sin(s["phase"])) * s["move_dir"]
        moved = (corners - pivot) @ rot.T + pivot + offset
        frame = b.copy()
        frame[moving, :3] = moved.min(axis=1)
        frame[moving, 3:] = moved.max(axis=1)
        out[f] = frame
    return out


def path_block(kind: str, boxes0: Any, frames: int, seed: int, params: Dict[str, Any]) -> np.ndarray:
    """One path of one motion kind, with the parameters of the config's motion section for that kind."""
    if kind == "drift":
        return drift_path(boxes0, frames, seed, slab_share=float(params["slab_share"]), shift=float(params["shift"]),
                          reference_frames=int(params["reference_frames"]))
    if kind == "growing":
        return growing_path(boxes0, frames, seed, slab_share=float(params["slab_share"]), turn=float(params["turn"]),
                            shift=float(params["shift"]), cycle_frames=int(params["cycle_frames"]),
                            amplitude_last=float(params["amplitude_last"]))
    raise ValueError(f"unknown motion kind {kind!r}; expected one of {MOTION_KINDS}")


def write_motion(path: Path, boxes0: Any, kind: str, paths: int, frames: int, seed: int,
                 params: Dict[str, Any]) -> Dict[str, Any]:
    """Write one motion file in the tool's layout, one path per chunk. Returns the file's size and its expected size."""
    b = np.asarray(boxes0, np.float64).reshape(-1, BOX_FLOATS)
    groups = int(b.shape[0])
    if paths < 1 or frames < 1:
        raise ValueError("paths and frames must be at least 1")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        np.array([paths, frames, groups], dtype="<i4").tofile(fh)
        for p in range(paths):
            block = path_block(kind, b, frames, int(seed) + p, params)
            block.astype("<f4").reshape(-1).tofile(fh)
    return {"file": str(path), "bytes": int(path.stat().st_size),
            "expected_bytes": HEADER_BYTES + 4 * BOX_FLOATS * groups * frames * paths, "groups": groups}
