"""
Idea 131 host answers: the network answer at a pose, for the three hosts (ideas 56, 100, 106), and this idea's own ONNX export of
idea 106's torch state dict. The hosts' code is loaded BY PATH and only called (never edited, never re-run): the feature
functions of idea 56 (tools/training/dataset_preprocessor.py), idea 100 (node_core.camera_features) and idea 106
(tiled_light_lists_core.tile_features, tile_rects). The decode is onion_anchor_core.decode_answers (the tool applies the same).

Idea 106 has no ONNX file on the host: export_tiled_onnx rebuilds the host's MLP (run_flow.py:155-162: Linear + ReLU per hidden
width, then Linear to 128) from the .pt state dict, adds the sigmoid inside, exports input "tile" (rows, 7) to "keep_prob"
(rows, 128) with a dynamic row axis (dynamo=False), and checks it against torch (max abs difference < 1e-5).

    load_by_path, quaternion_from_view    loading and the camera rotation convention (forward = -z, [ambigious] for 56 and 106)
    Host, open_host                       one host (net, mesh, seed): featurise, run (ONNX Runtime), decode
    export_tiled_onnx                     idea 106's .pt -> ONNX, with the torch check
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np

REPO = Path(__file__).resolve().parents[3]
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import onion_anchor_core as Q  # noqa: E402

_CHUNK = 4096   # rows per ONNX Runtime call (the untimed reference and the replay; the tool runs one pose at a time)


def load_by_path(name: str, rel: str) -> ModuleType:
    """A host module, imported under a private name from its file. Nothing of the host is edited."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(f"host module missing: {rel}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def quaternion_from_view(view: np.ndarray) -> np.ndarray:
    """(N, 4) quaternions (w, x, y, z) rotating the forward axis (0, 0, -1) onto each view direction. [ambigious]: the hosts'
    rotation convention is taken as this one; the owner confirms it with the 56 and 106 record layouts."""
    v = np.asarray(view, np.float64).reshape(-1, 3)
    v = v / np.linalg.norm(v, axis=1, keepdims=True)
    f = np.array([0.0, 0.0, -1.0])
    dot = v @ f
    cross = np.cross(np.broadcast_to(f, v.shape), v)
    q = np.concatenate([(1.0 + dot)[:, None], cross], axis=1)
    anti = dot < -1.0 + 1e-9
    q[anti] = np.array([0.0, 0.0, 1.0, 0.0])          # 180 degrees about y: forward -> backward
    return q / np.linalg.norm(q, axis=1, keepdims=True)


@dataclass
class Host:
    """One host answer: its session, its feature function and its decode. rows = feature rows per pose (256 tiles for 106)."""
    net: str
    mesh: str
    seed: int
    session: Any
    in_name: str
    out_name: str
    in_dim: int
    rows: int
    decode: str
    featurise: Callable[[np.ndarray, np.ndarray], np.ndarray]     # (N,3), (N,3) -> (N, rows, in_dim) float32
    tau: Optional[float] = None
    tree: Optional[Dict[str, np.ndarray]] = None
    out_dim: int = 0
    info: Dict[str, Any] = field(default_factory=dict)

    def network_outputs(self, feats: np.ndarray) -> np.ndarray:
        """(N, rows, in_dim) -> (N, rows * out_dim) float32, in chunks of _CHUNK rows."""
        n = feats.shape[0]
        flat = np.ascontiguousarray(feats.reshape(n * self.rows, self.in_dim), np.float32)
        out = np.zeros((n * self.rows, self.out_dim), np.float32)
        for lo in range(0, flat.shape[0], _CHUNK):
            hi = min(flat.shape[0], lo + _CHUNK)
            out[lo:hi] = self.session.run([self.out_name], {self.in_name: flat[lo:hi]})[0]
        return out.reshape(n, self.rows * self.out_dim)

    def answers(self, pos: np.ndarray, view: np.ndarray) -> np.ndarray:
        """The decoded answers (N, W) uint8 of the network at each pose."""
        feats = self.featurise(np.asarray(pos, np.float64), np.asarray(view, np.float64))
        outs = self.network_outputs(feats)           # (N, rows * out_dim); argmax and tree use rows == 1
        return Q.decode_answers(self.decode, outs, tau=self.tau, tree=self.tree)


def _session(onnx: Path):
    import onnxruntime as ort  # a missing runtime ends the stage as an error in the caller

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(onnx), options, providers=["CPUExecutionProvider"])


