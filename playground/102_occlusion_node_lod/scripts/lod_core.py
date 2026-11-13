"""
Idea 102 (a level of detail per tree node from the camera position): the gate sentence, its note and its GateSpec, the
distance-only rule, the cover walk over the tree, the PSNR floor of the timed rows, and the level network (training and
inference). Torch and onnxruntime are imported inside the functions only, so this module imports with numpy alone.
Plan: .ignore/implementation/plan_occlusion_node_lod.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC       the gate sentence (plan section 2, verbatim, declared by the owner in round 50), its
                                    note and its GateSpec
    cover_levels, choose_levels     per view, the group levels of the walk from the root: a node above level 0 covers its
                                    subtree at its level, a node at level 0 hands the walk to its children (plan section 3)
    node_levels                     per view and node, the arg-max level of the network's logits: the tool's --arm file
    tool_tree_lines                 the tree in the tool's --tree text form (node, parent, the groups of its subtree)
    node_distances, distance_levels the camera distance to each node's box and the two-threshold distance rule (plan 3)
    distance_node_levels            the same rule as each node's own level (V, N): the tool's --arm file of that arm
    fit_distance_rule               the smallest thresholds that keep every training label at 40 dB (plan section 3)
    psnr_floor_rows                 a view below 40 dB counts at the full mesh's time for that arm (plan section 2)
    split_holdout                   the held-out tenth of the training views (idea 100's split, loaded by path)
    train_level_net, predict_levels the level network: cross-entropy per node and level, ONNX export, CPU inference

The tree is idea 100's node_core.Tree (left, right, group, box_min, box_max, triangles), used by its attributes only.
Random draws happen in split_holdout only (repo rule 9).
"""
from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
_SHARED = _PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402


