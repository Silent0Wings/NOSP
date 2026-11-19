"""
Idea 127 reference: the every-frame answers of the three host networks along the camera paths, computed with the HOST's own
feature builders and decode rules, loaded by path (never copied, never edited). Also the feature rows the timing tool reads.

Per network (the answer is what the layer would serve when it recomputes):
  classifier_56  features: dataset_preprocessor.encode_pose_direction_logdist_rot6d (10 values per camera; the pose rotation is
                 the look-at quaternion of the view direction, roll 0 [ambigious]); the ONNX logits (153); answer = argmax (K = 1).
  node_100       features: node_core.camera_features (5 values per camera, unit radius R0); the ONNX keep_prob per tree node;
                 answer = node_core.walk_batch(keep_prob, tau, tree) kept, then kept | ~removable (K = groups).
  tiles_106      features: tiled_light_lists_core.tile_features with the light-ball centre of the mesh (offset 0) and the
                 region radius (7 values per tile, 256 tiles); the ONNX keep_prob (256 x 128, sigmoid inside); answer =
                 keep_prob >= tau (K = 256 * 128 = 32768).

The tree walk of idea 100 is part of the ANSWER; the tool times it apart (walk_ns, with --tree), outside the gated number.

2026-11-16 (owner request): the reference runs batched (one ONNX Runtime call per block of rows, never one view per call;
idea 106's tiles go through a dynamic-row copy of its export) on a session with an explicit, recorded thread count
(build_session; configs timing.build_threads), every graph optimisation.

Only functions below are called by run_flow.py. Host modules are loaded under private names by file path (the same pattern
as idea 126's run_flow.py); a missing host file raises FileNotFoundError, which the flow reports as ERROR.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import onion_hysteresis_core as Q  # noqa: E402

_LOADED: Dict[str, Any] = {}
CHUNK_ROWS = 65536   # feature rows per ONNX Runtime call of the (untimed) reference


def build_session(ort: Any, model: Path, threads: int) -> Any:
    """A CPU session of the untimed reference: intra-op `threads` (recorded by the flow), inter-op 1, ENABLE_ALL."""
    options = ort.SessionOptions()
    options.intra_op_num_threads = int(threads)
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])


def run_rows(session: Any, rows: np.ndarray, chunk_rows: int = CHUNK_ROWS) -> np.ndarray:
    """(N, D) float32 -> the session's first output for all rows, chunk_rows rows per call (batched, never row by row)."""
    x = np.ascontiguousarray(rows, np.float32)
    name_in = session.get_inputs()[0].name
    name_out = session.get_outputs()[0].name
    parts = [session.run([name_out], {name_in: x[lo:lo + chunk_rows]})[0] for lo in range(0, x.shape[0], int(chunk_rows))]
    return np.concatenate(parts, axis=0)


def load_host(name: str, rel: str) -> Any:
    """A host module by file path under a private name (loaded once; nothing of the host is written)."""
    if name not in _LOADED:
        path = REPO / rel
        if not path.is_file():
            raise FileNotFoundError(f"host module missing: {rel}")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        _LOADED[name] = module
    return _LOADED[name]


def dataset_module() -> Any:
    return load_host("idea127_dataset_preprocessor", "tools/training/dataset_preprocessor.py")


def node_module() -> Any:
    return load_host("idea127_node_core", "playground/100_occlusion_node_pruning/scripts/node_core.py")


def tiles_module() -> Any:
    return load_host("idea127_tiled_light_lists_core", "playground/106_tiled_light_lists/scripts/tiled_light_lists_core.py")


