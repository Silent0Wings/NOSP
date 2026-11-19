"""
Idea 131 host answers: the network answer at a pose, for the three hosts (ideas 56, 100, 106), and this idea's own ONNX export of
idea 106's torch state dict. The hosts' code is loaded BY PATH and only called (never edited, never re-run): the feature
functions of idea 56 (tools/training/dataset_preprocessor.py), idea 100 (node_core.camera_features) and idea 106
(tiled_light_lists_core.tile_features, tile_rects). The decode is onion_anchor_core.decode_answers (the tool applies the same).

Idea 106 has no ONNX file on the host: export_tiled_onnx rebuilds the host's MLP (run_flow.py:155-162: Linear + ReLU per hidden
width, then Linear to 128) from the .pt state dict, adds the sigmoid inside, exports input "tile" (rows, 7) to "keep_prob"
(rows, 128) with a dynamic row axis (dynamo=False), and checks it against torch (max abs difference < 1e-5).

    load_by_path, quaternion_from_view    loading and the camera rotation convention (forward = -z, [ambigious] for 56 and 106)
    Host, open_host                       one host (net, mesh, seed): featurise, run, decode. answers / mismatch_vs run in
                                          torch on CUDA: the build-stage answers are the GPU's, the same rule as the timed tool
                                          (2026-11-18 part 2: no CPU recheck; answers_cpu is the CPU path, used for a sample)
    pick_device, read_mlp, DeviceNet      the build device (no silent CPU), the ONNX MLP read into torch (checked graph)
    cpu_sample_check                      the untimed sampled equality report: the device answers against ONNX Runtime's
    export_tiled_onnx                     idea 106's .pt -> ONNX, with the torch check
"""
from __future__ import annotations

import importlib.util
import math
import os
import sys
import time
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

# Build-time (untimed) inference: anchors, envelope probes, reference and guard. 2026-11-16 (owner request): one ONNX Runtime
# call per block of poses (never a Python loop of single rows), an explicit, recorded thread count (configs: build_threads,
# about 8; the timed tool keeps its own measured pick), and the poses streamed in blocks so the output array stays bounded.
CHUNK_ROWS = 65536                  # feature rows per ONNX Runtime call
OUT_FLOATS_MAX = 16 * 1024 * 1024   # network outputs held at once (64 MB of float32): bounds a block for wide outputs
# 2026-11-18 (owner order: network work on the GPU): the build-time answers run in torch on CUDA, FP32, in large batches.
# 2026-11-18 part 2 (owner item: the build stages must agree with the GPU tool, not the CPU tool): the stored answers and the
# envelope probes are compared at run time only with the timed tool's GPU answers (the same network, the same decode rule:
# a threshold is the value before the Sigmoid against logit(tau), as the tool does). So no row is redone on the CPU; the
# CPU path (ONNX Runtime) is only a sampled equality report (cpu_sample_check, untimed, not gated).
DEVICE_FLOATS = 96 * 1024 * 1024    # floats of the widest layer per device batch (384 MB of float32)
MISMATCH_POSES = 2048               # poses compared with their reference rows at once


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


class GpuRequired(ValueError):
    """CUDA is missing and NOSP_ALLOW_CPU_TRAIN is not 1."""


def pick_device() -> Dict[str, Any]:
    """The build-time device: CUDA. No silent CPU: without CUDA this raises, unless env NOSP_ALLOW_CPU_TRAIN=1."""
    import torch

    if torch.cuda.is_available():
        return {"device": "cuda", "gpu_name": torch.cuda.get_device_name(0), "torch": torch.__version__}
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN") == "1":
        return {"device": "cpu", "gpu_name": "", "torch": torch.__version__, "note": "CPU allowed by NOSP_ALLOW_CPU_TRAIN=1"}
    raise GpuRequired("CUDA is not available: the build-time network must run on the GPU (owner order 2026-11-18); "
                      "set NOSP_ALLOW_CPU_TRAIN=1 to allow the CPU")


