"""
Idea 163 (measurement only): how the gain of idea 149's cached variants against the whole-mesh draw shrinks as the camera
moves faster and jumps. Numpy only. Pure rules: the camera paths, the path files the tool reads, the cache rules, the
cost arithmetic (idea 145's frame cost), the A/A control and the bootstrap ranges. Nothing here is a timing.

    AXIS / ARMS / TIME_COLUMNS      the tool's axis rule (cpp/src, Axes), the arms of a run, the tool's CSV columns
    setting_name, setting_list      the jump settings (speed deg/frame, teleport every N frames or none)
    camera_axis, rotate_about       the view's turn axis and the rotation, as the tool's own path does
    jump_direction, sweep_path      one view's path: a constant turn about the rig, jumps every N frames (seeded, SHA-256 draws)
    write_path_file, read_path_file the path file the tool reads ("pose,frame,ex,ey,ez"), exact to float32
    zone_key, inside_ball, expected_net_runs   the cache rules of 149 (V2 ball, V3 cell), for a cross-check
    read_time_csv, column           the tool's PREFIX_time.csv
    frame_cost, pct                 idea 145's frame cost: max(GPU, host submit) + host decide
    gain_pct, bootstrap_gain        gain of an arm against the whole mesh, in %, with a percentile range over views
    aa_ratio                        the A/A control: live run twice, pooled over the tier's meshes
    break_even_runs                 network runs per frame at which an arm costs as much as the whole mesh (linear fit)
"""
from __future__ import annotations

import csv
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ARMS: Tuple[str, ...] = ("whole", "live", "live_b", "v2", "v3")
VARIANT_ARMS: Tuple[str, ...] = ("v2", "v3")
TIME_COLUMNS: Tuple[str, ...] = (
    "view", "arm", "cold_ns", "warm_ns", "cold_min_ns", "warm_min_ns", "host_submit_ns", "host_decide_ns", "net_runs_cold",
    "net_runs_warm", "pyr_builds_cold", "pyr_builds_warm", "audited_frames", "kept_parts", "visible_parts", "visible_px",
    "holes_cold", "holes_warm", "hole_px_cold", "hole_px_warm", "false_keeps", "verify_model_false_culls",
    "verify_checked", "verify_stale_exact")
SAMPLE_COLUMNS: Tuple[str, ...] = ("view", "arm", "round", "cold_ns", "warm_ns", "position", "host_decide_ns", "host_submit_ns")
HOST_DECIDE_REPS = 16  # the tool's kDecideReps (header check)


def file_sha256(path: Path) -> str:
    """sha256 of a file, read in chunks (the pins of the config)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# -- the jump settings ----------------------------------------------------------------------------------------------

def setting_name(speed: float, teleport_every: Optional[int]) -> str:
    """'s0.125_nNone' or 's0.5_n16': the speed in degrees per frame and the teleport period (None = no teleport)."""
    return f"s{float(speed):g}_n{'None' if teleport_every is None else int(teleport_every)}"


def setting_list(cfg: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The settings of the config, in order. ValueError on a duplicate or a bad value."""
    out: List[Dict[str, Any]] = []
    for row in cfg["settings"]:
        speed = float(row["speed_deg"])
        n = row["teleport_every"]
        if speed <= 0.0:
            raise ValueError(f"speed {speed} must be above 0 degrees per frame")
        if n is not None and int(n) < 1:
            raise ValueError(f"teleport_every {n} must be at least 1 frame")
        rec = {"name": setting_name(speed, n), "speed_deg": speed,
               "teleport_every": None if n is None else int(n), "seeded": n is not None}
        out.append(rec)
    names = [s["name"] for s in out]
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate settings {names}")
    return out


def seeds_of(setting: Mapping[str, Any], seeds: Sequence[int], base: int) -> List[int]:
    """The path seeds a setting runs. A sweep with no teleport is the same path for every seed, so it runs once (base)."""
    return [int(s) for s in seeds] if setting["seeded"] else [int(base)]


# -- camera paths ----------------------------------------------------------------------------------------------------

