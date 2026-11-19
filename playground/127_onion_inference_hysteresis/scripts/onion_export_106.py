"""
Idea 127: export idea 106's tile network to ONNX. Idea 106 keeps no ONNX: its trained weights are a torch state dict
(05_train/<mesh>/net_seed<S>.pt) of the MLP built by its run_flow._mlp (Linear + ReLU per hidden width, then a Linear to the
lights). The export adds a Sigmoid, so the graph's output is the keep probability, the same value idea 106 thresholds.

Input "tile" (rows, 7) float32, output "keep_prob" (rows, lights) float32 (rows = 256 tiles, lights = 128). The export is
checked against torch on the given held-out feature rows: max absolute difference must be below 1e-5, else ValueError.

Called by run_flow.py's reference stage (torch and onnxruntime are imported there, not at module import). Not run by the tests.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import numpy as np

DIFF_MAX = 1e-5


def build_mlp(torch: Any, inputs: int, hidden: Sequence[int], outputs: int) -> Any:
    """The same layout as idea 106's run_flow._mlp: Linear and ReLU per hidden width, then a Linear."""
    layers: List[Any] = []
    width = inputs
    for h in hidden:
        layers += [torch.nn.Linear(width, int(h)), torch.nn.ReLU()]
        width = int(h)
    layers.append(torch.nn.Linear(width, outputs))
    return torch.nn.Sequential(*layers)


def export_tile_net(torch: Any, ort: Any, pt_path: Path, onnx_path: Path, hidden: Sequence[int], features: np.ndarray,
                    outputs: int = 128, inputs: int = 7, dynamic_rows: bool = False) -> Dict[str, Any]:
    """Writes onnx_path and returns {'max_abs_diff', 'rows', 'outputs'}. `features` (rows, inputs) float32 are held-out rows.
    dynamic_rows=False: the fixed (rows, 7) shape the timing tool binds. dynamic_rows=True (2026-11-16): a row axis of any
    length, for the batched untimed reference (all views' tiles in a few large calls)."""
    feats = np.asarray(features, np.float32).reshape(-1, inputs)
    net = build_mlp(torch, inputs, hidden, outputs)
    state = torch.load(str(pt_path), map_location="cpu")
    net.load_state_dict(state)
    model = torch.nn.Sequential(net, torch.nn.Sigmoid()).eval()
    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros((feats.shape[0], inputs), dtype=torch.float32)
    axes = {"tile": {0: "rows"}, "keep_prob": {0: "rows"}} if dynamic_rows else None
    torch.onnx.export(model, dummy, str(onnx_path), input_names=["tile"], output_names=["keep_prob"],
                      dynamic_axes=axes, opset_version=17, dynamo=False)
    with torch.no_grad():
        want = model(torch.from_numpy(feats)).numpy()
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    got = session.run(["keep_prob"], {"tile": feats})[0]
    diff = float(np.max(np.abs(np.asarray(got) - want)))
    if not diff < DIFF_MAX:
        raise ValueError(f"ONNX export of {pt_path.name} differs from torch by {diff:.3g} (limit {DIFF_MAX:g})")
    return {"max_abs_diff": diff, "rows": int(feats.shape[0]), "outputs": int(outputs)}
