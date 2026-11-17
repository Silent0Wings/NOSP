"""
Idea 132: the bucket answer table, pure functions on measured per-view data. No tool, no network, no GPU, no file but the data.

A bucket is one key of idea 73's keying (a cube-map cell of the view direction x a distance band of the shell; mode
"cell_band" by default, 288 keys). Two answer kinds, one per host family:

  column  (idea 56, a selection) the bucket's answer is ONE candidate column: among the network's own answers on the bucket's
          TRAINING views, the one with the lowest mean measured cost over them. Scored by counted cost against the network.
  mask    (ideas 100 and 106, a keep mask over groups or light pairs) the bucket keeps a group or pair if ANY of its TRAINING
          views keeps it (any-view-keeps; no costs needed). Scored by holes: visible groups or pairs the bucket removed.

Held-out views never enter a fill. At frame time the camera's bucket is a lookup and its answer is served; no network runs.

Table contract (one .npz per network mesh and seed; arrays, one row per view):
    kind            ()       "column" or "mask"
    view            (V,)     view id
    direction       (V, 3)   unit view direction (idea 73's keying input)
    direction_id    (V,)     id of the held-out direction (the bootstrap resamples whole directions)
    shell           (V,)     shell id 0..5 (idea 73's distance band input; ideas 100 and 106 map their distances to 0..5)
    split           (V,)     "train" or "heldout" (the host's own split; held-out rows are scored only)
  column only:
    network_answer  (V,)     column the host network answered on that view (its every-frame answer)
    costs           (V, C)   measured task cost of every candidate column on every view (finite, >= 0; rejected = SAH)
  mask only:
    keep            (V, G)   the network's keep mask on that view (1 keep, 0 remove)
    visible         (V, G)   groups or pairs visible on that view (the holes are visible & ~kept)

Empty buckets (no training view) take the nearest filled bucket of the same band (idea 73's "nearest" rule), else the
constant answer (the best single column, or the any-view OR of the training masks).

Random draws: only inside functions named split_* (the bootstrap). The rule-9 lint allows split_* and train_* only.
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

PLAYGROUND = Path(__file__).resolve().parents[2]
KEYS_SOURCE = PLAYGROUND / "73_direction_distance_table" / "scripts" / "table_core.py"
KEY_MODE = "cell_band"
SPLITS = ("train", "heldout")
KINDS = ("column", "mask")
COMMON = ("kind", "view", "direction", "direction_id", "shell", "split")
KIND_REQUIRED = {"column": ("network_answer", "costs"), "mask": ("keep", "visible")}
COLUMN_BYTES = 4  # one int32 index per bucket

_keys_module = None


def keys_module() -> Any:
    """Idea 73's table_core, loaded by path under its own name (it reads idea 65's cell indexing lazily). Its name is
    not this module's name, so both stay importable."""
    global _keys_module
    if _keys_module is None:
        spec = importlib.util.spec_from_file_location("idea73_table_core", KEYS_SOURCE)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {KEYS_SOURCE}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # before exec: dataclasses look their module up by name
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        _keys_module = module
    return _keys_module


def n_keys(mode: str = KEY_MODE) -> int:
    return int(keys_module().key_count(mode))


# -- the table -------------------------------------------------------------------------------------------------------------

