"""Convolutional head for idea 202 (torch). Pose features -> dense stem -> small transposed-convolution decoder to the
8 x 8 tile grid -> two channels: the cutoff (sigmoid) and the margin (softplus, never negative).

Shapes (batch B):
  input   (B, 30)        the 30 pose features of idea 185 (features.py, the same columns as idea 193's fast features)
  stem    (B, 16*2*2)    dense, then reshaped to (B, 16, 2, 2)
  up1     (B, 16, 4, 4)  transposed convolution, kernel 4, stride 2
  up2     (B, 8, 8, 8)   transposed convolution, kernel 4, stride 2
  head    (B, 2, 8, 8)   1 x 1 convolution: channel 0 = cutoff, channel 1 = margin (before the activations)

Cell order: row-major over the 8 x 8 grid, so flat cell index = row * 8 + col. The evaluator's columns
t_grid_pred_00 .. t_grid_pred_63 follow this order.

Nothing here reads a file or trains. Training is in train_conv.py (CUDA only).
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

N_FEATURES = 30
GRID_SIDE = 8
GRID_CELLS = GRID_SIDE * GRID_SIDE  # 64
MARGIN_BIAS_START = -4.0            # bias of the margin channel at construction (softplus of it is below 0.05)


class ConvCutoffHead(nn.Module):
    def __init__(self, n_in: int = N_FEATURES, stem_hidden: int = 64, base: int = 16, mid: int = 16,
                 last: int = 8) -> None:
        super().__init__()
        self.base = int(base)
        self.stem = nn.Sequential(
            nn.Linear(int(n_in), int(stem_hidden)),
            nn.ReLU(),
            nn.Linear(int(stem_hidden), self.base * 2 * 2),
            nn.ReLU(),
        )
        self.up1 = nn.ConvTranspose2d(self.base, int(mid), kernel_size=4, stride=2, padding=1)  # 2x2 -> 4x4
        self.up2 = nn.ConvTranspose2d(int(mid), int(last), kernel_size=4, stride=2, padding=1)  # 4x4 -> 8x8
        self.head = nn.Conv2d(int(last), 2, kernel_size=1)
        # The margin channel starts small: softplus(-4) is about 0.018, so the first margins are near zero.
        with torch.no_grad():
            nn.init.constant_(self.head.bias[1:2], MARGIN_BIAS_START)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.stem(x).reshape(-1, self.base, 2, 2)
        h = F.relu(self.up1(h))
        h = F.relu(self.up2(h))
        o = self.head(h)                       # (B, 2, 8, 8) before the activations
        cutoff = torch.sigmoid(o[:, 0:1])      # in (0, 1), as idea 185's sigmoid heads
        margin = F.softplus(o[:, 1:2])         # >= 0 by construction
        return torch.cat([cutoff, margin], dim=1)


def split_cells(out: torch.Tensor):
    """(B, 2, 8, 8) -> cutoff (B, 64) and margin (B, 64), row-major cells."""
    n = out.shape[0]
    return out[:, 0].reshape(n, GRID_CELLS), out[:, 1].reshape(n, GRID_CELLS)


def weights_hash(state: Dict[str, Any]) -> str:
    """sha256 over every tensor in name order (float32 bytes). The same weights give the same hash on any run."""
    h = hashlib.sha256()
    for name in sorted(state):
        arr = state[name].detach().cpu().contiguous().to(torch.float32).numpy()
        h.update(name.encode("utf-8"))
        h.update(np.ascontiguousarray(arr).tobytes())
    return h.hexdigest()
