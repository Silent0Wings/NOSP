"""
Idea 43: idea 09's graph with its hidden state exposed, the autoregressive rollout, and the rollback
head trained from the oracle's decisions.

The head reads what is available at inference: P(collapse | h, g_local, v_cam), with h the step's
64-wide hidden state at that node. A node's hidden state, features and camera lanes depend on its
ancestors only, so the head can decide while the tree is being built, without a trace. The base graph
is never retrained here: its weights are what idea 09's trainer wrote, and the only change to it is
one more output naming the hidden state it already computes.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
import rollback_oracle as O  # noqa: E402
from nosp_train.models_recursive import (CAMERA_FEATURE_DIM, HIDDEN_SIZE, NODE_FEATURE_DIM, ONNX_INPUT_CAMERA_FEATURES,  # type: ignore # noqa: E402
                                         ONNX_INPUT_NODE_FEATURES, ONNX_INPUT_PARENT_INDEX, ONNX_OPSET,
                                         ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_IS_LEAF, ONNX_OUTPUT_T_OFFSET,
                                         ROOT_PARENT_INDEX, STEP_INPUT_DIM)

try:
    import torch
    from torch import nn
except ImportError:  # the flow's train stages turn this into Incomplete
    torch = None

LEAF_THRESHOLD = 0.5  # RecursivePredictor::StepLevel
HEAD_INPUT = "head_input"
HEAD_OUTPUT = "p_collapse"


# -- the base graph ---------------------------------------------------------------------

class StepSession:
    """One exported step graph, loaded once, with its final hidden state as a fourth output. Rows
    beyond the tree are inert padding roots."""

    def __init__(self, onnx_path: Path):
        import onnx
        import onnxruntime as ort
        from onnx import TensorProto, helper

        self.path = Path(onnx_path)
        proto = onnx.load(str(onnx_path))
        levels = int({p.key: p.value for p in proto.metadata_props}["levels"])
        self.hidden_name = f"hidden_l{levels - 1}"  # build_onnx_model's name for the last level's state
        if not any(self.hidden_name in node.output for node in proto.graph.node):
            raise O.TreeMismatch(f"{onnx_path}: no {self.hidden_name}; this is not idea 09's step graph")
        self.batch = int(proto.graph.input[0].type.tensor_type.shape.dim[0].dim_value)
        proto.graph.output.append(helper.make_tensor_value_info(self.hidden_name, TensorProto.FLOAT, [self.batch, HIDDEN_SIZE]))
        self.session = ort.InferenceSession(proto.SerializeToString(), providers=["CPUExecutionProvider"])

    def run(self, records: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(axis logits, t, leaf, hidden), one row per record."""
        n = len(records)
        if n > self.batch:
            raise ValueError(f"{n} tree rows do not fit the graph's static batch {self.batch}")
        features = np.zeros((self.batch, NODE_FEATURE_DIM), np.float32)
        camera = np.zeros((self.batch, CAMERA_FEATURE_DIM), np.float32)
        parents = np.full(self.batch, ROOT_PARENT_INDEX, np.int64)
        features[:n] = records["features"]
        camera[:n] = records["camera"]
        parents[:n] = records["parentRow"]
        out = self.session.run([ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET, ONNX_OUTPUT_IS_LEAF, self.hidden_name],
                               {ONNX_INPUT_NODE_FEATURES: features, ONNX_INPUT_CAMERA_FEATURES: camera,
                                ONNX_INPUT_PARENT_INDEX: parents})
        return out[0][:n], out[1].reshape(-1)[:n], out[2].reshape(-1)[:n], out[3][:n]


def decode_split(logits: np.ndarray, t: float, leaf: float, node: int):
    """RecursivePredictor::StepLevel's reading: None when the leaf head stops the node, else argmax
    with ties to the lowest axis and t clamped."""
    if not (np.all(np.isfinite(logits)) and np.isfinite(t) and np.isfinite(leaf)):
        raise ValueError("the step graph emitted a non-finite value")
    if leaf >= LEAF_THRESHOLD:
        return None
    return O.Split(int(node), int(np.argmax(logits)), float(min(max(float(t), 0.0), 1.0)))