def _load_by_path(name: str, path: Path) -> ModuleType:
    """Idea 100's train_nodes.py, loaded under a private name (never copied). Its top level imports numpy only."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


TN = _load_by_path("idea100_train_nodes", _PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "train_nodes.py")

N_FEATURES = int(TN.N_FEATURES)  # the camera features of idea 100's camera_features (5)
N_LEVELS = 3                     # level 0 full, 1 about 50 %, 2 about 20 % of the group's triangles
PSNR_MIN_DB = 40.0

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Declared by the
# owner in round 50.
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer "
        "query) of the mesh with the network's level per node / that with the distance-only level rule fitted on the "
        "training views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against "
        "the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of "
        "the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded "
        "BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. PSNR per view is "
        "reported.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(plan_occlusion_node_lod.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_distance", "<", 1.0), Criterion("ci_upper_vs_distance", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the distance-only level rule fitted on the training views, drawn in the same rounds on the same cap views "
             "(the full mesh's GPU draw time is the reported full arm, not the gate's denominator)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned level per node) / (distance-only level rule), each view below 40 dB PSNR counted at the "
          "full mesh's time for that arm, with a percentile CI from resampling the shared cap direction ids jointly across "
          "the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / full, the "
          "same statistic) is read before the gate; the full arm's ratio, the per-view PSNR and the hole shares are "
          "reported, never gated")


# -- the walk over the tree -------------------------------------------------------------------------------------------

def _cover(own: Any, tree: Any) -> Tuple[np.ndarray, np.ndarray]:
    """own (V, N): each node's own level, 0 to 2. The walk starts at the root. A visited node whose own level is above 0,
    or that is a leaf, covers its whole subtree at its own level; a visited node at level 0 passes the walk to its two
    children. Returns (group_levels (V, G) uint8 over the leaves' group indices, nodes_visited (V,) int64)."""
    lv = np.asarray(own, np.int64)
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    if lv.ndim != 2 or lv.shape[1] != left.shape[0]:
        raise ValueError(f"own levels must be (V, {left.shape[0]}), got {lv.shape}")
    if lv.size and (lv.min() < 0 or lv.max() >= N_LEVELS):
        raise ValueError("a node's level is outside 0..2")
    v, n = lv.shape
    active = np.zeros((v, n), bool)  # the walk reaches the node
    owner = np.full((v, n), -1, np.int64)  # the node whose own level this node takes, -1 while none
    active[:, 0] = True
    visited = np.zeros(v, np.int64)
    for k in range(n):  # parents before children (breadth-first ids)
        act = active[:, k]
        visited += act
        leaf = bool(left[k] < 0)
        stop = act & ((lv[:, k] > 0) | leaf)
        owner[stop, k] = k
        if not leaf:
            descend = act & ~stop
            for c in (int(left[k]), int(right[k])):
                active[:, c] |= descend
                owner[:, c] = np.where(stop, k, owner[:, k])
    out = np.zeros((v, int(np.count_nonzero(group >= 0))), np.uint8)
    rows = np.arange(v)
    for k in np.flatnonzero(left < 0):
        who = owner[:, k]
        if (who < 0).any():
            raise ValueError(f"leaf {int(k)} is not covered by the walk")
        out[:, int(group[k])] = lv[rows, who]
    return out, visited


def choose_levels(logits: Any, tree: Any) -> Tuple[np.ndarray, np.ndarray]:
    """Per view the group levels of the network's logits (V, N, 3): each node takes its arg-max level, then the walk of
    _cover. Returns (group_levels (V, G) uint8, nodes_visited (V,) int64). ValueError for a shape that is not (V, N, 3)."""
    lg = np.asarray(logits, np.float64)
    if lg.ndim != 3 or lg.shape[2] != N_LEVELS or lg.shape[1] != np.asarray(tree.left).shape[0]:
        raise ValueError(f"logits must be (V, {np.asarray(tree.left).shape[0]}, {N_LEVELS}), got {lg.shape}")
    return _cover(np.argmax(lg, axis=2), tree)


def node_levels(logits: Any) -> np.ndarray:
    """Per view and node the arg-max level of the network's logits (V, N, 3): (V, N) uint8, the tool's --arm levels file of
    the learned arm. The tool's walk (ResolveGroupLevels: the shallowest node above level 0 that lists a group) gives the
    same group levels as choose_levels. ValueError for a shape that is not (V, N, 3) with V, N >= 1."""
    lg = np.asarray(logits, np.float64)
    if lg.ndim != 3 or lg.shape[2] != N_LEVELS or lg.shape[0] == 0 or lg.shape[1] == 0:
        raise ValueError(f"logits must be (V, N, {N_LEVELS}) with V and N at least 1, got {lg.shape}")
    return np.ascontiguousarray(np.argmax(lg, axis=2).astype(np.uint8))


def tool_tree_lines(tree: Any) -> List[str]:
    """The tree in the tool's --tree text form (nosp_x102_node_lod.cpp, "Tree file"): one line per node in index order,
    `PARENT G,G,...`, the groups of the node's whole subtree. Node 0 is the root (parent -1) and lists every group. ValueError
    when a child does not come after its parent, a leaf has no group, or the leaf groups are not 0..G-1."""
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    n = int(left.shape[0])
    parent = np.full(n, -1, np.int64)
    for k in range(n):
        if left[k] < 0:
            continue
        for c in (int(left[k]), int(right[k])):
            if c <= k or c >= n:
                raise ValueError(f"node {k} has child {c}; a child must come after its parent")
            parent[c] = k
    subtree: List[set] = [set() for _ in range(n)]
    for k in range(n - 1, -1, -1):  # children come after their parents, so the children are done first
        if left[k] < 0:
            if group[k] < 0:
                raise ValueError(f"leaf {k} has no group")
            subtree[k] = {int(group[k])}
        else:
            subtree[k] = subtree[int(left[k])] | subtree[int(right[k])]
    leaves = sorted(subtree[0])
    if leaves != list(range(len(leaves))):
        raise ValueError("the leaf groups are not 0..G-1 in order")
    return [f"{int(parent[k])} {','.join(str(g) for g in sorted(subtree[k]))}" for k in range(n)]


# -- the distance-only rule (plan section 3) ---------------------------------------------------------------------------

def node_distances(cameras: Any, tree: Any) -> np.ndarray:
    """(V, N) float64: the distance from each camera position to each node's box (0 inside). The boxes are idea 100's
    box_min and box_max, the bounds of the group centroids under the node."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    lo = np.asarray(tree.box_min, np.float64).reshape(-1, 3)
    hi = np.asarray(tree.box_max, np.float64).reshape(-1, 3)
    gap = np.maximum(lo[None, :, :] - cam[:, None, :], 0.0) + np.maximum(cam[:, None, :] - hi[None, :, :], 0.0)
    return np.linalg.norm(gap, axis=2)


def distance_node_levels(cameras: Any, tree: Any, thresholds: Sequence[float]) -> np.ndarray:
    """Per view the own level of each node under the distance-only rule: 2 beyond t2, 1 beyond t1 (t1 up to t2), else 0.
    Returns (V, N) uint8, the tool's --arm levels file of this arm (the tool's walk covers the groups). ValueError when
    t2 is below t1."""
    t1, t2 = float(thresholds[0]), float(thresholds[1])
    if not (np.isfinite(t1) and np.isfinite(t2)) or t2 < t1:
        raise ValueError(f"thresholds must be finite with t1 <= t2, got {t1!r}, {t2!r}")
    dist = node_distances(cameras, tree)
    return np.ascontiguousarray(np.where(dist > t2, 2, np.where(dist > t1, 1, 0)).astype(np.uint8))


def distance_levels(cameras: Any, tree: Any, thresholds: Sequence[float]) -> np.ndarray:
    """Per view the group levels of the distance-only rule: distance_node_levels, then the walk of _cover. Returns (V, G)
    uint8. ValueError when t2 is below t1."""
    return _cover(distance_node_levels(cameras, tree, thresholds), tree)[0]


def fit_distance_rule(train_views: Dict[str, Any]) -> Dict[str, float]:
    """The smallest thresholds whose distance-only rule never gives a node a level above its label. `train_views` holds
    "distance" (V, N), the node distances of the training cameras (node_distances), and "label" (V, N) uint8, the tool's
    coarsest level per node that keeps the image at 40 dB (0 when level 1 does not). Level 2 needs t2 >= the largest
    distance of a node with label below 2, level 1 needs t1 >= the largest distance of a node with label below 1; a set
    with no node gives 0. Returns {"t1": float, "t2": float}. ValueError on shapes or labels outside 0..2."""
    dist = np.asarray(train_views["distance"], np.float64)
    lab = np.asarray(train_views["label"], np.int64)
    if dist.ndim != 2 or dist.shape != lab.shape:
        raise ValueError(f"distance {dist.shape} and label {lab.shape} must be the same (V, N) shape")
    if lab.size and (lab.min() < 0 or lab.max() >= N_LEVELS):
        raise ValueError("a label is outside 0..2")
    if not np.isfinite(dist).all():
        raise ValueError("a node distance is not finite")

    def largest(mask: np.ndarray) -> float:
        return float(dist[mask].max()) if mask.any() else 0.0

    return {"t1": largest(lab < 1), "t2": largest(lab < 2)}


# -- PSNR floor (plan section 2) -----------------------------------------------------------------------------------------

def psnr_floor_rows(rows: Sequence[Dict[str, Any]], arms: Sequence[str], full_arm: str,
                    min_db: float = PSNR_MIN_DB) -> Tuple[List[Dict[str, Any]], int]:
    """Copies of the timed rows in which every listed arm's view below `min_db` (or with a NaN PSNR) takes the full arm's
    median_ns of the same view; the PSNR is kept as measured. Returns (new rows, number of views floored). Rows carry view,
    arm, median_ns and psnr_db. ValueError when a floored view has no full-arm row."""
    full = {int(r["view"]): float(r["median_ns"]) for r in rows if r["arm"] == full_arm}
    wanted = set(arms)
    out: List[Dict[str, Any]] = []
    count = 0
    for r in rows:
        new = dict(r)
        if r["arm"] in wanted and not (float(r["psnr_db"]) >= float(min_db)):  # NaN fails the test too
            view = int(r["view"])
            if view not in full:
                raise ValueError(f"view {view} has no {full_arm!r} row to take the full mesh's time from")
            new["median_ns"] = full[view]
            count += 1
        out.append(new)
    return out, count


# -- the level network (plan section 3; trained like idea 100's trainer) ---------------------------------------------

def split_holdout(n_rows: int, seed: int, fraction: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, held-out rows), both sorted: idea 100's split (train_nodes.split_holdout). The only random draw of this
    module, made inside idea 100's function."""
    return TN.split_holdout(n_rows, seed, fraction)


