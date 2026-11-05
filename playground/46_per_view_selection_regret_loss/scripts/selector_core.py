"""
Idea 46: the per-view structure selector. Ideas 40, 44, 45 and 53 import this module, so this
docstring is its contract. A change here must re-run them (their plans pin this file's sha256).

A selector maps a camera pose to one of ENTRANTS, the structures that win views. It never
computes a cost. A choice is scored by looking up what nosp_structsel measured for that entrant
on that view (rule 9).

    poses = read_poses(csv)                    nosp_datagen --dump-poses -> Poses
    table = read_cost_table(sidecar)           nosp_structsel .nospstruct -> CostTable
    x = encode_poses(poses)                    (N, POSE_DIM) float32: direction, log radius
    train, heldout = split_views(poses, name)  row indices; a direction never spans both
    regret_loss(logits, costs)                 mean of sum_e p(e) * (cost_e / min_cost - 1)
    ce_loss(logits, winner)                    cross-entropy on the measured winner
    StructureSelector(mean, std, ...)          encoded pose -> entrant logits, normalizes inside
    OnnxSelector(path)                         the deployed graph, callable like a model
    evaluate(selector, poses, table, rows)     the model's choices -> measured pooled cost
    single_pose_latency_us(selector, x, ...)   median wall time of one pose

Row i of Poses, of the encoding and of CostTable is view i: both readers require indices that
ascend from 0, and pair_checked() refuses a pose list and a table of different lengths.

An entrant that is not Ok on a view has no measured cost, so its cost is +inf. Losses mask it. A
selector cannot know a view's status when it is deployed, so evaluate() does not mask it: a
choice with no measured cost is counted in `unmeasured_choices` and makes the pooled cost NaN,
which no GateSpec criterion accepts.
"""
from __future__ import annotations

import csv
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
import predict_onnx as po  # type: ignore # noqa: E402
from dataset_preprocessor import CAP_DEFAULT, detect_shells  # type: ignore # noqa: E402
from nosp_struct_schema import ENTRANT_NAMES, STATUS_OK, read_nospstruct, summarize  # type: ignore # noqa: E402

try:
    import torch
    from torch import Tensor, nn
    from torch.nn import functional as F
except ImportError:  # a flow's train stage turns this into Incomplete
    torch = None

ENTRANTS: Tuple[str, ...] = ("flatbvh-sah", "uniform-grid", "tinybvh", "bvh-index")  # those that win views
POSE_DIM = 4         # unit direction from the target to the eye, log radius
INPUT_NAME = "pose"
OUTPUT_NAME = "entrant_logits"
NO_WINNER = -1       # no entrant of the table is Ok on this view; ce_loss ignores it
INTERLEAVE_MODULUS = 5
SAME_DIRECTION_COS = 1.0 - 1e-6  # far tighter than the pose generator's spacing of several degrees


# -- measured inputs ------------------------------------------------------------------

@dataclass(frozen=True)
class Poses:
    view_ids: np.ndarray    # (N,) int64, 0..N-1
    directions: np.ndarray  # (N, 3) float64, unit, target to eye
    radii: np.ndarray       # (N,) float64
    shells: np.ndarray      # (N,) int64, ascending by radius


@dataclass(frozen=True)
class CostTable:
    entrants: Tuple[str, ...]
    costs: np.ndarray         # (N, E) float64: measured composite, +inf where not Ok
    winner: np.ndarray        # (N,) int64 index into entrants, NO_WINNER when none is Ok
    global_best: str          # idea 14's: Ok on every view, lowest mean composite, whole sidecar
    global_best_costs: np.ndarray  # (N,) float64, that entrant's measured composite
    view_dependence_index: float
    oracle_gain_pct: float
    wins_outside_entrants: int  # views whose sidecar winner is not in `entrants`
    traversal_cost: float
    intersection_cost: float


