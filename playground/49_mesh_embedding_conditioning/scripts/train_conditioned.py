"""
Idea 49: idea 09's recursive model with a mesh descriptor added to its step.

    h_child = SiLU(fc2(SiLU(fc1([h_parent, g_local, v_cam]) + W_d d)))

d is the mesh's eight geometry descriptors (scripts/geometry_descriptors.py, the ones idea 17 used), as a
z-score against the fold's training meshes only. W_d starts at zero and draws nothing from the random
stream, so for a given seed the conditioned model starts as the no-descriptor model, to the bit, and any
difference between the two arms comes from what training does with d. With a descriptor of all zeros this
trainer writes the no-descriptor trainer's graph to the byte, which test_conditioned.py checks.

The loss is idea 48's weighted_loss at weight 1.0, called and not restated. It hands a batch's "camera" to
batched_recursive_forward, which hands it to the model's step untouched, so the descriptor rides in that
tensor's extra columns and ConditionedStep.step takes it back out.

The deployed graph keeps idea 09's contract (CONTRACT.md section 4): nosp_recursive_eval and the walks feed
node_features, camera_features and parent_index, and nothing else. For one mesh d is a constant, so W_d d is
a constant added to fc1, which is exactly a change of fc1's bias. export_graph writes that: a plain
RecursiveNodeModel graph per held-out mesh, by the repository's own exporter, with no new input and no
change to any tool.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Mapping, Sequence, Tuple

import numpy as np

_playground = Path(__file__).resolve().parents[2]
if str(_playground / "_shared") not in sys.path:
    sys.path.insert(0, str(_playground / "_shared"))
# Appended, not inserted: idea 48's folder holds a run_flow.py too, and the caller's own must win.
for _folder in (_playground / "48_failure_mining_curriculum" / "scripts", _playground.parent / "scripts"):
    if str(_folder) not in sys.path:
        sys.path.append(str(_folder))

import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
import geometry_descriptors as gd  # type: ignore # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402
import torch.nn.functional as F  # noqa: E402
import train_weighted as T  # type: ignore # noqa: E402
from nosp_train.models_recursive import (CAMERA_FEATURE_DIM, DEFAULT_LEVELS, DEFAULT_MAX_NODES, RecursiveNodeModel,  # type: ignore # noqa: E402
                                         export_onnx)

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "descriptors.json"


# -- the config and the descriptor ------------------------------------------------------

@dataclass(frozen=True)
class Config:
    features: Tuple[str, ...]
    min_std: float
    max_ratio_vs_heuristic: float
    max_ratio_vs_no_descriptor: float


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    features = tuple(str(f) for f in raw["features"])
    if features != tuple(gd.FEATURE_NAMES):
        raise ValueError(f"{path}: features {features} are not geometry_descriptors' {gd.FEATURE_NAMES}")
    return Config(features, float(raw["normalization"]["min_std"]), float(raw["gate"]["max_ratio_vs_heuristic"]),
                  float(raw["gate"]["max_ratio_vs_no_descriptor"]))


def descriptor(mesh_path: Path) -> np.ndarray:
    """The mesh's raw eight descriptors, computed from the file."""
    return np.asarray(gd.extract_mesh_descriptors(Path(mesh_path)), np.float64)


# -- normalization ----------------------------------------------------------------------

@dataclass(frozen=True)
class Normalization:
    mean: np.ndarray
    std: np.ndarray

    def apply(self, raw: np.ndarray) -> np.ndarray:
        return (np.asarray(raw, np.float64) - self.mean) / self.std


def fit_normalization(train_meshes: Sequence[str], descriptors: Mapping[str, np.ndarray], min_std: float) -> Normalization:
    """Mean and population std over `train_meshes`, reading no other entry of `descriptors`, so nothing of
    a held-out mesh can reach them. A feature constant on those meshes keeps a std of 1: its z is 0 on every
    training mesh, so its weights get no gradient, stay at zero, and it has no effect on any mesh."""
    stacked = np.stack([np.asarray(descriptors[name], np.float64) for name in train_meshes])
    std = stacked.std(axis=0)
    return Normalization(stacked.mean(axis=0), np.where(std > float(min_std), std, 1.0))