def camera_axis(eye: Any, target: Any, up: Any) -> np.ndarray:
    """The turn axis of a view: the camera's own up, as the tool's Axes() computes it (right = norm(fwd x up),
    up = right x fwd). ValueError when the view has no direction."""
    e, t, u = (np.asarray(v, np.float64) for v in (eye, target, up))
    d = t - e
    if np.linalg.norm(d) < 1e-12:
        raise ValueError("eye and target coincide")
    fwd = d / np.linalg.norm(d)
    right = np.cross(fwd, u)
    if np.linalg.norm(right) < 1e-6:
        right = np.cross(fwd, np.array([1.0, 0.0, 0.0]))
    right /= np.linalg.norm(right)
    return np.cross(right, fwd)


def rotate_about(p: np.ndarray, pivot: np.ndarray, axis: np.ndarray, degrees: float) -> np.ndarray:
    """Rodrigues rotation of point p about an axis through pivot (the tool's RotateAbout)."""
    a = np.radians(degrees)
    v = p - pivot
    return pivot + v * np.cos(a) + np.cross(axis, v) * np.sin(a) + axis * (axis @ v) * (1.0 - np.cos(a))


def jump_direction(seed: int, pose_row: int, setting_index: int, jump: int) -> np.ndarray:
    """A unit vector uniform on the sphere, fixed by (seed, view, setting, jump number). Counter-based: each draw is the
    SHA-256 of its key, so the same path comes out on every run and on every numpy version. Archimedes' rule: z uniform
    in [-1, 1], azimuth uniform in [0, 2 pi)."""
    def uniform(i: int) -> float:
        raw = hashlib.sha256(f"{int(seed)}:{int(pose_row)}:{int(setting_index)}:{int(jump)}:{i}".encode("ascii")).digest()
        return (int.from_bytes(raw[:8], "big") + 0.5) / 2.0 ** 64
    z = 2.0 * uniform(0) - 1.0
    phi = 2.0 * np.pi * uniform(1)
    r = np.sqrt(max(0.0, 1.0 - z * z))
    return np.array([r * np.cos(phi), r * np.sin(phi), z])