def read_poses(path: Path) -> Poses:
    """A nosp_datagen --dump-poses CSV. Refuses a list whose indices are not 0..N-1."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(ln for ln in f if not ln.startswith("#")))
    if not rows:
        raise ValueError(f"{path} holds no poses")
    ids = np.array([int(r["index"]) for r in rows], np.int64)
    if not np.array_equal(ids, np.arange(len(rows))):
        raise ValueError(f"{path}: pose indices must be 0..n-1 ascending")
    eye = np.array([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    target = np.array([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows], np.float64)
    offset = eye - target
    radii = np.linalg.norm(offset, axis=1)
    if not np.all(radii > 0.0):
        raise ValueError(f"{path}: a pose sits on its own target")
    return Poses(ids, offset / radii[:, None], radii, detect_shells(radii))


def encode_poses(poses: Poses) -> np.ndarray:
    """The selector's input. The pose list looks at one target with one up vector, so direction
    and radius fix the pose. Log radius because the shells are geometric."""
    return np.concatenate([poses.directions, np.log(poses.radii)[:, None]], axis=1).astype(np.float32)


def read_cost_table(path: Path, entrants: Sequence[str] = ENTRANTS) -> CostTable:
    """A .nospstruct sidecar, restricted to `entrants`. The winner is the sidecar's own where it
    is one of them and Ok (ties keep the tool's order), otherwise the cheapest of them. Refuses a
    sidecar with no global best, or an Ok row with a cost that is not positive: relative regret
    is undefined there, and no number is invented for it."""
    ds = read_nospstruct(path)
    summ = summarize(ds)
    views = ds["views"]
    if summ["global_best"] is None:
        raise ValueError(f"{path}: no entrant is Ok on every view, so there is no global best")
    ids = [ENTRANT_NAMES.index(n) for n in entrants]
    raw = views["costs"]["composite"].astype(np.float64)
    picked_ok = (views["costs"]["status"] == STATUS_OK)[:, ids]
    picked = raw[:, ids]
    if np.any(picked_ok & ~(np.isfinite(picked) & (picked > 0.0))):
        raise ValueError(f"{path}: an Ok entrant has a non-positive or non-finite composite")
    costs = np.where(picked_ok, picked, np.inf)

    index_of = {e: i for i, e in enumerate(ids)}
    sidecar_winner = views["winner"].astype(np.int64)
    inside = np.array([int(w) in index_of for w in sidecar_winner], bool)
    winner = np.argmin(costs, axis=1).astype(np.int64)
    winner[~np.isfinite(costs).any(axis=1)] = NO_WINNER
    for row in np.nonzero(inside)[0]:
        chosen = index_of[int(sidecar_winner[row])]
        if picked_ok[row, chosen]:
            winner[row] = chosen
    header = ds["header"]
    return CostTable(tuple(entrants), costs, winner, str(summ["global_best_name"]),
                     raw[:, int(summ["global_best"])], float(summ["view_dependence_index"]),
                     float(summ["oracle_gain_pct"]), int((~inside).sum()),
                     float(header["traversal_cost"]), float(header["intersection_cost"]))


def pair_checked(poses: Poses, table: CostTable) -> None:
    """Row i of both is view i only when they cover the same views."""
    if len(poses.view_ids) != len(table.costs):
        raise ValueError(f"{len(poses.view_ids)} poses but {len(table.costs)} sidecar views")


def split_views(poses: Poses, name: str, *, modulus: int = INTERLEAVE_MODULUS,
                min_direction_y: float = CAP_DEFAULT) -> Tuple[np.ndarray, np.ndarray]:
    """(train rows, held-out rows), the repository's two fold definitions:
        interleaved  every `modulus`-th pose is held out
        cap_holdout  unit direction y > min_direction_y is held out
    The folds partition the views. One direction traced at several shells must not span both
    folds, or a held-out view would be trained on at another distance: that raises. Interleaved
    meets this when the directions per shell are a multiple of `modulus`."""
    if name == "interleaved":
        heldout = poses.view_ids % modulus == 0
    elif name == "cap_holdout":
        heldout = poses.directions[:, 1] > min_direction_y
    else:
        raise ValueError(f"unknown split {name!r}")
    if heldout.all() or not heldout.any():
        raise ValueError(f"split {name!r} has {int(heldout.sum())} of {len(heldout)} views held out")
    if np.max(poses.directions[heldout] @ poses.directions[~heldout].T) > SAME_DIRECTION_COS:
        raise ValueError(f"split {name!r}: a held-out direction is also in the training fold")
    return np.nonzero(~heldout)[0], np.nonzero(heldout)[0]


# -- losses and the model -------------------------------------------------------------

def regret_per_view(logits: "Tensor", costs: "Tensor") -> "Tensor":
    """sum_e p(e) * (cost_e / min_cost - 1) per view, over the entrants with a measured cost.
    p is the softmax over those entrants only, so a non-Ok entrant takes no probability. A view
    with none has regret 0; regret_loss leaves it out of the mean."""
    costs = costs.to(logits.dtype)
    usable = torch.isfinite(costs) & (costs > 0)
    any_usable = usable.any(dim=1, keepdim=True)
    best = torch.where(usable, costs, torch.full_like(costs, math.inf)).min(dim=1, keepdim=True).values
    regret = torch.where(usable, costs / best - 1, torch.zeros_like(costs))
    probs = torch.softmax(logits.masked_fill(~usable & any_usable, -math.inf), dim=1)
    return (probs * regret).sum(dim=1)


def regret_loss(logits: "Tensor", costs: "Tensor") -> "Tensor":
    """Mean regret over the views that have a measured cost. Near-ties cost little."""
    keep = (torch.isfinite(costs) & (costs > 0)).any(dim=1)
    if not keep.any():
        raise ValueError("regret_loss: no view has a measured cost")
    return regret_per_view(logits, costs)[keep].mean()


def ce_loss(logits: "Tensor", winner: "Tensor") -> "Tensor":
    """Classification on the measured winner: a near-tie counts as a full error."""
    return F.cross_entropy(logits, winner, ignore_index=NO_WINNER)


if torch is not None:

    class StructureSelector(nn.Module):
        """Encoded pose -> entrant logits. The training fold's log-radius statistics are buffers,
        so the exported graph normalizes by itself and a consumer only needs encode_poses."""

        def __init__(self, log_radius_mean: float, log_radius_std: float, *, hidden: int = 64,
                     entrants: int = len(ENTRANTS)):
            super().__init__()
            std = log_radius_std if log_radius_std > 0.0 else 1.0  # a single shell has no spread
            self.register_buffer("center", torch.tensor([0.0, 0.0, 0.0, log_radius_mean], dtype=torch.float32))
            self.register_buffer("scale", torch.tensor([1.0, 1.0, 1.0, std], dtype=torch.float32))
            self.net = nn.Sequential(nn.Linear(POSE_DIM, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                                     nn.Linear(hidden, entrants))

        def forward(self, pose: "Tensor") -> "Tensor":
            return self.net((pose - self.center) / self.scale)


class OnnxSelector:
    """The deployed graph: what is scored is what would ship (rule 9)."""

    def __init__(self, path: Path):
        import onnxruntime as ort  # imported here so a missing runtime is the caller's Incomplete

        self.path = Path(path)
        self.sha256 = po.sha256_file(self.path)  # hash of exactly the bytes ORT loads below
        self.session = ort.InferenceSession(str(self.path), providers=["CPUExecutionProvider"])

    def __call__(self, encoded: np.ndarray) -> np.ndarray:
        return self.session.run([OUTPUT_NAME], {INPUT_NAME: np.ascontiguousarray(encoded, np.float32)})[0]


def _logits(selector: Callable[..., Any], encoded: np.ndarray) -> np.ndarray:
    if torch is not None and isinstance(selector, nn.Module):
        selector.eval()
        with torch.no_grad():
            return selector(torch.from_numpy(encoded)).numpy()
    return np.asarray(selector(encoded))


# -- scoring --------------------------------------------------------------------------

def _pooled(values: np.ndarray) -> float:
    """Mean over the rows, NaN if any row has no measured cost."""
    return float(values.mean()) if values.size and np.all(np.isfinite(values)) else math.nan


def _ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 else math.nan  # a NaN in either stays NaN


def evaluate(selector: Callable[..., Any], poses: Poses, sidecar: CostTable,
             rows: Optional[np.ndarray] = None) -> Dict[str, Any]:
    """The selector's actual choices on `rows` (default: every view), each looked up in the
    measured table. `selector` is a StructureSelector, an OnnxSelector or any callable from
    encoded poses to logits. Every number returned is a mean of measured costs, or a ratio of
    two such means. `choices` and `chosen_costs` are per row."""
    pair_checked(poses, sidecar)
    rows = np.arange(len(sidecar.costs)) if rows is None else np.asarray(rows, np.int64)
    logits = _logits(selector, encode_poses(poses)[rows])
    if logits.shape != (len(rows), len(sidecar.entrants)) or not np.all(np.isfinite(logits)):
        raise ValueError(f"selector returned logits of shape {logits.shape}, or non-finite ones")
    choices = np.argmax(logits, axis=1).astype(np.int64)
    table = sidecar.costs[rows]
    chosen = table[np.arange(len(rows)), choices]
    oracle = table.min(axis=1)
    baseline = sidecar.global_best_costs[rows]
    pooled = _pooled(chosen)
    shells = poses.shells[rows]
    per_shell = {}
    for shell in np.unique(shells):
        sel = shells == shell
        per_shell[str(int(shell))] = {
            "views": int(sel.sum()), "radius": float(poses.radii[rows][sel][0]),
            "pooled_cost": _pooled(chosen[sel]), "pooled_global_best": _pooled(baseline[sel]),
            "pooled_oracle": _pooled(oracle[sel]),
            "ratio_vs_global_best": _ratio(_pooled(chosen[sel]), _pooled(baseline[sel]))}
    with np.errstate(invalid="ignore"):  # inf / inf on a view with no measured entrant is NaN, as it should be
        relative = chosen / oracle
    return {
        "views": int(len(rows)),
        "choices": choices,
        "chosen_costs": chosen,
        "pooled_cost": pooled,
        "pooled_global_best": _pooled(baseline),
        "pooled_oracle": _pooled(oracle),
        "ratio_vs_global_best": _ratio(pooled, _pooled(baseline)),
        "unmeasured_choices": int((~np.isfinite(chosen)).sum()),
        "winner_accuracy": float(np.mean(choices == sidecar.winner[rows])),
        "mean_relative_regret": _pooled(relative) - 1,
        "choice_share": {e: float(np.mean(choices == i)) for i, e in enumerate(sidecar.entrants)},
        "per_shell": per_shell,
    }


def single_pose_latency_us(selector: Callable[..., Any], encoded: np.ndarray, *, repeats: int) -> float:
    """Median wall time of one forward pass on one pose, in microseconds, cycling over `encoded`."""
    times = []
    for i in range(int(repeats)):
        row = encoded[i % len(encoded)][None, :]
        t0 = time.perf_counter()
        _logits(selector, row)
        times.append(time.perf_counter() - t0)
    return float(np.median(times)) * 1e6
