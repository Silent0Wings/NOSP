"""Idea 217 - the learned arms: tree models (scikit-learn, LightGBM from tools/tabular/.venv) and the networks (GPU only).

Rules followed here:
  * a missing library stops the build (require_library raises ImportError); no arm is dropped quietly;
  * the networks train on CUDA only: refuse_cpu_training_env and require_cuda run before any tensor is made, as in
    idea 204's sine_core.py; playground/_shared/gpu_train.py supplies the device, seed, numeric-mode and early-stop helpers;
  * the networks stop early on the validation paths (lowest validation loss with patience); the step cap is a safety
    limit, and a fit that reaches it is flagged, as idea 184 does;
  * the flat forest file (int32 header [magic, mode, trees, nodes], int32 roots, int32 feature, float32 threshold, int32
    left, int32 right, float32 value; children are global node ids, a leaf has feature -1) is read by cpp/src/x217_picker.cpp.
    Thresholds are rounded DOWN to float32, so 'x <= threshold' gives the same answer for float32 inputs as the library's
    float64 threshold does; check_flat_parity compares the flat file with the library's own prediction and raises on a
    mismatch;
  * random draws happen only in functions named train_* or split_* (repo rule).
"""
from __future__ import annotations

import importlib
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
PLAYGROUND = SCRIPTS.parents[1]
SHARED = PLAYGROUND / "_shared"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import picker_core as PC  # noqa: E402

FOREST_MAGIC = 2171
MODE_MEAN, MODE_SUM = 0, 1          # random forest: mean of leaves; boosted trees: sum of leaves (raw score)
FOREST_KEYS = ("roots", "feature", "threshold", "left", "right", "value")
FOREST_TYPES = {"roots": "<i4", "feature": "<i4", "threshold": "<f4", "left": "<i4", "right": "<i4", "value": "<f4"}
ALLOW_CPU_ENV = "NOSP_ALLOW_CPU_TRAIN"
CPU_RULE = "idea 217 trains its networks on the GPU only"
PARITY_TOLERANCE = 1e-4             # flat file against the library, and C++ against Python (plan section 6)


class CpuRefused(RuntimeError):
    """Raised when a CPU training path is requested for a network."""


class ParityError(RuntimeError):
    """Raised when a flat model file does not reproduce the library's own prediction."""


# -- libraries and devices -------------------------------------------------------------------------------------------

def require_library(name: str) -> Any:
    """Import a library or stop loudly. The tree arms need scikit-learn and LightGBM from tools/tabular/.venv."""
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        raise ImportError(f"idea 217 needs the library {name!r} (tools/tabular/.venv). The build stops here; no arm is "
                          f"dropped. Install it or ask the owner. ({exc})") from exc


def refuse_cpu_training_env(environ: Optional[Mapping[str, str]] = None) -> None:
    """A non-empty NOSP_ALLOW_CPU_TRAIN other than 0 ends the start (only the unit tests may set it, and they do not train)."""
    value = str((os.environ if environ is None else environ).get(ALLOW_CPU_ENV, "")).strip()
    if value and value != "0":
        raise CpuRefused(f"refused: {ALLOW_CPU_ENV}={value} is set; {CPU_RULE}.")


def require_cuda(device_info: Any) -> None:
    """The network's device must be cuda. Any other device record is an error."""
    got = device_info.get("device") if isinstance(device_info, dict) else device_info
    if not isinstance(device_info, dict) or got != "cuda" or device_info.get("cpu_fallback"):
        raise RuntimeError(f"idea 217 trains its networks on CUDA only; the device is {got!r}. {CPU_RULE}.")


# -- flat forest and boosted trees -----------------------------------------------------------------------------------

def floor_float32(values: Any) -> np.ndarray:
    """The largest float32 not above each value. For a float32 input x, 'x <= floor_float32(t)' equals 'x <= t' with the
    float64 threshold t, so the flat file routes every row as the library does."""
    v = np.asarray(values, np.float64)
    f = v.astype(np.float32)
    above = f.astype(np.float64) > v
    f[above] = np.nextafter(f[above], np.float32(-np.inf), dtype=np.float32)
    return f