def flatten_cameras(poses: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(paths, frames, 6) -> positions (V, 3) and view directions (V, 3), V = paths * frames."""
    flat = np.asarray(poses, np.float64).reshape(-1, 6)
    return flat[:, :3], flat[:, 3:]


# -- classifier_56 ----------------------------------------------------------------------------------------------------

def features_56(positions: np.ndarray, directions: np.ndarray, stats_path: Path) -> np.ndarray:
    """(V, 10) float32: the host's encoder on records built from the path (position, look-at quaternion)."""
    ds = dataset_module()
    quats = np.stack([Q.look_at_quaternion(d) for d in directions])
    records = {"pose": {"posX": positions[:, 0], "posY": positions[:, 1], "posZ": positions[:, 2],
                        "rotW": quats[:, 0], "rotX": quats[:, 1], "rotY": quats[:, 2], "rotZ": quats[:, 3]}}
    stats = ds.NormalizationStats.load(stats_path)
    return np.asarray(ds.encode_pose_direction_logdist_rot6d(records, stats), dtype=np.float32)


def answers_56(logits: np.ndarray) -> np.ndarray:
    """(V, 1) uint8: the argmax class (153 classes fit a byte)."""
    return np.argmax(np.asarray(logits), axis=1).reshape(-1, 1).astype(np.uint8)


# -- node_100 ---------------------------------------------------------------------------------------------------------

def features_100(positions: np.ndarray, rig_centre: Any, unit_radius: float) -> np.ndarray:
    """(V, 5) float32 from node_core.camera_features (the host's own features)."""
    return np.asarray(node_module().camera_features(positions, rig_centre, unit_radius), dtype=np.float32)


def tree_from_npz(path: Path) -> Tuple[Any, np.ndarray]:
    """node_core.Tree and the removable flags from a host tree.npz (03_tree/<mesh>/tree.npz)."""
    nd = node_module()
    with np.load(path) as z:
        fields = {k: z[k] for k in nd.Tree._fields if k in z.files}
        removable = np.asarray(z["removable"], bool)
    return nd.Tree(**fields), removable


def answers_100(keep_prob: np.ndarray, tau: float, tree: Any, removable: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(V, G) uint8 answer per view and the walk's nodes tested. Answer = kept | ~removable (the host's removal rule)."""
    nd = node_module()
    kept, tested = nd.walk_batch(np.asarray(keep_prob, np.float64), float(tau), tree)
    answer = np.logical_or(kept, np.logical_not(removable.reshape(1, -1)))
    return answer.astype(np.uint8), tested


# -- tiles_106 --------------------------------------------------------------------------------------------------------

def features_106(positions: np.ndarray, directions: np.ndarray, centre: Any, region_radius: float) -> np.ndarray:
    """(V, 256, 7) float32: the host's tile features; the 7-value camera row is position then the look-at quaternion."""
    tl = tiles_module()
    quats = np.stack([Q.look_at_quaternion(d) for d in directions])
    cams = np.concatenate([positions, quats], axis=1)
    rects = tl.tile_rects(tl.IMAGE_W, tl.IMAGE_H, tl.TILE)
    return np.asarray(tl.tile_features(cams, rects, tl.IMAGE_W, tl.IMAGE_H, centre, float(region_radius)), dtype=np.float32)


def answers_106(keep_prob: np.ndarray, tau: float) -> np.ndarray:
    """(V, 32768) uint8: keep_prob (V, 256, 128) >= tau, flattened per view (tile-major, then light)."""
    kp = np.asarray(keep_prob)
    return (kp >= float(tau)).reshape(kp.shape[0], -1).astype(np.uint8)


# -- one (network, mesh, seed, kind, speed) reference, from the paths -------------------------------------------------

def reference_answers(net: str, poses: np.ndarray, *, session: Any, mesh_ctx: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """(answers (P, T, K) uint8, features (P, T, B, D) float32) for one path file. `session` is an onnxruntime session of the
    network (classifier, node or tile model); `mesh_ctx` holds the mesh's host values (see run_flow.py)."""
    paths, frames = poses.shape[0], poses.shape[1]
    positions, directions = flatten_cameras(poses)
    if net == "classifier_56":
        feats = features_56(positions, directions, mesh_ctx["stats_path"])               # (V, 10)
        out = run_rows(session, feats)                                                    # (V, 153), batched
        answers = answers_56(out)                                                         # (V, 1)
        feats = feats.reshape(paths, frames, 1, feats.shape[1])
    elif net == "node_100":
        feats = features_100(positions, mesh_ctx["rig_centre"], mesh_ctx["unit_radius"])  # (V, 5)
        keep = run_rows(session, feats)                                                   # (V, N), batched
        answers, _ = answers_100(keep, mesh_ctx["tau"], mesh_ctx["tree"], mesh_ctx["removable"])
        feats = feats.reshape(paths, frames, 1, feats.shape[1])
    elif net == "tiles_106":
        # `session` must take a dynamic row count here (the export's batch copy): all V x 256 tile rows in large calls.
        tile = features_106(positions, directions, mesh_ctx["centre"], mesh_ctx["region_radius"])  # (V, 256, 7)
        keep = run_rows(session, tile.reshape(-1, tile.shape[2])).reshape(tile.shape[0], tile.shape[1], -1)
        answers = answers_106(keep, mesh_ctx["tau"])                                      # (V, 32768)
        feats = tile.reshape(paths, frames, tile.shape[1], tile.shape[2])
    else:
        raise ValueError(f"unknown network {net!r}")
    return answers.reshape(paths, frames, -1), np.ascontiguousarray(feats, dtype=np.float32)


def write_binaries(stem: Path, poses: np.ndarray, feats: np.ndarray) -> Dict[str, str]:
    """The tool's inputs: poses as float64 (P, T, 6) and features as float32 (P, T, B, D), little-endian raw arrays."""
    stem.parent.mkdir(parents=True, exist_ok=True)
    pose_path = stem.with_suffix(".poses.f64")
    feat_path = stem.with_suffix(".feats.f32")
    np.ascontiguousarray(poses, dtype="<f8").tofile(pose_path)
    np.ascontiguousarray(feats, dtype="<f4").tofile(feat_path)
    return {"poses": pose_path.as_posix(), "features": feat_path.as_posix()}

