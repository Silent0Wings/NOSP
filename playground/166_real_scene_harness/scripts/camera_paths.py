"""
Idea 166 (real scene harness): the camera paths. Pure Python, seeded, no GPU.

Each path has 600 frames. A frame is (eye x, y, z, view x, y, z). The eye is 1.0 R above the ground and the view is
level (it turns about the up axis only). Paths are made per scene size (they depend on the layout).

The camera moves THROUGH and AROUND the populated scene and looks INTO it (owner, 2026-11-19):
- the eye walks towards waypoints placed between and around the objects (each waypoint is outside every bounding
  sphere by 0.2 R and inside the walk area), at 0.01 R per frame;
- the view turns towards a look-at target: an object centre, changed every 60 frames in a seeded order; the turn is
  rate-limited (0.25 degrees per frame in the slow blocks of the mix, 1 degree per frame in its turn blocks, 0.125 in the
  slow set, 1 in the fast set and the in-place set);
- jumps: the mix has 3 jump blocks of 40 frames (a teleport every 16 frames, to a free place near the objects); the fast
  set teleports every 16 frames; the slow set and the in-place set have no jumps.

Limits, checked for every frame and tested:
- the eye stays inside the walk area: the scene's object box grown by 2.5 R on every side (R = the pool's largest
  bounding-sphere radius, layout r_ref);
- every frame is outside every bounding sphere by at least 0.2 R (CLEARANCE_FRAC);
- a teleport target is at least 2 R from every sphere surface (FREE_JUMP_FRAC).

Blocks of 40 frames (not 100): 40 / 40 / 20 % of 600 frames needs whole blocks. A block that breaks a limit is drawn
again (up to 200 tries, new draws); if it still fails it starts with a teleport (a fallback, counted).

Shares in view are measured by in_view_share (sphere against the view frustum, 45 degrees, aspect 1, the tool's near
and far planes); check_view_shares states the limits the owner set.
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
SLOW_MOVE_FRAC = 0.01
TARGET_EVERY = 60
TARGET_NEAREST = 8
TARGET_CONE_DEG = 20.0
JUMP_EVERY = 16
MAX_BLOCK_TRIES = 200
MAX_TELEPORT_TRIES = 20000
FOVY_DEG = 45.0
NEAR, FAR = 0.1, 4000.0
SHARE_MIN, SHARE_MAX = 0.25, 0.70
MAX_EMPTY_FRAME_SHARE = 0.05

# (name, set, seed). Seeds 1..4: mix. 5..6: slow. 7..8: fast. 9: in place (plan section 2.4).
PATHS: List[Tuple[str, str, int]] = (
    [(f"mix_{s}", "mix", s) for s in (1, 2, 3, 4)]
    + [(f"slow_{s}", "slow", s) for s in (5, 6)]
    + [(f"fast_{s}", "fast", s) for s in (7, 8)]
    + [("inplace_9", "inplace", 9)]
)

# Per set: the eye speed (fraction of R per frame) and the view's yaw rate (degrees per frame) by block action.
SET_RATES: Dict[str, Dict[str, float]] = {
    "mix": {"speed": SLOW_MOVE_FRAC, "slow": 0.25, "turn": 1.0},
    "slow": {"speed": SLOW_MOVE_FRAC, "crawl": 0.125, "band": 1.0},
    "fast": {"speed": SLOW_MOVE_FRAC, "fast": 1.0},
    "inplace": {"speed": 0.0, "turn": 1.0},
}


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
            "eye_y": EYE_H_FRAC * R, "scene_lo": lo, "scene_hi": hi}


def clearance(eye: np.ndarray, lim: Dict[str, Any]) -> float:
    """Smallest distance from the eye to a sphere surface (negative when inside a sphere)."""
    d = np.linalg.norm(lim["centres"] - eye, axis=1) - lim["radii"]
    return float(d.min())


def inside_walk(eye: np.ndarray, lim: Dict[str, Any]) -> bool:
    return bool(np.all(eye >= lim["walk_lo"]) and np.all(eye <= lim["walk_hi"]))


def frame_ok(eye: np.ndarray, lim: Dict[str, Any], need: float) -> bool:
    return inside_walk(eye, lim) and clearance(eye, lim) >= need * lim["R"]


def free_point(rng: SeededStream, lim: Dict[str, Any], need: float, near_lo: float, near_hi: float) -> np.ndarray:
    """A free eye position: at a seeded distance (near_lo..near_hi R) from a seeded object centre, clear by `need` R."""
    n = len(lim["centres"])
    for _ in range(MAX_TELEPORT_TRIES):
        c = lim["centres"][min(n - 1, int(rng.uniform() * n))]
        ang = rng.uniform(0.0, 2.0 * math.pi)
        dist = rng.uniform(near_lo, near_hi) * lim["R"]
        eye = np.array([c[0] + dist * math.cos(ang), lim["eye_y"], c[2] + dist * math.sin(ang)])
        if frame_ok(eye, lim, need):
            return eye
    raise ValueError("no free position found near the objects (the layout leaves no room)")


def band_point(rng: SeededStream, lim: Dict[str, Any], need: float) -> np.ndarray:
    """A free eye position in the walk margin, outside the scene's object box: the view turns in from the edge."""
    lo, hi = lim["scene_lo"], lim["scene_hi"]
    for _ in range(MAX_TELEPORT_TRIES):
        x = rng.uniform(lim["walk_lo"][0], lim["walk_hi"][0])
        z = rng.uniform(lim["walk_lo"][2], lim["walk_hi"][2])
        outside = x < lo[0] or x > hi[0] or z < lo[2] or z > hi[2]
        eye = np.array([x, lim["eye_y"], z])
        if outside and frame_ok(eye, lim, need):
            return eye
    raise ValueError("no free position in the walk margin")


