"""
Model 1 Generalizer ResMLP network definition
(tools/training/nosp_train/model1_architecture.py).

DECISION RECORD (backlog `consolidate-loss-and-architecture-duplication`,
sub-task `single-model1-architecture`): `Model1ResMLP` in THIS module is the
CANONICAL — and only — Model 1 network implementation. The former duplicate
`nosp_train.model1.SplitResMLP` is retired as an implementation and survives
as a thin compatibility façade (a subclass with no architecture code) so its
frozen surface — `forward` as a 3-tuple and `predict`'s exact five keys, both
pinned by tests — stays import-compatible. `Model1ResMLP` was chosen as the
canonical body because its surface is a strict superset: parameterized
offset/depth bands and axis count (used by `nosp_train.train_model1.build_model`
and `ablations.py`), the 4-tuple `forward` that IS the ONNX export contract of
tools/training/train_model1.py::_ExportWrapper, and `forward_with_mode` for the
full head set. Both names construct the SAME module tree with the SAME
state-dict keys, so checkpoints move freely between them; the two historical
`forward` arities cannot both live on one class object, which is why the
compatibility layer is a two-method subclass instead of a plain alias.

Architecture (per .ignore/Model architecture/model_architecture.md section 2 and
the `model1-generalizer` tracker — the "MLP + Fourier encoding" recommendation):

    pose (7) -> optional Fourier lift -> stem -> N pre-norm residual blocks
             -> axis_logits (3)   # {X, Y, Z} split-axis classification
             -> split_offset (1)  # plane offset, scaled sigmoid in (0.1, 0.9)
             -> view_depth_distance (1)  # view-aligned slider t in [0.05, 0.95]
             -> mode_logits (4)   # split-mode classes: 0=X, 1=Y, 2=Z,
                                  # 3=VIEW_DEPTH_MODE (view_depth_mode_label)

Heads:
  * axis head   : Linear(hidden, 3) -> softmax over the three split axes.
  * offset head : Linear(hidden, 1) -> OFFSET_MIN + (OFFSET_MAX - OFFSET_MIN) *
                  sigmoid(...), so the offset is emitted strictly inside the
                  open interval (0.1, 0.9). This matches Task 14's split-offset
                  domain t in [0.1, 0.9] and keeps the head away from the
                  degenerate box faces (t = 0 / t = 1) where a split plane
                  collapses onto the tight bounding-box wall.
  * depth head  : Linear(hidden, 1) squashed into [VIEW_DEPTH_T_MIN,
                  VIEW_DEPTH_T_MAX] (the camera-relative split slider band).
  * mode head   : Linear(hidden, 4) -> the 4-way split-mode classifier of plan
                  stage 3, item 1, head A. Learned here instead of derived
                  post hoc; the target is exactly `view_depth_mode_label`.

The Fourier lift is an in-graph `nn.Module` (not a preprocessing step) so a
future ONNX export can own the encoding inside the graph and the runtime
contract stays "feed the raw normalized 7D pose vector".

This module is import-safe without torch: `TORCH_AVAILABLE` is False and the
`nn.Module` classes are undefined, but the constants and validation helpers
remain usable for error reporting.
"""

from __future__ import annotations

import math
from typing import Dict, Tuple

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - torch-free environments only
    TORCH_AVAILABLE = False

POSE_DIM = 7              # [px, py, pz, qw, qx, qy, qz] (normalized)
AXIS_CLASSES = 3          # {X, Y, Z}
MODE_CLASSES = 4          # {X, Y, Z, VIEW_DEPTH_MODE}: split-mode classes,
                          # exactly the view_depth_mode_label target domain
                          # (0=X, 1=Y, 2=Z, 3=view-aligned depth split).
OFFSET_MIN = 0.1          # split offset lower bound (t >= 0.1)
OFFSET_MAX = 0.9          # split offset upper bound (t <= 0.9)

DEFAULT_HIDDEN_WIDTH = 128
DEFAULT_DEPTH = 4
DEFAULT_FOURIER_BANDS = 4


def _require_torch() -> None:
    if not TORCH_AVAILABLE:
        raise ImportError(
            "model1_architecture requires torch (pip install torch).")