def open_host(net: str, mesh: str, seed: int, onnx: Path, info: Dict[str, Any]) -> Host:
    """Open one host. info carries what the host needs and the state files give: decode, tau, tree (npz), rig centre, radius,
    rows, in_dim and, for 56, the norm stats file; for 106, the tile layout (width, height, tile)."""
    session = _session(onnx)
    in_name = session.get_inputs()[0].name
    out_name = session.get_outputs()[0].name
    out_dim = int(session.get_outputs()[0].shape[-1])
    if net == "classifier_56":
        pre = load_by_path("host56_dataset_preprocessor", "tools/training/dataset_preprocessor.py")
        stats = pre.NormalizationStats.load(REPO / info["norm_stats"])

        def featurise(pos, view):
            n = pos.shape[0]
            records = np.zeros(n, dtype=[("pose", [("posX", "f8"), ("posY", "f8"), ("posZ", "f8"), ("rotW", "f8"),
                                                    ("rotX", "f8"), ("rotY", "f8"), ("rotZ", "f8")])])
            records["pose"]["posX"], records["pose"]["posY"], records["pose"]["posZ"] = pos[:, 0], pos[:, 1], pos[:, 2]
            q = quaternion_from_view(view)
            records["pose"]["rotW"], records["pose"]["rotX"] = q[:, 0], q[:, 1]
            records["pose"]["rotY"], records["pose"]["rotZ"] = q[:, 2], q[:, 3]
            return pre.encode_pose_direction_logdist_rot6d(records, stats).astype(np.float32).reshape(n, 1, -1)
        return Host(net, mesh, seed, session, in_name, out_name, in_dim=int(info["in_dim"]), rows=1, decode="argmax",
                    featurise=featurise, out_dim=out_dim, info=info)
    if net == "occlusion_100":
        core = load_by_path("host100_node_core", "playground/100_occlusion_node_pruning/scripts/node_core.py")
        centre, radius = np.asarray(info["rig_centre"], np.float64), float(info["unit_radius"])

        def featurise(pos, view):
            return core.camera_features(pos, centre, radius).astype(np.float32).reshape(pos.shape[0], 1, -1)
        tree_npz = np.load(REPO / info["tree"])
        for key in ("left", "right", "group", "removable"):
            if key not in tree_npz.files:
                raise ValueError(f"100's tree file lacks '{key}' (found {tree_npz.files})")
        tree = {k: np.asarray(tree_npz[k]) for k in ("left", "right", "group", "removable")}
        return Host(net, mesh, seed, session, in_name, out_name, in_dim=5, rows=1, decode="tree", featurise=featurise,
                    tau=float(info["tau"]), tree=tree, out_dim=out_dim, info=info)
    if net == "tiled_106":
        core = load_by_path("host106_tiled_core", "playground/106_tiled_light_lists/scripts/tiled_light_lists_core.py")
        width, height, tile = int(info["width"]), int(info["height"]), int(info["tile"])
        rects = core.tile_rects(width, height, tile)
        rows = int(rects.shape[0])
        centre, radius = np.asarray(info["rig_centre"], np.float64), float(info["region_radius"])

        def featurise(pos, view):
            cams = np.concatenate([pos, quaternion_from_view(view)], axis=1)     # (N, 7): eye, then the rotation
            cen = np.broadcast_to(centre, (pos.shape[0], 3))                    # offset 0 (owner decision)
            return core.tile_features(cams, rects, width, height, cen, radius).astype(np.float32)
        return Host(net, mesh, seed, session, in_name, out_name, in_dim=7, rows=rows, decode="threshold",
                    featurise=featurise, tau=float(info["tau"]), out_dim=out_dim, info=info)
    raise ValueError(f"unknown host {net!r}")


# -- idea 106: export of its torch state dict to ONNX ------------------------------------------------------------------------

def _mlp(torch: Any, inputs: int, outputs: int, hidden: Tuple[int, ...]) -> Any:
    """The host's MLP (run_flow.py:155-162): Linear + ReLU per hidden width, then Linear to the outputs."""
    layers, width = [], inputs
    for h in hidden:
        layers += [torch.nn.Linear(width, int(h)), torch.nn.ReLU()]
        width = int(h)
    layers.append(torch.nn.Linear(width, outputs))
    return torch.nn.Sequential(*layers)


def export_tiled_onnx(pt_path: Path, onnx_path: Path, hidden: Tuple[int, ...], inputs: int = 7, outputs: int = 128,
                      check_rows: int = 256, tolerance: float = 1e-5) -> Dict[str, Any]:
    """Export idea 106's state dict with the sigmoid inside. Input "tile" (rows, 7), output "keep_prob" (rows, 128), dynamic rows,
    dynamo=False. Raises ValueError when the ONNX output differs from torch by more than tolerance."""
    import torch  # imported here: a missing torch ends the stage as an error in the caller

    net = _mlp(torch, inputs, outputs, hidden)
    net.load_state_dict(torch.load(pt_path, map_location="cpu"))
    net.eval()

    class _WithSigmoid(torch.nn.Module):
        def __init__(self, body):
            super().__init__()
            self.body = body

        def forward(self, x):
            return torch.sigmoid(self.body(x))

    model = _WithSigmoid(net).eval()
    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros((check_rows, inputs), dtype=torch.float32)
    torch.onnx.export(model, dummy, str(onnx_path), input_names=["tile"], output_names=["keep_prob"],
                      dynamic_axes={"tile": {0: "rows"}, "keep_prob": {0: "rows"}}, opset_version=17, dynamo=False)
    sample = torch.linspace(-1.0, 1.0, check_rows * inputs, dtype=torch.float32).reshape(check_rows, inputs)
    with torch.no_grad():
        want = model(sample).numpy()
    got = _session(onnx_path).run(["keep_prob"], {"tile": sample.numpy()})[0]
    diff = float(np.max(np.abs(want - got)))
    if not diff < tolerance:
        raise ValueError(f"ONNX export differs from torch by {diff:.3g} (tolerance {tolerance})")
    return {"onnx": str(onnx_path), "max_abs_diff": diff}
