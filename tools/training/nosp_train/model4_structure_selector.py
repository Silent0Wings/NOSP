"""
Model 4 (structure selector): network, expected-cost loss, features, splits, Gate 1 check.

Contract (plan_partitioner_gradient.md, Model 4):
    inputs   camera_pose  float32 [B, 7]   p (xyz) + q (xyzw), raw world units
             depth_level  float32 [B, 1]   the distance-shell index, as a float
    output   structure_logits float32 [B, C, n]   C cells, n bucket slots

Decisions the owner should review (also listed in the task report):
  * camera_pose is built from the stored (eye, target) pair: q is the look-at
    rotation (camera -Z toward the target, world +Y up; shortest-arc fallback
    when parallel), canonicalised to w >= 0. The labeler deliberately does not
    store a quaternion, so the exact convention of Model 1's encoder is not
    available to this file; if it differs, change `look_at_quaternion` only.
  * depth_level is an ordinal scalar (index / (levels-1)), not a learned
    embedding: an embedding row for a held-out shell (distance_holdout split)
    would never be trained. The scale is baked into the graph.
  * the trunk is a plain GELU MLP; the "shared Model 1 ResMLP + Fourier lift"
    of the plan is NOT reused here (it is not a separable module in this repo).
  * slots that were never counted (all-zero counters) are masked out of the
    softmax by a constant additive bias baked into the graph.

Cost normalisation: per (pose, cell), r_s = (c_s - min_valid c) / (mean_valid c + eps).
It is >= 0, exactly 0 at the oracle slot, bounded by n, invariant to the cost
scale, and keeps the argmin of the C++ labeler. The expected-cost loss is
mean over (pose, cell) of sum_s softmax(logits)_s * r_s, so it is minimal
(zero) exactly when all mass sits on the oracle (or any tied) slot.

Per-slot costs are available: records.bin stores the raw counters of every slot
(see nosp_gradient_schema), so nothing here is winner-only.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

POSE_DIM = 7
SPLITS = ("interleaved", "cap_holdout", "distance_holdout")
VARIANTS = ("whole-view", "mesh-chunks", "frustum-cells")
HOLDOUT_FRACTION = 0.2
INTERLEAVE_MODULUS = 5
INTERLEAVE_RESIDUE = 4
GATE1_MIN_POOLED_PCT = 1.0
MASK_BIAS = -1.0e4
EPS = 1.0e-12


# --------------------------------------------------------------------------- features

def look_at_quaternion(pos: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Look-at rotation as unit quaternions [N, 4] (x, y, z, w), w >= 0.

    Camera forward is -Z in camera space; world up is +Y. When the view is
    (anti)parallel to +Y, +X is used as the up reference.
    """
    pos = np.asarray(pos, dtype=np.float64).reshape(-1, 3)
    target = np.asarray(target, dtype=np.float64).reshape(-1, 3)
    fwd = target - pos
    fwd /= np.maximum(np.linalg.norm(fwd, axis=1, keepdims=True), EPS)
    up = np.tile(np.array([0.0, 1.0, 0.0]), (len(fwd), 1))
    para = np.abs(np.sum(fwd * up, axis=1)) > 0.999999
    up[para] = np.array([1.0, 0.0, 0.0])
    right = np.cross(fwd, up)
    right /= np.maximum(np.linalg.norm(right, axis=1, keepdims=True), EPS)
    true_up = np.cross(right, fwd)
    # Rotation matrix with columns (right, true_up, -fwd).
    m = np.stack([right, true_up, -fwd], axis=2)  # [N, 3, 3]
    m00, m11, m22 = m[:, 0, 0], m[:, 1, 1], m[:, 2, 2]
    tr = m00 + m11 + m22
    q = np.zeros((len(m), 4))
    s0 = np.sqrt(np.maximum(1.0 + tr, 0)) * 2
    s1 = np.sqrt(np.maximum(1.0 + m00 - m11 - m22, 0)) * 2
    s2 = np.sqrt(np.maximum(1.0 + m11 - m00 - m22, 0)) * 2
    s3 = np.sqrt(np.maximum(1.0 + m22 - m00 - m11, 0)) * 2
    c0 = tr > 0
    c1 = ~c0 & (m00 >= m11) & (m00 >= m22)
    c2 = ~c0 & ~c1 & (m11 >= m22)
    c3 = ~c0 & ~c1 & ~c2
    def put(mask, x, y, z, w):
        q[mask] = np.stack([x[mask], y[mask], z[mask], w[mask]], axis=1)
    put(c0, (m[:, 2, 1] - m[:, 1, 2]) / np.maximum(s0, EPS), (m[:, 0, 2] - m[:, 2, 0]) / np.maximum(s0, EPS),
        (m[:, 1, 0] - m[:, 0, 1]) / np.maximum(s0, EPS), s0 / 4)
    put(c1, s1 / 4, (m[:, 0, 1] + m[:, 1, 0]) / np.maximum(s1, EPS), (m[:, 0, 2] + m[:, 2, 0]) / np.maximum(s1, EPS),
        (m[:, 2, 1] - m[:, 1, 2]) / np.maximum(s1, EPS))
    put(c2, (m[:, 0, 1] + m[:, 1, 0]) / np.maximum(s2, EPS), s2 / 4, (m[:, 1, 2] + m[:, 2, 1]) / np.maximum(s2, EPS),
        (m[:, 0, 2] - m[:, 2, 0]) / np.maximum(s2, EPS))
    put(c3, (m[:, 0, 2] + m[:, 2, 0]) / np.maximum(s3, EPS), (m[:, 1, 2] + m[:, 2, 1]) / np.maximum(s3, EPS), s3 / 4,
        (m[:, 1, 0] - m[:, 0, 1]) / np.maximum(s3, EPS))
    q /= np.maximum(np.linalg.norm(q, axis=1, keepdims=True), EPS)
    q[q[:, 3] < 0] *= -1.0
    return q


