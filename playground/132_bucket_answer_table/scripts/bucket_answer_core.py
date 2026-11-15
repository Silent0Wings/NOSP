"""
Idea 132: the bucket answer table, pure functions on measured per-view costs. No tool, no network, no GPU, no file but the data.

A bucket is one key of idea 73's keying (a cube-map cell of the view direction x a distance band of the shell; mode
"cell_band" by default, 288 keys). Its answer is ONE candidate column of the table, chosen from the answers the host network
gave on that bucket's TRAINING views: the candidate with the lowest mean measured cost over those views (the bucket's medoid
answer under the task's own cost). Held-out views never enter the fill. At frame time the camera's bucket is a lookup and
its answer is served; no network runs.

Table contract (one .npz per network mesh, written by the export this idea's source stage reads; arrays, one row per view):
    view            (V,)     view id
    direction       (V, 3)   unit view direction (idea 73's keying input)
    shell           (V,)     shell id 0..5 (idea 73's distance band input)
    split           (V,)     "train" or "heldout" (the host's own split; held-out rows are scored only)
    network_answer  (V,)     column the host network answered on that view (its every-frame answer)
    costs           (V, C)   measured task cost of every candidate column on every view (finite, >= 0)

Empty buckets (no training view) take the nearest filled bucket of the same band (idea 73's "nearest" rule), else the
constant answer (the best single column over the training views).

Random draws: only inside functions named split_* (the bootstrap). The rule-9 lint allows split_* and train_* only.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

PLAYGROUND = Path(__file__).resolve().parents[2]
KEYS_SOURCE = PLAYGROUND / "73_direction_distance_table" / "scripts" / "table_core.py"
KEY_MODE = "cell_band"
SPLITS = ("train", "heldout")
REQUIRED = ("view", "direction", "shell", "split", "network_answer", "costs")
FILL_SOURCE = {0: "own training views", 1: "nearest same-band bucket", 2: "constant answer"}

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

def check_cost_table(table: Mapping[str, np.ndarray], name: str = "table") -> Dict[str, np.ndarray]:
    """Shapes, dtypes and values of one table; raises ValueError with the reason. Returns a canonical copy."""
    missing = [k for k in REQUIRED if k not in table]
    if missing:
        raise ValueError(f"{name}: missing arrays {missing}")
    view = np.asarray(table["view"], np.int64)
    v = view.shape[0]
    direction = np.asarray(table["direction"], np.float64)
    shell = np.asarray(table["shell"], np.int64)
    split = np.asarray(table["split"]).astype(str)
    answer = np.asarray(table["network_answer"], np.int64)
    costs = np.asarray(table["costs"], np.float64)
    if v == 0:
        raise ValueError(f"{name}: no views")
    if direction.shape != (v, 3):
        raise ValueError(f"{name}: direction is {direction.shape}, expected {(v, 3)}")
    if shell.shape != (v,) or shell.min() < 0 or shell.max() > 5:
        raise ValueError(f"{name}: shell must be (V,) with ids 0..5")
    if split.shape != (v,) or not set(np.unique(split)).issubset(set(SPLITS)):
        raise ValueError(f"{name}: split must be (V,) of {SPLITS}")
    if not (np.any(split == "train") and np.any(split == "heldout")):
        raise ValueError(f"{name}: needs both training and held-out views")
    if costs.ndim != 2 or costs.shape[0] != v or costs.shape[1] < 1:
        raise ValueError(f"{name}: costs is {costs.shape}, expected (V, C)")
    if not np.all(np.isfinite(costs)) or np.any(costs < 0):
        raise ValueError(f"{name}: costs must be finite and >= 0 (a rejected candidate is charged by the export)")
    if answer.shape != (v,) or answer.min() < 0 or answer.max() >= costs.shape[1]:
        raise ValueError(f"{name}: network_answer must index the C columns of costs")
    return {"view": view, "direction": direction, "shell": shell, "split": split,
            "network_answer": answer, "costs": costs}


def read_cost_table(path: Path) -> Dict[str, np.ndarray]:
    with np.load(path, allow_pickle=False) as z:
        raw = {k: z[k] for k in z.files}
    return check_cost_table(raw, name=Path(path).name)


def view_keys(table: Mapping[str, np.ndarray], mode: str = KEY_MODE) -> np.ndarray:
    """(V,) bucket key of each view: idea 73's key_of (cube cell of the direction x band of the shell)."""
    return np.asarray(keys_module().key_of(table["direction"], table["shell"], mode), np.int64)


# -- the fill (training views only) ----------------------------------------------------------------------------------------