if TORCH_AVAILABLE:

    class PoseFourierEncoder(nn.Module):
        """
        In-graph Fourier lift: gamma(x) = [x, sin(2^k pi x), cos(2^k pi x)]
        for k < bands, applied per input dimension.

        Same harmonic family (2^k frequencies) as the model-architecture
        recommendation so the periodic structure of an orbital camera pose is
        representable before the MLP trunk.
        """

        def __init__(self, bands: int, in_dim: int = POSE_DIM,
                     include_raw: bool = True):
            super().__init__()
            if bands < 0:
                raise ValueError("bands must be >= 0")
            self.bands = int(bands)
            self.in_dim = int(in_dim)
            self.include_raw = bool(include_raw)
            freq = torch.tensor([float(1 << k) for k in range(self.bands)],
                                dtype=torch.float32)
            self.register_buffer("freq", freq, persistent=True)

        @property
        def out_dim(self) -> int:
            if self.bands == 0:
                # forward() returns the input untouched, so the effective width
                # is in_dim whatever include_raw says.
                return self.in_dim
            return self.in_dim * ((1 if self.include_raw else 0) + 2 * self.bands)

        def forward(self, x: "torch.Tensor") -> "torch.Tensor":
            if self.bands == 0:
                return x
            ang = x.unsqueeze(-1) * (math.pi * self.freq.reshape(1, 1, -1))
            parts = [x] if self.include_raw else []
            parts.append(torch.sin(ang).reshape(x.shape[0], -1))
            parts.append(torch.cos(ang).reshape(x.shape[0], -1))
            return torch.cat(parts, dim=1)

    class ResMLPBlock(nn.Module):
        """Pre-norm residual block: x + W2(GELU(W1(LayerNorm(x))))."""

        def __init__(self, width: int):
            super().__init__()
            self.norm = nn.LayerNorm(width)
            self.fc1 = nn.Linear(width, width)
            self.fc2 = nn.Linear(width, width)

        def forward(self, x: "torch.Tensor") -> "torch.Tensor":
            h = F.gelu(self.fc1(self.norm(x)))
            return x + self.fc2(h)

    class Model1ResMLP(nn.Module):
        """
        The canonical Model 1 network (see the module docstring for the
        consolidation decision): Fourier encoder -> residual MLP trunk
        -> (axis_logits[3], offset[1], depth_t[1], mode_logits[4]).

        Forward tuple ORDER is the ONNX export contract of
        tools/training/train_model1.py::_ExportWrapper: (axis_logits,
        split_offset, view_depth_distance, mode_logits) — the three historical
        outputs keep their positions and semantics, `mode_logits` is appended.

        `offset` is a scaled sigmoid, so the head can only emit the interior of
        the build's split range (OFFSET_MIN, OFFSET_MAX); the training script
        clamps its targets to the same band so prediction and label always live
        in the same domain.

        `depth_t` is the camera-relative view-aligned split position, squashed
        into [VIEW_DEPTH_T_MIN, VIEW_DEPTH_T_MAX] on the same principle. It is a
        THIRD output rather than a wider axis head so the exported ONNX graph
        can keep `axis_logits` at 3 wide and add `view_depth_distance` beside
        `split_offset`.

        `mode_logits` is the 4-way split-mode head (plan stage 3, item 1,
        head A): class 0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE, i.e. exactly the
        `view_depth_mode_label` target domain. It is a separate head beside the
        3-wide `axis_logits`, whose name, width and semantics must not move.
        """

        # Mirrors kMinViewDepthT/kMaxViewDepthT from
        # include/nosp/spatial/ViewAlignedSplitter.hpp: a split at either band
        # end collapses the partition to one side, so the head must not be able
        # to reach them.
        VIEW_DEPTH_T_MIN = 0.05
        VIEW_DEPTH_T_MAX = 0.95

        def __init__(self,
                     input_dim: int = POSE_DIM,
                     hidden_width: int = DEFAULT_HIDDEN_WIDTH,
                     depth: int = DEFAULT_DEPTH,
                     fourier_bands: int = DEFAULT_FOURIER_BANDS,
                     include_raw: bool = True,
                     num_axes: int = AXIS_CLASSES,
                     offset_min: float = OFFSET_MIN,
                     offset_max: float = OFFSET_MAX,
                     depth_min: float = VIEW_DEPTH_T_MIN,
                     depth_max: float = VIEW_DEPTH_T_MAX):
            super().__init__()
            if depth < 1:
                raise ValueError("depth must be >= 1")
            if fourier_bands < 0:
                raise ValueError("fourier_bands must be >= 0")
            if hidden_width < 1:
                raise ValueError("hidden_width must be >= 1")
            if num_axes < 2:
                raise ValueError("num_axes must be >= 2")
            if not (0.0 <= offset_min < offset_max <= 1.0):
                raise ValueError("need 0 <= offset_min < offset_max <= 1")
            if not (0.0 <= depth_min < depth_max <= 1.0):
                raise ValueError("need 0 <= depth_min < depth_max <= 1")

            self.input_dim = int(input_dim)
            self.hidden_width = int(hidden_width)
            self.depth = int(depth)
            self.fourier_bands = int(fourier_bands)
            self.num_axes = int(num_axes)
            self.offset_min = float(offset_min)
            self.offset_max = float(offset_max)
            self.offset_span = self.offset_max - self.offset_min
            self.depth_min = float(depth_min)
            self.depth_max = float(depth_max)
            self.depth_span = self.depth_max - self.depth_min

            self.encoder = PoseFourierEncoder(fourier_bands, self.input_dim,
                                              include_raw)
            self.stem = nn.Linear(self.encoder.out_dim, self.hidden_width)
            self.blocks = nn.ModuleList(
                [ResMLPBlock(self.hidden_width) for _ in range(self.depth)])
            self.trunk_norm = nn.LayerNorm(self.hidden_width)
            self.axis_head = nn.Linear(self.hidden_width, self.num_axes)
            self.offset_head = nn.Linear(self.hidden_width, 1)
            self.depth_head = nn.Linear(self.hidden_width, 1)
            self.mode_head = nn.Linear(self.hidden_width, MODE_CLASSES)

        def forward(self, pose: "torch.Tensor") -> Tuple["torch.Tensor",
                                                         "torch.Tensor",
                                                         "torch.Tensor",
                                                         "torch.Tensor"]:
            """(axis_logits, split_offset, view_depth_distance, mode_logits)."""
            return self.forward_with_mode(pose)

        def forward_with_mode(self, pose: "torch.Tensor"
                              ) -> Tuple["torch.Tensor", "torch.Tensor",
                                         "torch.Tensor", "torch.Tensor"]:
            """
            The full head set — (axis_logits, split_offset,
            view_depth_distance, mode_logits) — the ONE forward computation of
            the network. `forward` is this tuple unchanged; compatibility
            facades that narrow `forward` (e.g. `model1.SplitResMLP`'s frozen
            3-tuple) still compute through this method, so there is exactly
            one body of forward math.
            """
            h = self.stem(self.encoder(pose))
            for block in self.blocks:
                h = block(h)
            h = self.trunk_norm(h)
            axis_logits = self.axis_head(h)
            offset = self.offset_min + self.offset_span * torch.sigmoid(
                self.offset_head(h))
            depth_t = self.depth_min + self.depth_span * torch.sigmoid(
                self.depth_head(h))
            mode_logits = self.mode_head(h)
            return axis_logits, offset, depth_t, mode_logits

        @torch.no_grad()
        def predict(self, pose: "torch.Tensor") -> Dict[str, "torch.Tensor"]:
            # The dict keeps its historical five keys (the SplitResMLP facade's
            # key set is a frozen consumer contract); mode predictions ride the
            # forward tuple's fourth element instead. Read through
            # forward_with_mode so a compatibility facade that narrows
            # `forward` to its own frozen tuple still predicts identically.
            logits, offset, depth_t, _mode_logits = self.forward_with_mode(pose)
            return {"axis_logits": logits,
                    "axis_probs": torch.softmax(logits, dim=1),
                    "axis": logits.argmax(dim=1),
                    "offset": offset,
                    "depth_t": depth_t}


def build_model(input_dim: int = POSE_DIM,
                hidden_width: int = DEFAULT_HIDDEN_WIDTH,
                depth: int = DEFAULT_DEPTH,
                fourier_bands: int = DEFAULT_FOURIER_BANDS,
                include_raw: bool = True,
                num_axes: int = AXIS_CLASSES,
                offset_min: float = OFFSET_MIN,
                offset_max: float = OFFSET_MAX) -> "Model1ResMLP":
    """Construct the Model 1 ResMLP (architecture only, no data dependency)."""
    _require_torch()
    return Model1ResMLP(input_dim=input_dim, hidden_width=hidden_width,
                        depth=depth, fourier_bands=fourier_bands,
                        include_raw=include_raw, num_axes=num_axes,
                        offset_min=offset_min, offset_max=offset_max)


def count_parameters(model: "nn.Module") -> int:
    """Total trainable parameters (used for the training log line)."""
    _require_torch()
    return int(sum(p.numel() for p in model.parameters() if p.requires_grad))