def flatten_trees(trees: Sequence[Sequence[Mapping[str, Any]]], mode: int) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """trees: per tree, a list of node dicts {feature, threshold, left, right, value} with tree-local child ids (leaves:
    feature -1). Returns (the int32 header, the arrays of the layout in write_forest's order). Keeps the layout in one
    place. Thresholds are rounded down to float32 (floor_float32). A child id must be larger than its parent's (the C++
    loader refuses anything else)."""
    if mode not in (MODE_MEAN, MODE_SUM):
        raise ValueError("mode must be 0 (mean of leaves) or 1 (sum of leaves)")
    if not trees:
        raise ValueError("a forest needs at least one tree")
    feature: List[int] = []
    thr: List[float] = []
    left: List[int] = []
    right: List[int] = []
    value: List[float] = []
    roots: List[int] = []
    for nodes in trees:
        base = len(feature)
        roots.append(base)
        for i, nd in enumerate(nodes):
            leaf = int(nd["feature"]) < 0
            if not leaf:
                if int(nd["feature"]) >= PC.NODE_FEATURES:
                    raise ValueError(f"feature id {nd['feature']} is not one of the {PC.NODE_FEATURES} inputs")
                if not (i < int(nd["left"]) < len(nodes) and i < int(nd["right"]) < len(nodes)):
                    raise ValueError("a child id must be a later node of its tree")
            feature.append(-1 if leaf else int(nd["feature"]))
            thr.append(0.0 if leaf else float(nd["threshold"]))
            left.append(-1 if leaf else base + int(nd["left"]))
            right.append(-1 if leaf else base + int(nd["right"]))
            value.append(float(nd["value"]))
    header = np.array([FOREST_MAGIC, int(mode), len(trees), len(feature)], dtype="<i4")
    arrays = {"roots": np.asarray(roots, "<i4"), "feature": np.asarray(feature, "<i4"),
              "threshold": floor_float32(thr).astype("<f4"), "left": np.asarray(left, "<i4"),
              "right": np.asarray(right, "<i4"), "value": np.asarray(value, "<f4")}
    return header, arrays


