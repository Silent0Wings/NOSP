"""Idea 180: camera paths (numpy only, no GPU). Every path is a list of eyes; frame 0 is the view's own eye.

    read_eyes            the tool's <out>_eyes.csv (rig, unit, every frame's eye of every view), as idea 165 reads it
    own_path             winner 160's own path, as the tool's MakePath builds it (out to the amplitude and back)
    split_momentum_walk  a walk with momentum: constant speed, the heading turns at a rate that changes slowly
    split_no_momentum_walk   idea 126's walk: a new random heading every frame (worst case, reported only)
    jumpy()              idea 163's jumpy_core, loaded by path (constant turns and jumps; read only, never edited)
    write_path_file / read_path_file   the tool's --path-file format (idea 163's)

Random draws are counter-based (SHA-256 of the key), as idea 163's jump_direction: the same path on every run. They
only choose the camera path; nothing measured is drawn here (functions named split*, rule 9).
"""
from __future__ import annotations

import hashlib
import importlib.util
import math
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

REPO = Path(__file__).resolve().parents[3]
JUMPY_CORE = REPO / "playground" / "163_gpu_visibility_jumpy_camera" / "scripts" / "jumpy_core.py"
_jumpy = None


def jumpy():
    """Idea 163's jumpy_core module, loaded by path."""
    global _jumpy
    if _jumpy is None:
        spec = importlib.util.spec_from_file_location("x163_jumpy_core", JUMPY_CORE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _jumpy = mod
    return _jumpy


def read_eyes(path) -> Tuple[np.ndarray, float, List[Tuple[int, np.ndarray]]]:
    """(rig, unit, [(view, eyes (frames, 3)), ...]) in file order. A view listed twice (the flow primes the tool with
    a second copy of the first view) comes back twice."""
    rig = unit = None
    views: List[Tuple[int, List[List[float]]]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("# rig"):
                parts = line.split()
                rig = np.array([float(parts[2]), float(parts[3]), float(parts[4])])
                unit = float(parts[6])
            elif line.startswith("view,") or line.startswith("#") or not line.strip():
                continue
            else:
                v, k, x, y, z = line.strip().split(",")
                if not views or views[-1][0] != int(v) or int(k) == 0:  # frame 0 starts a view (a view may repeat)
                    views.append((int(v), []))
                views[-1][1].append([float(x), float(y), float(z)])
    if rig is None:
        raise ValueError(f"{path}: no rig line")
    return rig, float(unit), [(v, np.asarray(e, np.float64)) for v, e in views]


def path_offset_deg(k: int, n: int, amplitude: float) -> float:
    """The tool's PathOffsetDeg: out to the amplitude at the middle frame and back."""
    if n <= 1:
        return 0.0
    return amplitude * (1.0 - abs(2.0 * (k / n) - 1.0))


def own_path(eye, target, up, frames: int, amp_deg: float) -> np.ndarray:
    """Winner 160's own path: the pose turned about its own up axis through the target, out to amp_deg and back."""
    J = jumpy()
    e = np.asarray(eye, np.float64)
    t = np.asarray(target, np.float64)
    axis = J.camera_axis(e, t, up)
    return np.asarray([J.rotate_about(e, t, axis, path_offset_deg(k, frames, amp_deg)) for k in range(frames)])


def _uniform(key: Sequence[int], i: int) -> float:
    raw = hashlib.sha256((":".join(str(int(k)) for k in key) + f":{int(i)}").encode("ascii")).digest()
    return (int.from_bytes(raw[:8], "big") + 0.5) / 2.0 ** 64


def _tangent_frame(d: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Two unit vectors that span the tangent plane of the sphere at unit d."""
    ref = np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    t1 = np.cross(ref, d)
    t1 /= np.linalg.norm(t1)
    return t1, np.cross(d, t1)


def _step_on_sphere(d: np.ndarray, heading: np.ndarray, step_rad: float) -> Tuple[np.ndarray, np.ndarray]:
    """Move unit d by step_rad along the unit tangent `heading`; returns the new direction and the heading carried
    along the great circle (parallel transport)."""
    c, s = math.cos(step_rad), math.sin(step_rad)
    nd = c * d + s * heading
    nh = c * heading - s * d
    nd /= np.linalg.norm(nd)
    nh -= float(nh @ nd) * nd
    return nd, nh / np.linalg.norm(nh)


def split_momentum_walk(eye0, rig, speed_deg: float, frames: int, key: Sequence[int], *, turn_accel_deg: float = 1.0,
                        turn_rate_max_deg: float = 6.0, logdist_accel: float = 0.0005,
                        logdist_rate_max: float = 0.004) -> np.ndarray:
    """(frames, 3) eyes. The direction from the rig moves `speed_deg` per frame along a heading; the heading turns by a
    rate (degrees per frame) that changes by a uniform draw in +-turn_accel_deg each frame and is clamped to
    +-turn_rate_max_deg: bounded angular acceleration, the realistic non-constant case. The log2 distance drifts with
    a velocity that changes slowly and is clamped. `key` fixes every draw."""
    if frames < 1 or not speed_deg > 0.0:
        raise ValueError("frames must be at least 1 and the speed positive")
    rig_v = np.asarray(rig, np.float64)
    rel = np.asarray(eye0, np.float64) - rig_v
    radius = float(np.linalg.norm(rel))
    d = rel / radius
    t1, t2 = _tangent_frame(d)
    a0 = 2.0 * math.pi * _uniform(key, 0)
    heading = math.cos(a0) * t1 + math.sin(a0) * t2
    turn = 0.0
    lrate = 0.0
    logd = math.log2(radius)
    out = np.empty((frames, 3))
    out[0] = np.asarray(eye0, np.float64)
    for k in range(1, frames):
        turn = min(turn_rate_max_deg, max(-turn_rate_max_deg, turn + (2.0 * _uniform(key, 2 * k) - 1.0) * turn_accel_deg))
        lrate = min(logdist_rate_max, max(-logdist_rate_max, lrate + (2.0 * _uniform(key, 2 * k + 1) - 1.0) * logdist_accel))
        a = math.radians(turn)
        heading = math.cos(a) * heading + math.sin(a) * np.cross(d, heading)
        d, heading = _step_on_sphere(d, heading, math.radians(speed_deg))
        logd += lrate
        out[k] = rig_v + d * 2.0 ** logd
    return out


def split_no_momentum_walk(eye0, rig, step_rad: float, frames: int, key: Sequence[int], *,
                           logdist_step: float = 0.02) -> np.ndarray:
    """(frames, 3) eyes of idea 126's walk (free_view_core.split_free_paths, its orbit part): every frame the direction
    turns by exactly step_rad towards a NEW random tangent, and the log distance takes a normal-sized random step. The
    last velocity says nothing about the next step."""
    if frames < 1 or not step_rad > 0.0:
        raise ValueError("frames must be at least 1 and the step positive")
    rig_v = np.asarray(rig, np.float64)
    rel = np.asarray(eye0, np.float64) - rig_v
    radius = float(np.linalg.norm(rel))
    d = rel / radius
    logd = math.log(radius)
    out = np.empty((frames, 3))
    out[0] = np.asarray(eye0, np.float64)
    for k in range(1, frames):
        t1, t2 = _tangent_frame(d)
        a = 2.0 * math.pi * _uniform(key, 3 * k)
        d, _ = _step_on_sphere(d, math.cos(a) * t1 + math.sin(a) * t2, step_rad)
        # a symmetric step of the same spread as a normal draw (sum of two uniforms, centred)
        logd += (_uniform(key, 3 * k + 1) + _uniform(key, 3 * k + 2) - 1.0) * logdist_step * math.sqrt(6.0)
        out[k] = rig_v + d * math.exp(logd)
    return out


def write_path_file(path, paths: Dict[int, np.ndarray], frames: int, header: str) -> None:
    """The tool's --path-file (idea 163's format): 'pose,frame,ex,ey,ez', 9 digits (exact in float32)."""
    jumpy().write_path_file(Path(path), paths, frames, header)


def read_path_file(path, frames: int) -> Dict[int, np.ndarray]:
    return jumpy().read_path_file(Path(path), frames)


def read_126_paths(path) -> Dict[int, Tuple[np.ndarray, np.ndarray]]:
    """Idea 126's recorded paths.csv (frame,path,x,y,z,dx,dy,dz): {path: (positions (n, 3), view directions (n, 3))}."""
    rows = np.loadtxt(path, delimiter=",", skiprows=1)
    out: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
    for pid in sorted({int(v) for v in rows[:, 1]}):
        sel = rows[rows[:, 1] == pid]
        sel = sel[np.argsort(sel[:, 0])]
        out[pid] = (sel[:, 2:5].copy(), sel[:, 5:8].copy())
    return out
