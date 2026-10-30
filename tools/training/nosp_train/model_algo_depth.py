"""
Model "algorithm + split depth" (partitioner-gradient-algorithm-depth, Stage 2 Item 5).

NOT the Model 5 of idea 26 (nosp_train/model5_swap_scheduler.py, train_model5.py,
export_model5_onnx.py): that is the swap scheduler and is untouched. This file is
the plan's "Model 5" ([pose, orientation, distance level] -> [algorithm, split
depth]) under distinct names (algo_depth).

Contract (plan_partitioner_gradient_algorithm_depth.md, Stage 1 Item 4):
    inputs   camera_pose  float32 [B, 7]   p (xyz) + q (xyzw), raw world units
             depth_level  float32 [B, 1]   the CAMERA DISTANCE level (shell index)
    outputs  algorithm_logits float32 [B, C, E]      C cells, E entrants
             rung_logits      float32 [B, C, E, R]   rung choice CONDITIONAL on each
                                                     entrant; R = longest ladder
Split depth is a label (the rung) only, never an input. Rungs that do not exist
for an entrant (beyond its ladder, or a collapsed rung with no pair slot / no
counted structure) get a constant MASK_BIAS baked into the graph, so they are
never decoded. Entrants with no counted pair are masked the same way.

Loss (joint expected cost): per (pose, cell)
    sum_v sum_r p(v) p(r | v) regret(v, r)
with regret from `normalized_costs` over the valid PAIR slots, so it is zero
exactly when all joint mass sits on the pair oracle. Optional cross-entropy
auxiliaries: on the algorithm winner (entrant of the stored pair winner) and on
bestRungPerEntrant[v] for EVERY entrant v, so each algorithm's depth head learns
from every cell, not only from the cells that algorithm wins.

Decode (`decode_pairs`, mirrored by include/nosp/neural/AlgoDepthDecoder.hpp):
argmax entrant, then argmax rung of that entrant; if the pair is not in the
cached subset, the cached pair with the highest joint probability p(v) p(r|v).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

# Shared, deliberately not re-implemented: features, regret normalisation, splits,
# determinism witness (Model 4 module, unchanged).
from nosp_train.model4_structure_selector import (  # noqa: F401
    POSE_DIM,
    SPLITS,
    VARIANTS,
    camera_pose_features,
    make_split,
    normalized_costs,
    state_hash,
)

MASK_BIAS = -1.0e9  # graph-side mask for a rung / entrant that does not exist
GATE_D_FILE_FMT = "depth_audit_{workload}.json"


# --------------------------------------------------------------------------- layout

@dataclass(frozen=True)
class PairLayout:
    """Pair-slot <-> (entrant index, rung) tables of one v2 dataset."""

    entrants: int
    rungs: int                 # R = longest ladder
    slot_of: np.ndarray        # [E, R] int32, -1 where the pair has no (valid) slot
    entrant_of_slot: np.ndarray  # [n] int32 entrant INDEX of every slot
    rung_of_slot: np.ndarray     # [n] int32
    entrant_valid: np.ndarray    # [E] bool
    rung_valid: np.ndarray       # [E, R] bool

    def to_json_table(self, entrant_ids: Sequence[int], knobs: Sequence[int],
                      default_rungs: Sequence[int], rung_counts: Sequence[int]) -> list:
        """The `nosp.algo_depth.ladder_table` payload (entrant, knob, default rung, ladder, slot per rung)."""
        return [
            {"entrantId": int(entrant_ids[e]), "knob": int(knobs[e]), "defaultRung": int(default_rungs[e]),
             "rungCount": int(rung_counts[e]), "slotOfRung": [int(v) for v in self.slot_of[e]]}
            for e in range(self.entrants)
        ]


def build_layout(slot_entrant_ids: Sequence[int], slot_rungs: Sequence[int],
                 entrant_ids: Sequence[int], rung_counts: Sequence[int],
                 slot_valid: np.ndarray) -> PairLayout:
    """Layout from the v2 header tables. A slot that is not valid (never counted) is dropped."""
    index = {int(v): i for i, v in enumerate(entrant_ids)}
    e, r = len(entrant_ids), int(max(rung_counts))
    n = len(slot_entrant_ids)
    slot_of = np.full((e, r), -1, np.int32)
    eos = np.zeros(n, np.int32)
    ros = np.zeros(n, np.int32)
    for s in range(n):
        ei, ri = index[int(slot_entrant_ids[s])], int(slot_rungs[s])
        eos[s], ros[s] = ei, ri
        if slot_valid[s]:
            if slot_of[ei, ri] != -1:
                raise ValueError(f"two valid slots map to entrant index {ei} rung {ri}")
            slot_of[ei, ri] = s
    rung_valid = slot_of >= 0
    return PairLayout(e, r, slot_of, eos, ros, rung_valid.any(axis=1), rung_valid)


def pair_regret(costs: np.ndarray, layout: PairLayout, slot_valid: np.ndarray) -> np.ndarray:
    """[P, C, n] slot costs -> regret [P, C, E, R] float32 (0 at absent pairs; they are masked)."""
    reg = normalized_costs(costs, slot_valid)  # [P, C, n]
    out = np.zeros(reg.shape[:2] + (layout.entrants, layout.rungs), np.float32)
    for s in np.flatnonzero(slot_valid):
        out[:, :, layout.entrant_of_slot[s], layout.rung_of_slot[s]] = reg[:, :, s]
    return out


def algo_labels(winners: np.ndarray, layout: PairLayout) -> np.ndarray:
    """Stored pair winner slot [P, C] -> entrant index [P, C] int64."""
    return layout.entrant_of_slot[winners].astype(np.int64)


# --------------------------------------------------------------------------- loss

def joint_probs(algorithm_logits: torch.Tensor, rung_logits: torch.Tensor) -> torch.Tensor:
    """p(v) p(r | v) [B, C, E, R]. Masked entries carry ~0 mass (their bias is -1e9)."""
    return torch.softmax(algorithm_logits, dim=-1).unsqueeze(-1) * torch.softmax(rung_logits, dim=-1)


def joint_expected_cost_loss(algorithm_logits: torch.Tensor, rung_logits: torch.Tensor,
                             regret: torch.Tensor, pair_mask: torch.Tensor) -> torch.Tensor:
    """Mean over (B, C) of sum_{v,r} p(v) p(r|v) regret(v,r); absent pairs get exactly zero mass.

    `pair_mask` [E, R] bool is applied on the logits again (belt and braces next to the graph bias)."""
    mask = pair_mask.bool()
    rung_logits = rung_logits.masked_fill(~mask, -1.0e30)
    algorithm_logits = algorithm_logits.masked_fill(~mask.any(dim=-1), -1.0e30)
    p = joint_probs(algorithm_logits, rung_logits)
    return (p * regret).sum(dim=(-2, -1)).mean()


def auxiliary_loss(algorithm_logits: torch.Tensor, rung_logits: torch.Tensor,
                   algo_target: torch.Tensor, best_rung: torch.Tensor,
                   pair_mask: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
    """(algorithm CE, per-entrant rung CE averaged over EVERY entrant).

    algo_target [B, C] int64; best_rung [B, C, E] int64 (stored bestRungPerEntrant). The rung CE of
    entrant v is taken on every cell, skipping only (cell, v) whose best rung has no valid pair or
    an entrant with no valid pair at all."""
    mask = pair_mask.bool()
    alg = algorithm_logits.masked_fill(~mask.any(dim=-1), -1.0e30)
    ce_a = F.cross_entropy(alg.reshape(-1, alg.shape[-1]), algo_target.reshape(-1))
    rl = rung_logits.masked_fill(~mask, -1.0e30)
    b, c, e, r = rl.shape
    ce = F.cross_entropy(rl.reshape(-1, r), best_rung.reshape(-1).clamp(0, r - 1), reduction="none").reshape(b, c, e)
    ok = _best_rung_valid(mask, best_rung)
    ce_r = (ce * ok).sum() / ok.sum().clamp(min=1)
    return ce_a, ce_r


def _best_rung_valid(mask: torch.Tensor, best_rung: torch.Tensor) -> torch.Tensor:
    """[B, C, E] float: 1 where best_rung[b, c, v] is a valid rung of entrant v."""
    e, r = mask.shape
    idx = best_rung.clamp(0, r - 1)
    flat = mask.reshape(-1)[(torch.arange(e).reshape(1, 1, e) * r + idx)]
    return (flat & (best_rung < r)).float()


# --------------------------------------------------------------------------- model

class ModelAlgoDepth(nn.Module):
    """camera_pose [B,7] + depth_level [B,1] -> (algorithm_logits [B,C,E], rung_logits [B,C,E,R])."""

    def __init__(self, cells: int, entrants: int, rungs: int, levels: int, pos_scale: float,
                 rung_valid: np.ndarray, hidden: int = 64, depth: int = 2, use_depth: bool = True):
        super().__init__()
        self.cells, self.entrants, self.rungs, self.levels = int(cells), int(entrants), int(rungs), int(levels)
        self.use_depth = bool(use_depth)
        rung_valid = np.asarray(rung_valid, dtype=bool)
        if rung_valid.shape != (entrants, rungs):
            raise ValueError(f"rung_valid shape {rung_valid.shape} != ({entrants}, {rungs})")
        self.register_buffer("inv_pos_scale", torch.tensor(1.0 / max(float(pos_scale), 1e-9)))
        self.register_buffer("depth_gain", torch.tensor((1.0 / max(levels - 1, 1)) if use_depth else 0.0))
        abias = np.where(rung_valid.any(axis=1), 0.0, MASK_BIAS).astype(np.float32)
        rbias = np.where(rung_valid, 0.0, MASK_BIAS).astype(np.float32)
        self.register_buffer("algo_bias", torch.from_numpy(np.tile(abias, (cells, 1))))
        self.register_buffer("rung_bias", torch.from_numpy(np.tile(rbias, (cells, 1, 1))))
        self.register_buffer("pair_mask", torch.from_numpy(rung_valid))
        layers = []
        d_in = POSE_DIM + 1
        for _ in range(depth):
            layers += [nn.Linear(d_in, hidden), nn.GELU()]
            d_in = hidden
        self.trunk = nn.Sequential(*layers)
        self.algo_head = nn.Linear(d_in, cells * entrants)
        self.rung_head = nn.Linear(d_in, cells * entrants * rungs)

    def forward(self, camera_pose: torch.Tensor, depth_level: torch.Tensor):
        pos = camera_pose[:, 0:3] * self.inv_pos_scale
        quat = camera_pose[:, 3:7]
        h = self.trunk(torch.cat([pos, quat, depth_level * self.depth_gain], dim=1))
        a = self.algo_head(h).reshape(-1, self.cells, self.entrants) + self.algo_bias
        r = self.rung_head(h).reshape(-1, self.cells, self.entrants, self.rungs) + self.rung_bias
        return a, r


# --------------------------------------------------------------------------- decode

def decode_pairs(algorithm_logits: np.ndarray, rung_logits: np.ndarray, layout: PairLayout,
                 cached_slots: Optional[Sequence[int]] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Python mirror of AlgoDepthDecoder for a batch. Returns (slots [B, C] int64, uncached [B, C] bool).

    slot is -1 where no cached candidate exists (hold). `cached_slots` None or empty = every slot is cached."""
    a = np.asarray(algorithm_logits, np.float64)
    r = np.asarray(rung_logits, np.float64)
    a = np.where(np.isfinite(a), a, -np.inf)
    r = np.where(np.isfinite(r), r, -np.inf)
    b, c, e = a.shape
    cached = layout.slot_of >= 0
    # Same contract as the C++ decoder and the ONNX stamp nosp.pruned_pairs: None OR
    # an empty list means every slot is cached; a slot outside the table is refused.
    if cached_slots is not None and len(cached_slots) > 0:
        n_slots = int(layout.slot_of.max()) + 1 if layout.slot_of.size else 0
        bad = [s for s in cached_slots if not (0 <= int(s) < n_slots)]
        if bad:
            raise ValueError(f"cached slots outside the ladder table: {bad}")
        keep = np.zeros(n_slots + 1, bool)
        keep[list(cached_slots)] = True
        cached = cached & keep[np.maximum(layout.slot_of, 0)]
    slots = np.full((b, c), -1, np.int64)
    unc = np.zeros((b, c), bool)
    for i in range(b):
        for j in range(c):
            v = int(np.argmax(a[i, j]))
            if np.isfinite(a[i, j, v]):
                rr = int(np.argmax(r[i, j, v]))
                if np.isfinite(r[i, j, v, rr]) and cached[v, rr]:
                    slots[i, j] = layout.slot_of[v, rr]
                    continue
            unc[i, j] = True
            with np.errstate(divide="ignore", invalid="ignore"):
                la = a[i, j] - _lse(a[i, j])
                lr = r[i, j] - np.array([_lse(r[i, j, k]) for k in range(e)])[:, None]
            joint = np.where(cached, la[:, None] + lr, -np.inf)
            joint = np.where(np.isfinite(joint), joint, -np.inf)
            if np.isfinite(joint).any():
                v, rr = np.unravel_index(int(np.argmax(joint)), joint.shape)  # ties: lowest (v, r)
                slots[i, j] = layout.slot_of[v, rr]
    return slots, unc