def teleport(rng: SeededStream, lim: Dict[str, Any]) -> Tuple[np.ndarray, float]:
    eye = free_point(rng, lim, FREE_JUMP_FRAC, 1.0, 6.0)
    return eye, rng.uniform(0.0, 2.0 * math.pi)


def _wrap(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def _target(rng: SeededStream, lim: Dict[str, Any], eye: np.ndarray, psi: Optional[float] = None) -> np.ndarray:
    """A look-at target among the TARGET_NEAREST object centres: the ones nearest in angle to the current view when a
    view is given (a small turn brings them into view), else the ones nearest to the eye. Chosen with the seeded stream."""
    if psi is None:
        key = np.linalg.norm(lim["centres"] - eye, axis=1)
    else:
        want = np.arctan2(lim["centres"][:, 0] - eye[0], lim["centres"][:, 2] - eye[2])
        key = np.abs((want - psi + np.pi) % (2.0 * np.pi) - np.pi)
    order = np.argsort(key)
    k = min(TARGET_NEAREST, len(order))
    return lim["centres"][int(order[min(k - 1, int(rng.uniform() * k))])]


def _off_view(tgt: np.ndarray, eye: np.ndarray, psi: float) -> bool:
    """True when the look-at target has left the cone of +-TARGET_CONE_DEG around the view (then the view retargets)."""
    want = math.atan2(tgt[0] - eye[0], tgt[2] - eye[2])
    return abs(_wrap(want - psi)) > math.radians(TARGET_CONE_DEG)


def _face(rng: SeededStream, lim: Dict[str, Any], eye: np.ndarray) -> float:
    """A seeded view direction at a jump: towards one of the nearest objects."""
    c = _target(rng, lim, eye, None)
    return math.atan2(c[0] - eye[0], c[2] - eye[2])


def run_block(actions: Sequence[str], state: Dict[str, Any], rng: SeededStream, lim: Dict[str, Any],
              rates: Dict[str, float], frame0: int) -> Tuple[List[Tuple[np.ndarray, float]], Dict[str, Any], bool]:
    """Frames of one block from the state. Returns (frames, the new state, every frame inside the limits)."""
    R = lim["R"]
    eye = state["eye"].copy()
    psi = state["psi"]
    wp = state.get("wp")
    tgt = state.get("tgt")
    out: List[Tuple[np.ndarray, float]] = []
    ok = True
    for k, a in enumerate(actions):
        fr = frame0 + k
        if a == "teleport":
            eye, _ = teleport(rng, lim)
            psi = _face(rng, lim, eye)
            wp = None
            tgt = None  # retarget at once after a jump
            ok = ok and frame_ok(eye, lim, FREE_JUMP_FRAC)
        else:
            speed = rates["speed"] * R
            if speed > 0.0:
                if wp is None or np.linalg.norm(wp - eye) <= speed:
                    wp = band_point(rng, lim, CLEARANCE_FRAC) if rates.get("band") else free_point(rng, lim, CLEARANCE_FRAC, 2.0, 6.0)
                d = wp - eye
                eye = eye + d / np.linalg.norm(d) * min(speed, float(np.linalg.norm(d)))
            ok = ok and frame_ok(eye, lim, CLEARANCE_FRAC)
        if tgt is None or fr % TARGET_EVERY == 0 or _off_view(tgt, eye, psi):
            tgt = _target(rng, lim, eye, psi)
        if a != "teleport":
            want = math.atan2(tgt[0] - eye[0], tgt[2] - eye[2])
            step = rates[a] if a in rates else rates["turn"]
            psi = psi + max(-math.radians(step), min(math.radians(step), _wrap(want - psi)))
        out.append((eye.copy(), psi))
    return out, {"eye": eye, "psi": psi, "wp": wp, "tgt": tgt}, ok


def block_actions(kind: str, n: int) -> List[str]:
    if kind == "slow":
        return ["slow"] * n
    if kind == "turn":
        return ["turn"] * n
    if kind == "jump":
        return ["teleport" if k % JUMP_EVERY == 0 else "slow" for k in range(n)]
    if kind == "crawl":
        return ["crawl"] * n
    if kind == "fast":
        return ["teleport" if k % JUMP_EVERY == 0 else "fast" for k in range(n)]
    if kind == "inplace":
        return ["turn"] * n
    raise ValueError(f"unknown block kind {kind}")


def walk(blocks: Sequence[Tuple[str, int]], lim: Dict[str, Any], rng: SeededStream,
         rates: Dict[str, float]) -> Tuple[List[Tuple[np.ndarray, float]], Dict[str, Any]]:
    """Frames of a path made of blocks (kind, length). Frame 0 is always a teleport (the start)."""
    eye0, _ = teleport(rng, lim)
    state: Dict[str, Any] = {"eye": eye0, "psi": _face(rng, lim, eye0), "wp": None, "tgt": None}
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
        start = len(frames)
        out, new, ok = None, None, False
        for _ in range(MAX_BLOCK_TRIES):
            out, new, ok = run_block(actions, state, rng, lim, rates, start)
            if ok:
                break
        if not ok:
            fallbacks += 1
            actions = ["teleport"] + actions[1:]
            for _ in range(MAX_BLOCK_TRIES):
                out, new, ok = run_block(actions, state, rng, lim, rates, start)
                if ok:
                    break
            if not ok:
                raise ValueError("a block failed even after teleports: no room in this scene")
        teleport_frames += [start + k for k, a in enumerate(actions) if a == "teleport"]
        frames.extend(out)
        state = new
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
    if kind_set not in SET_RATES:
        raise ValueError(f"unknown path set {kind_set}")
    rng = SeededStream(seed)
    rates = SET_RATES[kind_set]
    if kind_set == "mix":
        blocks = mix_blocks(rng)
    elif kind_set == "slow":
        blocks = [("crawl", BLOCK)] * (FRAMES // BLOCK)
    elif kind_set == "fast":
        blocks = [("fast", JUMP_EVERY)] * (-(-FRAMES // JUMP_EVERY))
    else:
        blocks = [("inplace", FRAMES)]
    if kind_set == "inplace":
        # the eye stays at one free place near the objects; the view turns towards seeded targets at 1 degree per frame
        eye = band_point(rng, lim, FREE_JUMP_FRAC)
        state = {"eye": eye, "psi": rng.uniform(0.0, 2.0 * math.pi), "wp": None, "tgt": None}
        frames = []
        for k in range(FRAMES):
            if state["tgt"] is None or k % TARGET_EVERY == 0 or _off_view(state["tgt"], eye, state["psi"]):
                state["tgt"] = _target(rng, lim, eye, state["psi"])
            want = math.atan2(state["tgt"][0] - eye[0], state["tgt"][2] - eye[2])
            state["psi"] += max(-math.radians(1.0), min(math.radians(1.0), _wrap(want - state["psi"])))
            frames.append((eye.copy(), state["psi"]))
        info = {"blocks": [{"kind": "inplace", "start_frame": 0, "frames": FRAMES}], "fallbacks": 0, "teleport_frames": [0]}
    else:
        frames, info = walk(blocks, lim, rng, rates)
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


def in_view_share(centres: np.ndarray, radii: np.ndarray, eye: Sequence[float], psi: float) -> float:
    """Share of the objects whose bounding sphere meets the view frustum (45 degrees, aspect 1, near and far planes).
    A sphere meets a side plane when its signed distance to the plane is at most its radius (the test of the tool's
    box test, applied to spheres)."""
    f = fwd(psi)
    up = np.array([0.0, 1.0, 0.0])
    right = np.cross(f, up)
    right = right / np.linalg.norm(right)
    d = centres - np.asarray(eye, dtype=np.float64)
    z = d @ f
    a = math.radians(FOVY_DEG / 2.0)  # half angle: the horizontal and the vertical half angles are equal (aspect 1)
    ca, sa = math.cos(a), math.sin(a)
    normals = [ca * right - sa * f, -ca * right - sa * f, ca * up - sa * f, -ca * up - sa * f]
    inside = (z + radii >= NEAR) & (z - radii <= FAR)
    for n in normals:
        inside &= (d @ n) <= radii
    return float(inside.mean())


def path_view_shares(layout: Dict[str, Any], doc: Dict[str, Any]) -> Dict[str, Any]:
    """Per path set: the mean share of objects in view over all frames, and the share of frames with no object in view."""
    centres = np.array([o["sphere"]["centre"] for o in layout["objects"]], dtype=np.float64)
    radii = np.array([o["sphere"]["radius"] for o in layout["objects"]], dtype=np.float64)
    per_set: Dict[str, Dict[str, Any]] = {}
    for p in doc["paths"]:
        shares = []
        for row in p["frames"]:
            psi = math.atan2(row[3], row[5])
            shares.append(in_view_share(centres, radii, row[:3], psi))
        s = per_set.setdefault(p["set"], {"shares": [], "empty_frames": 0, "frames": 0})
        s["shares"].extend(shares)
        s["empty_frames"] += sum(1 for v in shares if v == 0.0)
        s["frames"] += len(shares)
    out = {}
    for name, s in per_set.items():
        mean = float(np.mean(s["shares"]))
        out[name] = {"mean_share_in_view": round(mean, 4), "empty_frame_share": round(s["empty_frames"] / s["frames"], 4)}
    return out


def check_view_shares(shares: Dict[str, Dict[str, Any]]) -> List[str]:
    """Problems against the owner's limits: mean share in view 25..70 %, empty frames at most 5 % of a set's frames."""
    problems = []
    for name, v in shares.items():
        if not SHARE_MIN <= v["mean_share_in_view"] <= SHARE_MAX:
            problems.append(f"{name}: mean share in view {v['mean_share_in_view']:.3f} outside 0.25..0.70")
        if v["empty_frame_share"] > MAX_EMPTY_FRAME_SHARE:
            problems.append(f"{name}: {v['empty_frame_share']:.3f} of frames see no object (limit 0.05)")
    return problems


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
        shares = path_view_shares(lay, doc)
        print(size, "problems", check_paths(doc, lay), "shares", shares, "limits", check_view_shares(shares))