def read_mlp(onnx_path: Path) -> Tuple[list, bool]:
    """The weights of a plain MLP ONNX file: ([(W (out, in), b (out,)) ...] float32, ends_in_sigmoid). The graph must be the
    chain Gemm, (Relu, Gemm)*, and at most one Sigmoid, as the LAST node (a Sigmoid anywhere else is refused, not skipped).
    Each Gemm: alpha 1, beta 1, transA 0; transB 1 (W is (out, in)) or transB 0 (W is (in, out), transposed here). Every
    other graph raises ValueError with the node list. The 2026-11-18 flow files (56: Gemm/Relu; 100 and 106: Gemm/Relu with a
    final Sigmoid) all pass; scratchpad check: 69 ONNX files, GPU forward against ONNX Runtime, max difference < 2e-6."""
    import onnx
    from onnx import numpy_helper

    graph = onnx.load(str(onnx_path)).graph
    init = {i.name: numpy_helper.to_array(i) for i in graph.initializer}
    inputs = [i.name for i in graph.input if i.name not in init]
    if len(inputs) != 1 or len(graph.output) != 1:
        raise ValueError(f"{onnx_path}: expected one input and one output")
    nodes = list(graph.node)
    types = [n.op_type for n in nodes]
    sigmoid = bool(types) and types[-1] == "Sigmoid"
    body = nodes[:-1] if sigmoid else nodes
    inner_types = types[:-1] if sigmoid else types
    if "Sigmoid" in inner_types:
        raise ValueError(f"{onnx_path}: a Sigmoid that is not the last node: {types}")
    want = ["Gemm" if i % 2 == 0 else "Relu" for i in range(len(body))]
    if not body or len(body) % 2 == 0 or [n.op_type for n in body] != want:
        raise ValueError(f"{onnx_path}: not a Gemm/Relu chain: {types}")
    layers, cur = [], inputs[0]
    for node in nodes:
        if not node.input or node.input[0] != cur or len(node.output) != 1:
            raise ValueError(f"{onnx_path}: node {node.name} does not follow the chain")
        cur = node.output[0]
        if node.op_type != "Gemm":
            if len(node.input) != 1:
                raise ValueError(f"{onnx_path}: {node.op_type} with extra inputs")
            continue
        attrs = {a.name: onnx.helper.get_attribute_value(a) for a in node.attribute}
        if (attrs.get("alpha", 1.0), attrs.get("beta", 1.0), attrs.get("transA", 0)) != (1.0, 1.0, 0):
            raise ValueError(f"{onnx_path}: Gemm attributes {attrs} are not a plain Linear")
        trans_b = int(attrs.get("transB", 0))
        if trans_b not in (0, 1):
            raise ValueError(f"{onnx_path}: Gemm transB {trans_b} unexpected")
        if len(node.input) != 3 or node.input[1] not in init or node.input[2] not in init:
            raise ValueError(f"{onnx_path}: Gemm weight or bias is not an initialiser")
        w, b = init[node.input[1]], init[node.input[2]]
        if w.dtype != np.float32 or b.dtype != np.float32 or w.ndim != 2 or b.shape != (w.shape[0] if trans_b else w.shape[1],):
            raise ValueError(f"{onnx_path}: Gemm weight {w.shape} {w.dtype} / bias {b.shape} {b.dtype} unexpected")
        if trans_b == 0:
            w = np.ascontiguousarray(w.T)
        if layers and layers[-1][0].shape[0] != w.shape[1]:
            raise ValueError(f"{onnx_path}: layer widths do not chain")
        layers.append((w, b))
    if cur != graph.output[0].name:
        raise ValueError(f"{onnx_path}: the chain does not end at the graph output")
    return layers, sigmoid


def tool_cut(tau: float, sigmoid: bool) -> float:
    """The decision threshold on the value BEFORE the final Sigmoid, as the timed tool computes it (CutOf in the C++ source):
    logit(tau) in double, cast to float32; -inf for tau <= 0 and +inf for tau >= 1; tau itself when there is no Sigmoid."""
    t = float(np.float32(tau))
    if not sigmoid:
        return t
    if not t > 0.0:
        return -math.inf
    if not t < 1.0:
        return math.inf
    return float(np.float32(math.log(t / (1.0 - t))))