def sweep_path(eye0: Any, rig: Any, axis: np.ndarray, speed: float, frames: int, teleport_every: Optional[int],
               key: Tuple[int, int, int]) -> np.ndarray:
    """(frames, 3) eyes of one view's path. Frame 0 is the view's own eye. Each later frame turns the previous eye about
    the rig's up axis by `speed` degrees (a constant turn, no reversal). At a frame k > 0 with k % teleport_every == 0 the
    eye jumps to a seeded direction from the rig, at the view's own distance from the rig; the turn goes on from there.
    `key` = (seed, view row, setting index) fixes every jump. No teleports when teleport_every is None. ValueError for
    frames < 1 or a bad period."""
    if frames < 1:
        raise ValueError("frames must be at least 1")
    if teleport_every is not None and int(teleport_every) < 1:
        raise ValueError("teleport_every must be at least 1")
    e0 = np.asarray(eye0, np.float64)
    rig_v = np.asarray(rig, np.float64)
    radius = float(np.linalg.norm(e0 - rig_v))
    out = np.empty((frames, 3))
    cur = e0.copy()
    out[0] = cur
    for k in range(1, frames):
        if teleport_every is not None and k % int(teleport_every) == 0:
            cur = rig_v + jump_direction(key[0], key[1], key[2], k // int(teleport_every)) * radius
        else:
            cur = rotate_about(cur, rig_v, axis, speed)
        out[k] = cur
    return out


def write_path_file(path: Path, paths: Mapping[int, np.ndarray], frames: int, header: str) -> None:
    """The tool's --path-file: '# ' header lines, then 'pose,frame,ex,ey,ez' for each view and frame, 9 digits (exact in
    float32). ValueError when a view does not have `frames` eyes."""
    lines = [f"# {header}"]
    for pose in sorted(paths):
        eyes = np.asarray(paths[pose], np.float64)
        if eyes.shape != (frames, 3):
            raise ValueError(f"pose {pose}: {eyes.shape}, expected {(frames, 3)}")
        for k in range(frames):
            x, y, z = (f"{float(v):.9g}" for v in eyes[k])
            lines.append(f"{pose},{k},{x},{y},{z}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_path_file(path: Path, frames: int) -> Dict[int, np.ndarray]:
    """The same file read back (for the flow's own checks). ValueError on a bad line, an out-of-order frame, or a view
    with the wrong number of frames."""
    out: Dict[int, List[List[float]]] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line.startswith("pose"):
            continue
        parts = line.split(",")
        if len(parts) != 5:
            raise ValueError(f"bad path line: {line!r}")
        pose, k = int(parts[0]), int(parts[1])
        eyes = out.setdefault(pose, [])
        if k != len(eyes):
            raise ValueError(f"pose {pose}: frame {k} out of order")
        eyes.append([float(parts[2]), float(parts[3]), float(parts[4])])
    for pose, eyes in out.items():
        if len(eyes) != frames:
            raise ValueError(f"pose {pose} has {len(eyes)} frames, expected {frames}")
    return {p: np.asarray(e, np.float64) for p, e in out.items()}


# -- the cache rules of idea 149 (cross-check only) ------------------------------------------------------------------

def zone_key(eye: Any, rig: Any, unit: float, zone_deg: float, shells_per_octave: float) -> Tuple[int, int, int]:
    """(shell, band, cell) of a camera position, as idea 149's tool keys its V3 table."""
    d = np.asarray(eye, np.float32) - np.asarray(rig, np.float32)
    dist = max(float(np.float32(np.sqrt(np.float32(d @ d)))), 1.0e-12)
    el = float(np.degrees(np.arcsin(np.clip(d[1] / dist, -1.0, 1.0))))
    az = float(np.degrees(np.arctan2(d[2], d[0])))
    if az < 0.0:
        az += 360.0
    bands = max(1, int(round(180.0 / zone_deg)))
    band = min(bands - 1, int((el + 90.0) / 180.0 * bands))
    mid = (band + 0.5) / bands * 180.0 - 90.0
    cells = max(1, int(round(360.0 * np.cos(np.radians(mid)) / zone_deg)))
    cell = min(cells - 1, int(az / 360.0 * cells))
    shell = int(np.floor(np.log2(dist / unit) * shells_per_octave))
    return shell, band, cell


def inside_ball(eye: Any, stored: Any, rig: Any, zone_deg: float, shells_per_octave: float) -> bool:
    """V2's validity ball: within zone_deg / 2 of the stored direction and within half a distance shell."""
    a = np.asarray(eye, np.float64) - np.asarray(rig, np.float64)
    b = np.asarray(stored, np.float64) - np.asarray(rig, np.float64)
    la, lb = max(np.linalg.norm(a), 1e-12), max(np.linalg.norm(b), 1e-12)
    ang = np.degrees(np.arccos(np.clip(a @ b / (la * lb), -1.0, 1.0)))
    return bool(ang <= 0.5 * zone_deg and abs(np.log2(la / lb)) <= 0.5 / shells_per_octave)


def expected_net_runs(eyes: np.ndarray, rig: Any, unit: float, zone_deg: float, shells_per_octave: float) -> Dict[str, List[int]]:
    """Network runs of the cold pass and the warm pass over `eyes`, from the cache rules alone (no slot collisions):
    [cold, warm] for v2 (leaving the ball) and v3 (a new cell). The warm pass repeats the same frames with the cache kept."""
    out: Dict[str, List[int]] = {}
    runs, stored = [0, 0], None
    for p in range(2):
        for e in eyes:
            if stored is None or not inside_ball(e, stored, rig, zone_deg, shells_per_octave):
                stored = e
                runs[p] += 1
    out["v2"] = runs
    seen: set = set()
    cells = [0, 0]
    for p in range(2):
        for e in eyes:
            key = zone_key(e, rig, unit, zone_deg, shells_per_octave)
            if key not in seen:
                seen.add(key)
                cells[p] += 1
    out["v3"] = list(cells)
    return out


# -- the tool's CSV and the cost arithmetic --------------------------------------------------------------------------

def read_time_csv(path: Path) -> Tuple[Dict[str, str], Dict[str, Dict[str, str]], List[Dict[str, Any]]]:
    """(header, arms, rows) of PREFIX_time.csv: '# key=value' header lines, '# arm NAME k=v' arm lines, then the rows.
    ValueError when the columns are not TIME_COLUMNS."""
    header: Dict[str, str] = {}
    arms: Dict[str, Dict[str, str]] = {}
    body: List[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("# arm "):
            parts = line[6:].split()
            arms[parts[0]] = dict(p.split("=", 1) for p in parts[1:])
        elif line.startswith("#"):
            key, _, value = line[1:].strip().partition("=")
            header[key] = value
        elif line.strip():
            body.append(line)
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != TIME_COLUMNS:
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not the expected ones")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        row: Dict[str, Any] = {"view": int(r["view"]), "arm": r["arm"]}
        for k in TIME_COLUMNS[2:]:
            row[k] = float(r[k])
        rows.append(row)
    return header, arms, rows


def read_samples_csv(path: Path) -> List[Dict[str, Any]]:
    """The per-round samples of PREFIX_samples.csv (one row per view, arm and timed round)."""
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != SAMPLE_COLUMNS:
            raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not the expected ones")
        out = []
        for r in reader:
            out.append({"view": int(r["view"]), "arm": r["arm"], "round": int(r["round"]), "cold_ns": float(r["cold_ns"]),
                        "warm_ns": float(r["warm_ns"]), "host_decide_ns": float(r["host_decide_ns"]),
                        "host_submit_ns": float(r["host_submit_ns"])})
        return out


def column(rows: Sequence[Mapping[str, Any]], arm: str, views: Sequence[int], key: str) -> np.ndarray:
    """float64 `key` of one arm on each view, in the order of `views`. ValueError when a view has no row of the arm."""
    by_view = {r["view"]: r[key] for r in rows if r["arm"] == arm}
    missing = [v for v in views if v not in by_view]
    if missing:
        raise ValueError(f"arm {arm!r} has no row for views {missing[:5]}")
    return np.asarray([by_view[v] for v in views], np.float64)


def frame_cost(cold_ns: Any, warm_ns: Any, submit_ns: Any, decide_ns: Any, arm: str = "") -> np.ndarray:
    """ns per frame of each view: the GPU part is the mean of the cold and warm passes (per frame), and the frame is
    max(GPU, host submit) + host decide (idea 145's rule, every arm the same). ValueError on bad shapes or values."""
    c = np.asarray(cold_ns, np.float64)
    w = np.asarray(warm_ns, np.float64)
    s = np.asarray(submit_ns, np.float64)
    d = np.asarray(decide_ns, np.float64)
    if not (c.shape == w.shape == s.shape == d.shape):
        raise ValueError(f"arm {arm!r}: shapes {c.shape}, {w.shape}, {s.shape}, {d.shape} differ")
    if not (np.isfinite(c).all() and np.isfinite(w).all() and (c > 0).all() and (w > 0).all()):
        raise ValueError(f"arm {arm!r}: a pass time is not finite and positive")
    if not (np.isfinite(s).all() and (s >= 0).all() and np.isfinite(d).all() and (d >= 0).all()):
        raise ValueError(f"arm {arm!r}: a host time is not finite and >= 0")
    total = np.maximum(0.5 * (c + w), s) + d
    if not (np.isfinite(total) & (total > 0)).all():
        raise ValueError(f"arm {arm!r}: a frame cost is not finite and positive")
    return total


def pct(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = ours / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"


def gain_pct(arm_cost: Any, whole_cost: Any) -> float:
    """Gain of an arm against the whole mesh, in % of the whole frame time (positive = faster). Pooled over the views:
    1 - sum(arm) / sum(whole). ValueError on empty or non-positive input."""
    a = np.asarray(arm_cost, np.float64)
    w = np.asarray(whole_cost, np.float64)
    if a.size == 0 or a.shape != w.shape or not (w.sum() > 0):
        raise ValueError("gain needs equal, non-empty arrays with a positive whole cost")
    return float(100.0 * (1.0 - a.sum() / w.sum()))


_MASK64 = (1 << 64) - 1


def _splitmix64(x: np.ndarray) -> np.ndarray:
    """SplitMix64 mixing of uint64 counters (wraps modulo 2**64): a fixed, seeded integer hash."""
    z = x + np.uint64(0x9E3779B97F4A7C15)
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return z ^ (z >> np.uint64(31))


def draw_indices(n: int, resamples: int, seed: int, stream: int) -> np.ndarray:
    """(resamples, n) indices into n views, fixed by (seed, stream): the bootstrap's resamples, counter-based (no
    generator state), so the same ranges come out on every run. ValueError for n < 1 or resamples < 1."""
    if n < 1 or resamples < 1:
        raise ValueError("bootstrap needs at least one view and one resample")
    key = np.uint64(((int(seed) * 1000003) + int(stream) * 7919 + 12345) & _MASK64)
    counter = np.arange(int(resamples) * int(n), dtype=np.uint64) + key
    return (_splitmix64(counter) % np.uint64(n)).astype(np.int64).reshape(int(resamples), int(n))


def bootstrap_gain(arm_cost: Any, whole_cost: Any, resamples: int, seed: int, level: float = 0.95) -> Tuple[float, float, float]:
    """(gain, low, high) in %: the percentile bootstrap over views (the same view drawn in both arrays)."""
    a = np.asarray(arm_cost, np.float64)
    w = np.asarray(whole_cost, np.float64)
    point = gain_pct(a, w)
    idx = draw_indices(a.size, resamples, seed, 0)
    draws = 100.0 * (1.0 - a[idx].sum(axis=1) / w[idx].sum(axis=1))
    lo, hi = np.percentile(draws, [50.0 * (1.0 - level), 100.0 - 50.0 * (1.0 - level)])
    return point, float(lo), float(hi)


def tier_gain(arm_by_mesh: Mapping[str, np.ndarray], whole_by_mesh: Mapping[str, np.ndarray], resamples: int, seed: int,
              level: float = 0.95) -> Tuple[float, float, float]:
    """Gain of a tier: the sums over its meshes of the mean frame cost (each mesh's views resampled on its own)."""
    meshes = sorted(arm_by_mesh)
    if sorted(whole_by_mesh) != meshes:
        raise ValueError("arm and whole meshes differ")
    a_sum = sum(float(np.mean(arm_by_mesh[m])) for m in meshes)
    w_sum = sum(float(np.mean(whole_by_mesh[m])) for m in meshes)
    point = 100.0 * (1.0 - a_sum / w_sum)
    da = np.zeros(int(resamples))
    dw = np.zeros(int(resamples))
    for k, m in enumerate(meshes):
        a = np.asarray(arm_by_mesh[m], np.float64)
        w = np.asarray(whole_by_mesh[m], np.float64)
        idx = draw_indices(a.size, resamples, seed, k + 1)
        da += a[idx].mean(axis=1)
        dw += w[idx].mean(axis=1)
    draws = 100.0 * (1.0 - da / dw)
    lo, hi = np.percentile(draws, [50.0 * (1.0 - level), 100.0 - 50.0 * (1.0 - level)])
    return point, float(lo), float(hi)


def aa_ratio(live_by_mesh: Mapping[str, np.ndarray], live_b_by_mesh: Mapping[str, np.ndarray], resamples: int, seed: int,
             level: float = 0.95) -> Tuple[float, float]:
    """(median ratio, half-width) of the A/A control of a tier: the live baseline run twice, pooled over the meshes. The
    half-width is half the percentile range of the bootstrap over views."""
    meshes = sorted(live_by_mesh)
    if sorted(live_b_by_mesh) != meshes:
        raise ValueError("A/A meshes differ")
    num = sum(float(np.mean(live_b_by_mesh[m])) for m in meshes)
    den = sum(float(np.mean(live_by_mesh[m])) for m in meshes)
    point = num / den
    dn = np.zeros(int(resamples))
    dd = np.zeros(int(resamples))
    for k, m in enumerate(meshes):
        a = np.asarray(live_b_by_mesh[m], np.float64)
        b = np.asarray(live_by_mesh[m], np.float64)
        idx = draw_indices(a.size, resamples, seed, 1000 + k)
        dn += a[idx].mean(axis=1)
        dd += b[idx].mean(axis=1)
    draws = dn / dd
    lo, hi = np.percentile(draws, [50.0 * (1.0 - level), 100.0 - 50.0 * (1.0 - level)])
    return float(point), 0.5 * float(hi - lo)


def break_even_runs(frame_us: Any, runs_per_frame: Any, whole_us: float) -> float:
    """Network runs per frame at which the arm costs as much as the whole mesh: a straight line through the (runs, frame
    time) points of the arm, solved for the whole frame time. nan when the line does not rise (no break-even)."""
    x = np.asarray(runs_per_frame, np.float64)
    y = np.asarray(frame_us, np.float64)
    if x.size < 2 or np.ptp(x) == 0.0:
        return float("nan")
    slope, intercept = np.polyfit(x, y, 1)
    if slope <= 0.0:
        return float("nan")
    return float((whole_us - intercept) / slope)


def percentiles(values: Any) -> Dict[str, float]:
    """p50, p95 and p99 of a list of samples (ValueError when empty)."""
    v = np.asarray(values, np.float64)
    if v.size == 0:
        raise ValueError("no samples")
    p50, p95, p99 = np.percentile(v, [50.0, 95.0, 99.0])
    return {"p50": float(p50), "p95": float(p95), "p99": float(p99)}


def run_arms(rows: Sequence[Mapping[str, Any]], views: Sequence[int], frames: int) -> Dict[str, Dict[str, Any]]:
    """Per arm of one timed run: the frame cost of every view (ns), the network runs per frame (cold and warm passes
    averaged), the hit rate (1 - runs per frame), the holes and visible parts, and the mean host times. ValueError when an
    arm has no row for a view."""
    out: Dict[str, Dict[str, Any]] = {}
    arms = sorted({r["arm"] for r in rows}, key=lambda a: ARMS.index(a) if a in ARMS else len(ARMS))
    for a in arms:
        cost = frame_cost(column(rows, a, views, "cold_ns"), column(rows, a, views, "warm_ns"),
                          column(rows, a, views, "host_submit_ns"), column(rows, a, views, "host_decide_ns"), a)
        runs = 0.5 * (column(rows, a, views, "net_runs_cold") + column(rows, a, views, "net_runs_warm")) / float(frames)
        holes = column(rows, a, views, "holes_cold") + column(rows, a, views, "holes_warm")
        vis = column(rows, a, views, "visible_parts")
        out[a] = {"cost_ns": cost, "runs_per_frame": runs, "hit_rate": 1.0 - runs, "holes": float(holes.sum()),
                  "visible": float(vis.sum()),
                  "decide_ns_mean": float(column(rows, a, views, "host_decide_ns").mean()),
                  "submit_ns_mean": float(column(rows, a, views, "host_submit_ns").mean())}
    return out


def speed_break_even(points: Sequence[Tuple[float, Optional[float]]]) -> Tuple[Optional[float], str]:
    """The speed (deg per frame) where a tier's gain crosses 0, from (speed, gain) points of the jump-free settings, by
    log-linear interpolation. Returns (value, note). value is None, with the reason in note, when there are fewer than
    two points or no sign change: that is a finding of the run, not a number."""
    pts = sorted((float(s), float(g)) for s, g in points if g is not None and np.isfinite(g))
    if len(pts) < 2:
        return None, f"{len(pts)} jump-free speed(s) in this run: a crossing needs two"
    for (s0, g0), (s1, g1) in zip(pts, pts[1:]):
        if (g0 >= 0.0) != (g1 >= 0.0):
            t = g0 / (g0 - g1)
            return float(2.0 ** (np.log2(s0) + t * (np.log2(s1) - np.log2(s0)))), "interpolated in log2 speed"
    return None, "no sign change between the speeds of this run"
