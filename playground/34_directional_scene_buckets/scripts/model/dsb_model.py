"""Model D: directional build-parameter predictor (plan Stage 2 Item 8).

MLP 3 x 128 (Linear, LayerNorm, GELU) on the standardized 35-d descriptor, 4 heads:
root_mode_logits [B,4], root_t [B,1] (0.1 + 0.8*sigmoid), alpha_logits [B,5], leaf_logits [B,3].
Standardization mean/std are buffers, so they become ONNX constants.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Sequence

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

from dsb_dataset import (ALPHA_COUNT, DESCRIPTOR_DIMS, LEAF_COUNT, DsbDataset, decompose, t_value)

HIDDEN, DEPTH = 128, 3
LOSS_WEIGHTS = (1.0, 1.0, 0.5, 0.5)       # mode, root_t, alpha, leaf
INPUT_NAME = "scene_face_descriptor"
OUTPUT_NAMES = ("root_mode_logits", "root_t", "alpha_logits", "leaf_logits")


class DsbModel(nn.Module):
    def __init__(self, mean: np.ndarray, std: np.ndarray, hidden: int = HIDDEN, depth: int = DEPTH):
        super().__init__()
        self.register_buffer("mean", torch.as_tensor(np.asarray(mean, np.float32)).reshape(1, -1))
        self.register_buffer("std", torch.as_tensor(np.asarray(std, np.float32)).reshape(1, -1))
        layers, d = [], DESCRIPTOR_DIMS
        for _ in range(depth):
            layers += [nn.Linear(d, hidden), nn.LayerNorm(hidden), nn.GELU()]
            d = hidden
        self.trunk = nn.Sequential(*layers)
        self.mode = nn.Linear(hidden, 4)
        self.t = nn.Linear(hidden, 1)
        self.alpha = nn.Linear(hidden, ALPHA_COUNT)
        self.leaf = nn.Linear(hidden, LEAF_COUNT)

    def forward(self, x):
        h = self.trunk((x - self.mean) / self.std)
        return self.mode(h), 0.1 + 0.8 * torch.sigmoid(self.t(h)), self.alpha(h), self.leaf(h)


def fit_standardizer(desc: np.ndarray):
    mean = desc.mean(0)
    std = desc.std(0)
    return mean.astype(np.float32), np.where(std < 1e-6, 1.0, std).astype(np.float32)


@dataclass
class Targets:
    mode_mask: torch.Tensor     # [N,4]  multi-hot over tie set (plus winner)
    alpha_mask: torch.Tensor    # [N,5]
    leaf_mask: torch.Tensor     # [N,3]
    t_target: torch.Tensor      # [N,1] winner t (0 where not forced)
    t_valid: torch.Tensor       # [N,1] 1 where winner is a forced root


def build_targets(ds: DsbDataset) -> Targets:
    n = len(ds.rows)
    m = np.zeros((n, 4), np.float32)
    a = np.zeros((n, ALPHA_COUNT), np.float32)
    l = np.zeros((n, LEAF_COUNT), np.float32)
    t = np.zeros((n, 1), np.float32)
    tv = np.zeros((n, 1), np.float32)
    for i, r in enumerate(ds.rows):
        for cid in set(r.tie_ids) | {r.winner}:      # the winner is always in its own tie set
            mode, _, al, lf = decompose(cid)
            m[i, mode] = a[i, al] = l[i, lf] = 1.0
        mode, step, _, _ = decompose(r.winner)
        if mode != 0:
            t[i, 0] = t_value(step)
            tv[i, 0] = 1.0
    return Targets(*(torch.as_tensor(v) for v in (m, a, l, t, tv)))


def tie_set_nll(logits: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """-log sum_{c in tie set} p(c), per row. A singleton mask equals cross-entropy."""
    neg = torch.finfo(logits.dtype).min
    return torch.logsumexp(logits, 1) - torch.logsumexp(logits.masked_fill(mask <= 0, neg), 1)


def dsb_loss(out: Sequence[torch.Tensor], tg: Targets, idx=None):
    mode, t, alpha, leaf = out
    sel = (lambda v: v) if idx is None else (lambda v: v[idx])
    lm = tie_set_nll(mode, sel(tg.mode_mask)).mean()
    la = tie_set_nll(alpha, sel(tg.alpha_mask)).mean()
    ll = tie_set_nll(leaf, sel(tg.leaf_mask)).mean()
    valid = sel(tg.t_valid)
    sl1 = F.smooth_l1_loss(t, sel(tg.t_target), reduction="none")
    lt = (sl1 * valid).sum() / valid.sum().clamp(min=1.0)     # masked for Sah winners
    w = LOSS_WEIGHTS
    return w[0] * lm + w[1] * lt + w[2] * la + w[3] * ll, (lm, lt, la, ll)


def weights_sha256(model: nn.Module) -> str:
    h = hashlib.sha256()
    for k, v in sorted(model.state_dict().items()):
        h.update(k.encode())
        h.update(v.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()