def check_table(table: Mapping[str, np.ndarray], name: str = "table") -> Dict[str, Any]:
    """Shapes, dtypes and values of one table; raises ValueError with the reason. Returns a canonical copy."""
    if "kind" not in table:
        raise ValueError(f"{name}: missing array 'kind'")
    kind = str(np.asarray(table["kind"]).reshape(-1)[0])
    if kind not in KINDS:
        raise ValueError(f"{name}: kind {kind!r}, expected one of {KINDS}")
    missing = [k for k in (*COMMON, *KIND_REQUIRED[kind]) if k not in table]
    if missing:
        raise ValueError(f"{name}: missing arrays {missing}")
    view = np.asarray(table["view"], np.int64)
    v = view.shape[0]
    direction = np.asarray(table["direction"], np.float64)
    direction_id = np.asarray(table["direction_id"], np.int64)
    shell = np.asarray(table["shell"], np.int64)
    split = np.asarray(table["split"]).astype(str)
    if v == 0:
        raise ValueError(f"{name}: no views")
    if direction.shape != (v, 3):
        raise ValueError(f"{name}: direction is {direction.shape}, expected {(v, 3)}")
    if direction_id.shape != (v,) or direction_id.min() < 0:
        raise ValueError(f"{name}: direction_id must be (V,) of ids >= 0")
    if shell.shape != (v,) or shell.min() < 0 or shell.max() > 5:
        raise ValueError(f"{name}: shell must be (V,) with ids 0..5")
    if split.shape != (v,) or not set(np.unique(split)).issubset(set(SPLITS)):
        raise ValueError(f"{name}: split must be (V,) of {SPLITS}")
    if not (np.any(split == "train") and np.any(split == "heldout")):
        raise ValueError(f"{name}: needs both training and held-out views")
    out: Dict[str, Any] = {"kind": np.array(kind), "view": view, "direction": direction, "direction_id": direction_id,
                           "shell": shell, "split": split}
    if kind == "column":
        answer = np.asarray(table["network_answer"], np.int64)
        costs = np.asarray(table["costs"], np.float64)
        if costs.ndim != 2 or costs.shape[0] != v or costs.shape[1] < 1:
            raise ValueError(f"{name}: costs is {costs.shape}, expected (V, C)")
        if not np.all(np.isfinite(costs)) or np.any(costs < 0):
            raise ValueError(f"{name}: costs must be finite and >= 0 (a rejected candidate is charged SAH by the export)")
        if answer.shape != (v,) or answer.min() < 0 or answer.max() >= costs.shape[1]:
            raise ValueError(f"{name}: network_answer must index the C columns of costs")
        out.update({"network_answer": answer, "costs": costs})
    else:
        keep = np.asarray(table["keep"], np.uint8)
        visible = np.asarray(table["visible"], np.uint8)
        if keep.ndim != 2 or keep.shape[0] != v or keep.shape[1] < 1 or keep.shape != visible.shape:
            raise ValueError(f"{name}: keep and visible must both be (V, G), got {keep.shape} and {visible.shape}")
        if not (set(np.unique(keep)).issubset({0, 1}) and set(np.unique(visible)).issubset({0, 1})):
            raise ValueError(f"{name}: keep and visible must be 0/1")
        out.update({"keep": keep, "visible": visible})
        out.update(_check_warmup(table, keep.shape[1], name))
    for scalar in ("tau", "seed", "train_seed"):
        if scalar in table:
            out[scalar] = np.asarray(table[scalar]).reshape(())
    return out


def _check_warmup(table: Mapping[str, np.ndarray], groups: int, name: str) -> Dict[str, Any]:
    """Optional mask arrays of the 2026-11-16 rework (idea 100 units): the warm-up samples (build-time network answers on
    a grid inside every cube cell at the host's distances: warm_direction (W,3), warm_shell (W,), warm_keep (W,G)) and
    group_triangles (G,). They are passed through checked; a table without them is still valid."""
    out: Dict[str, Any] = {}
    present = [k for k in ("warm_direction", "warm_shell", "warm_keep") if k in table]
    if present and len(present) != 3:
        raise ValueError(f"{name}: warm-up arrays come together, got only {present}")
    if present:
        wd = np.asarray(table["warm_direction"], np.float64)
        ws = np.asarray(table["warm_shell"], np.int64)
        wk = np.asarray(table["warm_keep"], np.uint8)
        w = wd.shape[0]
        if wd.shape != (w, 3) or ws.shape != (w,) or wk.shape != (w, groups) or w < 1:
            raise ValueError(f"{name}: warm-up arrays must be (W,3), (W,), (W,{groups}) with W >= 1")
        if ws.min() < 0 or ws.max() > 5 or not set(np.unique(wk)).issubset({0, 1}):
            raise ValueError(f"{name}: warm_shell must be 0..5 and warm_keep 0/1")
        out.update({"warm_direction": wd, "warm_shell": ws, "warm_keep": wk})
    if "group_triangles" in table:
        gt = np.asarray(table["group_triangles"], np.int64)
        if gt.shape != (groups,) or gt.min() < 0:
            raise ValueError(f"{name}: group_triangles must be ({groups},) and >= 0")
        out["group_triangles"] = gt
    return out


