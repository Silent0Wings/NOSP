"""
Idea 132, rework 2026-11-16 (owner request): the per-frame path of the bucket table, pure functions only (numpy and the
standard library; no tool, no network, no GPU, no host file at import).

The per-frame path (the "served" arm; the C++ tool's `served:` arm runs the same rule, and its --self-check and the tests
below check the two on the same synthetic case):

    key  = idea 73's cell x band of the view (288 keys, O(1): a cube-face pick, two floors, one multiply-add)
    fine = the same face with 64 x 64 cells per side x band (the view cache's key, 73728 slots, O(1))
    state[key] == SURE                       -> path "table":    the bucket's resident mask row
    else cache[fine] filled                  -> path "cache":    the mask an earlier miss stored for this camera cell
    else miss_cost_ns <= budget_ns and a cache slot is free
                                             -> path "miss":     features, inference, walk; the mask is stored in cache[fine]
    else                                     -> path "fallback": the bucket's row (a superset: any-view-keeps), "late"
    A key without a row (entry -1) serves the constant row (the any-view mask of every training view) on the same rule.

The cache starts cold at every pass over the views (the tool resets it before each sweep), so a pass pays every miss once.
The miss decision reads no clock: it compares the MEASURED miss cost (the tool's own phase medians of the network arm,
plus the host's measured upload of one mask) with the per-frame budget, so the Python simulation that writes the served
masks for the host draw and the tool's timed run take the same path on every frame (checked: the tool writes its paths).

A bucket is SURE when its any-view mask is not worth replacing: the expected draw it wastes against the network's own
mask, slack_triangles x ns_per_triangle x reuse_frames, is at most the miss cost. slack_triangles is the mean, over the
bucket's warm-up and training samples, of the triangles the bucket mask keeps that the sample's own mask drops (a
calibration on build-time samples only, never on held-out views). A bucket with no sample is UNSURE (no evidence).

Random draws: none here (the bootstrap is bucket_answer_core.split_bootstrap_ci).
"""
from __future__ import annotations

import csv
import importlib.util
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

PLAYGROUND = Path(__file__).resolve().parents[2]
CELL_SOURCE = PLAYGROUND / "65_structure_bucket_table" / "scripts" / "table_core.py"
PER_SIDE = 4                       # idea 73's keying: 4 x 4 cells per cube face
FINE_PER_SIDE = 64                 # the view cache's camera cell
BANDS = 3
BAND_OF_SHELL = np.array([0, 1, 2, 2, 2, 2], np.int64)  # idea 73's band of a shell id (0 | 1 | 2-5)
SURE, UNSURE = 0, 1
PATHS = ("table", "cache", "miss", "fallback")
PHASES = ("features", "key", "lookup", "infer", "decode", "walk", "pack")
TREE_MAGIC = 0x31333254  # "T231" little endian: the tool's tree file

_cell_module = None


def _cells() -> Any:
    """Idea 65's table_core (cell_index), loaded by path under a private name. Nothing of it is edited."""
    global _cell_module
    if _cell_module is None:
        name = "idea65_table_core_serve"
        spec = importlib.util.spec_from_file_location(name, CELL_SOURCE)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {CELL_SOURCE}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        _cell_module = module
    return _cell_module


# -- keys ------------------------------------------------------------------------------------------------------------------

def band_of(shell: Any) -> np.ndarray:
    s = np.asarray(shell, np.int64).reshape(-1)
    if s.size and (s.min() < 0 or s.max() > 5):
        raise ValueError("shell ids must be 0..5")
    return BAND_OF_SHELL[s]


def fine_keys(direction: Any, shell: Any, per_side: int = FINE_PER_SIDE) -> np.ndarray:
    """(V,) view-cache key: idea 65's cell_index at `per_side` cells per face side, x 3 bands + band."""
    d = np.asarray(direction, np.float64).reshape(-1, 3)
    cell = np.asarray(_cells().cell_index(d, int(per_side)), np.int64)
    return cell * BANDS + band_of(shell)


