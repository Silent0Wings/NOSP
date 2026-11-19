"""
Idea 16 -- pure pieces of the bunny five-baseline flow (plan: todo.md
`view-conditioned-parameter-predictor` / `five-baseline-benchmark`).

Everything here is deterministic numpy / torch code with no flow state, so the
unit tests (playground/16_.../tests) can run it on a tiny synthetic .nospfam:

  icosphere_normals      Python replica of nosp::math::IcosphereHemisphere (the 21
                         family-3 normals; the index into this list IS params[0])
  snap_normals           continuous predicted normal -> nearest family-3 normal,
                         sign-symmetric (n and -n are the same plane)
  view_features          per-view 30-d input: the existing vpp.encode_features on
                         the dataset's pose records + the bunny geometry descriptors
  oriented_targets       training targets read from the measured .nospfam labels
  neighbour_pairs        nearest train view (same shell, by direction) for the
                         view-smoothness term
  train_proposal         ViewConditionedParameterMLP, sign-symmetric normal loss,
                         SmoothL1 offset, BCE split prob, neighbour smoothness
  decode_rows            ONNX outputs -> CSV v1 rows `viewId,3,normalIndex,t,0,0`

The labels are the collector's measured bests (planes built and traced in C++);
nothing in this file prices a split.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

T_LO, T_HI = 0.02, 0.98          # kFamilyTMin / kFamilyTMax (SplitFamily.cpp)
FAMILY_ID = 3                    # kFamilyIdFreeOriented
ICOSPHERE_LEVEL = 1              # FreeOrientedFamily default: 21 normals
WORLD_UP = (0.0, 1.0, 0.0)


# -- family-3 normals -------------------------------------------------------------------

def icosphere_vertices(level: int) -> List[Tuple[float, float, float]]:
    """nosp::math::IcosphereVertices: 12 icosahedron vertices, then edge midpoints in
    first-encounter order (children {t0,a,c}, {t1,b,a}, {t2,c,b}, {a,b,c}), all
    normalised in double."""
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    v = [(-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0),
         (0, -1, phi), (0, 1, phi), (0, -1, -phi), (0, 1, -phi),
         (phi, 0, -1), (phi, 0, 1), (-phi, 0, -1), (-phi, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
         (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
         (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]

    def unit(p):
        n = math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2])
        return (p[0] / n, p[1] / n, p[2] / n)

    v = [unit(p) for p in v]
    for _ in range(level):
        mid: Dict[Tuple[int, int], int] = {}

        def midpoint(a: int, b: int) -> int:
            key = (min(a, b), max(a, b))
            if key in mid:
                return mid[key]
            v.append(unit((v[a][0] + v[b][0], v[a][1] + v[b][1], v[a][2] + v[b][2])))
            mid[key] = len(v) - 1
            return mid[key]

        nxt = []
        for t0, t1, t2 in f:
            a, b, c = midpoint(t0, t1), midpoint(t1, t2), midpoint(t2, t0)
            nxt += [(t0, a, c), (t1, b, a), (t2, c, b), (a, b, c)]
        f = nxt
    return v


def icosphere_normals(level: int = ICOSPHERE_LEVEL) -> np.ndarray:
    """nosp::math::IcosphereHemisphere(level) as (N, 3) float32: sign-canonical (first
    component with |c| > 1e-9 positive), antipode-deduplicated, world axes added when
    missing, sorted lexicographically. Level 1 -> 21 normals."""
    out: List[Tuple[float, float, float]] = []

    def add(p):
        p = list(p)
        for k in range(3):
            if abs(p[k]) > 1e-9:
                if p[k] < 0:
                    p = [-c for c in p]
                break
        for q in out:
            if all(abs(q[i] - p[i]) < 1e-9 for i in range(3)):
                return
        out.append((p[0], p[1], p[2]))

    for p in icosphere_vertices(level):
        add(p)
    for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
        add(axis)
    out.sort()
    return np.asarray(out, dtype=np.float32)


def snap_normals(pred: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """(B, 3) continuous normals -> (B,) index of the family-3 normal with the largest
    |cos| (sign-symmetric: a normal and its negation are the same plane)."""
    p = np.asarray(pred, dtype=np.float64)
    n = np.asarray(normals, dtype=np.float64)
    p = p / np.maximum(np.linalg.norm(p, axis=1, keepdims=True), 1e-12)
    return np.argmax(np.abs(p @ n.T), axis=1).astype(np.int64)


# -- bunny geometry + per-view features -----------------------------------------------------

def load_obj_vertices(path: Path) -> np.ndarray:
    """`v x y z` lines of a Wavefront file (the bunny .obj.txt) as (V, 3) float32."""
    rows = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("v "):
                parts = line.split()
                rows.append((float(parts[1]), float(parts[2]), float(parts[3])))
    if not rows:
        raise ValueError(f"{path}: no 'v' lines")
    return np.asarray(rows, dtype=np.float32)


def aabb_center(prov: dict) -> np.ndarray:
    """Scene-AABB centre from a dataset provenance. Every orbit camera looks at it
    (checked 2026-10-30 against the pose quaternions: max |dir error| 1.6e-7)."""
    return np.array([(prov[f"aabb_min_{a}"] + prov[f"aabb_max_{a}"]) * 0.5 for a in "xyz"],
                    dtype=np.float32)


def view_features(records: np.ndarray, target: np.ndarray, geom, *, encode=None) -> np.ndarray:
    """(N, 30) float32: vpp.encode_features(position, target, up, fov, geom) per record.

    The dataset stores position, a direction-only quaternion and fov; the camera
    target is the AABB centre, `up` is the world +Y (the datasets' world_pole_safe
    up differs only at the poles and enters one 3-lane block of the features)."""
    if encode is None:
        import view_parameter_predictor as vpp
        encode = vpp.encode_features
    pose = records["pose"]
    pos = np.stack([pose["posX"], pose["posY"], pose["posZ"]], axis=1).astype(np.float32)
    up = np.asarray(WORLD_UP, dtype=np.float32)
    tgt = np.asarray(target, dtype=np.float32)
    return np.stack([encode(pos[i], tgt, up, float(pose["fov"][i]), geom)
                     for i in range(len(pos))]).astype(np.float32)


# -- targets from the measured labels ------------------------------------------------------------

def oriented_targets(labels, normals: np.ndarray) -> Dict[str, np.ndarray]:
    """Training targets from family_root.Labels (the .nospfam best candidate per view):
    the best icosphere normal as a unit vector, its offset t, and p_split = 1 (the
    root is always split; the flow scores only normal and t)."""
    idx = np.asarray(labels.normal, dtype=np.int64)
    if idx.size and (idx.min() < 0 or idx.max() >= len(normals)):
        raise ValueError(f"label normal index outside [0, {len(normals)})")
    return {"normal": normals[idx].astype(np.float32),
            "offset": np.asarray(labels.t, dtype=np.float32).reshape(-1, 1),
            "split": np.ones((len(idx), 1), dtype=np.float32)}


def neighbour_pairs(directions: np.ndarray, shell: np.ndarray, members: Sequence[int]) -> np.ndarray:
    """For every index in `members`, the member of the SAME shell with the largest
    direction dot product (excluding itself); itself when its shell holds no other
    member. (len(members),) global indices, aligned with `members`. Neighbouring
    orbit views stand in for trajectory-adjacent poses (the dataset is a scatter)."""
    mem = np.asarray(members, dtype=np.int64)
    out = mem.copy()
    d = np.asarray(directions, dtype=np.float64)
    for s in np.unique(shell[mem]):
        sel = np.flatnonzero(shell[mem] == s)
        if len(sel) < 2:
            continue
        g = mem[sel]
        dots = d[g] @ d[g].T
        np.fill_diagonal(dots, -np.inf)
        out[sel] = g[np.argmax(dots, axis=1)]
    return out


# -- decode ------------------------------------------------------------------------------------------

def decode_rows(outputs: Dict[str, np.ndarray], view_ids: Sequence[int], normals: np.ndarray):
    """ONNX outputs {normal, offset, split_prob} -> CSV v1 rows `viewId,3,i,t,0,0`.
    The normal is snapped to the nearest family-3 normal (sign-symmetric); t is the
    sigmoid offset clipped to the family grid range [T_LO, T_HI] (PlaneAtT takes any t
    in range; the continuous t is kept, only the normal is discretised)."""
    idx = snap_normals(outputs["normal"], normals)
    t = np.clip(np.asarray(outputs["offset"], dtype=np.float64).reshape(-1), T_LO, T_HI)
    return [[int(v), FAMILY_ID, int(i), float(tt), 0.0, 0.0]
            for v, i, tt in zip(view_ids, idx, t)]


# -- training ------------------------------------------------------------------------------------------

def train_proposal(features: np.ndarray, targets: Dict[str, np.ndarray], train_idx: Sequence[int],
                   val_idx: Sequence[int], pair_of: np.ndarray, *, seed: int, epochs: int,
                   batch: int = 64, lr: float = 1e-3, lambda_n: float = 2.0, lambda_d: float = 1.5,
                   lambda_p: float = 0.5, lambda_smooth: float = 0.2):
    """Train ViewConditionedParameterMLP on the measured labels of `train_idx`.

    Loss = lambda_n * (1 - (n.n*)^2) + lambda_d * SmoothL1(t, t*) + lambda_p * BCE(p, 1)
         + lambda_smooth * smoothness(view, its nearest same-shell train view), where the
    smoothness term is the repo's ViewSmoothnessLoss formula on that pair.
    `pair_of[i]` is the partner of GLOBAL view i (only entries of train views are read).
    Returns (model with the best-validation weights, summary dict)."""
    import torch
    import torch.nn.functional as F
    import view_parameter_predictor as vpp

    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    x = torch.from_numpy(np.asarray(features, dtype=np.float32))
    tn = torch.from_numpy(targets["normal"])
    td = torch.from_numpy(targets["offset"])
    tp = torch.from_numpy(targets["split"])
    tr = np.asarray(train_idx, dtype=np.int64)
    va = np.asarray(val_idx, dtype=np.int64)
    pair = torch.from_numpy(np.asarray(pair_of, dtype=np.int64))

    model = vpp.ViewConditionedParameterMLP()
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs))
    normal_loss = vpp.SignSymmetricNormalLoss()

    def losses(ids: torch.Tensor, with_smooth: bool):
        pn, pd, pp = model(x[ids])
        ln = normal_loss(pn, tn[ids])
        ld = F.smooth_l1_loss(pd, td[ids])
        lp = F.binary_cross_entropy(pp, tp[ids])
        ls = torch.zeros(())
        if with_smooth:
            qn, qd, _ = model(x[pair[ids]])
            dot = torch.sum(pn * qn, dim=-1)
            ls = torch.mean(1.0 - torch.clamp(dot * dot, 0.0, 1.0)) + torch.mean(torch.square(pd - qd))
        total = lambda_n * ln + lambda_d * ld + lambda_p * lp + lambda_smooth * ls
        return total, ln, ld, ls

    best, best_state, history = float("inf"), None, []
    for epoch in range(epochs):
        model.train()
        order = tr[gen.permutation(len(tr))]
        run = 0.0
        for b in range(0, len(order), batch):
            ids = torch.from_numpy(order[b:b + batch])
            loss, *_ = losses(ids, lambda_smooth > 0.0)
            opt.zero_grad()
            loss.backward()
            opt.step()
            run += float(loss.item()) * len(ids)
        sched.step()
        model.eval()
        row = {"epoch": epoch + 1, "train_loss": run / max(1, len(tr))}
        if len(va):
            with torch.no_grad():
                vl, vn, vd, _ = losses(torch.from_numpy(va), False)
            row.update(val_loss=float(vl), val_loss_normal=float(vn), val_loss_offset=float(vd))
            if row["val_loss"] < best:
                best = row["val_loss"]
                best_state = {k: v.clone() for k, v in model.state_dict().items()}
        history.append(row)
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    last = history[-1] if history else {}
    ids = np.asarray(va if len(va) else tr, dtype=np.int64)
    with torch.no_grad():
        pn, pd, _ = model(x[torch.from_numpy(ids)])
    normals = icosphere_normals()
    snap_hit = float(np.mean(snap_normals(pn.numpy(), normals)
                             == snap_normals(targets["normal"][ids], normals))) if len(ids) else float("nan")
    summary = {"epochs": epochs, "train_views": int(len(tr)), "val_views": int(len(va)),
               "final_train_loss": last.get("train_loss"), "best_val_loss": None if best == float("inf") else best,
               "val_loss_normal": last.get("val_loss_normal"), "val_loss_offset": last.get("val_loss_offset"),
               "val_snapped_normal_acc": snap_hit,
               "val_offset_mae": float(np.mean(np.abs(pd.numpy() - targets["offset"][ids]))) if len(ids) else None,
               "history": history}
    return model, summary