def read_table(path: Path) -> Dict[str, Any]:
    with np.load(path, allow_pickle=False) as z:
        raw = {k: z[k] for k in z.files}
    return check_table(raw, name=Path(path).name)


def table_kind(table: Mapping[str, Any]) -> str:
    return str(table["kind"])


def view_keys(table: Mapping[str, Any], mode: str = KEY_MODE) -> np.ndarray:
    """(V,) bucket key of each view: idea 73's key_of (cube cell of the direction x band of the shell)."""
    return np.asarray(keys_module().key_of(table["direction"], table["shell"], mode), np.int64)


def answer_bytes(table: Mapping[str, Any]) -> int:
    """Bytes of one bucket's answer: an int32 column index, or a packed keep mask of G bits."""
    if table_kind(table) == "column":
        return COLUMN_BYTES
    return int(math.ceil(table["keep"].shape[1] / 8))


# -- the fill (training views only) ----------------------------------------------------------------------------------------

def fill_columns(keys: np.ndarray, split: np.ndarray, network_answer: np.ndarray, costs: np.ndarray,
                 count: int) -> np.ndarray:
    """(count,) answer column of each bucket, from the TRAINING views only. Candidates are the network's answers on the
    bucket's training views; the answer is the one with the lowest mean cost over them (ties: the lower column). -1 for a
    bucket with no training view."""
    train = split == "train"
    answers = np.full(count, -1, np.int64)
    for k in range(count):
        rows = np.flatnonzero(train & (keys == k))
        if rows.size == 0:
            continue
        cand = np.unique(network_answer[rows])
        mean = costs[np.ix_(rows, cand)].mean(axis=0)
        answers[k] = int(cand[int(np.argmin(mean))])
    return answers