def write_forest(path: Path, header: np.ndarray, arrays: Mapping[str, np.ndarray]) -> int:
    """Write the flat forest file. Returns the number of bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        np.asarray(header).astype("<i4").tofile(fh)
        for key in FOREST_KEYS:
            np.asarray(arrays[key]).astype(FOREST_TYPES[key]).tofile(fh)
    return int(path.stat().st_size)


def read_forest(path: Path) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """The inverse of write_forest. ValueError on a wrong magic or size."""
    raw = Path(path).read_bytes()
    header = np.frombuffer(raw, "<i4", 4)
    if int(header[0]) != FOREST_MAGIC:
        raise ValueError(f"{path} is not a forest file")
    trees, nodes = int(header[2]), int(header[3])
    pos = 16
    arrays: Dict[str, np.ndarray] = {}
    for key in FOREST_KEYS:
        count = trees if key == "roots" else nodes
        arrays[key] = np.frombuffer(raw, FOREST_TYPES[key], count, pos).copy()
        pos += 4 * count
    if pos != len(raw):
        raise ValueError(f"{path} has {len(raw)} bytes, the header says {pos}")
    return header.copy(), arrays


def forest_depth(arrays: Mapping[str, np.ndarray]) -> int:
    """The longest walk from a root to a leaf, in splits (children are later nodes, so one reverse pass is enough)."""
    feature = np.asarray(arrays["feature"])
    depth = np.zeros(feature.size, np.int64)
    for k in range(feature.size - 1, -1, -1):
        if feature[k] >= 0:
            depth[k] = 1 + max(depth[int(arrays["left"][k])], depth[int(arrays["right"][k])])
    return int(max(depth[int(r)] for r in arrays["roots"]))


def forest_predict(header: np.ndarray, arrays: Mapping[str, np.ndarray], x: Any) -> np.ndarray:
    """The flat forest's score for each float32 row of x (numpy; the reference the C++ scorer is compared with). float32
    sums in the tree order, as the C++ code."""
    xs = np.asarray(x, np.float32)
    feature, thr = np.asarray(arrays["feature"]), np.asarray(arrays["threshold"], np.float32)
    left, right, value = np.asarray(arrays["left"]), np.asarray(arrays["right"]), np.asarray(arrays["value"], np.float32)
    rows = np.arange(xs.shape[0])
    total = np.zeros(xs.shape[0], np.float32)
    steps = forest_depth(arrays)
    for root in np.asarray(arrays["roots"]):
        idx = np.full(xs.shape[0], int(root), np.int64)
        for _ in range(steps):
            f = feature[idx]
            leaf = f < 0
            go_left = xs[rows, np.maximum(f, 0)] <= thr[idx]
            idx = np.where(leaf, idx, np.where(go_left, left[idx], right[idx]))
        total = (total + value[idx]).astype(np.float32)
    if int(header[1]) == MODE_MEAN:
        total = (total / np.float32(len(arrays["roots"]))).astype(np.float32)
    return total


def sklearn_nodes(model: Any) -> List[List[Dict[str, Any]]]:
    """Node lists of a fitted scikit-learn forest regressor with one output. Leaves carry the mean target."""
    out: List[List[Dict[str, Any]]] = []
    for est in model.estimators_:
        t = est.tree_
        nodes = []
        for i in range(t.node_count):
            leaf = t.children_left[i] == -1
            val = float(t.value[i][0][0])
            nodes.append({"feature": -1 if leaf else int(t.feature[i]), "threshold": float(t.threshold[i]),
                          "left": int(t.children_left[i]), "right": int(t.children_right[i]), "value": val})
        out.append(nodes)
    return out


def lightgbm_nodes(booster: Any) -> List[List[Dict[str, Any]]]:
    """Node lists of a LightGBM model dumped as JSON.

    How the leaves combine: the raw prediction is the sum of every tree's leaf value. The leaf values include the learning
    rate, and the initial score (boost_from_average) is inside the first tree's leaves, so there is no separate term.
    This is checked, not assumed: check_flat_parity compares the flat file with booster.predict(raw_score=True) and the
    training stage fails on a mismatch. Only numeric '<=' splits without missing-value routing are taken."""
    dump = booster.dump_model()
    out: List[List[Dict[str, Any]]] = []

    def walk(node: Dict[str, Any], nodes: List[Dict[str, Any]]) -> int:
        idx = len(nodes)
        nodes.append({})
        if "leaf_value" in node:
            nodes[idx] = {"feature": -1, "threshold": 0.0, "left": -1, "right": -1, "value": float(node["leaf_value"])}
            return idx
        if node.get("decision_type") != "<=":
            raise ValueError(f"unsupported LightGBM split {node.get('decision_type')!r}; the flat format takes '<=' only")
        li = walk(node["left_child"], nodes)
        ri = walk(node["right_child"], nodes)
        nodes[idx] = {"feature": int(node["split_feature"]), "threshold": float(node["threshold"]), "left": li,
                      "right": ri, "value": 0.0}
        return idx

    for tree in dump["tree_info"]:
        nodes: List[Dict[str, Any]] = []
        walk(tree["tree_structure"], nodes)
        out.append(nodes)
    return out


def export_tree_model(kind: str, model: Any) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """(header, arrays) of a fitted tree model: 'rf' (mean of leaves) or 'gbt' (sum of leaves)."""
    if kind == "rf":
        return flatten_trees(sklearn_nodes(model), MODE_MEAN)
    if kind == "gbt":
        return flatten_trees(lightgbm_nodes(model.booster_), MODE_SUM)
    raise ValueError(f"unknown tree arm {kind!r}")


def library_scores(kind: str, model: Any, x: np.ndarray) -> np.ndarray:
    """The library's own prediction: scikit-learn's predict for 'rf', booster.predict(raw_score=True) for 'gbt'."""
    if kind == "rf":
        return np.asarray(model.predict(np.asarray(x, np.float32)), np.float64)
    if kind == "gbt":
        return np.asarray(model.booster_.predict(np.asarray(x, np.float32), raw_score=True), np.float64)
    raise ValueError(f"unknown tree arm {kind!r}")


def check_flat_parity(flat: Any, reference: Any, what: str, tolerance: float = PARITY_TOLERANCE) -> float:
    """The largest absolute difference between the flat file's scores and the reference's. Raises ParityError above the
    tolerance, on a length mismatch, or on a non-finite value."""
    a = np.asarray(flat, np.float64).reshape(-1)
    b = np.asarray(reference, np.float64).reshape(-1)
    if a.size != b.size or a.size == 0:
        raise ParityError(f"{what}: {a.size} flat scores against {b.size} reference scores")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ParityError(f"{what}: a score is not finite")
    worst = float(np.max(np.abs(a - b)))
    if worst > float(tolerance):
        raise ParityError(f"{what}: the flat file differs from the reference by {worst:.6g} (limit {tolerance:g})")
    return worst


# -- training (names start with train_: the only place random draws may be made) -------------------------------------

def train_tree_arm(kind: str, x: np.ndarray, y: np.ndarray, seed: int, size: Mapping[str, Any]) -> Any:
    """One tree model. kind 'rf': scikit-learn random forest with size {trees, depth}. kind 'gbt': LightGBM with size
    {trees, leaves, rate}. The target is a 0/1 choice or a log ratio: regression either way (a 0/1 target is fitted as a
    mean, i.e. a probability), so the score is the plain mean or sum of the leaves."""
    if kind == "rf":
        sk = require_library("sklearn.ensemble")
        model = sk.RandomForestRegressor(n_estimators=int(size["trees"]), max_depth=int(size["depth"]),
                                         random_state=int(seed), n_jobs=-1)
        model.fit(np.asarray(x, np.float32), np.asarray(y, np.float64))
        return model
    if kind == "gbt":
        lgb = require_library("lightgbm")
        model = lgb.LGBMRegressor(n_estimators=int(size["trees"]), num_leaves=int(size["leaves"]),
                                  learning_rate=float(size["rate"]), random_state=int(seed), n_jobs=1, verbose=-1,
                                  deterministic=True, force_row_wise=True)
        model.fit(np.asarray(x, np.float32), np.asarray(y, np.float64))
        return model
    raise ValueError(f"unknown tree arm {kind!r}")


def neighbour_matrices(n_nodes: int = PC.TOP_NODES) -> Tuple[np.ndarray, np.ndarray]:
    """(P, C), both (n, n) float32: (P @ h) is each node's parent state (zero at the root), (C @ h) the mean of its
    children's states (zero at a leaf). The same neighbours as picker_core.gnn_forward."""
    parent, children = PC.tree_neighbours(n_nodes)
    p = np.zeros((n_nodes, n_nodes), np.float32)
    c = np.zeros((n_nodes, n_nodes), np.float32)
    for i in range(n_nodes):
        if parent[i] >= 0:
            p[i, parent[i]] = 1.0
        kids = children[i][children[i] >= 0]
        for k in kids:
            c[i, k] = 1.0 / float(kids.size)
    return p, c