def train_level_net(features: Any, levels: Any, *, seed: int, cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """Trains on the fit rows of split_holdout(P, seed, cfg["val_fraction"]) and stops early on the held-out rows.

    features (P, 5) float32 (idea 100's camera_features), levels (P, N) uint8 in 0..2 (the tool's labels). cfg keys: hidden
    (list of widths), learning_rate, max_steps, patience, val_fraction, threads. The network outputs (N, 3) logits per
    pose and is trained with cross-entropy over the levels of every node, full batch, Adam. The state with the lowest
    held-out loss is kept and exported to out_dir/level_net_seed{seed}.onnx (input "camera" (batch, 5), output
    "level_logits" (batch, N, 3)). Returns the trainer's record: onnx, parameters, first_loss, final_loss, best_step,
    steps_run, val_loss, fit_rows, held_rows, threads, torch_version."""
    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(levels, np.int64)
    if x_np.ndim != 2 or x_np.shape[1] != N_FEATURES or x_np.shape[0] < 2:
        raise ValueError(f"features must be (P, {N_FEATURES}) with at least 2 rows, got {x_np.shape}")
    if y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0] or y_np.shape[1] == 0:
        raise ValueError(f"levels must be (P, N) with P = {x_np.shape[0]}, got {y_np.shape}")
    if y_np.min() < 0 or y_np.max() >= N_LEVELS:
        raise ValueError("a level label is outside 0..2")
    fit, held = split_holdout(x_np.shape[0], seed, float(cfg["val_fraction"]))

    import torch
    from torch import nn
    from torch.nn import functional as F

    torch.set_num_threads(int(cfg["threads"]))
    torch.manual_seed(int(seed))
    n_nodes = int(y_np.shape[1])
    layers: list = []
    prev = N_FEATURES
    for width in cfg["hidden"]:
        layers += [nn.Linear(prev, int(width)), nn.ReLU()]
        prev = int(width)
    layers.append(nn.Linear(prev, n_nodes * N_LEVELS))
    net = nn.Sequential(*layers)
    parameters = int(sum(int(p.numel()) for p in net.parameters()))

    class ExportWrapper(nn.Module):
        def __init__(self, inner: nn.Module) -> None:
            super().__init__()
            self.inner = inner

        def forward(self, h):  # type: ignore[no-untyped-def]
            return self.inner(h).reshape(-1, n_nodes, N_LEVELS)

    x_fit, x_held = torch.from_numpy(x_np[fit]), torch.from_numpy(x_np[held])
    y_fit_t = torch.from_numpy(y_np[fit])
    y_held_t = torch.from_numpy(y_np[held])

    def loss_of(x_batch, y_batch):  # type: ignore[no-untyped-def]
        logits = net(x_batch).reshape(-1, N_LEVELS)
        return F.cross_entropy(logits, y_batch.reshape(-1))

    optimizer = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
    max_steps, patience = int(cfg["max_steps"]), int(cfg["patience"])
    best_state = None
    best_loss = float("inf")
    best_step = 0
    stale = 0
    losses: list = []
    steps_run = 0
    for step in range(1, max_steps + 1):
        net.train()
        loss = loss_of(x_fit, y_fit_t)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))
        steps_run = step
        net.eval()
        with torch.no_grad():
            val = float(loss_of(x_held, y_held_t).item())
        if val < best_loss:
            best_loss, best_step, stale = val, step, 0
            best_state = copy.deepcopy(net.state_dict())
        else:
            stale += 1
            if stale >= patience:
                break

    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    onnx_path = out_path / f"level_net_seed{int(seed)}.onnx"
    wrapper = ExportWrapper(net)
    wrapper.eval()
    torch.onnx.export(wrapper, (torch.zeros(2, N_FEATURES),), str(onnx_path), input_names=["camera"],
                      output_names=["level_logits"], dynamic_axes={"camera": {0: "batch"}, "level_logits": {0: "batch"}},
                      opset_version=17, dynamo=False)
    return {"onnx": str(onnx_path), "parameters": parameters, "first_loss": losses[0], "final_loss": losses[-1],
            "best_step": int(best_step), "steps_run": int(steps_run), "val_loss": float(best_loss),
            "fit_rows": int(fit.size), "held_rows": int(held.size), "threads": int(torch.get_num_threads()),
            "torch_version": str(torch.__version__)}


_SESSIONS: Dict[str, Any] = {}


def _session(onnx_path: Any) -> Any:
    """One inference session per file, built on first use, so a timed call holds no session setup."""
    key = str(onnx_path)
    if key not in _SESSIONS:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        _SESSIONS[key] = ort.InferenceSession(key, options, providers=["CPUExecutionProvider"])
    return _SESSIONS[key]


def predict_levels(onnx_path: Any, features: Any) -> np.ndarray:
    """float32 (V, N, 3) level logits from the exported graph, CPU provider, one thread, in input order."""
    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {N_FEATURES}) array, got {x.shape}")
    out = _session(onnx_path).run(["level_logits"], {"camera": x})[0]
    return np.asarray(out, np.float32).reshape(x.shape[0], -1, N_LEVELS)