def fill_masks(keys: np.ndarray, split: np.ndarray, keep: np.ndarray, count: int,
               warm_keys: Optional[np.ndarray] = None, warm_keep: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Any-view-keeps: a bucket keeps group g if ANY of its TRAINING views keeps it, or (2026-11-16 rework, idea 100 units)
    any of its warm-up samples (the network's build-time answers on a grid inside the bucket's cell at the host's
    distances; never a held-out view). Returns (masks (count, G) uint8, filled (count,) bool); an empty bucket is not
    filled."""
    train = split == "train"
    masks = np.zeros((count, keep.shape[1]), np.uint8)
    filled = np.zeros(count, bool)
    for k in range(count):
        rows = np.flatnonzero(train & (keys == k))
        if rows.size == 0:
            continue
        masks[k] = keep[rows].max(axis=0)
        filled[k] = True
    if warm_keys is not None and warm_keep is not None:
        wk = np.asarray(warm_keys, np.int64).reshape(-1)
        wm = np.asarray(warm_keep, np.uint8)
        if wm.shape != (wk.size, keep.shape[1]):
            raise ValueError(f"warm_keep {wm.shape} must be ({wk.size}, {keep.shape[1]})")
        for k in np.unique(wk):
            masks[k] = np.maximum(masks[k], wm[wk == k].max(axis=0))
            filled[k] = True
    return masks, filled


def constant_column(split: np.ndarray, costs: np.ndarray) -> int:
    """The best single column over the training views (the single-global-answer ablation)."""
    rows = np.flatnonzero(split == "train")
    if rows.size == 0:
        raise ValueError("no training views")
    return int(np.argmin(costs[rows].mean(axis=0)))


def constant_mask(split: np.ndarray, keep: np.ndarray) -> np.ndarray:
    """The single global mask: any-view-keeps over every training view."""
    rows = np.flatnonzero(split == "train")
    if rows.size == 0:
        raise ValueError("no training views")
    return keep[rows].max(axis=0).astype(np.uint8)


def nearest_source(filled: np.ndarray, mode: str = KEY_MODE) -> np.ndarray:
    """For every bucket: itself if filled; else the filled bucket of the same band with the largest dot product of the cell
    centres (ties keep the smaller key); -1 if the band has no filled bucket."""
    mod = keys_module()
    cell_of, band_of = mod.key_cell_and_band(mode)
    centres = np.asarray(mod.cell_centres(), np.float64)
    src = np.full(filled.shape[0], -1, np.int64)
    for k in range(filled.shape[0]):
        if filled[k]:
            src[k] = k
            continue
        same = np.flatnonzero(filled & (band_of == band_of[k]))
        if same.size == 0:
            continue
        dots = centres[cell_of[same]] @ centres[cell_of[k]]
        src[k] = int(same[int(np.flatnonzero(dots == dots.max())[0])])
    return src


def fill_columns_full(answers: np.ndarray, constant: int, mode: str = KEY_MODE) -> Tuple[np.ndarray, np.ndarray]:
    """Empty buckets take the nearest same-band answer, else the constant. source: 0 own, 1 nearest, 2 constant."""
    filled = answers >= 0
    src = nearest_source(filled, mode)
    out = np.asarray(answers, np.int64).copy()
    source = np.zeros(out.shape[0], np.int64)
    for k in np.flatnonzero(~filled):
        if src[k] >= 0:
            out[k] = answers[src[k]]
            source[k] = 1
        else:
            out[k] = constant
            source[k] = 2
    return out, source


def fill_masks_full(masks: np.ndarray, filled: np.ndarray, constant: np.ndarray,
                    mode: str = KEY_MODE) -> Tuple[np.ndarray, np.ndarray]:
    src = nearest_source(filled, mode)
    out = masks.copy()
    source = np.zeros(out.shape[0], np.int64)
    for k in np.flatnonzero(~filled):
        if src[k] >= 0:
            out[k] = masks[src[k]]
            source[k] = 1
        else:
            out[k] = constant
            source[k] = 2
    return out, source


def degenerate(answers: np.ndarray) -> bool:
    """True when every bucket holds the same answer (column indices, or mask rows). Reported, not a FAIL: the table then is
    the single global answer."""
    if answers.ndim == 1:
        return int(np.unique(answers).size) <= 1
    return int(np.unique(answers, axis=0).shape[0]) <= 1


# -- lookup, scoring --------------------------------------------------------------------------------------------------------

def lookup(keys: np.ndarray, answers: np.ndarray) -> np.ndarray:
    """The frame-time path: one index per view, no network."""
    return answers[keys]


def score_columns(table: Mapping[str, Any], keys: np.ndarray, answers: np.ndarray, constant: int) -> Dict[str, np.ndarray]:
    h = np.flatnonzero(table["split"] == "heldout")
    costs = table["costs"]
    chosen = lookup(keys[h], answers)
    net = table["network_answer"][h]
    return {"chosen": chosen, "net_answer": net, "direction_id": table["direction_id"][h],
            "bucket": costs[h, chosen], "network": costs[h, net],
            "constant": costs[h, constant], "oracle": costs[h].min(axis=1)}


def score_masks(table: Mapping[str, Any], keys: np.ndarray, masks: np.ndarray, constant: np.ndarray) -> Dict[str, np.ndarray]:
    """Holes per held-out view: visible groups or pairs the answer removed (visible & not kept)."""
    h = np.flatnonzero(table["split"] == "heldout")
    vis = table["visible"][h].astype(bool)
    bucket = masks[keys[h]].astype(bool)
    net = table["keep"][h].astype(bool)
    const = np.broadcast_to(constant.astype(bool), vis.shape)
    return {"direction_id": table["direction_id"][h],
            "holes_bucket": (vis & ~bucket).sum(axis=1).astype(np.float64),
            "holes_network": (vis & ~net).sum(axis=1).astype(np.float64),
            "holes_constant": (vis & ~const).sum(axis=1).astype(np.float64),
            "visible": vis.sum(axis=1).astype(np.float64),
            "same_mask": np.all(bucket == net, axis=1)}


def split_bootstrap_ci(num: np.ndarray, den: np.ndarray, direction_id: np.ndarray, resamples: int, seed: int,
                       level: float = 0.95, chunk: int = 500) -> Tuple[float, float, float]:
    """Percentile bootstrap of sum(num) / sum(den) over WHOLE held-out directions: each direction's views are summed first,
    directions are resampled with replacement (seed fixed). Returns (point, lower, upper)."""
    if num.shape[0] == 0 or den.shape != num.shape or direction_id.shape != num.shape:
        raise ValueError("bootstrap needs matching, non-empty per-view arrays")
    if float(den.sum()) <= 0.0:
        raise ValueError("bootstrap: the denominator's total is not positive")
    _, inv = np.unique(direction_id, return_inverse=True)
    d = int(inv.max()) + 1
    nsum = np.bincount(inv, weights=num, minlength=d)
    dsum = np.bincount(inv, weights=den, minlength=d)
    point = float(nsum.sum() / dsum.sum())
    rng = np.random.default_rng(seed)
    ratios = []
    done = 0
    while done < resamples:
        m = min(chunk, resamples - done)
        idx = rng.integers(0, d, size=(m, d))
        ratios.append(nsum[idx].sum(axis=1) / dsum[idx].sum(axis=1))
        done += m
    r = np.concatenate(ratios)
    lo, hi = np.quantile(r, [(1.0 - level) / 2.0, 1.0 - (1.0 - level) / 2.0])
    return point, float(lo), float(hi)


def measure_table(table: Mapping[str, Any], keys: np.ndarray, answers: np.ndarray, constant: Any,
                  resamples: int, seed: int) -> Dict[str, Any]:
    """Counted metrics of one table. A mask table has no counted cost ratio: its gated ratio is NaN until the timed tool
    supplies it (the summary then ends INCOMPLETE). Held-out views only."""
    kind = table_kind(table)
    count = int(answers.shape[0])
    nan = float("nan")
    if kind == "column":
        s = score_columns(table, keys, answers, int(constant))
        point, lo, hi = split_bootstrap_ci(s["bucket"], s["network"], s["direction_id"], resamples, seed)
        filled_mask = answers >= 0
        m = {
            "kind": kind,
            "ratio_vs_network": point, "ci_lower": lo, "ci_upper": hi,
            "ratio_vs_constant": float(s["bucket"].sum() / s["constant"].sum()),
            "ratio_vs_oracle": float(s["bucket"].sum() / s["oracle"].sum()),
            "fidelity": float(np.mean(s["chosen"] == s["net_answer"])),
            "nonconstant_bucket_share": float(np.mean(answers[filled_mask] != int(constant))) if filled_mask.any() else nan,
            "distinct_answers": int(np.unique(answers[filled_mask]).size),
            "holes_per_view_bucket": nan, "holes_per_view_network": nan, "holes_per_view_constant": nan,
        }
    else:
        s = score_masks(table, keys, answers, np.asarray(constant))
        m = {
            "kind": kind,
            "ratio_vs_network": nan, "ci_lower": nan, "ci_upper": nan,
            "ratio_vs_constant": nan, "ratio_vs_oracle": nan,
            "fidelity": float(np.mean(s["same_mask"])),
            "nonconstant_bucket_share": float(np.mean(np.any(answers != np.asarray(constant), axis=1))),
            "distinct_answers": int(np.unique(answers, axis=0).shape[0]),
            "holes_per_view_bucket": float(np.mean(s["holes_bucket"])),
            "holes_per_view_network": float(np.mean(s["holes_network"])),
            "holes_per_view_constant": float(np.mean(s["holes_constant"])),
        }
    m.update({
        "heldout_views": int(s["direction_id"].shape[0]),
        "heldout_directions": int(np.unique(s["direction_id"]).size),
        "buckets": count,
        "answer_bytes_each": answer_bytes(table),
        "table_bytes": int(count * answer_bytes(table)),
    })
    return m


# -- reductions, unearned mark, failure breakdown -----------------------------------------------------------------------------

def worst(values: Sequence[float]) -> float:
    """The worst of several values: NaN if any is NaN (a missing measurement never reads as a pass), else the maximum."""
    vals = [float(v) for v in values]
    if any(math.isnan(v) for v in vals):
        return float("nan")
    return max(vals)


WORST_FIELDS = ("ratio_vs_network", "ci_upper", "decision_fraction")  # gated: the worst value is the one read


def _mean_finite(values: Sequence[float]) -> float:
    vals = [float(v) for v in values if math.isfinite(float(v))]
    return float(np.mean(vals)) if vals else float("nan")


def reduce_units(per_unit: Mapping[str, Mapping[str, Any]], fields: Sequence[str]) -> Dict[str, Dict[str, float]]:
    """Unit keys 'net/mesh/seedS' -> one row per network. Gated fields (WORST_FIELDS): each mesh's worst seed, then the
    network's worst mesh (NaN propagates). Reported fields: the mean over the network's units (finite values)."""
    nets: Dict[str, Dict[str, List[str]]] = {}
    for key in per_unit:
        net, mesh, _seed = key.split("/")
        nets.setdefault(net, {}).setdefault(mesh, []).append(key)
    out: Dict[str, Dict[str, float]] = {}
    for net, meshes in nets.items():
        row: Dict[str, float] = {}
        for f in fields:
            if f in WORST_FIELDS:
                row[f] = worst([worst([per_unit[k][f] for k in keys]) for keys in meshes.values()])
            else:
                row[f] = _mean_finite([per_unit[k][f] for keys in meshes.values() for k in keys])
        row["meshes"] = float(len(meshes))
        row["seeds_min"] = float(min(len(v) for v in meshes.values()))
        out[net] = row
    return out


def unearned_reason(passed: bool, ratio_vs_constant: float) -> Optional[str]:
    """Owner decision (idea 56 is a selection idea): a PASS that the constant arm matches (ratio_vs_constant >= 1) is kept,
    marked unearned. Only a column table has this ratio."""
    if passed and math.isfinite(ratio_vs_constant) and ratio_vs_constant >= 1.0:
        return f"the constant arm matches the bucket arm (bucket / constant {ratio_vs_constant:.4f} >= 1)"
    return None


def failing_criteria(row: Mapping[str, float], criteria: Mapping[str, Tuple[str, float]]) -> List[str]:
    """Which criteria a row misses, for the failure breakdown: criteria maps a metric to (op, threshold) with op '<=' only."""
    out = []
    for metric, (op, thr) in criteria.items():
        v = float(row.get(metric, float("nan")))
        if not math.isfinite(v):
            out.append(f"{metric} missing")
        elif op == "<=" and not v <= thr:
            out.append(f"{metric} {v:.4f} > {thr:g}")
    return out


def gate_row(unit: str, reduced: Mapping[str, float]) -> Dict[str, Any]:
    """The row GateSpec reads: ratio_vs_network, ci_upper, decision_fraction."""
    return {"unit": unit, "ratio_vs_network": float(reduced["ratio_vs_network"]),
            "ci_upper": float(reduced["ci_upper"]), "decision_fraction": float(reduced.get("decision_fraction", float("nan")))}


# -- timing inputs and the lookup tool's files (added 2026-11-16; pure, no tool, no host file) ----------------------------

KEY_HEADER_BYTES = 8  # int32 K, int32 in_key_count


def timing_meta_name(mesh: str, seed: int) -> str:
    """The timing json of one unit, in the export folder: the name timing_stage reads (`<mesh>__seed<S>__timing.json`)."""
    return f"{mesh}__seed{int(seed)}__timing.json"


def write_timing_inputs(folder: Any, mesh: str, seed: int, kind: str, onnx: Any, features: Any, out_dim: int,
                        decode: str, extra: Optional[Mapping[str, Any]] = None) -> Path:
    """The lookup tool's inputs of one unit's every-frame network on its HELD-OUT views: the features as a float32 binary
    (rows x in_dim, row-major, rows in the order of the table's held-out views), and the json that names the ONNX file, the
    features file and the decode. Writes `<mesh>__seed<S>__timing_features.f32` and `<mesh>__seed<S>__timing.json`.
    kind: "column" or "mask". decode: "argmax" (columns) or "prob:<tau>" (outputs already probabilities; a timing sink).
    extra (2026-11-16 rework): more json fields (idea 100: the native inputs, the INT8 model and its check, train_seed);
    they may not overwrite the base fields. ValueError on a non-2-D or non-finite feature array, a bad kind or decode, or out_dim < 1."""
    if kind not in KINDS:
        raise ValueError(f"kind {kind!r} is not one of {KINDS}")
    feats = np.ascontiguousarray(np.asarray(features), np.float32)
    if feats.ndim != 2 or feats.shape[0] < 1 or feats.shape[1] < 1:
        raise ValueError(f"timing features must be (rows, in_dim) with rows and in_dim >= 1, got {feats.shape}")
    if not np.isfinite(feats).all():
        raise ValueError("timing features must be finite")
    if int(out_dim) < 1:
        raise ValueError(f"out_dim must be >= 1, got {out_dim}")
    if decode != "argmax" and not (decode.startswith("prob:") and math.isfinite(float(decode[5:]))):
        raise ValueError(f"decode {decode!r} must be argmax or prob:<tau>")
    if (decode == "argmax") != (kind == "column"):
        raise ValueError("argmax decode goes with column units; prob decode with mask units")
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    feat_name = f"{mesh}__seed{int(seed)}__timing_features.f32"
    feats.tofile(out / feat_name)
    meta = {"kind": kind, "onnx": str(onnx), "features": feat_name, "rows": int(feats.shape[0]),
            "in_dim": int(feats.shape[1]), "out_dim": int(out_dim), "decode": decode}
    for key, value in dict(extra or {}).items():
        if key in meta:
            raise ValueError(f"extra field {key!r} would overwrite a base field")
        meta[key] = value
    path = out / timing_meta_name(mesh, seed)
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return path


def write_key_table(path: Any, entries: Any, in_key_count: int) -> Path:
    """The lookup tool's keys file: int32 K, int32 in_key_count, then K int32 entries. K must be in_key_count + 1: the last
    entry is the constant fallback. Entries are column numbers (column units) or row numbers (mask units, masktable)."""
    e = np.asarray(entries, np.int64).reshape(-1)
    if e.size != int(in_key_count) + 1:
        raise ValueError(f"keys file needs in_key_count + 1 = {int(in_key_count) + 1} entries, got {e.size}")
    if e.min() < -1:
        raise ValueError("keys file entries must be >= -1 (-1 = use the constant fallback)")
    if e[-1] < 0:
        raise ValueError("the constant fallback (last entry) must be >= 0")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.concatenate([np.array([e.size, int(in_key_count)], np.int32), e.astype(np.int32)]).tofile(out)
    return out


def read_key_table(path: Any) -> Tuple[int, np.ndarray]:
    """Reads a keys file the way the lookup tool does (the same checks on the header). Returns (in_key_count, entries)."""
    raw = np.fromfile(path, np.int32)
    if raw.size < 2:
        raise ValueError("keys file is shorter than its header")
    k, n = int(raw[0]), int(raw[1])
    if k != n + 1 or raw.size != 2 + k:
        raise ValueError(f"keys file: K {k}, in_key_count {n}, {raw.size - 2} entries do not agree")
    return n, raw[2:].astype(np.int64)


def column_entries(answers: Any, constant: int) -> np.ndarray:
    """Keys-file entries of a column table: the bucket's column, then the constant column last."""
    a = np.asarray(answers, np.int64).reshape(-1)
    if a.size and a.min() < 0:
        raise ValueError("filled column answers must be >= 0")
    return np.concatenate([a, [int(constant)]])


def mask_rows_for_tool(answers: Any, constant: Any) -> Tuple[np.ndarray, np.ndarray]:
    """A mask table as the lookup tool reads it: rows = the bucket masks then the constant mask (uint8, K rows x G bytes,
    K = buckets + 1), and entries = the row number of each bucket (0..buckets-1) with the constant's row last.
    ValueError on a non-binary mask or a width mismatch."""
    m = np.asarray(answers)
    c = np.asarray(constant).reshape(-1)
    if m.ndim != 2 or c.shape[0] != m.shape[1]:
        raise ValueError(f"bucket masks {m.shape} and the constant {c.shape} must agree on the groups")
    if not np.isin(m, (0, 1)).all() or not np.isin(c, (0, 1)).all():
        raise ValueError("masks must hold only 0 and 1")
    rows = np.vstack([m.astype(np.uint8), c.astype(np.uint8)[None, :]])
    entries = np.concatenate([np.arange(m.shape[0], dtype=np.int64), [m.shape[0]]])
    return np.ascontiguousarray(rows), entries


def timing_command(tool: Any, *, meta: Mapping[str, Any], onnx: Any, features: Any, keys_file: Any, poses: Any,
                   prefix: Any, timing: Mapping[str, Any], kind: str, mask_rows: Any = None,
                   mask_width: Optional[int] = None, net_spec: str = "every@1", arms: Optional[Sequence[Tuple[str, str]]] = None,
                   onnx_q: Any = None, native: Optional[Mapping[str, Any]] = None,
                   served: Optional[Mapping[str, Any]] = None) -> List[str]:
    """The lookup tool's command line for one unit (column: table arm; mask: masktable arm with its rows file).
    meta: the unit's timing json (rows, in_dim, out_dim, decode). timing: CFG['timing'] (warmup, repeats, inner, order_seed).

    2026-11-16 rework (all optional, so the column and idea 106 units keep their command):
      net_spec   the every-frame network's arm spec, every@T (fp32, T intra-op threads) or every_q@T (INT8); the A/A twin
                 net_b gets the same settings (every_b@T / every_qb@T).
      arms       replaces the arm list (the thread sweep passes only network arms; then keys_file is not used).
      onnx_q     the INT8 model (--onnx-q), needed by every_q arms.
      native     {"cameras", "rig", "unit_radius", "tree", "tau"}: features computed in the tool from the camera position
                 (idea 100's camera_features) and the walk decode on the tree (--decode walk:<tau>), so the network arm's
                 per-frame cost is features + inference + walk, all native.
      served     {"state", "fine_per_side", "miss_cost_ns", "budget_ns", "cache_rows"}: adds the served arm
                 (bucket=served:<keys file>, the per-frame path) and keeps the pure table as table=masktable:<keys file>."""
    decode = str(meta["decode"])
    if native:
        decode = f"walk:{float(native['tau'])!r}"
    cmd = [str(tool), "--onnx", str(onnx), "--input", str(features), "--features", str(features),
           "--poses", str(poses), "--rows", str(int(meta["rows"])), "--in-dim", str(int(meta["in_dim"])),
           "--out-dim", str(int(meta["out_dim"])), "--decode", decode]
    if onnx_q is not None:
        cmd += ["--onnx-q", str(onnx_q)]
    if native:
        rig = ",".join(f"{float(v):.17g}" for v in native["rig"])
        cmd += ["--cameras", str(native["cameras"]), "--camera-features", f"{rig},{float(native['unit_radius']):.17g}",
                "--tree", str(native["tree"])]
    if arms is not None:
        for name, spec in arms:
            cmd += ["--arm", f"{name}={spec}"]
        if any(spec.startswith(("table:", "masktable:", "served:")) for _, spec in arms):
            raise ValueError("an explicit arm list is for network arms only (the sweep)")
    else:
        base, threads = (net_spec.split("@") + ["1"])[:2]
        if base not in ("every", "every_q"):
            raise ValueError(f"net_spec {net_spec!r} must be every@T or every_q@T")
        twin = {"every": "every_b", "every_q": "every_qb"}[base]
        cmd += ["--arm", f"net={base}@{int(threads)}", "--arm", f"net_b={twin}@{int(threads)}"]
        if kind == "column":
            cmd += ["--arm", f"bucket=table:{keys_file}"]
        elif kind == "mask":
            if mask_rows is None or mask_width is None or int(mask_width) < 1:
                raise ValueError("a mask timing command needs mask_rows and mask_width")
            if served:
                if not native:
                    raise ValueError("the served arm needs the native features and walk (its misses run the network)")
                cmd += ["--arm", f"bucket=served:{keys_file}", "--arm", f"table=masktable:{keys_file}",
                        "--state", str(served["state"]), "--fine-per-side", str(int(served["fine_per_side"])),
                        "--miss-cost-ns", f"{float(served['miss_cost_ns']):.17g}",
                        "--miss-budget-ns", f"{float(served['budget_ns']):.17g}",
                        "--cache-rows", str(int(served["cache_rows"])), "--served-net", f"{base}@{int(threads)}"]
            else:
                cmd += ["--arm", f"bucket=masktable:{keys_file}"]
            cmd += ["--mask-rows", str(mask_rows), "--mask-width", str(int(mask_width))]
        else:
            raise ValueError(f"kind {kind!r} is not one of {KINDS}")
    if base_needs_q(cmd) and onnx_q is None:
        raise ValueError("an every_q arm needs onnx_q")
    cmd += ["--warmup", str(timing["warmup"]), "--repeats", str(timing["repeats"]), "--inner", str(timing["inner"]),
            "--order-seed", str(timing["order_seed"]), "--out", str(prefix)]
    return cmd


def base_needs_q(cmd: Sequence[str]) -> bool:
    return any(c.split("=", 1)[-1].startswith("every_q") for c in cmd if "=" in c)