# -- the model --------------------------------------------------------------------------

class ConditionedStep(RecursiveNodeModel):
    """RecursiveNodeModel with W_d added to the step's first layer. super().__init__ draws the same
    weights from the random stream; a plain zero tensor draws nothing after them."""

    def __init__(self, descriptor_dim: int):
        super().__init__()
        if int(descriptor_dim) < 1:
            raise ValueError(f"descriptor_dim must be at least 1, got {descriptor_dim}")
        self.descriptor_dim = int(descriptor_dim)
        self.descriptor_weight = nn.Parameter(torch.zeros(self.hidden_size, self.descriptor_dim))

    def conditioned_step(self, h, g_local, v_cam, mesh_descriptor):
        x = torch.cat([h, g_local, v_cam], dim=1)
        first = self.step_fc1(x) + mesh_descriptor @ self.descriptor_weight.T
        return F.silu(self.step_fc2(F.silu(first)))

    def step(self, h_parent, node_features, camera_features):
        """What step_level calls: the descriptor is camera_features' columns past the frozen twelve."""
        return self.conditioned_step(h_parent, node_features, camera_features[:, :CAMERA_FEATURE_DIM],
                                     camera_features[:, CAMERA_FEATURE_DIM:])

    def forward(self, h, g_local, v_cam, mesh_descriptor):
        """One step and idea 09's heads: (axis_logits, t_offset, is_leaf, h_child)."""
        hidden = self.conditioned_step(h, g_local, v_cam, mesh_descriptor)
        return (*self.heads(hidden), hidden)


def conditioned_batches(batches: Mapping[int, Dict], z: np.ndarray) -> Dict[int, Dict]:
    """The same batches, each camera tensor carrying `z` in extra columns. Other tensors are shared."""
    values = torch.as_tensor(np.asarray(z, np.float32))
    out: Dict[int, Dict] = {}
    for view, batch in batches.items():
        lanes = values.reshape(1, -1).expand(batch["camera"].shape[0], -1)
        out[view] = {**batch, "camera": torch.cat([batch["camera"], lanes], dim=1)}
    return out


# -- training and the deployed graph ----------------------------------------------------

def train(batches: Mapping[int, Dict], *, seed: int, epochs: int) -> Tuple[ConditionedStep, Dict[str, float]]:
    """The recipe's training as idea 48's train writes it: seed, model, full-batch Adam at its learning
    rate, its loss at weight 1.0 for every view. `batches` come from conditioned_batches."""
    if not batches:
        raise ValueError("no training views")
    descriptor_dim = int(next(iter(batches.values()))["camera"].shape[1]) - CAMERA_FEATURE_DIM
    torch.manual_seed(int(seed))
    model = ConditionedStep(descriptor_dim)
    optimizer = torch.optim.Adam(model.parameters(), lr=T.LEARNING_RATE)
    weights = {key: 1.0 for key in batches}
    model.train()
    first = last = float("nan")
    for epoch in range(int(epochs)):
        optimizer.zero_grad(set_to_none=True)
        total, parts = T.weighted_loss(model, batches, weights)
        total.backward()
        optimizer.step()
        last = parts["total"]
        if epoch == 0:
            first = last
    model.eval()
    return model, {"first_loss": first, "final_loss": last, "views": len(batches)}


def baked(model: ConditionedStep, z: np.ndarray) -> RecursiveNodeModel:
    """A plain RecursiveNodeModel computing what `model` computes for this one descriptor: W_d z is added
    to fc1's bias. `model` is left as it was."""
    state = {name: value.clone() for name, value in model.state_dict().items()}
    weight = state.pop("descriptor_weight")
    state["step_fc1.bias"] = state["step_fc1.bias"] + weight @ torch.as_tensor(np.asarray(z, np.float32))
    plain = RecursiveNodeModel()
    plain.load_state_dict(state)
    plain.eval()
    return plain


def export_graph(model: ConditionedStep, z: np.ndarray, out_path: Path) -> Path:
    """Idea 09's graph, for the mesh whose normalized descriptor is `z`."""
    return export_onnx(baked(model, z), Path(out_path), levels=DEFAULT_LEVELS, max_nodes=DEFAULT_MAX_NODES)
