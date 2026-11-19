"""
Idea 149 (owner design 2026-11-18): GPU-resident visibility. A network that answers visibility per mesh part, evaluated in
a compute shader, with caches on the GPU, against the three culls computed live on the GPU. Four variants as arms of one
tool. Numbers in, numbers out: numpy only at import; torch only inside the train_* and torch_* functions.
Plan: .ignore/implementation/plan_gpu_resident_visibility.md.

    GATE, DECLARED, GATE_SPEC     the declared gate (best of V1..V4 per tier) and its GateSpec, one row per tier
    frames_per_sample, best_variant   the timing setting (fast / middle / careful) and the best variant of a tier
    VARIANTS, arm_name, arm_specs the arms of a run and the tool's --arm values
    TIME_COLUMNS, read_time_csv   the tool's PREFIX_time.csv
    path_cost                     ns per frame of the whole camera path (cold pass + warm pass), the GPU part
    frame_cost                    ns per frame of a path: max(GPU, host submit) + host decide (idea 145's rule)
    zone_key, inside_ball, path_eyes, expected_net_runs   the cache keys and the camera path, as the tool computes them
    PART_DTYPE, read_parts        the tool's PREFIX_parts.bin
    features                      the network's 15 geometric inputs per (pose, part), as cull.comp computes them
    pack_weights, unpack_weights  the X149NET1 weights file (FP32)
    labels_for                    training targets and loss weights from the exact pixel counts and the exact tests
    train_visibility_net          one network on the GPU (playground/_shared/gpu_train.py)
    torch_logits                  the trained network's logits in torch (the round-trip reference of the shader)
    pct                           a ratio as "x % faster / slower"
"""
from __future__ import annotations

import csv
import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

GATE = ("DECLARED by the owner on 2026-11-18 (multiple choice): the verdict is on the BEST of the four variants V1, V2, V3 and "
        "V4. Best = the lowest worst-seed median frame-time ratio against the live baseline, per tier, chosen on the same data "
        "it is judged on (the other three are reported beside it, so the selection is visible). The verdict, for every size tier (T100k, "
        "T250k, T500k), on idea 96's 9 merged meshes and the held-out far cap views ideas 125 and 145 use, each view walked as "
        "a camera path (cold pass then warm pass), taking each mesh's worst of 3 seeds: the median over the tier's meshes of "
        "the pooled sum over views of the best variant's whole frame time (max(GPU timer query, host submit) + host decision time, the rule of "
        "idea 145 applied to every arm, every cost of the method inside the frame) is below the three live GPU culls (frustum, back-face cone and depth pyramid per part, one "
        "indirect multi-draw, the pyramid of the frame) AND below the plain whole-mesh draw, and the upper end of the 95 % "
        "bootstrap CI over whole directions (10000 resamples, seed 20261109, resampled jointly across the tier's meshes) is "
        "below 1 against each of the two baselines. Per tier, a pooled A/A control (the live baseline run twice) must be "
        "within the limits (ratio within 0.25 % of 1, CI half-width at most 0.5 %), else INCOMPLETE; also INCOMPLETE if the "
        "renderer is not the RTX 3080. Holes (visible parts a variant did not draw) are reported only, never pass or fail. "
        "The verdict names the best variant of each tier; a PASS where the best differs between tiers says so per tier.")
DECLARED = ("Gate declared 2026-11-18 by the owner (multiple choice: best of V1 to V4 on the same data it is judged on; "
            "plan_gpu_resident_visibility.md section 9)")

UNITS_EXPECTED = 3
VARIANTS: Tuple[str, ...] = ("v1", "v2", "v3", "v4")
NET_OF: Dict[str, str] = {"v1": "all", "v2": "all", "v3": "all", "v4": "occ"}
FIXED_ARMS: Tuple[str, ...] = ("whole", "live", "live_b")

# Timing settings: the frames inside one warm timer query (a sample). The cold pass is always one path (64 frames),
# because its caches start empty. The owner chose "fast" to start; "middle" only as the confirmation.
FRAMES_PER_SAMPLE: Dict[str, int] = {"fast": 64, "middle": 256, "careful": 512}