def camera_pose_features(pos: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Raw 7-D camera_pose [N, 7] float32: eye position + look-at quaternion."""
    pos = np.asarray(pos, dtype=np.float64).reshape(-1, 3)
    return np.concatenate([pos, look_at_quaternion(pos, target)], axis=1).astype(np.float32)


# --------------------------------------------------------------------------- costs

def normalized_costs(costs: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """[P, C, n] costs -> regret in [0, n]: (c - min_valid) / (mean_valid + eps).

    Invalid slots are reported as the row's maximum regret (they are masked out
    of the softmax anyway)."""
    costs = np.asarray(costs, dtype=np.float64)
    valid = np.asarray(valid, dtype=bool)
    if not valid.any():
        raise ValueError("no valid slot")
    cv = costs[..., valid]
    lo = cv.min(axis=-1, keepdims=True)
    mean = cv.mean(axis=-1, keepdims=True)
    reg = (costs - lo) / (mean + EPS)
    if (~valid).any():
        worst = reg[..., valid].max(axis=-1, keepdims=True)
        reg[..., ~valid] = np.broadcast_to(worst, reg[..., ~valid].shape)
    return reg.astype(np.float32)


def expected_cost_loss(logits: torch.Tensor, regret: torch.Tensor,
                       slot_mask: Optional[torch.Tensor] = None) -> torch.Tensor:
    """Mean over (B, C) of sum_s softmax(logits)_s * regret_s; masked slots get zero mass."""
    if slot_mask is not None:
        logits = logits.masked_fill(~slot_mask.bool(), -1.0e30)
    p = torch.softmax(logits, dim=-1)
    return (p * regret).sum(dim=-1).mean()


# --------------------------------------------------------------------------- model

class Model4(nn.Module):
    """camera_pose [B,7] + depth_level [B,1] -> structure_logits [B,C,n]."""

    def __init__(self, cells: int, slots: int, levels: int, pos_scale: float,
                 slot_mask: np.ndarray, hidden: int = 64, depth: int = 2, use_depth: bool = True):
        super().__init__()
        self.cells, self.slots, self.levels = int(cells), int(slots), int(levels)
        self.use_depth = bool(use_depth)
        self.register_buffer("inv_pos_scale", torch.tensor(1.0 / max(float(pos_scale), 1e-9)))
        self.register_buffer("depth_gain", torch.tensor((1.0 / max(levels - 1, 1)) if use_depth else 0.0))
        bias = np.where(np.asarray(slot_mask, dtype=bool), 0.0, MASK_BIAS).astype(np.float32)
        self.register_buffer("slot_bias", torch.from_numpy(np.tile(bias, (cells, 1))))
        layers = []
        d_in = POSE_DIM + 1
        for _ in range(depth):
            layers += [nn.Linear(d_in, hidden), nn.GELU()]
            d_in = hidden
        layers.append(nn.Linear(d_in, cells * slots))
        self.net = nn.Sequential(*layers)

    def forward(self, camera_pose: torch.Tensor, depth_level: torch.Tensor) -> torch.Tensor:
        pos = camera_pose[:, 0:3] * self.inv_pos_scale
        quat = camera_pose[:, 3:7]
        x = torch.cat([pos, quat, depth_level * self.depth_gain], dim=1)
        return self.net(x).reshape(-1, self.cells, self.slots) + self.slot_bias


def state_hash(model: nn.Module) -> str:
    """SHA-256 over the state_dict tensors (sorted by key), the determinism witness."""
    h = hashlib.sha256()
    for key in sorted(model.state_dict()):
        t = model.state_dict()[key].detach().cpu().contiguous()
        h.update(key.encode())
        h.update(t.numpy().tobytes())
    return h.hexdigest()


# --------------------------------------------------------------------------- splits

def make_split(split: str, pos: np.ndarray, target: np.ndarray, depth_level: np.ndarray,
               distance: np.ndarray) -> np.ndarray:
    """Boolean validation mask [P] for a named split (train = ~mask)."""
    n = len(pos)
    k = max(1, math.ceil(HOLDOUT_FRACTION * n))
    if split == "interleaved":
        return (np.arange(n) % INTERLEAVE_MODULUS) == INTERLEAVE_RESIDUE
    if split == "cap_holdout":
        d = np.asarray(pos, np.float64) - np.asarray(target, np.float64)
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), EPS)
        order = np.argsort(-d[:, 2], kind="stable")  # cap around +Z
        val = np.zeros(n, bool)
        val[order[:k]] = True
        return val
    if split == "distance_holdout":
        levels = np.unique(depth_level)
        if len(levels) > 1:
            return depth_level == levels.max()
        order = np.argsort(-np.asarray(distance), kind="stable")
        val = np.zeros(n, bool)
        val[order[:k]] = True
        return val
    raise ValueError(f"unknown split {split!r}; expected one of {SPLITS}")


# --------------------------------------------------------------------------- Gate 1

class Gate1Refused(RuntimeError):
    """The playground Gate 1 verdict says there is nothing to learn (or is unusable)."""


@dataclass(frozen=True)
class GateDecision:
    ok: bool
    reason: str
    source: str


def _norm(s: str) -> str:
    return str(s).replace("_", "-").lower()


def check_gate1(verdict_path: Path, variant: str, workload: str) -> GateDecision:
    """Evaluate the playground Gate 1 JSON for (variant, workload). Fails closed.

    Accepted files (both written by playground/10_*/scripts/run_flow.py):
      verdict.json     {"idea", "verdict": "PASS"|"FAIL"|"ERROR", "key_metrics":
                        {"netGainPct_pooled_<workload>": percent, ...}}
                       -> ok only if verdict == PASS and the pooled net oracle
                          gain of `workload` is >= 1 %.
      gate1_rules.json {"variant", "survivingWorkloads": [...], "allNothingToLearn"}
                       -> ok only if `workload` survives and not allNothingToLearn.
    """
    try:
        doc = json.loads(Path(verdict_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return GateDecision(False, f"cannot read Gate 1 verdict {verdict_path}: {exc}", str(verdict_path))
    src = str(verdict_path)
    if not isinstance(doc, dict):
        return GateDecision(False, "Gate 1 verdict is not a JSON object", src)

    if "survivingWorkloads" in doc and "verdict" not in doc:  # gate1_rules.json
        v = doc.get("variant")
        if v is None or _norm(v) != _norm(variant):
            return GateDecision(False, f"Gate 1 file is for variant {v!r}, not {variant!r}", src)
        if doc.get("allNothingToLearn") is True:
            return GateDecision(False, "NOTHING TO LEARN: allNothingToLearn is true", src)
        if workload not in (doc.get("survivingWorkloads") or []):
            return GateDecision(False, f"NOTHING TO LEARN: workload {workload} did not survive Gate 1", src)
        return GateDecision(True, f"workload {workload} survives Gate 1", src)

    idea = _norm(doc.get("idea", ""))
    if _norm(variant) not in idea:
        return GateDecision(False, f"verdict is for idea {doc.get('idea')!r}, not variant {variant!r}", src)
    if doc.get("verdict") != "PASS":
        return GateDecision(False, f"NOTHING TO LEARN: Gate 1 verdict is {doc.get('verdict')!r}", src)
    gain = (doc.get("key_metrics") or {}).get(f"netGainPct_pooled_{workload}")
    if not isinstance(gain, (int, float)) or isinstance(gain, bool):
        return GateDecision(False, f"verdict has no netGainPct_pooled_{workload}", src)
    if not (gain >= GATE1_MIN_POOLED_PCT):  # NaN fails closed
        return GateDecision(False, f"NOTHING TO LEARN: pooled net oracle gain {gain:.4f} % < "
                                   f"{GATE1_MIN_POOLED_PCT} % for {workload}", src)
    return GateDecision(True, f"pooled net oracle gain {gain:.4f} % >= {GATE1_MIN_POOLED_PCT} %", src)