def rollout(view_ids: Sequence[int], step: StepSession, levels: int, walk: O.Walk, tag: str) -> Dict[int, Tuple[O.Tree, np.ndarray]]:
    """Idea 09's autoregressive tree (CONTRACT.md section 4.1) per view: a child's features come from
    the plane applied at its parent, resolved by the tool. Returns each view's raw tree and the node
    records of its final walk."""
    views = [int(v) for v in view_ids]
    splits: Dict[int, List[O.Split]] = {v: [] for v in views}

    def rows_now() -> List[O.Row]:
        return O.rows_of(O.Tree(v, tuple(s)) for v, s in splits.items() if s)

    for level in range(int(levels)):
        walked = walk(rows_now(), views, f"{tag}_level{level}")
        for view, records in walked.items():
            logits, t, leaf, _hidden = step.run(records)
            for i, rec in enumerate(records):
                if int(rec["depth"]) == level and not int(rec["refused"]):
                    split = decode_split(logits[i], float(t[i]), float(leaf[i]), int(rec["slot"]))
                    if split is not None:
                        splits[view].append(split)
    final = walk(rows_now(), views, f"{tag}_final")
    return {view: (O.Tree(view, tuple(splits[view]), tuple(int(rec["slot"]) for rec in records if int(rec["refused"]))), records)
            for view, records in final.items()}


# -- the head ---------------------------------------------------------------------------

def head_inputs(tree: O.Tree, records: np.ndarray, hidden: np.ndarray) -> Tuple[List[int], np.ndarray]:
    """(the tree's nodes, [h, g_local, v_cam] per node): one row per split of the effective tree,
    read from the walk that holds it."""
    row_of = {int(rec["slot"]): i for i, rec in enumerate(records)}
    nodes = list(tree.nodes)
    missing = [n for n in nodes if n not in row_of]
    if missing:
        raise O.TreeMismatch(f"view {tree.view}: nodes {missing} are not in the walk")
    rows = [row_of[n] for n in nodes]
    return nodes, np.concatenate([hidden[rows], records["features"][rows], records["camera"][rows]], axis=1).astype(np.float32)


if torch is not None:

    class RollbackHead(nn.Module):
        """P(collapse | h, g_local, v_cam): one hidden layer with the step's activation."""

        def __init__(self, hidden: int = HIDDEN_SIZE):
            super().__init__()
            self.fc1 = nn.Linear(STEP_INPUT_DIM, int(hidden))
            self.fc2 = nn.Linear(int(hidden), 1)
            for linear in (self.fc1, self.fc2):
                nn.init.xavier_uniform_(linear.weight)
                nn.init.zeros_(linear.bias)

        def logits(self, x):
            return self.fc2(torch.nn.functional.silu(self.fc1(x)))

        def forward(self, x):
            return torch.sigmoid(self.logits(x))


def build_head_graph(head):
    """The head as an ONNX graph, hand-built like idea 09's so the bytes do not depend on the torch
    exporter. SiLU is x * sigmoid(x), as in that graph: this onnx has no Silu op at opset 17."""
    import onnx  # noqa: F401
    from onnx import TensorProto, helper, numpy_helper

    def weights(linear, name):
        return [numpy_helper.from_array(linear.weight.detach().cpu().numpy().astype(np.float32).T, name=f"{name}.weight_t"),
                numpy_helper.from_array(linear.bias.detach().cpu().numpy().astype(np.float32), name=f"{name}.bias")]

    nodes = [helper.make_node("MatMul", [HEAD_INPUT, "fc1.weight_t"], ["fc1_m"]),
             helper.make_node("Add", ["fc1_m", "fc1.bias"], ["fc1_out"]),
             helper.make_node("Sigmoid", ["fc1_out"], ["fc1_sig"]),
             helper.make_node("Mul", ["fc1_out", "fc1_sig"], ["act"]),
             helper.make_node("MatMul", ["act", "fc2.weight_t"], ["fc2_m"]),
             helper.make_node("Add", ["fc2_m", "fc2.bias"], ["fc2_out"]),
             helper.make_node("Sigmoid", ["fc2_out"], [HEAD_OUTPUT])]
    graph = helper.make_graph(nodes, "rollback_head",
                              [helper.make_tensor_value_info(HEAD_INPUT, TensorProto.FLOAT, [None, STEP_INPUT_DIM])],
                              [helper.make_tensor_value_info(HEAD_OUTPUT, TensorProto.FLOAT, [None, 1])],
                              initializer=weights(head.fc1, "fc1") + weights(head.fc2, "fc2"))
    proto = helper.make_model(graph, opset_imports=[helper.make_opsetid("", ONNX_OPSET)])
    proto.ir_version = 8
    return proto