def frames_per_sample(cfg: Mapping[str, Any]) -> Tuple[str, int, int]:
    """(setting name, frames per warm sample, path cycles per warm query) from the config. ValueError for an unknown
    setting, or a sample that is not a whole number of path cycles."""
    name = str(cfg.get("frames_per_sample", "fast"))
    if name not in FRAMES_PER_SAMPLE:
        raise ValueError(f"frames_per_sample {name!r} is not one of {sorted(FRAMES_PER_SAMPLE)}")
    frames = int(cfg["frames"])
    sample = FRAMES_PER_SAMPLE[name]
    if sample % frames != 0:
        raise ValueError(f"{name}: {sample} frames per sample is not a whole number of {frames}-frame paths")
    return name, sample, sample // frames


def best_variant(medians: Mapping[str, float]) -> str:
    """The variant with the lowest worst-seed median ratio against the live baseline (ties: the first in VARIANTS).
    ValueError when a variant has no finite ratio: no best is chosen from missing numbers."""
    bad = [v for v in VARIANTS if v not in medians or not np.isfinite(float(medians[v]))]
    if bad:
        raise ValueError(f"no finite ratio for {bad}; no best variant can be chosen")
    return min(VARIANTS, key=lambda v: (float(medians[v]), VARIANTS.index(v)))


# The gate as declared: the best variant's median and CI upper end against the live baseline AND the whole mesh.
GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_live", "<", 1.0), Criterion("ci_upper_vs_live", "<", 1.0),
              Criterion("median_ratio_vs_whole", "<", 1.0), Criterion("ci_upper_vs_whole", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the three live GPU culls (the live arm, run twice for the A/A control) AND the plain whole-mesh draw, on the "
             "same camera paths, timed in the same rounds; the best variant of each tier is the one judged",
    notes="one row per size tier: the best variant (lowest worst-seed median ratio against live, on the same data), its "
          "median and CI upper end against live and against the whole mesh; percentile CI from resampling the shared cap "
          "direction ids jointly across the tier's meshes; the other variants and holes are reported, not gated")

TIME_COLUMNS: Tuple[str, ...] = (
    "view", "arm", "cold_ns", "warm_ns", "cold_min_ns", "warm_min_ns", "host_submit_ns", "host_decide_ns", "net_runs_cold",
    "net_runs_warm", "pyr_builds_cold", "pyr_builds_warm", "audited_frames", "kept_parts", "visible_parts", "visible_px",
    "holes_cold", "holes_warm", "hole_px_cold", "hole_px_warm", "false_keeps", "verify_model_false_culls",
    "verify_checked", "verify_stale_exact")
N_GEO = 15  # geometric inputs of the network; the per-part embedding follows
HOST_DECIDE_REPS = 16  # the tool's kDecideReps: timed repeats of a pass's host decisions (header check)


def arm_name(variant: str, seed: Any) -> str:
    return f"{variant}_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """Every arm of a timing run: the reference, the baseline twice (A/A), then the four variants per seed."""
    return [*FIXED_ARMS, *[arm_name(v, s) for s in seeds for v in VARIANTS]]


def arm_specs(seeds: Sequence[Any], weights: Mapping[str, Mapping[str, Any]]) -> List[str]:
    """The tool's --arm values. `weights[str(seed)][kind]` is the weights file of the 'all' or the 'occ' network."""
    out = ["whole=whole", "live=live", "live_b=live"]
    for s in seeds:
        for v in VARIANTS:
            out.append(f"{arm_name(v, s)}={v}:{weights[str(int(s))][NET_OF[v]]}")
    return out


def read_time_csv(path: Path) -> Tuple[Dict[str, str], Dict[str, Dict[str, str]], List[Dict[str, Any]]]:
    """(header, arms, rows) of PREFIX_time.csv. '# key=value' lines are the header; '# arm NAME k=v ...' lines describe
    the arms. ValueError when the columns are not TIME_COLUMNS or a row does not parse."""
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


def column(rows: Sequence[Mapping[str, Any]], arm: str, views: Sequence[int], key: str) -> np.ndarray:
    """float64 `key` of one arm on each view, in the order of `views`. ValueError when a view has no row of the arm."""
    by_view = {r["view"]: r[key] for r in rows if r["arm"] == arm}
    missing = [v for v in views if v not in by_view]
    if missing:
        raise ValueError(f"arm {arm!r} has no row for views {missing[:5]}")
    return np.asarray([by_view[v] for v in views], np.float64)


