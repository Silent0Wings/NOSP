"""
Recursive node-wise predictor: shared step model, level-batched forward and the
frozen ONNX export (tools/training/nosp_train/models_recursive.py).

Python half of ``CONTRACT.md`` §3.4 and §4 (playground
``09_recursive_node_wise_predictor``). Spec:
``.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md`` §4.2.

The model is ONE shared step function applied recursively down the partition
tree::

    h_child = SiLU(fc2(SiLU(fc1([h_parent, g_local, v_cam]))))

with ``h_parent`` 64-wide (``kHiddenSize``), ``g_local`` the 24-float node
feature vector and ``v_cam`` the 12-float camera vector, so the step input is
``64 + 24 + 12 = 100``. A learned root embedding supplies ``h_parent`` for a
root slot. Heads: ``axis_logits[3]``, ``t_offset[1]`` (sigmoid),
``is_leaf[1]`` (sigmoid).

RECURSION SEMANTICS (read this before comparing against the C++ side)
--------------------------------------------------------------------
The exported graph is UNROLLED to ``levels`` over a STATIC batch ``N``
(``max_nodes``, default 15 = ``2**4 - 1``): it applies the shared step exactly
``levels`` times to the whole ``[N]`` batch, and at every level ``h_parent`` is
Gathered from the running hidden buffer, with nodes flagged as roots
(``parent_index < 0``) receiving the learned root embedding instead. The hidden
buffer starts as the root embedding broadcast, so level 0 reads a well-defined
value for every slot. Outputs are the head outputs of the LAST level.

``BatchedRecursiveForward`` implements exactly that computation in torch, so
training and the exported graph cannot drift: one ``Gather`` + one MLP per
level, never one call per node. ``RecursiveNodeModel.forward`` is the single
step (the training-side mirror of ``RecursivePredictor::StepLevel``).

NOTE the contract carries two statements that are only compatible for
``levels == 1``: §4 says the ``.onnx`` is unrolled to ``levels`` while §2.2 says
``RecursivePredictor`` invokes it "ONCE PER LEVEL". ``levels`` is a parameter of
``export_onnx``, so a consumer that wants one step per Run exports with
``levels=1``; the frozen default stays 4.

ONNX reproducibility
--------------------
The graph is built DIRECTLY with ``onnx.helper`` from the module's own weights
rather than traced with ``torch.onnx.export``. Tracing would make the written
bytes depend on the torch/exporter version, on dynamic-axis metadata and on
constant-folding; building the graph by hand pins the op set, the shapes and the
initializer order, so the same weights produce a BYTE-IDENTICAL file (asserted
by tests/test_models_recursive.py).
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Tuple, Union

import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - torch-free environments only
    TORCH_AVAILABLE = False

# --- Frozen dimensions (mirror of CONTRACT.md §2.2 / §3.3 / §4) --------------

#: ``kNodeFeatureCount``.
NODE_FEATURE_DIM = 24
#: ``kCameraFeatureCount``.
CAMERA_FEATURE_DIM = 12
#: ``kHiddenSize``.
HIDDEN_SIZE = 64
#: Split-axis classes {X, Y, Z}.
AXIS_COUNT = 3
#: The step function's input width: ``hidden + node + camera``.
STEP_INPUT_DIM = HIDDEN_SIZE + NODE_FEATURE_DIM + CAMERA_FEATURE_DIM
#: Contract §4 defaults.
DEFAULT_LEVELS = 4
DEFAULT_MAX_NODES = 15
#: ONNX opset pinned by contract §4.
ONNX_OPSET = 17

# Frozen ONNX names (contract §4) — the C++ bridge binds BY NAME.
ONNX_CONTRACT_KEY = "nosp.contract"
ONNX_CONTRACT_VALUE = "recursive-node-step/v1"
ONNX_INPUT_NODE_FEATURES = "node_features"
ONNX_INPUT_CAMERA_FEATURES = "camera_features"
ONNX_INPUT_PARENT_INDEX = "parent_index"
ONNX_OUTPUT_AXIS_LOGITS = "axis_logits"
ONNX_OUTPUT_T_OFFSET = "t_offset"
ONNX_OUTPUT_IS_LEAF = "is_leaf"

#: Input name -> shape (batch fixed at ``max_nodes``), in contract order.
ONNX_INPUT_SPECS: Tuple[Tuple[str, Tuple[int, int]], ...] = (
    (ONNX_INPUT_NODE_FEATURES, (DEFAULT_MAX_NODES, NODE_FEATURE_DIM)),
    (ONNX_INPUT_CAMERA_FEATURES, (DEFAULT_MAX_NODES, CAMERA_FEATURE_DIM)),
)
#: Output name -> width, in contract order.
ONNX_OUTPUT_SPECS: Tuple[Tuple[str, int], ...] = (
    (ONNX_OUTPUT_AXIS_LOGITS, AXIS_COUNT),
    (ONNX_OUTPUT_T_OFFSET, 1),
    (ONNX_OUTPUT_IS_LEAF, 1),
)

#: ``parent_index`` value meaning "this node is a root".
ROOT_PARENT_INDEX = -1


def _require_torch() -> None:
    if not TORCH_AVAILABLE:
        raise ImportError(
            "models_recursive requires torch (pip install torch).")


if TORCH_AVAILABLE:

    class RecursiveNodeModel(nn.Module):
        """
        The shared step function plus its three heads (contract §3.4).

        ``forward`` performs ONE step (``h_child = step(h_parent, g_local,
        v_cam)``) and returns ``(axis_logits, t_offset, is_leaf, h_child)``;
        ``hidden_in=None`` initializes ``h_parent`` for every slot from the
        learned root embedding, i.e. it treats the whole batch as roots. That is
        exactly ``RecursivePredictor::StepLevel``'s contract on the torch side.

        Use ``BatchedRecursiveForward`` (or ``predict_tree``) for the full
        ``levels``-deep unrolled recursion the ONNX graph implements.
        """

        def __init__(self,
                     node_feature_dim: int = NODE_FEATURE_DIM,
                     camera_feature_dim: int = CAMERA_FEATURE_DIM,
                     hidden_size: int = HIDDEN_SIZE,
                     num_axes: int = AXIS_COUNT):
            super().__init__()
            if node_feature_dim != NODE_FEATURE_DIM:
                raise ValueError(
                    f"node_feature_dim must be the frozen {NODE_FEATURE_DIM}, got "
                    f"{node_feature_dim}")
            if camera_feature_dim != CAMERA_FEATURE_DIM:
                raise ValueError(
                    f"camera_feature_dim must be the frozen {CAMERA_FEATURE_DIM}, "
                    f"got {camera_feature_dim}")
            if hidden_size < 1:
                raise ValueError("hidden_size must be >= 1")
            if num_axes != AXIS_COUNT:
                raise ValueError(
                    f"num_axes must be the frozen {AXIS_COUNT}, got {num_axes}")

            self.node_feature_dim = int(node_feature_dim)
            self.camera_feature_dim = int(camera_feature_dim)
            self.hidden_size = int(hidden_size)
            self.num_axes = int(num_axes)
            self.step_input_dim = self.hidden_size + self.node_feature_dim + self.camera_feature_dim

            # Learned hidden state for a root slot (contract §3.4).
            self.root_embedding = nn.Parameter(torch.zeros(self.hidden_size))
            # 2-layer MLP backbone, hidden -> hidden, SiLU activation.
            self.step_fc1 = nn.Linear(self.step_input_dim, self.hidden_size)
            self.step_fc2 = nn.Linear(self.hidden_size, self.hidden_size)
            # Heads.
            self.axis_head = nn.Linear(self.hidden_size, self.num_axes)
            self.t_head = nn.Linear(self.hidden_size, 1)
            self.leaf_head = nn.Linear(self.hidden_size, 1)

            self.reset_parameters()

        def reset_parameters(self) -> None:
            """Deterministic initialization (same seed -> same weights)."""
            nn.init.zeros_(self.root_embedding)
            for linear in (self.step_fc1, self.step_fc2, self.axis_head,
                           self.t_head, self.leaf_head):
                nn.init.xavier_uniform_(linear.weight)
                nn.init.zeros_(linear.bias)

        # -- the shared step ---------------------------------------------------

        def root_hidden(self, batch_size: int,
                        device=None, dtype=None) -> "torch.Tensor":
            """``[batch_size, hidden]`` filled with the learned root embedding."""
            ref = self.root_embedding
            out = ref.reshape(1, -1).expand(int(batch_size), -1)
            if device is not None or dtype is not None:
                out = out.to(device=device or ref.device, dtype=dtype or ref.dtype)
            return out

        def gather_parent_hidden(self,
                                 hidden: "torch.Tensor",
                                 parent_index: "torch.Tensor") -> "torch.Tensor":
            """
            ONE gather for a whole level's batch: ``h_parent[i]`` is
            ``hidden[parent_index[i]]``, or the learned root embedding when
            ``parent_index[i] == ROOT_PARENT_INDEX`` (``< 0``).
            """
            parent = parent_index.reshape(-1).long()
            is_root = parent < 0
            safe_index = torch.where(is_root, torch.zeros_like(parent), parent)
            gathered = hidden.index_select(0, safe_index)
            root = self.root_hidden(hidden.shape[0], device=hidden.device,
                                    dtype=hidden.dtype)
            return torch.where(is_root.reshape(-1, 1), root, gathered)

        def step(self, h_parent: "torch.Tensor",
                 node_features: "torch.Tensor",
                 camera_features: "torch.Tensor") -> "torch.Tensor":
            """
            ``h_child = SiLU(fc2(SiLU(fc1([h_parent, g_local, v_cam]))))``.

            The concatenation order is FROZEN: hidden, then node features, then
            camera features -- it is what the exported graph's single initializer
            row layout encodes.
            """
            x = torch.cat([h_parent, node_features, camera_features], dim=1)
            h = F.silu(self.step_fc1(x))
            return F.silu(self.step_fc2(h))

        def step_level(self, node_features: "torch.Tensor",
                       camera_features: "torch.Tensor",
                       parent_index: "torch.Tensor",
                       hidden_in: Optional["torch.Tensor"] = None
                       ) -> "torch.Tensor":
            """
            ONE level, batched: one gather of ``h_parent`` plus ONE step for the
            whole ``[N]`` batch. ``hidden_in`` supplies the running hidden buffer
            (the tree's states as of the previous level); ``None`` starts from the
            root embedding for every slot.
            """
            if hidden_in is None:
                hidden_in = self.root_hidden(node_features.shape[0],
                                             device=node_features.device,
                                             dtype=node_features.dtype)
            h_parent = self.gather_parent_hidden(hidden_in, parent_index)
            return self.step(h_parent, node_features, camera_features)

        def heads(self, hidden: "torch.Tensor"
                  ) -> Tuple["torch.Tensor", "torch.Tensor", "torch.Tensor"]:
            """``(axis_logits[N,3], t_offset[N,1], is_leaf[N,1])``."""
            return (self.axis_head(hidden),
                    torch.sigmoid(self.t_head(hidden)),
                    torch.sigmoid(self.leaf_head(hidden)))

        def forward(self, node_features: "torch.Tensor",
                    camera_features: "torch.Tensor",
                    parent_index: "torch.Tensor",
                    hidden_in: Optional["torch.Tensor"] = None):
            """
            ONE step + heads:
            ``(axis_logits, t_offset, is_leaf, hidden_out)``.

            This is the torch mirror of ``RecursivePredictor::StepLevel``; the
            hidden state is returned so a caller can drive the recursion level by
            level exactly as the C++ predictor does.
            """
            hidden_out = self.step_level(node_features, camera_features,
                                         parent_index, hidden_in)
            axis_logits, t_offset, is_leaf = self.heads(hidden_out)
            return axis_logits, t_offset, is_leaf, hidden_out

        @torch.no_grad()
        def predict(self, node_features: "torch.Tensor",
                    camera_features: "torch.Tensor",
                    parent_index: "torch.Tensor",
                    levels: int = DEFAULT_LEVELS) -> Dict[str, "torch.Tensor"]:
            """Full ``levels``-deep prediction: the same dict the trainer logs."""
            axis_logits, t_offset, is_leaf, hidden = batched_recursive_forward(
                self, node_features, camera_features, parent_index, levels=levels)
            return {
                "axis_logits": axis_logits,
                "axis_probs": torch.softmax(axis_logits, dim=1),
                "axis": axis_logits.argmax(dim=1),
                "t_offset": t_offset,
                "is_leaf": is_leaf,
                "hidden": hidden,
            }

    class BatchedRecursiveForward(nn.Module):
        """
        The full ``levels``-deep recursion, applied LEVEL BY LEVEL over a whole
        tree's node batch (contract §3.4): one gather + one MLP per level,
        never one call per node. This is the training-side mirror of
        ``RecursivePredictor::StepLevel`` driven ``levels`` times, and it is the
        exact computation the exported ONNX graph performs.
        """

        def __init__(self, model: "RecursiveNodeModel",
                     levels: int = DEFAULT_LEVELS):
            super().__init__()
            if levels < 1:
                raise ValueError("levels must be >= 1")
            self.model = model
            self.levels = int(levels)

        def forward(self, node_features: "torch.Tensor",
                    camera_features: "torch.Tensor",
                    parent_index: "torch.Tensor"):
            """
            ``(axis_logits[N,3], t_offset[N,1], is_leaf[N,1], hidden[N,64])``
            taken from the LAST level processed.
            """
            return batched_recursive_forward(self.model, node_features,
                                             camera_features, parent_index,
                                             levels=self.levels)

    def batched_recursive_forward(model: "RecursiveNodeModel",
                                  node_features: "torch.Tensor",
                                  camera_features: "torch.Tensor",
                                  parent_index: "torch.Tensor",
                                  levels: int = DEFAULT_LEVELS):
        """
        Functional form of :class:`BatchedRecursiveForward` (see its docstring).

        The hidden buffer starts as the root embedding broadcast; each level does
        ONE gather plus ONE step over the whole ``[N]`` batch, and the outputs are
        the heads evaluated on the final level's hidden state.
        """
        if levels < 1:
            raise ValueError("levels must be >= 1")
        hidden = model.root_hidden(node_features.shape[0],
                                   device=node_features.device,
                                   dtype=node_features.dtype)
        for _ in range(int(levels)):
            hidden = model.step_level(node_features, camera_features,
                                      parent_index, hidden)
        axis_logits, t_offset, is_leaf = model.heads(hidden)
        return axis_logits, t_offset, is_leaf, hidden

    def per_node_loop_forward(model: "RecursiveNodeModel",
                              node_features: "torch.Tensor",
                              camera_features: "torch.Tensor",
                              parent_index: "torch.Tensor",
                              levels: int = DEFAULT_LEVELS):
        """
        Reference implementation used ONLY by the equivalence test: the same
        ``levels``-deep recursion written as an explicit per-level, per-node loop
        that gathers each parent state from a SNAPSHOT of the previous level's
        hidden states. Returns the same tuple as
        :func:`batched_recursive_forward`.
        """
        _require_torch()
        count = int(node_features.shape[0])
        parent = parent_index.reshape(-1).long()
        root = model.root_hidden(count, device=node_features.device,
                                 dtype=node_features.dtype)
        hidden = root.clone()
        for _ in range(int(levels)):
            snapshot = hidden.clone()
            updated = hidden.clone()
            for i in range(count):
                p = int(parent[i].item())
                h_parent = root[i] if p < 0 else snapshot[p]
                updated[i] = model.step(h_parent.reshape(1, -1),
                                        node_features[i].reshape(1, -1),
                                        camera_features[i].reshape(1, -1))[0]
            hidden = updated
        axis_logits, t_offset, is_leaf = model.heads(hidden)
        return axis_logits, t_offset, is_leaf, hidden


def build_model(seed: Optional[int] = None) -> "RecursiveNodeModel":
    """Construct the model; ``seed`` makes the initialization reproducible."""
    _require_torch()
    if seed is not None:
        torch.manual_seed(int(seed))
    return RecursiveNodeModel()


def count_parameters(model: "nn.Module") -> int:
    """Total trainable parameters (used for the training log line)."""
    _require_torch()
    return int(sum(p.numel() for p in model.parameters() if p.requires_grad))


# ---------------------------------------------------------------------------
# ONNX export (contract §4) -- built by hand, never traced
# ---------------------------------------------------------------------------


def _linear_initializers(prefix: str, linear) -> Tuple[np.ndarray, np.ndarray]:
    """
    ``nn.Linear``'s weight as ``[in, out]`` (i.e. ``W.T``, so a single ``MatMul``
    equals ``Linear``) plus its bias, both float32 and C-contiguous.
    """
    weight = linear.weight.detach().cpu().numpy().astype(np.float32).T
    bias = linear.bias.detach().cpu().numpy().astype(np.float32)
    return np.ascontiguousarray(weight), np.ascontiguousarray(bias)


def build_onnx_model(model: "RecursiveNodeModel",
                     levels: int = DEFAULT_LEVELS,
                     max_nodes: int = DEFAULT_MAX_NODES):
    """
    Build the frozen §4 graph as an ``onnx.ModelProto`` (in-memory; no file I/O).

    Kept separate from :func:`export_onnx` so tests can validate the graph
    without touching disk.
    """
    _require_torch()
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    if levels < 1:
        raise ValueError("levels must be >= 1")
    if max_nodes < 1:
        raise ValueError("max_nodes must be >= 1")
    if model.hidden_size != HIDDEN_SIZE:
        raise ValueError(
            f"the frozen graph requires hidden {HIDDEN_SIZE}, model has "
            f"{model.hidden_size}")

    batch = int(max_nodes)
    hidden_size = int(model.hidden_size)
    was_training = model.training
    model.eval()
    try:
        initializers = []

        def add_initializer(name: str, array: np.ndarray):
            initializers.append(numpy_helper.from_array(
                np.ascontiguousarray(array), name=name))
            return name

        # -- constants -------------------------------------------------------
        root_broadcast = np.repeat(
            model.root_embedding.detach().cpu().numpy().astype(np.float32)
            .reshape(1, hidden_size), batch, axis=0)
        add_initializer("root_hidden", root_broadcast)
        add_initializer("zeros_i64", np.zeros(batch, dtype=np.int64))

        step_w1, step_b1 = _linear_initializers("step_fc1", model.step_fc1)
        step_w2, step_b2 = _linear_initializers("step_fc2", model.step_fc2)
        axis_w, axis_b = _linear_initializers("axis_head", model.axis_head)
        t_w, t_b = _linear_initializers("t_head", model.t_head)
        leaf_w, leaf_b = _linear_initializers("leaf_head", model.leaf_head)
        add_initializer("step_fc1.weight_t", step_w1)
        add_initializer("step_fc1.bias", step_b1)
        add_initializer("step_fc2.weight_t", step_w2)
        add_initializer("step_fc2.bias", step_b2)
        add_initializer("axis_head.weight_t", axis_w)
        add_initializer("axis_head.bias", axis_b)
        add_initializer("t_head.weight_t", t_w)
        add_initializer("t_head.bias", t_b)
        add_initializer("leaf_head.weight_t", leaf_w)
        add_initializer("leaf_head.bias", leaf_b)

        nodes = []

        # `Unsqueeze`'s axes input is an initializer (opset 13+ form).
        add_initializer("unsqueeze_axes_1", np.asarray([1], dtype=np.int64))

        # is_root = parent_index < 0, computed ONCE and reused by every level.
        nodes.append(helper.make_node(
            "Less", [ONNX_INPUT_PARENT_INDEX, "zeros_i64"], ["is_root"],
            name="is_root"))
        nodes.append(helper.make_node(
            "Where", ["is_root", "zeros_i64", ONNX_INPUT_PARENT_INDEX],
            ["parent_index_safe"], name="parent_index_safe"))
        nodes.append(helper.make_node(
            "Unsqueeze", ["is_root", "unsqueeze_axes_1"], ["is_root_col"],
            name="is_root_col"))

        hidden_name = "root_hidden"
        for level in range(int(levels)):
            suffix = f"_l{level}"
            gather = f"h_gather{suffix}"
            h_parent = f"h_parent{suffix}"
            concat = f"step_in{suffix}"
            fc1 = f"fc1_out{suffix}"
            act1 = f"act1{suffix}"
            fc2 = f"fc2_out{suffix}"
            out = f"hidden{suffix}"

            nodes.append(helper.make_node(
                "Gather", [hidden_name, "parent_index_safe"], [gather],
                name=f"gather{suffix}", axis=0))
            nodes.append(helper.make_node(
                "Where", ["is_root_col", "root_hidden", gather], [h_parent],
                name=f"h_parent{suffix}"))
            nodes.append(helper.make_node(
                "Concat", [h_parent, ONNX_INPUT_NODE_FEATURES,
                           ONNX_INPUT_CAMERA_FEATURES],
                [concat], name=f"step_in{suffix}", axis=1))
            nodes.append(helper.make_node(
                "MatMul", [concat, "step_fc1.weight_t"], [fc1],
                name=f"step_fc1_matmul{suffix}"))
            nodes.append(helper.make_node(
                "Add", [fc1, "step_fc1.bias"], [f"fc1_bias{suffix}"],
                name=f"step_fc1_add{suffix}"))
            # SiLU written as x * sigmoid(x) from two universally available ops.
            # The ONNX schema registry shipped with onnx 1.23.1 has NO `Silu`
            # op ("No Op registered for Silu with domain_version of 17"), so a
            # one-node Silu would produce a graph this repository cannot even
            # validate, let alone run. The numeric result is the same function.
            nodes.append(helper.make_node(
                "Sigmoid", [f"fc1_bias{suffix}"], [f"fc1_sig{suffix}"],
                name=f"step_fc1_sigmoid{suffix}"))
            nodes.append(helper.make_node(
                "Mul", [f"fc1_bias{suffix}", f"fc1_sig{suffix}"], [act1],
                name=f"step_fc1_silu{suffix}"))
            nodes.append(helper.make_node(
                "MatMul", [act1, "step_fc2.weight_t"], [fc2],
                name=f"step_fc2_matmul{suffix}"))
            nodes.append(helper.make_node(
                "Add", [fc2, "step_fc2.bias"], [f"fc2_bias{suffix}"],
                name=f"step_fc2_add{suffix}"))
            nodes.append(helper.make_node(
                "Sigmoid", [f"fc2_bias{suffix}"], [f"fc2_sig{suffix}"],
                name=f"step_fc2_sigmoid{suffix}"))
            nodes.append(helper.make_node(
                "Mul", [f"fc2_bias{suffix}", f"fc2_sig{suffix}"], [out],
                name=f"step_fc2_silu{suffix}"))

            hidden_name = out

        final = hidden_name
        nodes.append(helper.make_node(
            "MatMul", [final, "axis_head.weight_t"], ["axis_logits_matmul"],
            name="axis_head_matmul"))
        nodes.append(helper.make_node(
            "Add", ["axis_logits_matmul", "axis_head.bias"],
            [ONNX_OUTPUT_AXIS_LOGITS], name="axis_head_add"))
        nodes.append(helper.make_node(
            "MatMul", [final, "t_head.weight_t"], ["t_logits_matmul"],
            name="t_head_matmul"))
        nodes.append(helper.make_node(
            "Add", ["t_logits_matmul", "t_head.bias"], ["t_logits"],
            name="t_head_add"))
        nodes.append(helper.make_node(
            "Sigmoid", ["t_logits"], [ONNX_OUTPUT_T_OFFSET], name="t_sigmoid"))
        nodes.append(helper.make_node(
            "MatMul", [final, "leaf_head.weight_t"], ["leaf_logits_matmul"],
            name="leaf_head_matmul"))
        nodes.append(helper.make_node(
            "Add", ["leaf_logits_matmul", "leaf_head.bias"], ["leaf_logits"],
            name="leaf_head_add"))
        nodes.append(helper.make_node(
            "Sigmoid", ["leaf_logits"], [ONNX_OUTPUT_IS_LEAF], name="leaf_sigmoid"))

        graph_inputs = [
            helper.make_tensor_value_info(ONNX_INPUT_NODE_FEATURES, TensorProto.FLOAT,
                                          [batch, NODE_FEATURE_DIM]),
            helper.make_tensor_value_info(ONNX_INPUT_CAMERA_FEATURES, TensorProto.FLOAT,
                                          [batch, CAMERA_FEATURE_DIM]),
            helper.make_tensor_value_info(ONNX_INPUT_PARENT_INDEX, TensorProto.INT64,
                                          [batch]),
        ]
        graph_outputs = [
            helper.make_tensor_value_info(ONNX_OUTPUT_AXIS_LOGITS, TensorProto.FLOAT,
                                          [batch, AXIS_COUNT]),
            helper.make_tensor_value_info(ONNX_OUTPUT_T_OFFSET, TensorProto.FLOAT,
                                          [batch, 1]),
            helper.make_tensor_value_info(ONNX_OUTPUT_IS_LEAF, TensorProto.FLOAT,
                                          [batch, 1]),
        ]

        graph = helper.make_graph(nodes, "recursive_node_step", graph_inputs,
                                  graph_outputs, initializer=initializers)
        onnx_model = helper.make_model(
            graph, opset_imports=[helper.make_opsetid("", ONNX_OPSET)])
        onnx_model.producer_name = "nosp_train.models_recursive"
        onnx_model.doc_string = (f"recursive node step, unrolled to {levels} "
                                 f"levels over static batch {batch}")

        # metadata_props, in the exact key order contract §4 lists them.
        for key, value in (
            (ONNX_CONTRACT_KEY, ONNX_CONTRACT_VALUE),
            ("levels", str(int(levels))),
            ("max_nodes", str(batch)),
            ("hidden", str(hidden_size)),
            ("node_features", str(NODE_FEATURE_DIM)),
            ("camera_features", str(CAMERA_FEATURE_DIM)),
        ):
            entry = onnx_model.metadata_props.add()
            entry.key = key
            entry.value = value
    finally:
        if was_training:
            model.train()

    # IR version 8 is the OPSET-17-era IR and is accepted by every ONNX Runtime
    # release that supports opset 17; pinning it keeps the bytes stable across
    # onnx package versions.
    onnx_model.ir_version = 8
    return onnx_model


def export_onnx(model: "RecursiveNodeModel",
                path: Union[str, Path],
                levels: int = DEFAULT_LEVELS,
                max_nodes: int = DEFAULT_MAX_NODES) -> Path:
    """
    Write the frozen §4 step graph to ``path`` and return it.

    Opset 17, single graph, static shapes, unrolled over ``levels``; inputs
    ``node_features [N,24]`` / ``camera_features [N,12]`` / ``parent_index [N]``
    (int64, ``-1`` for roots); outputs ``axis_logits [N,3]`` / ``t_offset [N,1]``
    / ``is_leaf [N,1]``; plus the contract's ``metadata_props``. Deterministic:
    the same weights, ``levels`` and ``max_nodes`` produce byte-identical bytes.
    """
    _require_torch()
    import onnx

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    onnx_model = build_onnx_model(model, levels=levels, max_nodes=max_nodes)
    onnx.save(onnx_model, str(out_path))
    return out_path


def read_onnx_metadata(path: Union[str, Path]) -> Dict[str, str]:
    """``metadata_props`` of an exported graph as a plain dict."""
    import onnx

    model = onnx.load(str(path), load_external_data=False)
    return {p.key: p.value for p in model.metadata_props}