class DeviceNet:
    """The ONNX MLP as FP32 torch tensors on the build device. logits() is the value before the final Sigmoid (if any)."""

    def __init__(self, onnx_path: Path, device: str):
        import torch

        self.torch = torch
        self.device = device
        layers, self.sigmoid = read_mlp(onnx_path)
        self.layers = [(torch.from_numpy(np.ascontiguousarray(w.T)).to(device), torch.from_numpy(b.copy()).to(device))
                       for w, b in layers]
        self.in_dim = int(layers[0][0].shape[1])
        self.out_dim = int(layers[-1][0].shape[0])
        self.widest = max(int(w.shape[0]) for w, _ in layers)

    def logits(self, x: Any) -> Any:
        last = len(self.layers) - 1
        for i, (wt, b) in enumerate(self.layers):
            x = self.torch.addmm(b, x, wt)
            if i < last:
                x = self.torch.relu_(x)
        return x


@dataclass
class Host:
    """One host answer: its network, its feature function and its decode. rows = feature rows per pose (256 tiles for 106).
    answers() and mismatch_vs() run on the build device (CUDA), with the timed tool's rule; answers_cpu() is the ONNX Runtime
    CPU path, used only for the untimed sampled equality report (cpu_sample_check)."""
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
    threads: int = 1
    levels: Optional[Dict[str, Any]] = None       # tree_levels of the tree, built once (the batched tree decode)
    onnx_path: Optional[Path] = None              # the file the device network is read from
    # Tiled hosts: features = pose_feats (N, in_dim) repeated per tile, with columns tile_cols taken from tile_feats (rows, in_dim).
    pose_feats: Optional[Callable[[np.ndarray, np.ndarray], np.ndarray]] = None
    tile_feats: Optional[np.ndarray] = None
    tile_cols: Tuple[int, ...] = ()
    stats: Dict[str, Any] = field(default_factory=dict)   # device, poses, feature rows, seconds per part
    _dev: Any = None

    # -- the CPU path (ONNX Runtime): the build answers on the CPU, used only by the untimed sampled check ------------------

    def network_outputs_cpu(self, feats: np.ndarray) -> np.ndarray:
        """(N, rows, in_dim) -> (N, rows * out_dim) float32, CHUNK_ROWS feature rows per ONNX Runtime call."""
        n = feats.shape[0]
        flat = np.ascontiguousarray(feats.reshape(n * self.rows, self.in_dim), np.float32)
        out = np.zeros((n * self.rows, self.out_dim), np.float32)
        for lo in range(0, flat.shape[0], CHUNK_ROWS):
            hi = min(flat.shape[0], lo + CHUNK_ROWS)
            out[lo:hi] = self.session.run([self.out_name], {self.in_name: flat[lo:hi]})[0]
        return out.reshape(n, self.rows * self.out_dim)

    def answers_cpu(self, pos: np.ndarray, view: np.ndarray) -> np.ndarray:
        """The decoded answers (N, W) uint8 on the CPU only (ONNX Runtime, numpy decode), in blocks of block_poses poses."""
        pos = np.asarray(pos, np.float64).reshape(-1, 3)
        view = np.asarray(view, np.float64).reshape(-1, 3)
        self._tree_ready()
        step = block_poses(self.rows, self.out_dim)
        parts = []
        for lo in range(0, pos.shape[0], step):
            hi = min(pos.shape[0], lo + step)
            outs = self.network_outputs_cpu(self.featurise(pos[lo:hi], view[lo:hi]))
            parts.append(Q.decode_answers(self.decode, outs, tau=self.tau, tree=self.tree, levels=self.levels))
        if not parts:
            raise ValueError("no poses to answer")
        return np.concatenate(parts, axis=0)

    # -- the device path ---------------------------------------------------------------------------------------------------

    def _tree_ready(self) -> None:
        if self.decode == "tree" and self.levels is None and self.tree is not None:
            self.levels = Q.tree_levels(self.tree)

    def _device(self) -> Any:
        """The device network and the decode constants, built once."""
        if self._dev is not None:
            return self._dev
        import torch

        if self.onnx_path is None:
            raise ValueError("the host has no onnx_path for the device network")
        picked = pick_device()
        dev = picked["device"]
        net = DeviceNet(self.onnx_path, dev)
        if net.in_dim != self.in_dim or net.out_dim != self.out_dim:
            raise ValueError(f"{self.onnx_path}: network is {net.in_dim} -> {net.out_dim}, the host expects "
                             f"{self.in_dim} -> {self.out_dim}")
        d: Dict[str, Any] = {"torch": torch, "net": net, "device": dev}
        d["batch_poses"] = max(1, DEVICE_FLOATS // (self.rows * max(net.widest, self.in_dim)))
        if self.decode in ("threshold", "tree"):
            if self.tau is None:
                raise ValueError(f"{self.decode} needs tau")
            # The threshold on the value before the Sigmoid: logit(tau), exactly the timed tool's rule (tool_cut).
            d["tau"] = float(np.float32(self.tau))
            d["cut"] = tool_cut(self.tau, net.sigmoid)
            d["cut_t"] = torch.tensor(float(np.float32(d["cut"])), dtype=torch.float32, device=dev)
        if self.decode == "tree":
            self._tree_ready()
            lv = self.levels
            d["levels"] = [torch.from_numpy(np.asarray(x, np.int64)).to(dev) for x in lv["levels"]]
            d["parents"] = [torch.from_numpy(np.asarray(lv["parent"][x], np.int64)).to(dev) for x in lv["levels"]]
            d["leaves"] = torch.from_numpy(np.asarray(lv["leaves"], np.int64)).to(dev)
            d["leaf_group"] = torch.from_numpy(np.asarray(lv["leaf_group"], np.int64)).to(dev)
            d["fixed"] = torch.from_numpy(~np.asarray(self.tree["removable"], bool)).to(dev)
        if self.pose_feats is not None:
            d["tile_feats"] = torch.from_numpy(np.ascontiguousarray(self.tile_feats, np.float32)).to(dev)
            d["tile_cols"] = torch.tensor(list(self.tile_cols), dtype=torch.int64, device=dev)
        self.stats.update({"device": dev, "gpu_name": picked["gpu_name"], "torch": picked["torch"],
                           "cut": d.get("cut"), "cut_rule": "logit(tau) as the timed tool (no CPU recheck)",
                           "poses": 0, "feature_rows": 0, "featurise_s": 0.0, "network_s": 0.0, "decode_s": 0.0})
        self._dev = d
        return d

    def _features(self, d: Dict[str, Any], pos: np.ndarray, view: np.ndarray) -> Any:
        """(n * rows, in_dim) float32 on the device. Tiled hosts send one row per pose and expand per tile on the device."""
        torch = d["torch"]
        n = pos.shape[0]
        if self.pose_feats is None:
            feats = np.ascontiguousarray(self.featurise(pos, view).reshape(n * self.rows, self.in_dim), np.float32)
            return torch.from_numpy(feats).to(d["device"])
        per_pose = torch.from_numpy(np.ascontiguousarray(self.pose_feats(pos, view), np.float32)).to(d["device"])
        x = per_pose[:, None, :].expand(n, self.rows, self.in_dim).clone()
        x[:, :, d["tile_cols"]] = d["tile_feats"][None, :, d["tile_cols"]]
        return x.reshape(n * self.rows, self.in_dim)

    def _decode_block(self, d: Dict[str, Any], x: Any, n: int) -> Any:
        """The answers of n poses on the device, the timed tool's rule: argmax of the logits (argmax decode), the value before
        the Sigmoid against logit(tau) (threshold decode), or the tree walk on those tests (tree decode). No CPU row."""
        torch = d["torch"]
        net = d["net"]
        t0 = _now(d)
        pre = net.logits(x)
        t1 = _now(d)
        if self.decode == "argmax":
            ans = torch.argmax(pre, dim=1, keepdim=True)
        elif self.decode == "threshold":
            ans = (pre >= d["cut_t"]).reshape(n, self.rows * self.out_dim)
        else:
            ans = self._tree_walk(d, pre >= d["cut_t"])
        self._count(n, x.shape[0], t1 - t0, _now(d) - t1)
        return ans

    def _tree_walk(self, d: Dict[str, Any], ge: Any) -> Any:
        """The drawn mask of a tree (n, W) bool from the tests ge (n, nodes): a node is alive when it and every ancestor pass;
        a group is drawn when a live leaf of it is kept or the group is not removable (idea 100's rule, batched by level)."""
        torch = d["torch"]
        alive = torch.zeros_like(ge)
        alive[:, 0] = ge[:, 0]
        for nodes, parents in zip(d["levels"][1:], d["parents"][1:]):
            alive[:, nodes] = alive[:, parents] & ge[:, nodes]
        kept = torch.zeros((ge.shape[0], d["fixed"].shape[0]), dtype=torch.int32, device=ge.device)
        kept.index_add_(1, d["leaf_group"], alive[:, d["leaves"]].to(torch.int32))
        return (kept > 0) | d["fixed"][None, :]

    def _count(self, poses: int, rows: int, network_s: float, decode_s: float) -> None:
        s = self.stats
        s["poses"] += int(poses)
        s["feature_rows"] += int(rows)
        s["network_s"] += network_s
        s["decode_s"] += decode_s

    def _blocks(self, pos: np.ndarray, view: np.ndarray):
        """Yields (lo, hi, answers on the device) over device batches of poses."""
        d = self._device()
        torch = d["torch"]
        if pos.shape[0] == 0:
            raise ValueError("no poses to answer")
        with torch.no_grad():
            for lo in range(0, pos.shape[0], d["batch_poses"]):
                hi = min(pos.shape[0], lo + d["batch_poses"])
                t0 = _now(d)
                x = self._features(d, pos[lo:hi], view[lo:hi])
                self.stats["featurise_s"] += _now(d) - t0
                yield lo, hi, self._decode_block(d, x, hi - lo)

    def network_outputs(self, feats: np.ndarray) -> np.ndarray:
        """(N, rows, in_dim) -> (N, rows * out_dim) float32 from the device network (FP32, torch.sigmoid). Not bit-equal to
        the CPU session (its Sigmoid is an approximation); answers() is the device rule, cpu_sample_check() the CPU one."""
        d = self._device()
        torch = d["torch"]
        n = feats.shape[0]
        flat = np.ascontiguousarray(feats.reshape(n * self.rows, self.in_dim), np.float32)
        step = d["batch_poses"] * self.rows
        parts = []
        with torch.no_grad():
            for lo in range(0, flat.shape[0], step):
                pre = d["net"].logits(torch.from_numpy(flat[lo:lo + step]).to(d["device"]))
                parts.append((torch.sigmoid(pre) if d["net"].sigmoid else pre).cpu().numpy())
        return np.concatenate(parts, axis=0).reshape(n, self.rows * self.out_dim)

    def answers(self, pos: np.ndarray, view: np.ndarray) -> np.ndarray:
        """The decoded answers (N, W) uint8 of the network at each pose, computed on the device in large batches."""
        pos = np.asarray(pos, np.float64).reshape(-1, 3)
        view = np.asarray(view, np.float64).reshape(-1, 3)
        parts = [ans.to(self._dev["torch"].uint8).cpu().numpy() for _, _, ans in self._blocks(pos, view)]
        return np.concatenate(parts, axis=0)

    def mismatch_vs(self, pos: np.ndarray, view: np.ndarray, ref: np.ndarray, ref_index: np.ndarray) -> np.ndarray:
        """Per pose: the share of answer cells that differ from ref[ref_index[i]] (ref: (A, W) uint8). The same value as
        Q.mismatch_share(answers(pos, view), ref[ref_index]), counted on the device (the answers never leave it)."""
        pos = np.asarray(pos, np.float64).reshape(-1, 3)
        view = np.asarray(view, np.float64).reshape(-1, 3)
        ref = np.asarray(ref, np.uint8)
        idx = np.asarray(ref_index, np.int64).reshape(-1)
        if idx.shape[0] != pos.shape[0] or ref.ndim != 2:
            raise ValueError("mismatch_vs needs one reference index per pose and (A, W) reference answers")
        d = self._device()
        torch = d["torch"]
        counts = np.zeros(pos.shape[0], np.int64)
        ref_d = torch.from_numpy(ref).to(d["device"])
        ref_d = ref_d.to(torch.int64) if self.decode == "argmax" else ref_d.to(torch.bool)
        idx_d = torch.from_numpy(idx).to(d["device"])
        width = int(ref.shape[1])
        for lo, hi, ans in self._blocks(pos, view):
            if ans.shape[1] != width:
                raise ValueError("served and reference answers must share one shape")
            t0 = _now(d)
            for a in range(0, hi - lo, MISMATCH_POSES):          # bounded: the gathered reference rows are (poses, W)
                b = min(hi - lo, a + MISMATCH_POSES)
                counts[lo + a:lo + b] = (ans[a:b] != ref_d[idx_d[lo + a:lo + b]]).sum(dim=1).cpu().numpy()
            self.stats["decode_s"] += _now(d) - t0
        return counts.astype(np.float64) / float(width)

    def cpu_sample_check(self, pos: np.ndarray, view: np.ndarray, answers: np.ndarray) -> Dict[str, Any]:
        """The untimed sampled equality report: the device answers (answers, one row per pose) against the CPU path's (ONNX
        Runtime) at the same poses. Reported, never gated; the only CPU network work of the build stages (declared in the config)."""
        pos = np.asarray(pos, np.float64).reshape(-1, 3)
        view = np.asarray(view, np.float64).reshape(-1, 3)
        cpu = self.answers_cpu(pos, view)
        differ = cpu != np.asarray(answers)
        return {"poses": int(pos.shape[0]), "poses_differ": int(differ.any(axis=1).sum()), "cells": int(differ.size),
                "cells_differ": int(differ.sum())}


def _now(d: Dict[str, Any]) -> float:
    """A clock that waits for the device first (so the parts are timed apart)."""
    if d["device"] == "cuda":
        d["torch"].cuda.synchronize()
    return time.perf_counter()


def block_poses(rows: int, out_dim: int, chunk_rows: int = CHUNK_ROWS, out_floats_max: int = OUT_FLOATS_MAX) -> int:
    """Poses per CPU block (at least one): chunk_rows feature rows, and at most out_floats_max output floats."""
    by_rows = max(1, int(chunk_rows) // max(1, int(rows)))
    by_out = max(1, int(out_floats_max) // max(1, int(rows) * max(1, int(out_dim))))
    return int(min(by_rows, by_out))


def _session(onnx: Path, threads: int = 1):
    """A CPU session with an explicit intra-op thread count (recorded by the caller) and every graph optimisation."""
    import onnxruntime as ort  # a missing runtime ends the stage as an error in the caller

    options = ort.SessionOptions()
    options.intra_op_num_threads = int(threads)
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(onnx), options, providers=["CPUExecutionProvider"])


def open_host(net: str, mesh: str, seed: int, onnx: Path, info: Dict[str, Any], threads: int = 1) -> Host:
    """Open one host. info carries what the host needs and the state files give: decode, tau, tree (npz), rig centre, radius,
    rows, in_dim and, for 56, the norm stats file; for 106, the tile layout (width, height, tile). threads: the build-time
    ONNX Runtime thread count of the untimed stages (the flow records it)."""
    session = _session(onnx, threads)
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
                    featurise=featurise, out_dim=out_dim, info=info, threads=int(threads), onnx_path=Path(onnx))
    if net == "occlusion_100":
        # The network and tree come from idea 136's run (idea 100's layout, its usable-network retrain; 2026-11-16). The
        # feature function is idea 100's node_core, which idea 136 also uses.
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
                    tau=float(info["tau"]), tree=tree, out_dim=out_dim, info=info, threads=int(threads), onnx_path=Path(onnx))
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

        def pose_feats(pos, view):
            # The host's own function on one tile: the per-pose columns (direction, log distance, bias).
            cams = np.concatenate([pos, quaternion_from_view(view)], axis=1)
            cen = np.broadcast_to(centre, (pos.shape[0], 3))
            return core.tile_features(cams, rects[:1], width, height, cen, radius).astype(np.float32).reshape(-1, 7)
        # The host's own function on one camera: the per-tile columns 4 and 5 (tile centre u, v).
        one = np.array([[centre[0] + radius, centre[1], centre[2], 1.0, 0.0, 0.0, 0.0]])
        tile_feats = core.tile_features(one, rects, width, height, centre, radius).astype(np.float32).reshape(rows, 7)
        return Host(net, mesh, seed, session, in_name, out_name, in_dim=7, rows=rows, decode="threshold",
                    featurise=featurise, tau=float(info["tau"]), out_dim=out_dim, info=info, threads=int(threads),
                    onnx_path=Path(onnx), pose_feats=pose_feats, tile_feats=tile_feats, tile_cols=(4, 5))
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
