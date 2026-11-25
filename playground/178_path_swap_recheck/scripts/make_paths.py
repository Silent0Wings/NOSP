"""Idea 178: two extra camera paths whose views really differ, written in the pose CSV format that
`nosp_swap_scheduler write-path` writes and `--poses` reads.

  skim       a close pass along the surface, then far away: the camera circles 0.4 mesh radii above the bounding
             sphere while looking along the surface ahead of it, climbs out, and finishes on a far orbit at 8 radii.
  two_sides  stays in front of the mesh, crosses to the back, stays there, and returns.

The shapes are fixed by configs/recheck.json before any cost is read. The mesh frame (center, radius) is the
bounding box of the OBJ's vertices: center = box center, radius = half the box diagonal (the engine's rule).

    python make_paths.py --kind skim --obj external/3d/dragon_res1.obj.txt --frames 720 --out skim.csv
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

Vec = Tuple[float, float, float]
HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"
FOVY = 45.0
UP: Vec = (0.0, 1.0, 0.0)
KINDS = ("skim", "two_sides")
CONFIG = Path(__file__).resolve().parents[1] / "configs" / "recheck.json"


def mesh_frame(obj_path: Path) -> Tuple[Vec, float]:
    """(center, radius) of an OBJ: bounding box center and half its diagonal."""
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    count = 0
    with Path(obj_path).open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.startswith("v "):
                continue
            parts = line.split()
            if len(parts) < 4:
                raise ValueError(f"{obj_path}: malformed vertex line: {line.strip()!r}")
            for i in range(3):
                x = float(parts[i + 1])
                lo[i] = min(lo[i], x)
                hi[i] = max(hi[i], x)
            count += 1
    if count == 0:
        raise ValueError(f"{obj_path}: no vertices")
    center = tuple((lo[i] + hi[i]) / 2.0 for i in range(3))
    radius = 0.5 * math.sqrt(sum((hi[i] - lo[i]) ** 2 for i in range(3)))
    if not radius > 0.0:
        raise ValueError(f"{obj_path}: the bounding box is empty")
    return center, radius  # type: ignore[return-value]


def direction(azimuth_deg: float, elevation_deg: float) -> Vec:
    """Unit vector of the engine's orbit convention: azimuth 0 = +x, turning towards +z; elevation towards +y."""
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return (math.cos(el) * math.cos(az), math.sin(el), math.cos(el) * math.sin(az))


def _at(center: Vec, dist: float, d: Vec) -> Vec:
    return (center[0] + dist * d[0], center[1] + dist * d[1], center[2] + dist * d[2])