class HeadSession:
    """The exported rollback head: what the learned arm runs."""

    def __init__(self, onnx_path: Path):
        import onnxruntime as ort

        self.path = Path(onnx_path)
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])

    def run(self, x: np.ndarray) -> np.ndarray:
        return self.session.run([HEAD_OUTPUT], {HEAD_INPUT: np.ascontiguousarray(x, np.float32)})[0].reshape(-1)


def collect_training_rows(trees: Mapping[int, O.Tree], walks: Mapping[int, np.ndarray], fired: Mapping[int, Sequence[int]],
                          step: StepSession) -> Tuple[np.ndarray, np.ndarray]:
    """(inputs, targets): one row per internal node of each training tree, target 1 when the oracle's
    deepest-first test kept that node's collapse. Every node has a decision of its own, including
    one an ancestor's collapse later removed. `trees` must be effective."""
    xs: List[np.ndarray] = []
    ys: List[np.ndarray] = []
    for view, tree in sorted(trees.items()):
        if not tree.splits:
            continue
        hidden = step.run(walks[view])[3]
        nodes, x = head_inputs(tree, walks[view], hidden)
        kept = set(int(n) for n in fired[view])
        unknown = kept - set(nodes)
        if unknown:
            raise O.TreeMismatch(f"view {view}: the oracle fired {sorted(unknown)}, not in the tree")
        xs.append(x)
        ys.append(np.array([1.0 if n in kept else 0.0 for n in nodes], np.float32))
    if not xs:
        raise ValueError("no training tree has a split: nothing to train on")
    return np.concatenate(xs), np.concatenate(ys)


def train_head(x: np.ndarray, y: np.ndarray, *, seed: int, epochs: int, hidden: int, learning_rate: float, out_dir: Path,
               dataset: Path) -> Dict[str, object]:
    """BCE on the oracle's decisions, full-batch Adam as in idea 09's trainer. Unweighted: the head
    estimates P(collapse), and the flow compares it with the config's threshold."""
    import onnx
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(int(seed))
    head = RollbackHead(hidden)
    optimizer = torch.optim.Adam(head.parameters(), lr=float(learning_rate))
    inputs, targets = torch.from_numpy(x), torch.from_numpy(y).reshape(-1, 1)
    loss_fn = nn.BCEWithLogitsLoss()
    first = last = float("nan")
    for epoch in range(int(epochs)):
        loss = loss_fn(head.logits(inputs), targets)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        last = float(loss.detach())
        if epoch == 0:
            first = last
    head.eval()
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt = out_dir / "head.pt"
    torch.save(head.state_dict(), ckpt)
    path = out_dir / "head.onnx"
    onnx.save(build_head_graph(head), str(path))
    stamp_onnx(path, provenance_for_dataset(dataset, ckpt))
    return {"onnx": str(path), "first_loss": first, "final_loss": last, "rows": int(len(y)), "positives": int(y.sum())}


def learned_rollback(tree: O.Tree, records: np.ndarray, step: StepSession, head: HeadSession, threshold: float) -> Tuple[O.Tree, List[int]]:
    """(the rolled-back tree, the nodes the head fired on). No ray is traced. `tree` must be effective."""
    if not tree.splits:
        return tree, []
    nodes, x = head_inputs(tree, records, step.run(records)[3])
    probabilities = head.run(x)
    if not np.all(np.isfinite(probabilities)):
        raise ValueError("the rollback head emitted a non-finite value")
    fired = [n for n, p in zip(nodes, probabilities) if float(p) >= float(threshold)]
    return O.rollback(tree, fired), fired
