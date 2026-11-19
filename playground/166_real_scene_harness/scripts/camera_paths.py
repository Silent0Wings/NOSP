"""
Idea 166 (real scene harness): the camera paths. Pure Python, seeded, no GPU.

Each path has 600 frames. A frame is (eye x, y, z, view x, y, z). The eye is 1.0 R above the ground; the view has
no pitch (it turns about the up axis). Paths are made per scene size (they depend on the layout).

Limits (checked for every frame, and tested):
- the eye stays inside the walk area: the scene's object box grown by 2.5 R on every side (R = the pool's largest
  bounding-sphere radius, layout r_ref);
- every frame is outside every bounding sphere by at least 0.2 R (CLEARANCE);
- a teleport target is at least 2 R from every sphere surface (FREE_JUMP).

Motion kinds (plan section 2; the blocks are 40 frames, not 100: 40 / 40 / 20 % of 600 frames needs whole blocks):
- slow: the view turns 0.25 degrees per frame and the eye moves 0.01 R per frame along the view;
- turn: an orbit at 1 degree per frame: the eye moves on a circle of radius 1.5 R about a centre, looking at it;
- jump run: every 16 frames the eye is teleported to a seeded free position with a seeded view; between jumps slow.
Slow-only paths: orbits at 0.125 degrees per frame, no jumps. Fast-only paths: orbits at 1 degree per frame, a
teleport every 16 frames. In-place path: one teleport, then the view turns 1 degree per frame.

A block that breaks a limit is drawn again (up to 200 tries, new sign and new draws). If it still fails, the block
starts with a teleport to a free position and is drawn again (a fallback, counted and reported as such).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from seeded import SeededStream

FRAMES = 600
BLOCK = 40
EYE_H_FRAC = 1.0
WALK_MARGIN_FRAC = 2.5
CLEARANCE_FRAC = 0.2
FREE_JUMP_FRAC = 2.0
ORBIT_RADIUS_FRAC = 1.5
SLOW_MOVE_FRAC = 0.01
SLOW_DEG = 0.25
SLOW_ONLY_DEG = 0.125
FAST_DEG = 1.0
JUMP_EVERY = 16
MAX_BLOCK_TRIES = 200
MAX_TELEPORT_TRIES = 20000

# (name, set, seed). Seeds 1..4: mix. 5..6: slow only. 7..8: fast only. 9: in place (plan section 2.4).
PATHS: List[Tuple[str, str, int]] = (
    [(f"mix_{s}", "mix", s) for s in (1, 2, 3, 4)]
    + [(f"slow_{s}", "slow", s) for s in (5, 6)]
    + [(f"fast_{s}", "fast", s) for s in (7, 8)]
    + [("inplace_9", "inplace", 9)]
)


def fwd(psi: float) -> np.ndarray:
    return np.array([math.sin(psi), 0.0, math.cos(psi)])


def scene_limits(layout: Dict[str, Any]) -> Dict[str, Any]:
    R = float(layout["r_ref"])
    lo = np.array(layout["scene_box"]["min"], dtype=np.float64)
    hi = np.array(layout["scene_box"]["max"], dtype=np.float64)
    margin = WALK_MARGIN_FRAC * R
    centres = np.array([o["sphere"]["centre"] for o in layout["objects"]], dtype=np.float64)
    radii = np.array([o["sphere"]["radius"] for o in layout["objects"]], dtype=np.float64)
    return {"R": R, "walk_lo": lo - margin, "walk_hi": hi + margin, "centres": centres, "radii": radii,
            "eye_y": EYE_H_FRAC * R}


def clearance(eye: np.ndarray, lim: Dict[str, Any]) -> float:
    """Smallest distance from the eye to a sphere surface (negative when inside a sphere)."""
    d = np.linalg.norm(lim["centres"] - eye, axis=1) - lim["radii"]
    return float(d.min())


def inside_walk(eye: np.ndarray, lim: Dict[str, Any]) -> bool:
    return bool(np.all(eye >= lim["walk_lo"]) and np.all(eye <= lim["walk_hi"]))


def frame_ok(eye: np.ndarray, lim: Dict[str, Any], need: float) -> bool:
    return inside_walk(eye, lim) and clearance(eye, lim) >= need * lim["R"]


def teleport(rng: SeededStream, lim: Dict[str, Any]) -> Tuple[np.ndarray, float]:
    for _ in range(MAX_TELEPORT_TRIES):
        x = rng.uniform(float(lim["walk_lo"][0]), float(lim["walk_hi"][0]))
        z = rng.uniform(float(lim["walk_lo"][2]), float(lim["walk_hi"][2]))
        eye = np.array([x, lim["eye_y"], z])
        if frame_ok(eye, lim, FREE_JUMP_FRAC):
            return eye, rng.uniform(0.0, 2.0 * math.pi)
    raise ValueError("no free teleport position found (the layout leaves no room for a jump)")


def run_block(actions: Sequence[str], start: Tuple[np.ndarray, float], rng: SeededStream,
              lim: Dict[str, Any], orbit_deg: float) -> Tuple[List[Tuple[np.ndarray, float]], bool]:
    """Frames of one block from the start state. Returns (frames, every frame inside the limits)."""
    R = lim["R"]
    sign = 1.0 if rng.uniform() < 0.5 else -1.0
    eye, psi = start[0].copy(), start[1]
    centre: Optional[np.ndarray] = None
    out: List[Tuple[np.ndarray, float]] = []
    ok = True
    for a in actions:
        if a == "teleport":
            eye, psi = teleport(rng, lim)
            centre = None
            ok = ok and frame_ok(eye, lim, FREE_JUMP_FRAC)
        else:
            if a == "slow":
                psi += sign * math.radians(SLOW_DEG)
                eye = eye + SLOW_MOVE_FRAC * R * fwd(psi)
                centre = None
            elif a == "orbit":
                if centre is None:
                    centre = eye + ORBIT_RADIUS_FRAC * R * fwd(psi)
                psi += sign * math.radians(orbit_deg)
                eye = centre - ORBIT_RADIUS_FRAC * R * fwd(psi)
            else:
                raise ValueError(f"unknown action {a}")
            ok = ok and frame_ok(eye, lim, CLEARANCE_FRAC)
        out.append((eye.copy(), psi))
    return out, ok


def block_actions(kind: str, n: int) -> List[str]:
    if kind == "slow":
        acts = ["slow"] * n
    elif kind == "turn":
        acts = ["orbit"] * n
    elif kind == "jump":
        acts = ["teleport" if k % JUMP_EVERY == 0 else "slow" for k in range(n)]
    elif kind == "orbit_cycle":
        acts = ["teleport" if k % JUMP_EVERY == 0 else "orbit" for k in range(n)]
    elif kind == "orbit_only":
        acts = ["orbit"] * n
    else:
        raise ValueError(f"unknown block kind {kind}")
    return acts


def walk(blocks: Sequence[Tuple[str, int]], lim: Dict[str, Any], rng: SeededStream,
         orbit_deg: float) -> Tuple[List[Tuple[np.ndarray, float]], Dict[str, Any]]:
    """The frames of a path made of blocks (kind, length). Frame 0 is always a teleport (the start).

    A block that breaks a limit is drawn again; after MAX_BLOCK_TRIES it starts with a teleport (a fallback)."""
    state = teleport(rng, lim)
    frames: List[Tuple[np.ndarray, float]] = []
    fallbacks = 0
    teleport_frames: List[int] = []
    info_blocks = []
    for kind, n in blocks:
        remaining = FRAMES - len(frames)
        if remaining <= 0:
            break
        n = min(n, remaining)
        actions = block_actions(kind, n)
        if not frames:
            actions[0] = "teleport"
        out, ok = None, False
        for _ in range(MAX_BLOCK_TRIES):
            out, ok = run_block(actions, state, rng, lim, orbit_deg)
            if ok:
                break
        if not ok:
            fallbacks += 1
            actions = ["teleport"] + actions[1:]
            for _ in range(MAX_BLOCK_TRIES):
                out, ok = run_block(actions, state, rng, lim, orbit_deg)
                if ok:
                    break
            if not ok:
                raise ValueError("a block failed even after teleports: no room in this scene")
        start = len(frames)
        teleport_frames += [start + k for k, a in enumerate(actions) if a == "teleport"]
        frames.extend(out)
        state = out[-1]
        info_blocks.append({"kind": kind, "start_frame": start, "frames": n})
    if len(frames) != FRAMES:
        raise ValueError(f"blocks give {len(frames)} frames, expected {FRAMES}")
    return frames, {"blocks": info_blocks, "fallbacks": fallbacks, "teleport_frames": teleport_frames}


def mix_blocks(rng: SeededStream) -> List[Tuple[str, int]]:
    """15 blocks of 40 frames: 6 slow, 6 turn, 3 jump runs (40 / 40 / 20 % of the frames), in a seeded order."""
    kinds = ["slow"] * 6 + ["turn"] * 6 + ["jump"] * 3
    rng.shuffle(kinds)
    return [(k, BLOCK) for k in kinds]


def build_path(name: str, kind_set: str, seed: int, lim: Dict[str, Any]) -> Dict[str, Any]:
    rng = SeededStream(seed)
    if kind_set == "mix":
        frames, info = walk(mix_blocks(rng), lim, rng, orbit_deg=1.0)
    elif kind_set == "slow":
        frames, info = walk([("orbit_only", BLOCK)] * (FRAMES // BLOCK), lim, rng, orbit_deg=SLOW_ONLY_DEG)
    elif kind_set == "fast":
        n_cycles = -(-FRAMES // JUMP_EVERY)
        frames, info = walk([("orbit_cycle", JUMP_EVERY)] * n_cycles, lim, rng, orbit_deg=FAST_DEG)
    elif kind_set == "inplace":
        eye, psi = teleport(rng, lim)
        frames = [(eye.copy(), psi + math.radians(FAST_DEG) * k) for k in range(FRAMES)]
        if not frame_ok(eye, lim, FREE_JUMP_FRAC):
            raise ValueError("in-place start breaks a limit")
        info = {"blocks": [{"kind": "turn_in_place", "start_frame": 0, "frames": FRAMES}], "fallbacks": 0,
                "teleport_frames": [0]}
    else:
        raise ValueError(f"unknown path set {kind_set}")
    rows = []
    for e, psi in frames:
        f = fwd(psi)
        rows.append([round(float(v), 6) for v in (*e, *f)])
    return {**info, "name": name, "set": kind_set, "seed": int(seed), "frames_n": FRAMES, "frames": rows}


def build_paths(layout: Dict[str, Any]) -> Dict[str, Any]:
    lim = scene_limits(layout)
    paths = [build_path(name, s, seed, lim) for name, s, seed in PATHS]
    return {"size": layout["size"], "layout_sha256": layout["sha256"], "r_ref": lim["R"], "eye_height": lim["eye_y"],
            "walk_box": {"min": lim["walk_lo"].tolist(), "max": lim["walk_hi"].tolist()},
            "frames_per_path": FRAMES, "paths": paths}


def check_paths(doc: Dict[str, Any], layout: Dict[str, Any]) -> List[str]:
    """Problems in a paths file against its layout (empty when sound)."""
    lim = scene_limits(layout)
    problems = []
    if doc["layout_sha256"] != layout["sha256"]:
        problems.append("paths were made for another layout")
    for p in doc["paths"]:
        if len(p["frames"]) != FRAMES:
            problems.append(f"{p['name']}: {len(p['frames'])} frames")
            continue
        tele = set(p["teleport_frames"])
        for k, row in enumerate(p["frames"]):
            eye = np.array(row[:3])
            if not inside_walk(eye, lim):
                problems.append(f"{p['name']} frame {k}: eye outside the walk area")
                break
            need = FREE_JUMP_FRAC if k in tele else CLEARANCE_FRAC
            if clearance(eye, lim) < need * lim["R"] - 1e-6:
                problems.append(f"{p['name']} frame {k}: eye too close to an object")
                break
    return problems


def write_paths(doc: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import scene_layout as L
    pool = L.load_pool()
    for size in sys.argv[1:] or list(L.SIZES):
        lay = L.finish_layout(L.build_layout(size, pool))
        doc = build_paths(lay)
        for p in doc["paths"]:
            print(size, p["name"], "fallbacks", p["fallbacks"], "teleports", len(p["teleport_frames"]))
        print("problems", check_paths(doc, lay))