def _lerp(a: Vec, b: Vec, t: float) -> Vec:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _smooth(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def _phase_counts(frames: int, fractions: Sequence[float]) -> List[int]:
    """Whole frame counts per phase that add up to `frames` (the last phase takes the remainder)."""
    counts = [int(round(frames * f)) for f in fractions[:-1]]
    counts.append(frames - sum(counts))
    if min(counts) < 2:
        raise ValueError(f"{frames} frames are too few for phases {list(fractions)}")
    return counts


def skim_path(center: Vec, radius: float, frames: int, cfg: Mapping[str, Any]) -> List[Dict[str, Any]]:
    near, far = float(cfg["near_distance_radii"]), float(cfg["far_distance_radii"])
    el = float(cfg["elevation_deg"])
    az0, az1, az2 = (float(cfg[k]) for k in ("near_azimuth_start_deg", "near_azimuth_end_deg", "far_azimuth_end_deg"))
    ahead = float(cfg["look_ahead_deg"])
    n_near, n_climb, n_far = _phase_counts(frames, (cfg["near_fraction"], cfg["climb_fraction"],
                                                    1.0 - cfg["near_fraction"] - cfg["climb_fraction"]))
    poses: List[Dict[str, Any]] = []
    for i in range(n_near):                      # close pass, looking along the surface
        az = az0 + (az1 - az0) * i / n_near
        poses.append(_pose(_at(center, near * radius, direction(az, el)),
                           _at(center, radius, direction(az + ahead, el)), az, el))
    surface_target = _at(center, radius, direction(az1 + ahead, el))
    for i in range(n_climb):                     # climb out, turning to look at the mesh
        t = _smooth(i / n_climb)
        dist = near + (far - near) * t
        poses.append(_pose(_at(center, dist * radius, direction(az1, el)), _lerp(surface_target, center, t), az1, el))
    for i in range(n_far):                       # far orbit, looking at the center
        az = az1 + (az2 - az1) * i / (n_far - 1)
        poses.append(_pose(_at(center, far * radius, direction(az, el)), center, az, el))
    return _index(poses)


def two_sides_path(center: Vec, radius: float, frames: int, cfg: Mapping[str, Any]) -> List[Dict[str, Any]]:
    dist = float(cfg["distance_radii"]) * radius
    el = float(cfg["elevation_deg"])
    swing = float(cfg["swing_deg"])
    fr = cfg["fractions"]  # front, cross, back, return, front again
    counts = _phase_counts(frames, (fr["front"], fr["cross"], fr["back"], fr["return"],
                                    1.0 - fr["front"] - fr["cross"] - fr["back"] - fr["return"]))
    plan = (("dwell", 0.0), ("move", 0.0), ("dwell", 180.0), ("move", 180.0), ("dwell", 360.0))
    poses: List[Dict[str, Any]] = []
    for (kind, base), n in zip(plan, counts):
        for i in range(n):
            u = i / n
            az = base + (swing * math.sin(2.0 * math.pi * u) if kind == "dwell" else 180.0 * u)
            poses.append(_pose(_at(center, dist, direction(az, el)), center, az, el))
    return _index(poses)


def _pose(position: Vec, target: Vec, azimuth_deg: float, elevation_deg: float) -> Dict[str, Any]:
    return {"position": position, "target": target, "up": UP, "fovy": FOVY, "azimuth_deg": azimuth_deg % 360.0,
            "elevation_deg": elevation_deg, "radius": math.dist(position, target)}


def _index(poses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    for i, p in enumerate(poses):
        p["index"] = i
    return poses


def make_path(kind: str, center: Vec, radius: float, frames: int, config: Mapping[str, Any]) -> List[Dict[str, Any]]:
    if kind == "skim":
        return skim_path(center, radius, frames, config["made_paths"]["skim"])
    if kind == "two_sides":
        return two_sides_path(center, radius, frames, config["made_paths"]["two_sides"])
    raise ValueError(f"unknown path kind {kind!r}; this script makes {KINDS}")


def arc_steps(poses: Sequence[Mapping[str, Any]], radius: float) -> List[float]:
    """Arc of every frame step, by the segmentation's rule: |p_f - p_{f-1}| + radius * angle between the view
    directions. Used by the tests to show that no step is longer than one segment."""
    def view(p: Mapping[str, Any]) -> Vec:
        d = tuple(p["target"][i] - p["position"][i] for i in range(3))
        n = math.sqrt(sum(x * x for x in d))
        return tuple(x / n for x in d)  # type: ignore[return-value]
    steps = []
    for a, b in zip(poses, poses[1:]):
        dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(view(a), view(b)))))
        steps.append(math.dist(a["position"], b["position"]) + radius * math.acos(dot))
    return steps


def poses_csv(poses: Sequence[Mapping[str, Any]], comment: str) -> str:
    """The pose file text: a `# comment` line, the header, one row per pose, floats with 9 significant digits."""
    lines = [f"# {comment}", HEADER]
    for p in poses:
        nums = [*p["position"], *p["target"], *p["up"], p["fovy"], p["azimuth_deg"], p["elevation_deg"], p["radius"]]
        if not all(math.isfinite(x) for x in nums):
            raise ValueError(f"pose {p['index']} is not finite")
        lines.append(f"{p['index']}," + ",".join(f"{x:.9g}" for x in nums))
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 178: write the skim or the two_sides pose file")
    ap.add_argument("--kind", required=True, choices=KINDS)
    ap.add_argument("--obj", required=True, type=Path, help="the mesh (OBJ text)")
    ap.add_argument("--frames", required=True, type=int)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--config", type=Path, default=CONFIG)
    a = ap.parse_args(argv)
    config = json.loads(a.config.read_text(encoding="utf-8"))
    center, radius = mesh_frame(a.obj)
    poses = make_path(a.kind, center, radius, a.frames, config)
    comment = (f"kind={a.kind} mesh={a.obj.name} frames={len(poses)} made_by=playground/178_path_swap_recheck/"
               f"scripts/make_paths.py center={center[0]:.9g};{center[1]:.9g};{center[2]:.9g} radius={radius:.9g}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(poses_csv(poses, comment))
    print(f"wrote {len(poses)} poses ({a.kind}) to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