def fine_key_count(per_side: int = FINE_PER_SIDE) -> int:
    return 6 * int(per_side) * int(per_side) * BANDS


# -- warm-up samples (build time: the network runs on these, batched, never on held-out views) ------------------------------

def warmup_directions(per_side: int = PER_SIDE, samples: int = 4) -> Tuple[np.ndarray, np.ndarray]:
    """(N, 3) unit directions on a samples x samples grid inside every cube cell, and (N,) their cell (idea 65's order:
    (axis * 2 + negative) * per_side^2 + u * per_side + v). N = 6 * per_side^2 * samples^2. Deterministic."""
    if per_side < 1 or samples < 1:
        raise ValueError("per_side and samples must be >= 1")
    dirs: List[np.ndarray] = []
    cells: List[int] = []
    for axis in range(3):
        for negative in (0, 1):
            u_axis, v_axis = (axis + 1) % 3, (axis + 2) % 3
            for u in range(per_side):
                for v in range(per_side):
                    cell = (axis * 2 + negative) * per_side * per_side + u * per_side + v
                    for i in range(samples):
                        for j in range(samples):
                            p = np.zeros(3, np.float64)
                            p[axis] = -1.0 if negative else 1.0
                            p[u_axis] = -1.0 + 2.0 * (u + (i + 0.5) / samples) / per_side
                            p[v_axis] = -1.0 + 2.0 * (v + (j + 0.5) / samples) / per_side
                            dirs.append(p / np.linalg.norm(p))
                            cells.append(cell)
    return np.asarray(dirs, np.float64), np.asarray(cells, np.int64)


def warmup_cameras(rig: Any, distances: Sequence[float], per_side: int = PER_SIDE,
                   samples: int = 4) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Warm-up camera positions: every warm-up direction at every host distance. Returns (cameras (M,3), directions (M,3),
    shell ids (M,), the index of the distance, 0..len-1). The host's distances are its band list (idea 100: 2, 4, 8 x the
    unit radius -> bands 0, 1, 2)."""
    d = np.asarray(distances, np.float64).reshape(-1)
    if d.size < 1 or d.size > 6 or not (np.isfinite(d).all() and (d > 0).all()):
        raise ValueError("distances must be 1..6 positive numbers")
    dirs, _ = warmup_directions(per_side, samples)
    rig3 = np.asarray(rig, np.float64).reshape(3)
    cams = np.concatenate([rig3[None, :] + dirs * float(r) for r in d])
    all_dirs = np.concatenate([dirs] * d.size)
    shells = np.repeat(np.arange(d.size, dtype=np.int64), dirs.shape[0])
    return cams, all_dirs, shells


# -- the tree and the walk (the tool's walk decode reads this file) ----------------------------------------------------------

def check_tree(left: Any, right: Any, group: Any, removable: Any) -> Tuple[np.ndarray, ...]:
    l, r, g = (np.asarray(a, np.int64).reshape(-1) for a in (left, right, group))
    rem = np.asarray(removable, bool).reshape(-1)
    n = l.size
    if n < 1 or r.size != n or g.size != n:
        raise ValueError("left, right and group must be (N,) with N >= 1")
    leaf = l < 0
    if not np.array_equal(leaf, r < 0):
        raise ValueError("a node has one child")
    ids = np.arange(n)
    if np.any(l[~leaf] <= ids[~leaf]) or np.any(r[~leaf] <= ids[~leaf]) or np.any(r[~leaf] >= n) or np.any(l[~leaf] >= n):
        raise ValueError("children must have larger ids than their parent (breadth-first)")
    if np.any(g[leaf] < 0) or np.any(g[~leaf] != -1):
        raise ValueError("a leaf needs a group >= 0 and an inner node group -1")
    groups = int(g[leaf].max()) + 1
    if rem.size != groups or np.unique(g[leaf]).size != groups:
        raise ValueError(f"removable has {rem.size} entries, the leaves cover {groups} groups once each")
    return l, r, g, rem


def write_tree_file(path: Any, left: Any, right: Any, group: Any, removable: Any) -> Path:
    """The tool's --tree file: int32 magic, int32 N, int32 G, int32 left[N], right[N], group[N], uint8 removable[G]."""
    l, r, g, rem = check_tree(left, right, group, removable)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    head = np.array([TREE_MAGIC, l.size, rem.size], np.int32)
    with open(out, "wb") as f:
        f.write(head.tobytes())
        f.write(np.concatenate([l, r, g]).astype(np.int32).tobytes())
        f.write(rem.astype(np.uint8).tobytes())
    return out