def train_gnn(x_fit: np.ndarray, y_fit: np.ndarray, m_fit: np.ndarray, x_val: np.ndarray, y_val: np.ndarray,
              m_val: np.ndarray, *, seed: int, hidden: int, rounds: int, loss: str, fit: Mapping[str, Any],
              device_info: Mapping[str, Any]) -> Dict[str, Any]:
    """One network on CUDA. x (S, 31, 12) float32 raw inputs, y (S, 31) targets (0/1 for loss 'bce', a log ratio for
    'mse'), m (S, 31) bool: the rows that count. rounds 0 is the per-node network (the 'mlp' arm), rounds 1 or 2 the graph
    network. Full-batch Adam at fit['learning_rate']; after every step the loss on the VALIDATION states is read and the
    weights of the lowest one are kept (gpu_train.DeviceEarlyStop, patience fit['patience']); fit['max_steps'] is a safety
    cap and reaching it is flagged. Inputs are standardised with the fit rows' mean and deviation, and that step is folded
    into the first layer, so the returned parameters take RAW inputs (picker_core.gnn_forward's layout).
    Refuses any device but cuda before a tensor is made."""
    refuse_cpu_training_env()
    require_cuda(device_info)
    if loss not in ("bce", "mse"):
        raise ValueError("loss must be 'bce' or 'mse'")
    import torch
    from torch import nn
    gpu_train = importlib.import_module("gpu_train")
    n_nodes, n_in = int(x_fit.shape[1]), int(x_fit.shape[2])
    flat = np.asarray(x_fit, np.float64).reshape(-1, n_in)
    mean = flat.mean(axis=0)
    std = np.maximum(flat.std(axis=0), 1e-6)
    dev = torch.device("cuda")
    p_np, c_np = neighbour_matrices(n_nodes)
    t0 = time.time()
    with gpu_train.numeric_mode("cuda"):
        gpu_train.train_seed_everything(int(seed))

        def to_dev(x: np.ndarray, y: np.ndarray, m: np.ndarray) -> Tuple[Any, Any, Any]:
            z = ((np.asarray(x, np.float64) - mean) / std).astype(np.float32)
            return (torch.as_tensor(z, device=dev), torch.as_tensor(np.asarray(y, np.float32), device=dev),
                    torch.as_tensor(np.asarray(m, np.float32), device=dev))

        xf, yf, mf = to_dev(x_fit, y_fit, m_fit)
        xv, yv, mv = to_dev(x_val, y_val, m_val)
        p_t = torch.as_tensor(p_np, device=dev)
        c_t = torch.as_tensor(c_np, device=dev)

        class Net(nn.Module):
            def __init__(self) -> None:
                super().__init__()
                self.w_in = nn.Linear(n_in, int(hidden))
                self.rounds = nn.ModuleList([nn.ModuleDict({"s": nn.Linear(int(hidden), int(hidden), bias=True),
                                                            "p": nn.Linear(int(hidden), int(hidden), bias=False),
                                                            "c": nn.Linear(int(hidden), int(hidden), bias=False)})
                                             for _ in range(int(rounds))])
                self.w_out = nn.Linear(int(hidden), 1)

            def forward(self, x: Any) -> Any:
                h = torch.relu(self.w_in(x))
                for r in self.rounds:
                    h = torch.relu(r["s"](h) + r["p"](torch.matmul(p_t, h)) + r["c"](torch.matmul(c_t, h)))
                return self.w_out(h).squeeze(-1)

        def masked(out: Any, y: Any, m: Any) -> Any:
            if loss == "bce":
                per = nn.functional.binary_cross_entropy_with_logits(out, y, reduction="none")
            else:
                per = (out - y) ** 2
            return (per * m).sum() / m.sum().clamp(min=1.0)

        net = Net().to(dev)
        names = [n for n, _ in net.named_parameters()]
        params = [p for _, p in net.named_parameters()]
        opt = torch.optim.Adam(params, lr=float(fit["learning_rate"]))
        stop = gpu_train.DeviceEarlyStop(params, 1, int(fit["patience"]), stacked=False, device=dev)
        max_steps, sync_every = int(fit["max_steps"]), max(1, int(fit.get("sync_every", 50)))
        step = 0
        while step < max_steps:
            chunk_end = min(max_steps, step + sync_every)
            while step < chunk_end:
                opt.zero_grad(set_to_none=True)
                masked(net(xf), yf, mf).backward()
                opt.step()
                with torch.no_grad():
                    val = masked(net(xv), yv, mv)
                stop.update(val.reshape(1))
                step += 1
            if stop.all_done():
                break
        best_step = int(stop.best_step[0].item())
        steps_run = int(stop.steps_run[0].item())
        val_loss = float(stop.best[0].item())
        source = stop.snap if best_step > 0 else params  # no improving step at all: the last weights (flagged below)
        sd = {n: t.detach().cpu().numpy().astype(np.float64) for n, t in zip(names, source)}
    rounds_out = []
    for i in range(int(rounds)):
        rounds_out.append({"w_self": sd[f"rounds.{i}.s.weight"], "w_parent": sd[f"rounds.{i}.p.weight"],
                           "w_child": sd[f"rounds.{i}.c.weight"], "b": sd[f"rounds.{i}.s.bias"]})
    raw = PC.gnn_fold_standardise({"w_in": sd["w_in.weight"], "b_in": sd["w_in.bias"], "rounds": rounds_out,
                                   "w_out": sd["w_out.weight"].reshape(-1), "b_out": float(sd["w_out.bias"][0])}, mean, std)
    finite = PC.params_finite(raw) and np.isfinite(val_loss)  # every layer, the round weights included
    return {"params": raw, "best_step": best_step, "steps_run": steps_run, "val_loss": val_loss,
            "reached_max_steps": steps_run >= max_steps, "no_improving_step": best_step == 0, "finite": bool(finite),
            "seconds": round(time.time() - t0, 2), "device": str(device_info.get("device")),
            "device_name": str(device_info.get("device_name", ""))}