def path_cost(cold_ns: Any, warm_ns: Any, arm: str = "") -> np.ndarray:
    """ns per frame of the whole camera path of a view: the cold pass (caches empty) and the warm pass count equally, so
    the cost of filling a cache is in. ValueError on a shape mismatch or a time that is not finite and positive."""
    c = np.asarray(cold_ns, np.float64)
    w = np.asarray(warm_ns, np.float64)
    if c.shape != w.shape:
        raise ValueError(f"arm {arm!r}: cold {c.shape} and warm {w.shape} differ")
    total = 0.5 * (c + w)
    if not (np.isfinite(total).all() and (c > 0.0).all() and (w > 0.0).all()):
        raise ValueError(f"arm {arm!r}: a pass time is not finite and positive")
    return total


def frame_cost(cold_ns: Any, warm_ns: Any, submit_ns: Any, decide_ns: Any, arm: str = "") -> np.ndarray:
    """ns per frame of each view, the rule of idea 145 for every arm: max(GPU, host submit) + host decide. The GPU part
    is path_cost (cold and warm passes); the host parts are the per-frame host times of the same passes (the tool's
    host_submit_ns and host_decide_ns, cold and warm averaged the same way). ValueError on a shape mismatch, a
    negative or non-finite host time, or a frame cost that is not finite and positive."""
    gpu = path_cost(cold_ns, warm_ns, arm)
    s = np.asarray(submit_ns, np.float64)
    d = np.asarray(decide_ns, np.float64)
    if s.shape != gpu.shape or d.shape != gpu.shape:
        raise ValueError(f"arm {arm!r}: host times {s.shape}, {d.shape} and GPU {gpu.shape} differ")
    if not (np.isfinite(s).all() and (s >= 0.0).all() and np.isfinite(d).all() and (d >= 0.0).all()):
        raise ValueError(f"arm {arm!r}: a host time is not finite and >= 0")
    total = np.maximum(gpu, s) + d
    if not (np.isfinite(total).all() and (total > 0.0).all()):
        raise ValueError(f"arm {arm!r}: a frame cost is not finite and positive")
    return total