def _lse(x: np.ndarray) -> float:
    m = np.max(x)
    return float(m + np.log(np.exp(x - m).sum())) if np.isfinite(m) else -np.inf


# --------------------------------------------------------------------------- Gate D

class GateDRefused(RuntimeError):
    """The Gate D verdict says depth is not worth learning (or is unusable)."""


@dataclass(frozen=True)
class GateDecision:
    ok: bool
    reason: str
    source: str


def check_gate_d(verdict_path, workload: str) -> GateDecision:
    """Evaluate a `nosp_partitioner_gradient --depth-audit` JSON (depth_audit_<workload>.json). Fails closed.

    Fields read (DepthAuditJson): "valid" (bool), "workload" ("W_ray"/"W_cull"),
    "depth_worth_learning" (bool), "verdict", "levels_reaching_threshold". `verdict_path` may be the
    JSON file or the audit output directory (then depth_audit_<workload>.json is used)."""
    import json
    from pathlib import Path
    p = Path(verdict_path)
    if p.is_dir():
        p = p / GATE_D_FILE_FMT.format(workload=workload)
    src = str(p)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return GateDecision(False, f"cannot read Gate D verdict {p}: {exc}", src)
    if not isinstance(doc, dict):
        return GateDecision(False, "Gate D verdict is not a JSON object", src)
    if doc.get("workload") != workload:
        return GateDecision(False, f"Gate D file is for workload {doc.get('workload')!r}, not {workload!r}", src)
    if doc.get("valid") is not True:
        return GateDecision(False, "Gate D audit is not valid (no usable cells)", src)
    flag = doc.get("depth_worth_learning")
    if flag is not True:
        return GateDecision(False, f"DEPTH NOT WORTH LEARNING: verdict {doc.get('verdict')!r} "
                                   f"(depth_worth_learning={flag!r}, levels reaching threshold "
                                   f"{doc.get('levels_reaching_threshold')!r})", src)
    return GateDecision(True, f"verdict {doc.get('verdict')!r}; levels reaching threshold "
                              f"{doc.get('levels_reaching_threshold')}", src)