def write_gnn(path: Path, params: Mapping[str, Any]) -> int:
    """Write the network's flat file (picker_core.gnn_pack). Returns the number of bytes."""
    header, body = PC.gnn_pack(params)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        header.tofile(fh)
        body.tofile(fh)
    return int(path.stat().st_size)


def read_gnn(path: Path) -> Dict[str, Any]:
    """Read the network's flat file back (picker_core.gnn_unpack): float32 values, as the C++ tool reads them."""
    raw = Path(path).read_bytes()
    words = PC.GNN_HEADER_WORDS
    return PC.gnn_unpack(np.frombuffer(raw, "<i4", words), np.frombuffer(raw, "<f4", offset=4 * words))


def gnn_scores(params: Mapping[str, Any], x: Any) -> np.ndarray:
    """Scores of (S, 31, 12) states with picker_core.gnn_forward (the Python reference of the C++ scorer)."""
    xs = np.asarray(x, np.float64)
    return np.stack([PC.gnn_forward(xs[i], params) for i in range(xs.shape[0])]) if xs.shape[0] else np.zeros((0, xs.shape[1]))


# -- GPU inference timing (reported, never gated) ----------------------------------------------------------------------

def gpu_scorer_gnn(params: Mapping[str, Any]) -> Callable[[np.ndarray], Any]:
    """A function that scores (B, 31, 12) float32 states on CUDA with the full round trip: host array in, host array out."""
    import torch
    dev = torch.device("cuda")
    p_np, c_np = neighbour_matrices(PC.TOP_NODES)
    f32 = lambda a: torch.as_tensor(np.asarray(a, np.float32), device=dev)  # noqa: E731
    w_in, b_in, w_out = f32(params["w_in"]), f32(params["b_in"]), f32(params["w_out"])
    rounds = [(f32(r["w_self"]), f32(r["w_parent"]), f32(r["w_child"]), f32(r["b"])) for r in params["rounds"]]
    p_t, c_t, b_out = f32(p_np), f32(c_np), float(params["b_out"])

    def call(x: np.ndarray) -> Any:
        with torch.no_grad():
            h = torch.relu(torch.as_tensor(x).to(dev) @ w_in.T + b_in)
            for ws, wp, wc, b in rounds:
                h = torch.relu(h @ ws.T + torch.matmul(p_t, h) @ wp.T + torch.matmul(c_t, h) @ wc.T + b)
            return (h @ w_out + b_out).cpu().numpy()
    return call


