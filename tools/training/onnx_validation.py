"""
Shared ONNX graph validation helpers (tools/training/onnx_validation.py).

Backlog `onnx-exporter-validator`, sub-task `graph-validation`: after
`onnx.checker`, take an operator inventory of the exported graph and reject any
op type outside ALLOWED_OPS. Called by the Model 1 exporter
(train_model1.export_model1_onnx) and the Model 2 exporter
(export_model2_onnx.Model2LUTExporter.validate_onnx_graph).

ALLOWED_OPS is derived from the graphs the Python side actually exports today
(opset 14 and 17, `torch.onnx.export(dynamo=False)`):

  * Model 2 export (export_model2_onnx.py, opset 17): Gemm (nn.Linear), Add,
    Mul, Div, Erf (GELU decomposition), Softmax, Sigmoid, Slice, Concat,
    Constant.
  * Model 1 export (train_model1.py -> nosp_train.model1_architecture):
    Gemm (nn.Linear), Sin / Cos (Fourier lift), Shape / Gather / Unsqueeze /
    Concat / Reshape (lift reshape), Erf + Mul (GELU), Sigmoid, Identity,
    Constant. At opset 14 nn.LayerNorm decomposed into ReduceMean / Sub / Pow /
    Sqrt / Div / Mul / Add; at opset 17 it exports as the native
    LayerNormalization op (listed separately, so both forms are covered).
  * Shipped assets/neural/nosp_view_param_predictor.onnx (view_parameter_predictor
    export): ReduceL2 (normalisation), Clip, Expand, Shape, Constant.

Nothing outside that list is needed: in particular no MatMul (Linear exports as
Gemm), no ReLU, no Conv, no control-flow op (If / Loop / Scan).
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, Union

ALLOWED_OPS = frozenset({
    "Add",
    "Clip",
    "Concat",
    "Constant",
    "Cos",
    "Div",
    "Erf",
    "Expand",
    "Gather",
    "Gemm",
    "Identity",
    "LayerNormalization",
    "Mul",
    "Pow",
    "ReduceL2",
    "ReduceMean",
    "Reshape",
    "Shape",
    "Sigmoid",
    "Sin",
    "Slice",
    "Softmax",
    "Sqrt",
    "Sub",
    "Unsqueeze",
})

# A path to an .onnx file, or an already-loaded onnx.ModelProto.
GraphLike = Union[str, Path, Any]


def _load(model: GraphLike):
    import onnx

    if isinstance(model, (str, Path)):
        return onnx.load(str(model), load_external_data=False)
    return model


def _graphs(graph) -> Iterable:
    """The graph and every subgraph nested in its node attributes."""
    yield graph
    for node in graph.node:
        for attr in node.attribute:
            yield from _graphs(attr.g)
            for sub in attr.graphs:
                yield from _graphs(sub)


def op_inventory(model: GraphLike) -> Dict[str, int]:
    """Count of each op_type in the graph (subgraphs included), keyed by op name."""
    onnx_model = _load(model)
    counts: Counter = Counter()
    for graph in _graphs(onnx_model.graph):
        counts.update(node.op_type for node in graph.node)
    return dict(sorted(counts.items()))


def check_ops_supported(model: GraphLike,
                        allowed: Iterable[str] = ALLOWED_OPS) -> Dict[str, int]:
    """Raise ValueError naming every op type outside `allowed`; otherwise return
    the op inventory."""
    allowed_set = set(allowed)
    inventory = op_inventory(model)
    offending = sorted(op for op in inventory if op not in allowed_set)
    if offending:
        detail = ", ".join(f"{op} (x{inventory[op]})" for op in offending)
        raise ValueError(
            f"graph uses ops outside the allowed set: {detail}")
    return inventory