def pct(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = ours / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"


# -- cache keys and the camera path (mirrors of cpp/src/x149_math.hpp) ------------------------------------------------

def zone_key(eye: Any, rig: Any, unit: float, zone_deg: float, shells_per_octave: float) -> Tuple[int, int, int]:
    """(shell, band, cell) of a camera position: elevation band, azimuth cell (fewer cells near the poles) and distance
    shell. The tool packs the same three numbers into its 64-bit key."""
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


def path_offset_deg(k: int, n: int, amplitude: float) -> float:
    """Offset of frame k of an n-frame pass: 0 out to `amplitude` and back (a triangle wave)."""
    if n <= 1:
        return 0.0
    return float(amplitude * (1.0 - abs(2.0 * k / n - 1.0)))


def path_eyes(eye: Any, target: Any, up: Any, frames: int, amplitude: float) -> np.ndarray:
    """(frames, 3) camera positions of one view's path: the pose turned about its own up axis through the target."""
    e, t, u = (np.asarray(v, np.float64) for v in (eye, target, up))
    fwd = (t - e) / np.linalg.norm(t - e)
    right = np.cross(fwd, u)
    if np.linalg.norm(right) < 1e-6:
        right = np.cross(fwd, np.array([1.0, 0.0, 0.0]))
    right /= np.linalg.norm(right)
    axis = np.cross(right, fwd)
    out = np.empty((frames, 3))
    v = e - t
    for k in range(frames):
        a = np.radians(path_offset_deg(k, frames, amplitude))
        out[k] = t + v * np.cos(a) + np.cross(axis, v) * np.sin(a) + axis * (axis @ v) * (1.0 - np.cos(a))
    return out


def expected_net_runs(eyes: np.ndarray, rig: Any, unit: float, zone_deg: float, shells_per_octave: float) -> Dict[str, List[int]]:
    """Network runs of the cold and the warm pass over `eyes`, per variant, from the cache rules alone (no slot
    collisions assumed): v1 every frame, v2 on leaving the ball, v3 and v4 on a new cell."""
    n = len(eyes)
    out: Dict[str, List[int]] = {"v1": [n, n]}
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
            k = zone_key(e, rig, unit, zone_deg, shells_per_octave)
            if k not in seen:
                seen.add(k)
                cells[p] += 1
    out["v3"] = list(cells)
    out["v4"] = list(cells)
    return out


# -- parts, features, weights -----------------------------------------------------------------------------------------

PART_DTYPE = np.dtype([("sphere", np.float32, 4), ("cone", np.float32, 4), ("first", np.uint32), ("count", np.uint32),
                       ("sin_a", np.float32), ("pad", np.float32)])


def read_parts(path: Path) -> np.ndarray:
    """PREFIX_parts.bin: one 48-byte record per part (the layout of cull.comp's Part)."""
    return np.fromfile(path, PART_DTYPE)


def features(parts: np.ndarray, eye: Any, fwd: Any, rig: Any, unit: float) -> np.ndarray:
    """(parts, 15) float32: the geometric inputs of the network for one camera, exactly as cull.comp computes them."""
    c = parts["sphere"][:, :3].astype(np.float32)
    r = parts["sphere"][:, 3].astype(np.float32)
    axis = parts["cone"][:, :3].astype(np.float32)
    eye, fwd, rig = (np.asarray(v, np.float32) for v in (eye, fwd, rig))
    v = c - eye
    dist = np.maximum(np.linalg.norm(v, axis=1), 1e-12).astype(np.float32)
    direction = v / dist[:, None]
    ce = eye - rig
    cd = max(float(np.linalg.norm(ce)), 1e-12)
    x = np.empty((len(parts), N_GEO), np.float32)
    x[:, 0:3] = ce / cd
    x[:, 3] = np.log2(cd / unit) / 3.0
    x[:, 4] = (direction * axis).sum(1)
    x[:, 5] = np.maximum(parts["cone"][:, 3], -1.0)
    x[:, 6] = np.minimum(r / dist * 16.0, 4.0)
    x[:, 7:10] = (c - rig) / unit
    x[:, 10:13] = axis
    x[:, 13] = direction @ fwd
    x[:, 14] = (dist - cd) / unit
    return x


MAGIC = b"X149NET1"


def pack_weights(w1: Any, b1: Any, w2: Any, b2: Any, w3: Any, b3: Any, emb: Any, hide_threshold: float) -> bytes:
    """The X149NET1 file: magic, uint32 nIn, h1, h2, emb, parts, float32 hide threshold, then float32 W1 (h1 x nIn), b1,
    W2 (h2 x h1), b2, W3 (h2), b3, then the embedding (parts x emb). FP32, little endian."""
    w1, w2, emb = (np.asarray(a, np.float32) for a in (w1, w2, emb))
    h1, n_in = w1.shape
    h2 = w2.shape[0]
    parts, e = emb.shape
    if n_in != N_GEO + e or w2.shape[1] != h1 or np.asarray(w3).size != h2 or np.asarray(b3).size != 1:
        raise ValueError("layer shapes do not chain")
    if not 0.0 < hide_threshold < 1.0:
        raise ValueError("hide threshold must be in (0, 1)")
    body = np.concatenate([w1.reshape(-1), np.asarray(b1, np.float32).reshape(-1), w2.reshape(-1),
                           np.asarray(b2, np.float32).reshape(-1), np.asarray(w3, np.float32).reshape(-1),
                           np.asarray(b3, np.float32).reshape(-1), emb.reshape(-1)]).astype("<f4")
    if not np.isfinite(body).all():
        raise ValueError("a weight is not finite")
    return MAGIC + struct.pack("<5If", n_in, h1, h2, e, parts, float(hide_threshold)) + body.tobytes()


def unpack_weights(blob: bytes) -> Dict[str, Any]:
    if blob[:8] != MAGIC:
        raise ValueError("not an X149NET1 file")
    n_in, h1, h2, e, parts, thr = struct.unpack("<5If", blob[8:32])
    body = np.frombuffer(blob, "<f4", offset=32)
    sizes = [h1 * n_in, h1, h2 * h1, h2, h2, 1, parts * e]
    if body.size != sum(sizes):
        raise ValueError("size does not match the header")
    cuts = np.cumsum([0, *sizes])
    a = [body[cuts[i]:cuts[i + 1]] for i in range(7)]
    return {"w1": a[0].reshape(h1, n_in), "b1": a[1], "w2": a[2].reshape(h2, h1), "b2": a[3], "w3": a[4], "b3": a[5],
            "emb": a[6].reshape(parts, e), "hide_threshold": thr}


def numpy_logits(net: Mapping[str, Any], geo: np.ndarray) -> np.ndarray:
    """The network on (parts, 15) geometric features, float32 numpy (tests and small checks)."""
    x = np.concatenate([geo.astype(np.float32), net["emb"]], axis=1)
    h = np.maximum(x @ net["w1"].T + net["b1"], 0.0)
    h = np.maximum(h @ net["w2"].T + net["b2"], 0.0)
    return (h @ net["w3"] + net["b3"][0]).astype(np.float32)


def labels_for(kind: str, counts: np.ndarray, flags: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(target, weight) per (pose, part) from the exact pixel counts and the exact test flags (1 frustum pass, 2 back-face
    pass). 'all': target = the part has pixels, every row counts. 'occ' (V4): the same target, but rows the exact frustum
    or back-face test already removes get weight 0, because V4 never asks the network about them."""
    target = (np.asarray(counts) > 0).astype(np.float32)
    if kind == "all":
        return target, np.ones_like(target)
    if kind == "occ":
        return target, ((np.asarray(flags) & 3) == 3).astype(np.float32)
    raise ValueError(f"unknown network kind {kind!r}")


def train_visibility_net(parts: np.ndarray, eyes: np.ndarray, fwds: np.ndarray, target: np.ndarray, weight: np.ndarray,
                         rig: Any, unit: float, *, seed: int, hidden: Sequence[int], emb: int, epochs: int,
                         poses_per_step: int, lr: float, wrong_hidden_weight: float, held_fraction: float,
                         max_wrong_share: float) -> Dict[str, Any]:
    """One network on the GPU. Rows are (pose, part); a step takes `poses_per_step` poses with all their parts. Loss: BCE
    on 'visible' with a visible row weighted `wrong_hidden_weight` times (a wrong 'hidden' is the dear error). The last
    `held_fraction` of a seeded shuffle of the poses is held out; the weights of the lowest held loss are kept.
    The hide cut is CALIBRATED after training on the held training poses (never on the gate's views): the cut hides
    as many parts as possible while at most `max_wrong_share` of the visible part-views are hidden. The 'trained'
    flag says whether the held loss beat the constant base-rate loss.
    Returns {"blob": X149NET1 bytes (with the calibrated threshold), "record": device, seconds, calibration, ...}."""
    import torch
    import gpu_train  # type: ignore

    dev = gpu_train.resolve_device()
    device = torch.device(dev["device"])
    if len(hidden) != 2:
        raise ValueError("the shader network has exactly two hidden layers")
    t0 = time.perf_counter()
    with gpu_train.numeric_mode(device.type):
        gpu_train.train_seed_everything(int(seed))
        n_pose, n_part = target.shape
        geo = torch.from_numpy(np.stack([features(parts, eyes[i], fwds[i], rig, unit) for i in range(n_pose)])).to(device)
        y = torch.from_numpy(target).to(device)
        wt = torch.from_numpy(weight).to(device)
        mlp = gpu_train.build_mlp(N_GEO + emb, list(hidden), 1, device)
        table = torch.nn.Parameter(torch.zeros(n_part, emb, device=device).normal_(0.0, 0.1))
        opt = torch.optim.Adam([*mlp.parameters(), table], lr=lr)
        order = torch.randperm(n_pose, device=device)
        held_n = max(1, int(round(held_fraction * n_pose)))
        held, fit = order[:held_n], order[held_n:]
        if fit.numel() == 0:
            raise ValueError("no pose left to fit on")

        def loss_of(idx: Any) -> Any:
            x = torch.cat([geo[idx], table.unsqueeze(0).expand(idx.numel(), -1, -1)], dim=2)
            z = mlp(x).squeeze(-1)
            w = wt[idx] * (1.0 + (wrong_hidden_weight - 1.0) * y[idx])
            per = torch.nn.functional.binary_cross_entropy_with_logits(z, y[idx], reduction="none")
            return (per * w).sum() / w.sum().clamp_min(1.0)

        best, best_state, history = float("inf"), None, []
        for epoch in range(int(epochs)):
            perm = fit[torch.randperm(fit.numel(), device=device)]
            for s in range(0, perm.numel(), int(poses_per_step)):
                opt.zero_grad(set_to_none=True)
                loss = loss_of(perm[s:s + int(poses_per_step)])
                loss.backward()
                opt.step()
            with torch.no_grad():
                h = float(loss_of(held))
            history.append(h)
            if h < best:
                best = h
                best_state = ([p.detach().clone() for p in mlp.parameters()], table.detach().clone())
        assert best_state is not None
        w1, b1, w2, b2, w3, b3 = [p.cpu().numpy() for p in best_state[0]]
        emb_out = best_state[1].cpu().numpy()
        # The constant base-rate loss on the same held rows (the best constant, weighted like the training loss).
        fit_np, held_np = fit.cpu().numpy(), held.cpu().numpy()
        base_rate_loss, base_logit = base_rate_held_loss(target, weight, fit_np, held_np, wrong_hidden_weight)
        trained = bool(best < base_rate_loss)
        # The calibration: held training poses only, with the best weights, in numpy (the flow's guard uses the gate's views).
        net_np = {"w1": w1, "b1": b1, "w2": w2, "b2": b2, "w3": w3.reshape(-1), "b3": b3, "emb": emb_out}
        geo_held = geo[held].cpu().numpy()
        logits_held = np.stack([numpy_logits(net_np, geo_held[i]) for i in range(geo_held.shape[0])])
        if device.type == "cuda":
            torch.cuda.synchronize()
    seconds = time.perf_counter() - t0
    cal = calibrate_cut(logits_held, target[held_np] > 0.5, weight[held_np] > 0.0, max_wrong_share)
    blob = pack_weights(w1, b1, w2, b2, w3, b3, emb_out, cal["threshold"])
    record = {"device": dev["device"], "gpu": dev.get("device_name", ""), "seconds": round(seconds, 3),
              "seed": int(seed), "fit_poses": int(fit.numel()), "held_poses": int(held_n), "parts": int(n_part),
              "network_rows": int(fit.numel()) * int(n_part) * int(epochs), "best_held_loss": best,
              "base_rate_held_loss": base_rate_loss, "base_rate_logit": base_logit, "trained": trained,
              "held_loss_per_epoch": history, "precision": "fp32", "cpu_fallback": bool(dev.get("cpu_fallback", False)),
              "calibration": {**cal, "max_wrong_share": float(max_wrong_share), "poses": int(held_n)}}
    return {"blob": blob, "record": record}


def weighted_bce(z: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    """The training loss in numpy: BCE with logits, each row weighted, divided by the weight sum (at least 1)."""
    per = np.maximum(z, 0.0) - z * y + np.log1p(np.exp(-np.abs(z)))
    return float((per * w).sum() / max(float(w.sum()), 1.0))


def base_rate_held_loss(target: np.ndarray, weight: np.ndarray, fit: np.ndarray, held: np.ndarray,
                        wrong_hidden_weight: float) -> Tuple[float, float]:
    """(held loss of the best constant predictor fitted on the fit poses, its logit). A network that has not beaten this
    has learned nothing about the parts: 'not trained'."""
    yf = target[fit].astype(np.float64)
    wf = weight[fit].astype(np.float64) * (1.0 + (wrong_hidden_weight - 1.0) * yf)
    p = float(np.clip((wf * yf).sum() / max(wf.sum(), 1e-12), 1e-6, 1.0 - 1e-6))
    z0 = float(np.log(p / (1.0 - p)))
    yh = target[held].astype(np.float64)
    wh = weight[held].astype(np.float64) * (1.0 + (wrong_hidden_weight - 1.0) * yh)
    return weighted_bce(np.full_like(yh, z0), yh, wh), z0


def share_stats(logits: np.ndarray, visible: np.ndarray, asked: np.ndarray, cut: float) -> Dict[str, float]:
    """Hidden share of the asked rows and the wrongly hidden share (visible part-views hidden / visible asked rows)."""
    hidden = (np.asarray(logits, np.float64) < cut) & asked
    vis = np.asarray(visible, bool) & asked
    return {"hidden_share": float(hidden.sum() / max(int(asked.sum()), 1)),
            "wrong_hidden_share": float((hidden & vis).sum() / max(int(vis.sum()), 1)),
            "visible_asked": int(vis.sum()), "asked": int(asked.sum())}


def calibrate_cut(logits: np.ndarray, visible: np.ndarray, asked: np.ndarray, max_wrong_share: float) -> Dict[str, Any]:
    """The calibrated hide cut of one network on calibration poses. logits, visible, asked: (poses, parts). The cut is the
    logit of the (m+1)-th smallest visible logit, m = floor(max_wrong_share x visible asked rows): at most m visible rows
    fall below it, and no other cut hides more asked rows at that wrongly hidden share. Returns the threshold t (hide when
    P(visible) < t, the weights file's value), the cut it implies, and the shares on these poses."""
    if not 0.0 <= max_wrong_share < 1.0:
        raise ValueError("max_wrong_share must be in [0, 1)")
    z = np.asarray(logits, np.float64)[asked]
    v = np.asarray(visible, bool)[asked]
    n_vis = int(v.sum())
    if n_vis == 0:
        raise ValueError("no visible part-view on the calibration poses")
    m = int(np.floor(max_wrong_share * n_vis + 1e-9))
    if m >= n_vis:
        raise ValueError("the wrongly hidden target allows every visible part to be hidden")
    srt = np.sort(z[v])
    # Midway between the m-th and (m+1)-th smallest visible logit: the float32 threshold round trip cannot move a row
    # across the cut, and ties at the boundary are not hidden.
    lower = float(srt[m - 1]) if m > 0 else float(srt[0]) - 1.0
    cut0 = 0.5 * (lower + float(srt[m]))
    t = float(np.clip(np.float32(1.0 / (1.0 + np.exp(cut0))), 1e-6, 1.0 - 1e-6))
    cut = float(zcut(t))  # the cut the stored threshold gives (float32 round trip)
    stats = share_stats(logits, visible, asked, cut)
    return {"threshold": t, "cut": cut, "cut_logit_target": cut0, **stats}


def never_visible(train_visible: np.ndarray) -> np.ndarray:
    """(parts,) bool: the part was visible in none of the training poses (the per-part prior's hide list)."""
    return ~np.asarray(train_visible, bool).any(axis=0)


def prior_stats(never: np.ndarray, visible: np.ndarray, asked: np.ndarray) -> Dict[str, float]:
    """The trivial per-part rule on other poses (the held views): hide the parts in `never`. Its hidden and wrongly
    hidden shares, the same definitions as share_stats."""
    hide = np.broadcast_to(np.asarray(never, bool)[None, :], np.asarray(visible).shape) & asked
    vis = np.asarray(visible, bool) & asked
    return {"hidden_share": float(hide.sum() / max(int(asked.sum()), 1)),
            "wrong_hidden_share": float((hide & vis).sum() / max(int(vis.sum()), 1)),
            "never_visible_part_share": float(np.asarray(never, bool).mean())}


def torch_logits(blob: bytes, parts: np.ndarray, eyes: np.ndarray, fwds: np.ndarray, rig: Any, unit: float) -> np.ndarray:
    """(poses, parts) logits of a packed network, evaluated by torch on the training device: the reference the compute
    shader's output is compared with."""
    import torch
    import gpu_train  # type: ignore

    device = torch.device(gpu_train.resolve_device()["device"])
    net = unpack_weights(blob)
    t = {k: torch.from_numpy(np.array(v)).to(device) for k, v in net.items() if k != "hide_threshold"}
    out = []
    with torch.no_grad():
        for i in range(len(eyes)):
            x = torch.cat([torch.from_numpy(features(parts, eyes[i], fwds[i], rig, unit)).to(device), t["emb"]], dim=1)
            h = torch.relu(x @ t["w1"].T + t["b1"])
            h = torch.relu(h @ t["w2"].T + t["b2"])
            out.append((h @ t["w3"] + t["b3"][0]).cpu().numpy())
    return np.stack(out).astype(np.float32)


def zcut(hide_threshold: float) -> float:
    """The logit below which the network hides a part: logit(1 - threshold)."""
    return float(np.log((1.0 - hide_threshold) / hide_threshold))


def split_training_directions(count: int, cap_dirs: np.ndarray, margin_deg: float, dist_lo: float, dist_hi: float,
                              seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """(unit directions, distances) of `count` training cameras: uniform directions on the sphere that stay at least
    `margin_deg` away from every held-out direction of `cap_dirs` (unit vectors), log-uniform distances in
    [dist_lo, dist_hi]. Rule 9 keeps random draws in functions named split*: these pick where cameras stand, and every
    label is then measured there by the tool."""
    rng = np.random.default_rng(seed)
    cap = np.asarray(cap_dirs, np.float64)
    limit = np.cos(np.radians(margin_deg))
    dirs: List[np.ndarray] = []
    kept = 0
    while kept < count:
        d = rng.normal(size=(4 * count, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        ok = d[(d @ cap.T).max(axis=1) < limit]
        dirs.append(ok)
        kept += len(ok)
    directions = np.concatenate(dirs)[:count]
    distances = np.exp(rng.uniform(np.log(dist_lo), np.log(dist_hi), size=count))
    return directions, distances