def fill_bucket_answers(keys: np.ndarray, split: np.ndarray, network_answer: np.ndarray, costs: np.ndarray,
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


def constant_answer(split: np.ndarray, costs: np.ndarray) -> int:
    """The best single column over the training views (the single-global-answer ablation)."""
    rows = np.flatnonzero(split == "train")
    if rows.size == 0:
        raise ValueError("no training views")
    return int(np.argmin(costs[rows].mean(axis=0)))


def fill_empty(answers: np.ndarray, constant: int, mode: str = KEY_MODE) -> Tuple[np.ndarray, np.ndarray]:
    """Empty buckets take the nearest filled bucket of the same band (largest dot product of the cell centres; ties keep the
    smaller key), else the constant. Returns (answers, source) with source 0 own, 1 nearest, 2 constant."""
    mod = keys_module()
    cell_of, band_of = mod.key_cell_and_band(mode)
    centres = np.asarray(mod.cell_centres(), np.float64)
    out = np.asarray(answers, np.int64).copy()
    source = np.zeros(out.shape[0], np.int64)
    filled = out >= 0
    for k in np.flatnonzero(~filled):
        same = np.flatnonzero(filled & (band_of == band_of[k]))
        if same.size == 0:
            out[k] = constant
            source[k] = 2
            continue
        dots = centres[cell_of[same]] @ centres[cell_of[k]]
        best = int(same[int(np.flatnonzero(dots == dots.max())[0])])
        out[k] = out[best]
        source[k] = 1
    return out, source


def degenerate(answers: np.ndarray) -> bool:
    """True when every bucket holds the same answer: the table is then a single global answer and is not scored."""
    return int(np.unique(answers).size) <= 1


# -- lookup, scoring --------------------------------------------------------------------------------------------------------

def lookup(keys: np.ndarray, answers: np.ndarray) -> np.ndarray:
    """The frame-time path: one index per view, no network."""
    return answers[keys]


def score_heldout(table: Mapping[str, np.ndarray], keys: np.ndarray, answers: np.ndarray, constant: int) -> Dict[str, np.ndarray]:
    """Per held-out view: the cost of the bucket answer, of the network's every-frame answer, of the constant, and of the
    oracle (the cheapest column of that view; reported as headroom only)."""
    h = np.flatnonzero(table["split"] == "heldout")
    costs = table["costs"]
    chosen = lookup(keys[h], answers)
    net = table["network_answer"][h]
    return {"rows": h, "chosen": chosen, "net_answer": net,
            "bucket": costs[h, chosen], "network": costs[h, net],
            "constant": costs[h, constant], "oracle": costs[h].min(axis=1)}


def split_bootstrap_ci(bucket: np.ndarray, network: np.ndarray, resamples: int, seed: int,
                       level: float = 0.95, chunk: int = 500) -> Tuple[float, float, float]:
    """Percentile bootstrap of sum(bucket) / sum(network) over held-out views (resampled with replacement, seed fixed).
    Returns (point, lower, upper)."""
    n = int(bucket.shape[0])
    if n == 0 or network.shape[0] != n:
        raise ValueError("bootstrap needs matching, non-empty per-view costs")
    if float(network.sum()) <= 0.0:
        raise ValueError("bootstrap: the network's total cost is not positive")
    point = float(bucket.sum() / network.sum())
    rng = np.random.default_rng(seed)
    ratios = []
    done = 0
    while done < resamples:
        m = min(chunk, resamples - done)
        idx = rng.integers(0, n, size=(m, n))
        ratios.append(bucket[idx].sum(axis=1) / network[idx].sum(axis=1))
        done += m
    r = np.concatenate(ratios)
    lo, hi = np.quantile(r, [(1.0 - level) / 2.0, 1.0 - (1.0 - level) / 2.0])
    return point, float(lo), float(hi)


def measure_unit(table: Mapping[str, np.ndarray], keys: np.ndarray, answers: np.ndarray, constant: int,
                 resamples: int, seed: int) -> Dict[str, Any]:
    """One gate row (without decision_fraction, which the timing stage measures) plus the reported arms."""
    s = score_heldout(table, keys, answers, constant)
    point, lo, hi = split_bootstrap_ci(s["bucket"], s["network"], resamples, seed)
    _, c_lo, c_hi = split_bootstrap_ci(s["bucket"], s["constant"], resamples, seed)  # ablation CI, reported
    filled = answers[answers >= 0]
    nonconstant = float(np.mean(answers != constant)) if answers.size else float("nan")
    return {
        "ratio_vs_network": point,
        "ci_lower": lo,
        "ci_upper": hi,
        "ratio_vs_constant": float(s["bucket"].sum() / s["constant"].sum()),
        "ratio_vs_constant_ci_upper": c_hi,
        "ratio_vs_oracle": float(s["bucket"].sum() / s["oracle"].sum()),
        "fidelity": float(np.mean(s["chosen"] == s["net_answer"])),
        "nonconstant_bucket_share": nonconstant,
        "distinct_answers": int(np.unique(filled).size),
        "heldout_views": int(s["bucket"].shape[0]),
        "buckets": int(answers.shape[0]),
        "filled_buckets": int(np.count_nonzero(answers >= 0)),
    }


def gate_row(unit: str, metrics: Mapping[str, Any], decision_fraction: float = float("nan")) -> Dict[str, Any]:
    """The row GateSpec reads: its criteria are ratio_vs_network, ci_upper and decision_fraction."""
    return {"unit": unit, "ratio_vs_network": float(metrics["ratio_vs_network"]),
            "ci_upper": float(metrics["ci_upper"]), "decision_fraction": float(decision_fraction)}