def gpu_scorer_forest(header: np.ndarray, arrays: Mapping[str, np.ndarray]) -> Callable[[np.ndarray], Any]:
    """The flat forest on CUDA (every row walks every tree at once, one gather per level), full round trip."""
    import torch
    dev = torch.device("cuda")
    feature = torch.as_tensor(np.asarray(arrays["feature"], np.int64), device=dev)
    thr = torch.as_tensor(np.asarray(arrays["threshold"], np.float32), device=dev)
    left = torch.as_tensor(np.asarray(arrays["left"], np.int64), device=dev)
    right = torch.as_tensor(np.asarray(arrays["right"], np.int64), device=dev)
    value = torch.as_tensor(np.asarray(arrays["value"], np.float32), device=dev)
    roots = torch.as_tensor(np.asarray(arrays["roots"], np.int64), device=dev)
    steps, mean = forest_depth(arrays), int(header[1]) == MODE_MEAN

    def call(x: np.ndarray) -> Any:
        with torch.no_grad():
            xs = torch.as_tensor(x).to(dev).reshape(-1, PC.NODE_FEATURES)
            idx = roots.unsqueeze(0).expand(xs.shape[0], -1)
            for _ in range(steps):
                f = feature[idx]
                go_left = xs.gather(1, f.clamp(min=0)) <= thr[idx]
                idx = torch.where(f < 0, idx, torch.where(go_left, left[idx], right[idx]))
            total = value[idx].sum(dim=1)
            return ((total / roots.numel()) if mean else total).cpu().numpy()
    return call


def gpu_time(call: Callable[[np.ndarray], Any], states: np.ndarray, warmup: int, calls: int, batch: int) -> Dict[str, Any]:
    """Times `call` on CUDA. Batch 1: one frame (31 rows) per call, synchronized around each call, host to device to host
    inside the timer; p50, p95, p99 in microseconds. Batched: `batch` frames per call; microseconds per frame."""
    import torch
    xs = np.ascontiguousarray(np.asarray(states, np.float32))
    n = int(xs.shape[0])
    if n < 1:
        raise ValueError("no states to time")
    for i in range(int(warmup)):
        call(xs[i % n:i % n + 1])
    torch.cuda.synchronize()
    one: List[float] = []
    for i in range(int(calls)):
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        call(xs[i % n:i % n + 1])
        torch.cuda.synchronize()
        one.append((time.perf_counter() - t0) * 1e6)
    b = max(1, min(int(batch), n))
    many: List[float] = []
    for _ in range(max(3, int(calls) // 50)):
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        call(xs[:b])
        torch.cuda.synchronize()
        many.append((time.perf_counter() - t0) * 1e6 / b)
    arr = np.asarray(one)
    return {"calls": int(arr.size), "batch1_p50_us": float(np.percentile(arr, 50)),
            "batch1_p95_us": float(np.percentile(arr, 95)), "batch1_p99_us": float(np.percentile(arr, 99)),
            "batched_frames": b, "batched_us_per_frame": float(np.median(many)),
            "device_name": str(torch.cuda.get_device_name(0))}