def read_tree_file(path: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    raw = Path(path).read_bytes()
    head = np.frombuffer(raw[:12], np.int32)
    if head.size != 3 or int(head[0]) != TREE_MAGIC:
        raise ValueError("not a tree file")
    n, groups = int(head[1]), int(head[2])
    if len(raw) != 12 + 12 * n + groups:
        raise ValueError("tree file size does not match its header")
    body = np.frombuffer(raw[12:12 + 12 * n], np.int32).astype(np.int64)
    rem = np.frombuffer(raw[12 + 12 * n:], np.uint8).astype(bool)
    l, r, g, rem = check_tree(body[:n], body[n:2 * n], body[2 * n:], rem)
    return l, r, g, rem


def walk_mask(prob: Any, tau: float, left: Any, right: Any, group: Any, removable: Any) -> np.ndarray:
    """The tool's walk decode for one view, written loop for loop as the C++ (and equal to idea 100's walk_batch, a test
    checks it): a tested node with p >= tau tests its children, a tested leaf with p >= tau keeps its group; the drawn mask
    is kept | ~removable (uint8, 1 = draw)."""
    p = np.asarray(prob, np.float64).reshape(-1)
    l, r, g, rem = check_tree(left, right, group, removable)
    if p.size != l.size:
        raise ValueError(f"prob has {p.size} entries, the tree {l.size} nodes")
    tested = np.zeros(l.size, bool)
    tested[0] = True
    kept = np.zeros(rem.size, bool)
    for k in range(l.size):
        if not tested[k] or not p[k] >= float(tau):
            continue
        if l[k] < 0:
            kept[g[k]] = True
        else:
            tested[l[k]] = True
            tested[r[k]] = True
    return (kept | ~rem).astype(np.uint8)


def group_triangles(left: Any, group: Any, node_triangles: Any) -> np.ndarray:
    """(G,) triangles of each group: a leaf's node triangle count is its group's."""
    l = np.asarray(left, np.int64).reshape(-1)
    g = np.asarray(group, np.int64).reshape(-1)
    t = np.asarray(node_triangles, np.int64).reshape(-1)
    leaf = l < 0
    out = np.zeros(int(g[leaf].max()) + 1, np.int64)
    out[g[leaf]] = t[leaf]
    return out


# -- calibration: which buckets are worth a miss --------------------------------------------------------------------------

def bucket_slack(answers: Any, sample_keys: Any, sample_keep: Any, tri: Any) -> Tuple[np.ndarray, np.ndarray]:
    """Per bucket: (mean over its samples of the triangles the bucket mask keeps beyond the sample's own mask, sample
    count). NaN slack for a bucket with no sample. answers (K, G), sample_keys (S,), sample_keep (S, G), tri (G,)."""
    a = np.asarray(answers, np.int64)
    keys = np.asarray(sample_keys, np.int64).reshape(-1)
    keep = np.asarray(sample_keep, np.int64)
    w = np.asarray(tri, np.float64).reshape(-1)
    if a.ndim != 2 or keep.ndim != 2 or a.shape[1] != keep.shape[1] or w.size != a.shape[1] or keys.size != keep.shape[0]:
        raise ValueError("answers (K,G), sample_keys (S,), sample_keep (S,G) and tri (G,) must agree")
    if keys.size and (keys.min() < 0 or keys.max() >= a.shape[0]):
        raise ValueError("a sample key is outside the table")
    bucket_tri = a.astype(np.float64) @ w
    own_tri = keep.astype(np.float64) @ w
    extra = bucket_tri[keys] - own_tri
    count = np.bincount(keys, minlength=a.shape[0]).astype(np.int64)
    total = np.bincount(keys, weights=extra, minlength=a.shape[0])
    slack = np.full(a.shape[0], np.nan)
    has = count > 0
    slack[has] = total[has] / count[has]
    return slack, count


def bucket_states(slack_tri: Any, ns_per_triangle: float, miss_cost_ns: float, reuse_frames: float = 1.0) -> np.ndarray:
    """(K,) uint8: SURE (0) when slack x ns_per_triangle x reuse_frames <= miss_cost_ns, else UNSURE (1); a NaN slack (no
    sample) is UNSURE. The calibrated confidence threshold is the slack at which one miss pays for itself:
    miss_cost_ns / (ns_per_triangle x reuse_frames) triangles."""
    s = np.asarray(slack_tri, np.float64).reshape(-1)
    for name, v in (("ns_per_triangle", ns_per_triangle), ("miss_cost_ns", miss_cost_ns), ("reuse_frames", reuse_frames)):
        if not (math.isfinite(float(v)) and float(v) > 0.0):
            raise ValueError(f"{name} must be a positive number, got {v!r}")
    threshold = float(miss_cost_ns) / (float(ns_per_triangle) * float(reuse_frames))
    out = np.full(s.size, UNSURE, np.uint8)
    out[np.isfinite(s) & (s <= threshold)] = SURE
    return out


def slack_threshold(ns_per_triangle: float, miss_cost_ns: float, reuse_frames: float = 1.0) -> float:
    return float(miss_cost_ns) / (float(ns_per_triangle) * float(reuse_frames))


def state_entries(states: Any) -> np.ndarray:
    """The tool's --state file entries: the bucket states, then SURE for the constant row (the fallback is never a miss)."""
    s = np.asarray(states, np.int64).reshape(-1)
    if s.size and not np.isin(s, (SURE, UNSURE)).all():
        raise ValueError("states must be 0 (sure) or 1 (unsure)")
    return np.concatenate([s, [SURE]])


# -- the per-frame rule (the same as the tool's served arm) -----------------------------------------------------------------

def serve_policy(keys: Any, fine: Any, entries: Any, states: Any, rows: Any, miss_masks: Any, miss_cost_ns: float,
                 budget_ns: float, cache_rows: int) -> Tuple[np.ndarray, List[str]]:
    """Frames in order, cold cache. keys (V,) bucket keys 0..K-2; fine (V,) view-cache keys; entries (K,) row of each key
    (-1 = none: the last entry, the constant row); states (K,) SURE/UNSURE per key; rows (R, G) the resident mask rows;
    miss_masks (V, G) the mask a miss would compute for that frame (the network's walk). Returns (served (V, G) uint8,
    path per frame)."""
    k = np.asarray(keys, np.int64).reshape(-1)
    f = np.asarray(fine, np.int64).reshape(-1)
    e = np.asarray(entries, np.int64).reshape(-1)
    st = np.asarray(states, np.int64).reshape(-1)
    r = np.asarray(rows, np.uint8)
    m = np.asarray(miss_masks, np.uint8)
    if f.shape != k.shape or m.ndim != 2 or m.shape[0] != k.size or r.ndim != 2 or r.shape[1] != m.shape[1]:
        raise ValueError("keys, fine, miss_masks and rows disagree")
    if st.shape != e.shape or e[-1] < 0 or e.max() >= r.shape[0]:
        raise ValueError("entries and states must be (K,) with the constant row last and rows for every entry")
    if k.size and (k.min() < 0 or k.max() >= e.size - 1):
        raise ValueError("a key is outside the table")
    cache: Dict[int, int] = {}
    pool: List[np.ndarray] = []
    served = np.zeros_like(m)
    paths: List[str] = []
    for v in range(k.size):
        row = int(e[k[v]]) if e[k[v]] >= 0 else int(e[-1])
        if st[k[v]] == SURE:
            served[v], path = r[row], "table"
        elif int(f[v]) in cache:
            served[v], path = pool[cache[int(f[v])]], "cache"
        elif float(miss_cost_ns) <= float(budget_ns) and len(pool) < int(cache_rows):
            cache[int(f[v])] = len(pool)
            pool.append(m[v].copy())
            served[v], path = m[v], "miss"
        else:
            served[v], path = r[row], "fallback"
        paths.append(path)
    return served, paths


def path_shares(paths: Sequence[str]) -> Dict[str, float]:
    """Share of frames per path (every path named, 0 when unused)."""
    n = len(paths)
    if n == 0:
        raise ValueError("no frames")
    bad = sorted(set(paths) - set(PATHS))
    if bad:
        raise ValueError(f"unknown paths {bad}")
    return {p: sum(1 for x in paths if x == p) / n for p in PATHS}


def decision_ns_per_view(paths: Sequence[str], hit_ns: float, miss_cost_ns: float) -> np.ndarray:
    """Counted per-frame decision time: every frame pays the lookup (the table arm's measured per-frame time); a miss
    frame also pays the measured miss cost."""
    out = np.full(len(paths), float(hit_ns), np.float64)
    out[[i for i, p in enumerate(paths) if p == "miss"]] += float(miss_cost_ns)
    return out


def miss_cost_ns(net_phases: Mapping[str, float], upload_ns: float) -> float:
    """A miss = the network arm's measured features + infer + walk + pack per frame (tool phase medians) + one mask
    upload (the host tool's measured upload of one entry). A missing phase counts 0, a missing infer is an error."""
    if "infer" not in net_phases or not math.isfinite(float(net_phases["infer"])):
        raise ValueError("the network arm has no measured infer phase")
    total = sum(float(net_phases.get(p, 0.0)) for p in ("features", "infer", "decode", "walk", "pack"))
    return total + max(0.0, float(upload_ns))


# -- the tool's files ------------------------------------------------------------------------------------------------------

def read_phases(path: Any) -> Dict[str, Dict[str, float]]:
    """<prefix>_phases.csv: arm,phase,blocks,median_ns_per_frame,mean_ns_per_frame,total_ns -> {arm: {phase: median}}."""
    out: Dict[str, Dict[str, float]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(line for line in f if not line.startswith("#"))
        need = {"arm", "phase", "blocks", "median_ns_per_frame", "mean_ns_per_frame", "total_ns"}
        if not need.issubset(set(reader.fieldnames or ())):
            raise ValueError(f"{path}: columns {reader.fieldnames}, need {sorted(need)}")
        for row in reader:
            if row["phase"] not in PHASES:
                raise ValueError(f"{path}: unknown phase {row['phase']!r}")
            v = float(row["median_ns_per_frame"])
            if not (math.isfinite(v) and v >= 0.0):
                raise ValueError(f"{path}: phase {row['phase']} of {row['arm']} is {v}")
            out.setdefault(row["arm"], {})[row["phase"]] = v
    return out


def read_summary(path: Any) -> Dict[str, Dict[str, Any]]:
    """<prefix>_summary.csv: arm,kind,threads,quant,rounds,median_ns,mean_ns,min_ns,max_ns -> {arm: row}."""
    out: Dict[str, Dict[str, Any]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(line for line in f if not line.startswith("#")):
            out[row["arm"]] = {"kind": row.get("kind", ""), "threads": int(row.get("threads", "0") or 0),
                               "quant": row.get("quant", "fp32"), "median_ns": float(row["median_ns"])}
    return out


def read_paths(path: Any) -> Dict[str, List[str]]:
    """<prefix>_paths.csv: arm,frame,path (one cold pass per served arm) -> {arm: paths in frame order}."""
    out: Dict[str, Dict[int, str]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(line for line in f if not line.startswith("#")):
            if row["path"] not in PATHS:
                raise ValueError(f"{path}: unknown path {row['path']!r}")
            out.setdefault(row["arm"], {})[int(row["frame"])] = row["path"]
    res: Dict[str, List[str]] = {}
    for arm, by in out.items():
        if sorted(by) != list(range(len(by))):
            raise ValueError(f"{path}: arm {arm} does not cover frames 0..{len(by) - 1}")
        res[arm] = [by[i] for i in range(len(by))]
    return res


def network_arms(threads: Sequence[int], int8: bool) -> List[Tuple[str, str]]:
    """The thread sweep's arms: (name, spec) for fp32 at every thread count, and int8 when its quality check passed."""
    out = [(f"net_t{int(t)}", f"every@{int(t)}") for t in threads]
    if int8:
        out += [(f"netq_t{int(t)}", f"every_q@{int(t)}") for t in threads]
    return out


def pick_network(summary: Mapping[str, Mapping[str, Any]], arms: Sequence[Tuple[str, str]]) -> Dict[str, Any]:
    """The fastest network arm of the sweep by median ns per frame (ties: fewer threads, then fp32). Returns
    {"arm", "spec", "threads", "quant", "median_ns", "all": {arm: median}}."""
    rows = []
    for name, spec in arms:
        if name not in summary:
            raise ValueError(f"the sweep has no arm {name}")
        threads = int(spec.split("@")[1])
        quant = "int8" if spec.startswith("every_q") else "fp32"
        rows.append((float(summary[name]["median_ns"]), threads, quant != "fp32", name, spec, quant))
    if not rows:
        raise ValueError("no network arm in the sweep")
    best = min(rows)
    return {"arm": best[3], "spec": best[4], "threads": best[1], "quant": best[5], "median_ns": best[0],
            "all": {r[3]: r[0] for r in rows}}


def twin_spec(spec: str) -> str:
    """The A/A twin of a network spec: every@T -> every_b@T, every_q@T -> every_qb@T (a second session, same settings)."""
    base, threads = spec.split("@")
    return {"every": "every_b", "every_q": "every_qb"}[base] + "@" + threads


# -- host draw facts (parsing only; the host files are read by export_masks) -------------------------------------------------

def ns_per_triangle(full_median_ns: Sequence[float], triangles: int) -> float:
    """Draw time per triangle of the full mesh on this GPU: median over views of the host's full arm / triangles."""
    v = np.asarray(full_median_ns, np.float64)
    if v.size == 0 or not (np.isfinite(v).all() and (v > 0).all()) or int(triangles) < 1:
        raise ValueError("need positive full-draw medians and a triangle count")
    return float(np.median(v)) / float(triangles)


def tier_of(mesh: str) -> str:
    """'T100k_1' -> 'T100k' (idea 95's tier names); a mesh without '_' is its own tier."""
    return mesh.split("_")[0]


def reduce_tiers(per_unit: Mapping[str, Mapping[str, float]], field: str) -> Dict[str, float]:
    """Unit keys 'net/mesh/seedS' -> per tier: each mesh's worst (largest) seed value, then the median over the tier's
    meshes (idea 100's / 136's reading). NaN when any value is missing."""
    meshes: Dict[str, List[float]] = {}
    for unit, row in per_unit.items():
        _, mesh, _ = unit.split("/")
        meshes.setdefault(mesh, []).append(float(row[field]))
    tiers: Dict[str, List[float]] = {}
    for mesh, vals in meshes.items():
        w = float("nan") if any(math.isnan(x) for x in vals) else max(vals)
        tiers.setdefault(tier_of(mesh), []).append(w)
    return {t: (float("nan") if any(math.isnan(x) for x in v) else float(np.median(v))) for t, v in sorted(tiers.items())}


def write_int32_entries(path: Any, entries: Any, in_key_count: int) -> Path:
    """int32 K, int32 in_key_count, then K int32 values (the keys-file layout; used for the --state file)."""
    e = np.asarray(entries, np.int64).reshape(-1)
    if e.size != int(in_key_count) + 1:
        raise ValueError(f"need in_key_count + 1 = {int(in_key_count) + 1} entries, got {e.size}")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.concatenate([np.array([e.size, int(in_key_count)], np.int32), e.astype(np.int32)]).tofile(out)
    return out


