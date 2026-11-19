"""
Train the RFF kernel-SVM surface field of plan_svm_curved_occlusion_split.md §4.3.

    f(x, p) = a * eta + b0 + sum_k w_k cos(g_k . x~ + h_k . omega + s_k rho + phi_k)
    x~ = (x - c) / R_b,  omega = (p - c)/|p - c|,  rho = log(|p - c| / R_b),  eta = x~ . omega

Two modes, both reading a `.nospvis` label file (svm_surface_dataset.py):

  --mode per-view      one fit per view (omega, rho fixed), for the G1c audit.
                       Writes a `.nospfield` with K = fitted views weight sets.
  --mode conditional   one field over all training views (region holdout split),
                       global tau calibrated on the validation views to the P caps.
                       Writes a `.nospfield` with K = 1, plus split.json / metrics.json.

Objective: squared hinge (L2-SVM) with an L2 penalty on (w, a), b0 unpenalised.
The squared hinge is used instead of the plain hinge so that L-BFGS (per-view)
and Adam (conditional) see a smooth objective; plan §4.3 names the hinge as the
surrogate and the budget is enforced by tau either way. Sample weights:
c = max(1, pixels / mean visible pixels) for visible units, kappa for occluded.
Only front-facing frustum survivors are samples (§4.2).

`.nospfield` v1 is mirrored from include/nosp/spatial/ConditionalSurfaceField.hpp.
The RFF matrices are drawn here (numpy default_rng(rff_seed)) and stored in the
file; C++ never re-samples them.

Exit codes: 0 ok, 2 usage / input error, 3 missing dependency.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from svm_surface_dataset import VisLabels, read_labels, view_splits  # noqa: E402

FIELD_MAGIC = b"NOSPFLD1"
FIELD_VERSION = 1


# -- .nospfield -----------------------------------------------------------------

@dataclass
class FieldFile:
    D: int
    sigma_x: float
    sigma_omega: float
    sigma_rho: float
    rff_seed: int
    tau: float
    center: np.ndarray       # (3,)
    radius: float
    G: np.ndarray            # (D, 3) float32
    H: np.ndarray            # (D, 3)
    S: np.ndarray            # (D,)
    Phi: np.ndarray          # (D,)
    weights: np.ndarray      # (K, D + 2): [a, b0, w...]


def sample_rff(D: int, sigma_x: float, sigma_omega: float, sigma_rho: float, seed: int):
    """g ~ N(0, sigma_x^-2 I3), h ~ N(0, sigma_omega^-2 I3), s ~ N(0, sigma_rho^-2), phi ~ U[0, 2pi)."""
    rng = np.random.default_rng(seed)
    G = rng.normal(0.0, 1.0 / sigma_x, (D, 3))
    H = rng.normal(0.0, 1.0 / sigma_omega, (D, 3))
    S = rng.normal(0.0, 1.0 / sigma_rho, D)
    Phi = rng.uniform(0.0, 2.0 * np.pi, D)
    return (G.astype(np.float32), H.astype(np.float32), S.astype(np.float32), Phi.astype(np.float32))


def write_field(path, ff: FieldFile) -> None:
    K = int(ff.weights.shape[0])
    body = bytearray()
    body += FIELD_MAGIC
    body += struct.pack("<3I", FIELD_VERSION, ff.D, K)
    body += struct.pack("<3fQf", ff.sigma_x, ff.sigma_omega, ff.sigma_rho, ff.rff_seed, ff.tau)
    body += struct.pack("<4f", float(ff.center[0]), float(ff.center[1]), float(ff.center[2]), ff.radius)
    for arr in (ff.G, ff.H, ff.S, ff.Phi, ff.weights):
        body += np.ascontiguousarray(arr, "<f4").tobytes()
    body += struct.pack("<I", zlib.crc32(bytes(body)) & 0xFFFFFFFF)
    Path(path).write_bytes(bytes(body))


def read_field(path) -> FieldFile:
    raw = Path(path).read_bytes()
    if zlib.crc32(raw[:-4]) & 0xFFFFFFFF != struct.unpack("<I", raw[-4:])[0]:
        raise ValueError(f"{path}: CRC mismatch")
    if raw[:8] != FIELD_MAGIC:
        raise ValueError(f"{path}: bad magic")
    version, D, K = struct.unpack_from("<3I", raw, 8)
    sx, so, sr, seed, tau = struct.unpack_from("<3fQf", raw, 20)
    cx, cy, cz, rad = struct.unpack_from("<4f", raw, 44)
    if version != FIELD_VERSION:
        raise ValueError(f"{path}: version {version}")
    off = 60
    def take(n):
        nonlocal off
        a = np.frombuffer(raw, "<f4", n, off).copy()
        off += 4 * n
        return a
    G, H, S, Phi = take(3 * D).reshape(D, 3), take(3 * D).reshape(D, 3), take(D), take(D)
    W = take(K * (D + 2)).reshape(K, D + 2)
    if off != len(raw) - 4:
        raise ValueError(f"{path}: size mismatch")
    return FieldFile(D, sx, so, sr, seed, tau, np.array([cx, cy, cz]), rad, G, H, S, Phi, W)


# -- field evaluation (numpy, float64) --------------------------------------------

def phase(ff: FieldFile, omega: np.ndarray, rho: float) -> np.ndarray:
    """u_k(p) = h_k . omega + s_k rho + phi_k  -> (D,)."""
    return ff.H.astype(np.float64) @ omega + ff.S.astype(np.float64) * rho + ff.Phi.astype(np.float64)


def eval_field(ff: FieldFile, ws: np.ndarray, xn: np.ndarray, omega: np.ndarray, rho: float) -> np.ndarray:
    """f for every row of xn (U, 3) at one camera; ws = [a, b0, w...]."""
    arg = xn @ ff.G.astype(np.float64).T + phase(ff, omega, rho)
    return ws[0] * (xn @ omega) + ws[1] + np.cos(arg) @ ws[2:].astype(np.float64)


def sample_weights(pixels: np.ndarray, visible: np.ndarray, kappa: float) -> np.ndarray:
    mean_vis = float(pixels[visible].mean()) if visible.any() else 1.0
    return np.where(visible, np.maximum(1.0, pixels / max(mean_vis, 1e-9)), kappa)


def view_auc(f: np.ndarray, y: np.ndarray) -> float:
    pos, neg = int(y.sum()), int((~y).sum())
    if pos == 0 or neg == 0:
        return float("nan")
    order = np.argsort(f, kind="stable")
    ranks = np.empty(len(f))
    ranks[order] = np.arange(1, len(f) + 1)
    # average ranks over ties
    fs = f[order]
    i = 0
    while i < len(fs):
        j = i
        while j < len(fs) and fs[j] == fs[i]:
            j += 1
        ranks[order[i:j]] = 0.5 * (i + 1 + j)
        i = j
    return float((ranks[y].sum() - pos * (pos + 1) / 2.0) / (pos * neg))


# -- tau calibration --------------------------------------------------------------

def select_tau(fs: List[np.ndarray], pixels: List[np.ndarray], budget: float, p95_cap: float,
               p99_cap: float, candidates: int = 512) -> Tuple[float, Dict]:
    """Largest global tau whose per-view P satisfies median <= B, p95 <= cap95, p99 <= cap99.

    P(tau) is non-decreasing in tau for every view, so the feasible taus form a
    prefix of the sorted candidates; the largest feasible one maximises S.
    """
    allf = np.concatenate(fs)
    cand = np.unique(np.quantile(allf, np.linspace(0.0, 1.0, candidates)))
    cand = np.concatenate([[allf.min() - 1.0], cand])

    def stats(t):
        p = np.array([px[f < t].sum() / max(px.sum(), 1) for f, px in zip(fs, pixels)], np.float64)
        return float(np.median(p)), float(np.quantile(p, 0.95)), float(np.quantile(p, 0.99))

    lo, hi = 0, len(cand) - 1  # cand[0] keeps everything near: P = 0, always feasible
    while lo < hi:
        mid = (lo + hi + 1) // 2
        m, q95, q99 = stats(cand[mid])
        if m <= budget and q95 <= p95_cap and q99 <= p99_cap:
            lo = mid
        else:
            hi = mid - 1
    m, q95, q99 = stats(cand[lo])
    return float(cand[lo]), {"val_median_P": m, "val_p95_P": q95, "val_p99_P": q99}


# -- per-view fits ------------------------------------------------------------------

def fit_per_view(d: VisLabels, ff: FieldFile, views: np.ndarray, reg: float, kappa: float,
                 max_iter: int = 100) -> Tuple[np.ndarray, Dict]:
    import torch

    torch.manual_seed(0)
    xn = d.normalized_points()
    omega_all, rho_all = d.view_terms()
    vis_all, ff_all = d.visible(), d.front_facing()
    G = ff.G.astype(np.float64)
    W = np.zeros((len(views), ff.D + 2), np.float32)
    single_class = 0
    for i, v in enumerate(views):
        m = ff_all[v]
        y = vis_all[v][m]
        if m.sum() == 0 or y.all() or (~y).all():
            W[i, 0] = 1.0  # planar fallback f = eta: nothing to separate
            single_class += 1
            continue
        X = np.cos(xn[m] @ G.T + phase(ff, omega_all[v], rho_all[v]))
        eta = xn[m] @ omega_all[v]
        c = sample_weights(d.pixels[v][m].astype(np.float64), y, kappa)
        Xt, et = torch.tensor(X), torch.tensor(eta)
        yt = torch.tensor(np.where(y, 1.0, -1.0))
        ct = torch.tensor(c / c.sum())
        w = torch.zeros(ff.D, dtype=torch.float64, requires_grad=True)
        ab = torch.tensor([1.0, 0.0], dtype=torch.float64, requires_grad=True)
        opt = torch.optim.LBFGS([w, ab], max_iter=max_iter, line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad()
            f = ab[0] * et + ab[1] + Xt @ w
            loss = (ct * torch.relu(1.0 - yt * f) ** 2).sum() + 0.5 * reg * (w.dot(w) + ab[0] ** 2)
            loss.backward()
            return loss

        opt.step(closure)
        W[i, 0], W[i, 1] = ab.detach().numpy()
        W[i, 2:] = w.detach().numpy()
    return W, {"views_fitted": int(len(views)), "single_class_views": single_class}


# -- conditional field -------------------------------------------------------------

def fit_conditional(d: VisLabels, ff: FieldFile, train: np.ndarray, reg: float, kappa: float,
                    epochs: int, batch: int, lr: float, seed: int) -> Tuple[np.ndarray, Dict]:
    import torch

    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    xn = torch.tensor(d.normalized_points())
    omega_np, rho_np = d.view_terms()
    vis, ffm = d.visible(), d.front_facing()
    vi, ui, yy, cc = [], [], [], []
    for v in train:
        m = np.flatnonzero(ffm[v])
        if m.size == 0:
            continue
        y = vis[v][m]
        vi.append(np.full(m.size, v))
        ui.append(m)
        yy.append(np.where(y, 1.0, -1.0))
        cc.append(sample_weights(d.pixels[v][m].astype(np.float64), y, kappa))
    vi_t = torch.tensor(np.concatenate(vi))
    ui_t = torch.tensor(np.concatenate(ui))
    y_t = torch.tensor(np.concatenate(yy))
    c_np = np.concatenate(cc)
    c_t = torch.tensor(c_np / c_np.mean())
    n = int(y_t.numel())
    G = torch.tensor(ff.G, dtype=torch.float64)
    phase_t = torch.tensor(np.stack([phase(ff, omega_np[v], rho_np[v]) for v in range(d.views)]))
    omega_t = torch.tensor(omega_np)
    w = torch.zeros(ff.D, dtype=torch.float64, requires_grad=True)
    ab = torch.tensor([1.0, 0.0], dtype=torch.float64, requires_grad=True)
    opt = torch.optim.Adam([w, ab], lr=lr)
    gen = torch.Generator().manual_seed(seed)
    history = []
    for ep in range(epochs):
        perm = torch.randperm(n, generator=gen)
        total = 0.0
        for s in range(0, n, batch):
            idx = perm[s:s + batch]
            u, v = ui_t[idx], vi_t[idx]
            x = xn[u]
            f = ab[0] * (x * omega_t[v]).sum(1) + ab[1] + torch.cos(x @ G.T + phase_t[v]) @ w
            loss = (c_t[idx] * torch.relu(1.0 - y_t[idx] * f) ** 2).mean() \
                + 0.5 * reg * (w.dot(w) + ab[0] ** 2)
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss.detach()) * idx.numel()
        history.append(total / n)
    W = np.concatenate([ab.detach().numpy(), w.detach().numpy()]).astype(np.float32)[None, :]
    return W, {"samples": n, "train_loss": history}


# -- CLI ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--out", required=True, help="output .nospfield path")
    ap.add_argument("--mode", choices=("per-view", "conditional"), required=True)
    ap.add_argument("--D", type=int, default=256)
    ap.add_argument("--sigma-x", type=float, default=0.15)
    ap.add_argument("--sigma-omega", type=float, default=0.35)
    ap.add_argument("--sigma-rho", type=float, default=0.5)
    ap.add_argument("--rff-seed", type=int, default=2026)
    ap.add_argument("--reg", type=float, default=1e-3)
    ap.add_argument("--kappa", type=float, default=1.0)
    ap.add_argument("--views-from", type=int, default=0)
    ap.add_argument("--views-count", type=int, default=-1)
    ap.add_argument("--split", choices=("cap", "wedge"), default="cap")
    ap.add_argument("--seed", type=int, default=1337)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--lr", type=float, default=1e-2)
    ap.add_argument("--budget", type=float, default=0.0025)
    ap.add_argument("--p95-cap", type=float, default=0.02)
    ap.add_argument("--p99-cap", type=float, default=0.05)
    a = ap.parse_args(argv)
    try:
        import torch  # noqa: F401
    except ImportError:
        print("[svm] torch is required", file=sys.stderr)
        return 3
    try:
        d = read_labels(a.labels)
    except (OSError, ValueError) as exc:
        print(f"[svm] {exc}", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    G, H, S, Phi = sample_rff(a.D, a.sigma_x, a.sigma_omega, a.sigma_rho, a.rff_seed)
    ff = FieldFile(a.D, a.sigma_x, a.sigma_omega, a.sigma_rho, a.rff_seed, 0.0, d.frame_center,
                   d.frame_radius, G, H, S, Phi, np.zeros((1, a.D + 2), np.float32))
    t0 = time.perf_counter()
    meta: Dict = {"mode": a.mode, "labels": str(a.labels), "D": a.D, "sigma_x": a.sigma_x,
                  "sigma_omega": a.sigma_omega, "sigma_rho": a.sigma_rho, "rff_seed": a.rff_seed,
                  "reg": a.reg, "kappa": a.kappa, "objective": "squared hinge + L2",
                  "labels_crc32": d.payload_crc32}
    if a.mode == "per-view":
        end = d.views if a.views_count < 0 else min(d.views, a.views_from + a.views_count)
        views = np.arange(a.views_from, end)
        if views.size == 0:
            print("[svm] empty view range", file=sys.stderr)
            return 2
        ff.weights, info = fit_per_view(d, ff, views, a.reg, a.kappa)
        meta.update(info, views_from=int(a.views_from), views_count=int(views.size))
    else:
        sp = view_splits(d, a.split, seed=a.seed)
        if sp["train"].size == 0 or sp["val"].size == 0:
            print("[svm] split left no training or validation views", file=sys.stderr)
            return 2
        ff.weights, info = fit_conditional(d, ff, sp["train"], a.reg, a.kappa, a.epochs, a.batch, a.lr, a.seed)
        xn = d.normalized_points()
        omega, rho = d.view_terms()
        fs, pxs, aucs = [], [], []
        for v in sp["val"]:
            f = eval_field(ff, ff.weights[0].astype(np.float64), xn, omega[v], rho[v])
            fs.append(f)
            pxs.append(d.pixels[v].astype(np.float64))
            m = d.front_facing()[v]
            aucs.append(view_auc(f[m], d.visible()[v][m]))
        ff.tau, tau_stats = select_tau(fs, pxs, a.budget, a.p95_cap, a.p99_cap)
        meta.update(info, split=a.split, seed=a.seed, tau=ff.tau, **tau_stats,
                    val_median_auc=float(np.nanmedian(aucs)) if aucs else float("nan"),
                    epochs=a.epochs, batch=a.batch, lr=a.lr, budget=a.budget,
                    split_sizes={k: int(v.size) for k, v in sp.items()})
        (out.parent / "split.json").write_text(json.dumps({k: v.tolist() for k, v in sp.items()}), "utf-8")
    meta["seconds"] = time.perf_counter() - t0
    write_field(out, ff)
    meta_path = out.with_suffix(".metrics.json")
    meta_path.write_text(json.dumps(meta, indent=2, default=float), "utf-8")
    print(f"[svm] {a.mode}: wrote {out} (K={ff.weights.shape[0]}, D={a.D}) in {meta['seconds']:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
