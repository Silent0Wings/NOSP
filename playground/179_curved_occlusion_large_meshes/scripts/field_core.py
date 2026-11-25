"""
Idea 179 (curved occlusion field on large meshes): the field maths, the blend, the threshold search and the file formats.
numpy only (float64 unless a name says otherwise). No GPU, no torch here. The GPU trainer (field_train_gpu.py) and the
native tool (cpp/src/x179_field.hpp) mirror these formulas; tests/test_field_core.py checks them against idea 27's.

The field (idea 27, plan_svm_curved_occlusion_split.md section 4.3), one camera position p, one unit point x:

    x~ = (x - c) / R        omega = (p - c) / |p - c|        rho = log(|p - c| / R)
    f(x, p) = a * (x~ . omega) + b0 + sum_k w_k cos(g_k . x~ + u_k(p)),    u_k(p) = h_k . omega + s_k rho + phi_k
    drawn(x) <=> f(x, p) >= tau

Exact factorisation (what the run time uses): with A_jk = g_k . x~_j stored per unit as cos A and sin A,
    w_k cos(A_jk + u_k) = cos(A_jk) alpha_k - sin(A_jk) beta_k,   alpha_k = w_k cos u_k,  beta_k = w_k sin u_k.
The 2D + 2 numbers [a, b0, alpha, beta] are the coefficients of one camera position (closed form, no network call).

The weights [a, b0, w_0..w_{D-1}] of a camera come from one of three models (kind):
    0 atlas     K anchor views, each with its own weights (a per-view fit); the 3 nearest anchors are blended
    1 one_set   one weight set for every view (idea 27's single set)
    2 hyper     a small network, (omega, rho) -> weights

Files (little-endian; C++ mirror in cpp/src/x179_field.hpp):
    .x179f  the model     char[8] "X179FLD1", u32 version 1, kind, D, K, U, hyper layers,
                          f32 tau, sigma_x, sigma_omega, sigma_rho, rho_weight, rho_min, rho_max, 0,
                          f32 centre[3], radius, u64 rff seed, u64 units hash,
                          f32 G[D][3], H[D][3], S[D], Phi[D],
                          kinds 0 and 1: f32 anchors[K][3] (eye positions), f32 weights[K][D + 2]
                          kind 2: u32 sizes[4], then per layer f32 W[out][in], f32 b[out]
                          u32 crc32 of every byte before it
    .x179m  stored masks  char[8] "X179MSK1", u32 K, U, words, 0, f32 centre[3], radius, f32 rho_weight, 0, 0, 0,
                          f32 anchors[K][3], u32 bits[K][words] (bit u of row k = draw unit u), u32 crc32
    labels  written by the tool's --mode labels: PREFIX_pixels.bin (u32 V x U), PREFIX_flags.bin (u8 V x U, bit 0 =
            a triangle of the unit faces the camera), PREFIX_units.bin (U x 32 bytes), PREFIX_meta.json
"""
from __future__ import annotations

import json
import math
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

FIELD_MAGIC = b"X179FLD1"
MASK_MAGIC = b"X179MSK1"
FIELD_VERSION = 1
KIND_ATLAS, KIND_ONE_SET, KIND_HYPER = 0, 1, 2
KIND_NAMES = {KIND_ATLAS: "atlas", KIND_ONE_SET: "one_set", KIND_HYPER: "hyper"}
BLEND_ANCHORS = 3
BLEND_EPS = 1.0e-12
UNIT_DTYPE = np.dtype([("centroid", "<f4", (3,)), ("radius", "<f4"), ("first_tri", "<u4"), ("tri_count", "<u4"),
                       ("area", "<f4"), ("reserved", "<u4")])
assert UNIT_DTYPE.itemsize == 32


# -- the random features ------------------------------------------------------------------------------------------

@dataclass
class Rff:
    G: np.ndarray    # (D, 3) float32
    H: np.ndarray    # (D, 3) float32
    S: np.ndarray    # (D,) float32
    Phi: np.ndarray  # (D,) float32
    sigma_x: float
    sigma_omega: float
    sigma_rho: float
    seed: int

    @property
    def D(self) -> int:
        return int(self.G.shape[0])


def train_sample_rff(D: int, sigma_x: float, sigma_omega: float, sigma_rho: float, seed: int) -> Rff:
    """Idea 27's draw: g ~ N(0, sigma_x^-2 I), h ~ N(0, sigma_omega^-2 I), s ~ N(0, sigma_rho^-2), phi ~ U[0, 2 pi).
    The same numpy generator and the same order of draws as tools/training/train_svm_surface.py sample_rff."""
    rng = np.random.default_rng(int(seed))
    G = rng.normal(0.0, 1.0 / sigma_x, (D, 3))
    H = rng.normal(0.0, 1.0 / sigma_omega, (D, 3))
    S = rng.normal(0.0, 1.0 / sigma_rho, D)
    Phi = rng.uniform(0.0, 2.0 * np.pi, D)
    return Rff(G.astype(np.float32), H.astype(np.float32), S.astype(np.float32), Phi.astype(np.float32),
               float(sigma_x), float(sigma_omega), float(sigma_rho), int(seed))


# -- geometry terms -----------------------------------------------------------------------------------------------

def normalized_points(points: np.ndarray, centre: Sequence[float], radius: float) -> np.ndarray:
    """x~ = (x - c) / R, (U, 3) float64."""
    return (np.asarray(points, np.float64) - np.asarray(centre, np.float64)) / float(radius)


def view_terms(eyes: np.ndarray, centre: Sequence[float], radius: float) -> Tuple[np.ndarray, np.ndarray]:
    """omega (V, 3) and rho (V,) of camera positions. A camera at the centre: omega = +Z, rho = 0 (as the C++ field)."""
    d = np.atleast_2d(np.asarray(eyes, np.float64)) - np.asarray(centre, np.float64)
    ln = np.linalg.norm(d, axis=1)
    ok = ln > 1.0e-12
    omega = np.zeros_like(d)
    omega[ok] = d[ok] / ln[ok, None]
    omega[~ok] = (0.0, 0.0, 1.0)
    rho = np.zeros(len(d))
    rho[ok] = np.log(ln[ok] / float(radius))
    return omega, rho


def phase(rff: Rff, omega: np.ndarray, rho: np.ndarray) -> np.ndarray:
    """u_k(p) = h_k . omega + s_k rho + phi_k, (V, D)."""
    omega = np.atleast_2d(np.asarray(omega, np.float64))
    rho = np.atleast_1d(np.asarray(rho, np.float64))
    return omega @ rff.H.astype(np.float64).T + rho[:, None] * rff.S.astype(np.float64)[None, :] \
        + rff.Phi.astype(np.float64)[None, :]


def unit_table(xn: np.ndarray, rff: Rff) -> Tuple[np.ndarray, np.ndarray]:
    """cos A and sin A, each (U, D), A_jk = g_k . x~_j: the static table of a mesh."""
    A = np.asarray(xn, np.float64) @ rff.G.astype(np.float64).T
    return np.cos(A), np.sin(A)


def coefficients(w: np.ndarray, ph: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(a, b0, alpha, beta) of weight rows w (V, D + 2) at phases ph (V, D)."""
    w = np.atleast_2d(np.asarray(w, np.float64))
    ph = np.atleast_2d(np.asarray(ph, np.float64))
    return w[:, 0], w[:, 1], w[:, 2:] * np.cos(ph), w[:, 2:] * np.sin(ph)


def scores(xn: np.ndarray, cos_a: np.ndarray, sin_a: np.ndarray, w: np.ndarray, omega: np.ndarray,
           ph: np.ndarray) -> np.ndarray:
    """f for every view and unit, (V, U), through the factorisation (one matrix product per half)."""
    a, b0, alpha, beta = coefficients(w, ph)
    eta = np.atleast_2d(omega) @ np.asarray(xn, np.float64).T
    return a[:, None] * eta + b0[:, None] + alpha @ cos_a.T - beta @ sin_a.T


def eval_direct(xn: np.ndarray, rff: Rff, w: np.ndarray, omega: np.ndarray, rho: float) -> np.ndarray:
    """Idea 27's eval_field for one camera (no factorisation): the parity reference. w = [a, b0, w...]; (U,)."""
    xn = np.asarray(xn, np.float64)
    arg = xn @ rff.G.astype(np.float64).T + phase(rff, omega, np.asarray([rho]))[0]
    return w[0] * (xn @ np.asarray(omega, np.float64)) + w[1] + np.cos(arg) @ np.asarray(w[2:], np.float64)


def pack_half_table(cos_a: np.ndarray, sin_a: np.ndarray) -> np.ndarray:
    """The run-time table: one u32 per (unit, feature), cos as IEEE half in the low 16 bits, sin in the high 16 bits
    (GLSL unpackHalf2x16 gives vec2(cos, sin)). (U, D) uint32."""
    c = np.asarray(cos_a, np.float16).view(np.uint16).astype(np.uint32)
    s = np.asarray(sin_a, np.float16).view(np.uint16).astype(np.uint32)
    return c | (s << np.uint32(16))


def unpack_half_table(packed: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    p = np.asarray(packed, np.uint32)
    c = (p & np.uint32(0xFFFF)).astype(np.uint16).view(np.float16).astype(np.float64)
    s = (p >> np.uint32(16)).astype(np.uint16).view(np.float16).astype(np.float64)
    return c, s


# -- the blend of the 3 nearest anchors ---------------------------------------------------------------------------

def blend_weights(anchor_omega: np.ndarray, anchor_rho: np.ndarray, omega: np.ndarray, rho: float,
                  rho_weight: float) -> Tuple[np.ndarray, np.ndarray]:
    """The anchors a camera uses and their shares. Distance of anchor i: |omega - omega_i|^2 + (rho_weight (rho - rho_i))^2.
    The 3 nearest (ties: the lower index), share = 1 / (distance + 1e-12), normalised. With fewer than 3 anchors: all.
    Returns (indices, shares)."""
    d = np.sum((np.asarray(anchor_omega, np.float64) - np.asarray(omega, np.float64)[None, :]) ** 2, axis=1) \
        + (float(rho_weight) * (np.asarray(anchor_rho, np.float64) - float(rho))) ** 2
    n = min(BLEND_ANCHORS, len(d))
    idx = np.argsort(d, kind="stable")[:n]
    lam = 1.0 / (d[idx] + BLEND_EPS)
    return idx, lam / lam.sum()


def blend(weights: np.ndarray, anchor_omega: np.ndarray, anchor_rho: np.ndarray, omega: np.ndarray, rho: np.ndarray,
          rho_weight: float) -> np.ndarray:
    """The blended weight row of each camera, (V, D + 2)."""
    omega = np.atleast_2d(omega)
    rho = np.atleast_1d(rho)
    out = np.zeros((len(omega), weights.shape[1]))
    for v in range(len(omega)):
        idx, lam = blend_weights(anchor_omega, anchor_rho, omega[v], rho[v], rho_weight)
        out[v] = lam @ np.asarray(weights, np.float64)[idx]
    return out


def nearest_anchor(anchor_omega: np.ndarray, anchor_rho: np.ndarray, omega: np.ndarray, rho: float,
                   rho_weight: float) -> Tuple[int, float]:
    """The nearest anchor of a camera (the stored-mask arm) and the angle to it in degrees."""
    idx, _ = blend_weights(anchor_omega, anchor_rho, omega, rho, rho_weight)
    i = int(idx[0])
    cosang = float(np.clip(np.dot(anchor_omega[i], omega), -1.0, 1.0))
    return i, math.degrees(math.acos(cosang))


def inside_shells(rho: float, rho_min: float, rho_max: float, margin: float = 0.05) -> bool:
    """True when a camera's log distance lies inside the trained shells (a small margin on each side). Outside: the
    run time draws the whole mesh."""
    return (rho_min - margin) <= rho <= (rho_max + margin)


# -- the hyper network (numpy forward, the reference of the tool's GPU layers) ------------------------------------

def hyper_forward(layers: Sequence[Tuple[np.ndarray, np.ndarray]], omega: np.ndarray, rho: np.ndarray) -> np.ndarray:
    """(V, D + 2) weights from (omega, rho): Linear, ReLU, Linear, ReLU, Linear. layers: [(W (out, in), b (out,)), ...]."""
    x = np.concatenate([np.atleast_2d(omega), np.atleast_1d(rho)[:, None]], axis=1).astype(np.float64)
    for i, (W, b) in enumerate(layers):
        x = x @ np.asarray(W, np.float64).T + np.asarray(b, np.float64)[None, :]
        if i + 1 < len(layers):
            x = np.maximum(x, 0.0)
    return x


# -- sample weights, losses, thresholds (idea 27's rules) ---------------------------------------------------------

def sample_weights(pixels: np.ndarray, visible: np.ndarray, kappa: float) -> np.ndarray:
    """Idea 27: max(1, pixels / mean visible pixels) for a visible unit, kappa for a hidden one. One view."""
    mean_vis = float(pixels[visible].mean()) if visible.any() else 1.0
    return np.where(visible, np.maximum(1.0, pixels / max(mean_vis, 1e-9)), kappa)


def pixel_loss_and_skip(f: np.ndarray, pixels: np.ndarray, ff: np.ndarray, tau: float) -> Tuple[float, float]:
    """One view, the cut `drawn <=> f >= tau`: P = share of the covered pixels on hidden units (the holes), S = share of
    the camera-facing units that are hidden (the work skipped)."""
    far = f < tau
    covered = pixels.sum(dtype=np.float64)
    p = float(pixels[far].sum(dtype=np.float64) / covered) if covered > 0 else 0.0
    nff = int(ff.sum())
    s = float((far & ff).sum() / nff) if nff else 0.0
    return p, s


def per_view_tau(f: np.ndarray, pixels: np.ndarray, budget: float) -> float:
    """The largest threshold of ONE view whose hidden-pixel share stays within the budget (the per-view oracle cut of the
    headroom check). Units are hidden in ascending f; the cut is placed just above the last unit that fits."""
    order = np.argsort(f, kind="stable")
    covered = float(pixels.sum(dtype=np.float64))
    if covered <= 0:
        return float(f.max()) + 1.0
    cum = np.cumsum(pixels[order].astype(np.float64)) / covered
    fs = f[order]
    n = int(np.searchsorted(cum, budget, side="right"))  # the first n units fit the budget
    # Never cut inside a run of equal scores: all of them fall on the same side.
    while 0 < n < len(fs) and fs[n] == fs[n - 1]:
        n -= 1
    if n >= len(fs):
        return float(fs[-1]) + 1.0
    return float(fs[n])


def select_tau(fs: Sequence[np.ndarray], pixels: Sequence[np.ndarray], budget: float, p95_cap: float, p99_cap: float,
               candidates: int = 512) -> Tuple[float, Dict[str, float]]:
    """Idea 27's global threshold: the largest tau whose per-view hidden-pixel share has median <= budget,
    p95 <= p95_cap and p99 <= p99_cap over the validation views."""
    allf = np.concatenate([np.asarray(f, np.float64).ravel() for f in fs])
    cand = np.unique(np.quantile(allf, np.linspace(0.0, 1.0, candidates)))
    cand = np.concatenate([[allf.min() - 1.0], cand])

    def stats(t: float) -> Tuple[float, float, float]:
        p = np.array([px[f < t].sum(dtype=np.float64) / max(float(px.sum(dtype=np.float64)), 1.0)
                      for f, px in zip(fs, pixels)], np.float64)
        return float(np.median(p)), float(np.quantile(p, 0.95)), float(np.quantile(p, 0.99))

    lo, hi = 0, len(cand) - 1  # cand[0] hides nothing: always feasible
    while lo < hi:
        mid = (lo + hi + 1) // 2
        m, q95, q99 = stats(float(cand[mid]))
        if m <= budget and q95 <= p95_cap and q99 <= p99_cap:
            lo = mid
        else:
            hi = mid - 1
    m, q95, q99 = stats(float(cand[lo]))
    return float(cand[lo]), {"val_median_P": m, "val_p95_P": q95, "val_p99_P": q99}


def view_auc(f: np.ndarray, y: np.ndarray) -> float:
    """ROC-AUC of one view (average ranks over ties); NaN when one class is empty."""
    pos, neg = int(y.sum()), int((~y).sum())
    if pos == 0 or neg == 0:
        return float("nan")
    order = np.argsort(f, kind="stable")
    fs = f[order]
    ranks = np.empty(len(f))
    i = 0
    while i < len(fs):
        j = i
        while j < len(fs) and fs[j] == fs[i]:
            j += 1
        ranks[order[i:j]] = 0.5 * (i + 1 + j)
        i = j
    return float((ranks[y].sum() - pos * (pos + 1) / 2.0) / (pos * neg))


# -- views --------------------------------------------------------------------------------------------------------

def fibonacci_dirs(n: int) -> np.ndarray:
    """n unit directions, the Fibonacci lattice on the sphere (deterministic)."""
    i = np.arange(n, dtype=np.float64) + 0.5
    y = 1.0 - 2.0 * i / n
    r = np.sqrt(np.maximum(0.0, 1.0 - y * y))
    t = i * (math.pi * (3.0 - math.sqrt(5.0)))
    return np.stack([r * np.cos(t), y, r * np.sin(t)], axis=1)


def split_view_directions(n: int, seed: int) -> np.ndarray:
    """n directions: the Fibonacci lattice turned by a seeded rotation, so two calls with two seeds do not coincide."""
    rng = np.random.default_rng(int(seed))
    q = rng.normal(size=4)
    q /= np.linalg.norm(q)
    w, x, y, z = q
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    return fibonacci_dirs(n) @ R.T


def split_shell_views(n: int, shells_units: Sequence[float], centre: Sequence[float], unit: float,
                      seed: int) -> np.ndarray:
    """n eye positions over the distance shells (in unit radii), as equal as possible; each shell has its own turned
    lattice (seed + shell index). (n, 3) float64."""
    shells = [float(s) for s in shells_units]
    per = [n // len(shells) + (1 if k < n % len(shells) else 0) for k in range(len(shells))]
    eyes = []
    for k, (count, s) in enumerate(zip(per, shells)):
        if count:
            eyes.append(np.asarray(centre, np.float64)[None, :] + split_view_directions(count, seed + k) * s * float(unit))
    return np.concatenate(eyes, axis=0)


def split_anchor_validation(n: int, validation: int, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """The labelled training views split into anchors (the atlas) and validation views (the threshold). Seeded."""
    if not 0 < validation < n:
        raise ValueError(f"validation must be between 1 and {n - 1}")
    perm = np.random.default_rng(int(seed)).permutation(n)
    return np.sort(perm[validation:]), np.sort(perm[:validation])


def write_views_csv(path: Path, eyes: np.ndarray, target: Sequence[float], fovy: float) -> Path:
    """The tool's views file (the engine's poses.csv columns): index, eye, target, up (0, 1, 0), fovy."""
    t = [float(v) for v in target]
    lines = ["index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy"]
    for i, e in enumerate(np.asarray(eyes, np.float64)):
        lines.append(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{t[0]:.9g},{t[1]:.9g},{t[2]:.9g},0,1,0,{float(fovy):.9g}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return path


def read_views_csv(path: Path, rows: Optional[Sequence[int]] = None) -> np.ndarray:
    """The eyes (V, 3) of a views file (or of the engine's poses.csv); rows picks lines by their index column."""
    out: Dict[int, List[float]] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line or line[0] in "#i":
            continue
        c = line.split(",")
        out[int(c[0])] = [float(c[1]), float(c[2]), float(c[3])]
    keys = list(rows) if rows is not None else sorted(out)
    return np.asarray([out[int(k)] for k in keys], np.float64)


# -- labels (the tool's raw files) --------------------------------------------------------------------------------

@dataclass
class Labels:
    units: np.ndarray       # UNIT_DTYPE (U,)
    pixels: np.ndarray      # (V, U) uint32
    flags: np.ndarray       # (V, U) uint8, bit 0 = a triangle of the unit faces the camera
    eyes: np.ndarray        # (V, 3) float64
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def points(self) -> np.ndarray:
        return self.units["centroid"]

    def visible(self) -> np.ndarray:
        return self.pixels > 0

    def front_facing(self) -> np.ndarray:
        return (self.flags & 1) != 0


def read_labels(prefix: Path, eyes: np.ndarray) -> Labels:
    prefix = Path(prefix)
    units = np.fromfile(f"{prefix}_units.bin", UNIT_DTYPE)
    u = len(units)
    if u == 0:
        raise ValueError(f"{prefix}: no units")
    pixels = np.fromfile(f"{prefix}_pixels.bin", "<u4")
    flags = np.fromfile(f"{prefix}_flags.bin", np.uint8)
    v = len(np.atleast_2d(eyes))
    if pixels.size != v * u or flags.size != v * u:
        raise ValueError(f"{prefix}: {pixels.size} pixel counts and {flags.size} flags for {v} views x {u} units")
    meta_path = Path(f"{prefix}_meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    return Labels(units, pixels.reshape(v, u), flags.reshape(v, u), np.atleast_2d(np.asarray(eyes, np.float64)), meta)


def units_hash(points: np.ndarray) -> int:
    """crc32 of the unit centroids as float32 bytes: a model is used only with the units it was trained for."""
    return zlib.crc32(np.ascontiguousarray(points, "<f4").tobytes()) & 0xFFFFFFFF


# -- the model file -----------------------------------------------------------------------------------------------

@dataclass
class FieldModel:
    kind: int
    rff: Rff
    tau: float
    centre: np.ndarray                  # (3,)
    radius: float
    units: int
    units_crc: int
    rho_weight: float
    rho_min: float
    rho_max: float
    anchors: np.ndarray = field(default_factory=lambda: np.zeros((0, 3), np.float32))   # (K, 3) eyes
    weights: np.ndarray = field(default_factory=lambda: np.zeros((0, 2), np.float32))   # (K, D + 2)
    layers: List[Tuple[np.ndarray, np.ndarray]] = field(default_factory=list)            # hyper only

    @property
    def D(self) -> int:
        return self.rff.D

    def anchor_terms(self) -> Tuple[np.ndarray, np.ndarray]:
        return view_terms(self.anchors, self.centre, self.radius)

    def weights_for(self, eyes: np.ndarray) -> np.ndarray:
        """The weight row of each camera, (V, D + 2): the blend, the single set, or the network."""
        omega, rho = view_terms(eyes, self.centre, self.radius)
        if self.kind == KIND_ATLAS:
            ao, ar = self.anchor_terms()
            return blend(self.weights, ao, ar, omega, rho, self.rho_weight)
        if self.kind == KIND_ONE_SET:
            return np.repeat(np.asarray(self.weights[:1], np.float64), len(omega), axis=0)
        if self.kind == KIND_HYPER:
            return hyper_forward(self.layers, omega, rho)
        raise ValueError(f"unknown model kind {self.kind}")

    def scores_for(self, eyes: np.ndarray, xn: np.ndarray, cos_a: np.ndarray, sin_a: np.ndarray) -> np.ndarray:
        """f (V, U) of cameras, in numpy (tests and small checks; the flow scores on the GPU)."""
        omega, rho = view_terms(eyes, self.centre, self.radius)
        return scores(xn, cos_a, sin_a, self.weights_for(eyes), omega, phase(self.rff, omega, rho))


def write_field(path: Path, m: FieldModel) -> Path:
    D = m.D
    if m.kind in (KIND_ATLAS, KIND_ONE_SET):
        K = int(m.weights.shape[0])
        if K < 1 or m.weights.shape[1] != D + 2 or m.anchors.shape != (K, 3):
            raise ValueError("inconsistent anchors or weights")
        if m.kind == KIND_ONE_SET and K != 1:
            raise ValueError("a one_set model has exactly one weight set")
        n_layers = 0
    elif m.kind == KIND_HYPER:
        K, n_layers = 0, len(m.layers)
        if n_layers != 3 or m.layers[0][0].shape[1] != 4 or m.layers[-1][0].shape[0] != D + 2:
            raise ValueError("a hyper model has 3 layers, 4 inputs and D + 2 outputs")
    else:
        raise ValueError(f"unknown model kind {m.kind}")
    body = bytearray()
    body += FIELD_MAGIC
    body += struct.pack("<6I", FIELD_VERSION, m.kind, D, K, int(m.units), n_layers)
    body += struct.pack("<8f", m.tau, m.rff.sigma_x, m.rff.sigma_omega, m.rff.sigma_rho, m.rho_weight, m.rho_min,
                        m.rho_max, 0.0)
    body += struct.pack("<4f", float(m.centre[0]), float(m.centre[1]), float(m.centre[2]), float(m.radius))
    body += struct.pack("<2Q", int(m.rff.seed), int(m.units_crc))
    for arr in (m.rff.G, m.rff.H, m.rff.S, m.rff.Phi):
        body += np.ascontiguousarray(arr, "<f4").tobytes()
    if m.kind == KIND_HYPER:
        sizes = [int(m.layers[0][0].shape[1])] + [int(W.shape[0]) for W, _ in m.layers]
        body += struct.pack("<4I", *sizes)
        for W, b in m.layers:
            body += np.ascontiguousarray(W, "<f4").tobytes() + np.ascontiguousarray(b, "<f4").tobytes()
    else:
        body += np.ascontiguousarray(m.anchors, "<f4").tobytes() + np.ascontiguousarray(m.weights, "<f4").tobytes()
    body += struct.pack("<I", zlib.crc32(bytes(body)) & 0xFFFFFFFF)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(body))
    return path


def read_field(path: Path) -> FieldModel:
    raw = Path(path).read_bytes()
    if len(raw) < 100 or raw[:8] != FIELD_MAGIC:
        raise ValueError(f"{path}: not an idea 179 model file")
    if zlib.crc32(raw[:-4]) & 0xFFFFFFFF != struct.unpack("<I", raw[-4:])[0]:
        raise ValueError(f"{path}: CRC mismatch")
    version, kind, D, K, units, n_layers = struct.unpack_from("<6I", raw, 8)
    tau, sx, so, sr, rw, rmin, rmax, _pad = struct.unpack_from("<8f", raw, 32)
    cx, cy, cz, rad = struct.unpack_from("<4f", raw, 64)
    seed, ucrc = struct.unpack_from("<2Q", raw, 80)
    if version != FIELD_VERSION:
        raise ValueError(f"{path}: version {version}")
    off = 96

    def take(n: int) -> np.ndarray:
        nonlocal off
        a = np.frombuffer(raw, "<f4", n, off).copy()
        off += 4 * n
        return a

    G, H, S, Phi = take(3 * D).reshape(D, 3), take(3 * D).reshape(D, 3), take(D), take(D)
    rff = Rff(G, H, S, Phi, sx, so, sr, seed)
    m = FieldModel(kind, rff, tau, np.array([cx, cy, cz], np.float64), rad, units, ucrc, rw, rmin, rmax)
    if kind == KIND_HYPER:
        sizes = struct.unpack_from("<4I", raw, off)
        off += 16
        for i in range(n_layers):
            W = take(sizes[i] * sizes[i + 1]).reshape(sizes[i + 1], sizes[i])
            m.layers.append((W, take(sizes[i + 1])))
    else:
        m.anchors = take(3 * K).reshape(K, 3)
        m.weights = take(K * (D + 2)).reshape(K, D + 2)
    if off != len(raw) - 4:
        raise ValueError(f"{path}: size mismatch")
    return m


# -- the stored-mask file -----------------------------------------------------------------------------------------

def pack_mask_rows(draw: np.ndarray) -> np.ndarray:
    """(K, U) booleans -> (K, words) uint32, bit u of a row = draw unit u."""
    draw = np.asarray(draw, bool)
    k, u = draw.shape
    words = (u + 31) // 32
    padded = np.zeros((k, words * 32), bool)
    padded[:, :u] = draw
    return np.packbits(padded.reshape(k, words, 32), axis=2, bitorder="little").view("<u4").reshape(k, words)


def write_mask(path: Path, anchors: np.ndarray, draw: np.ndarray, centre: Sequence[float], radius: float,
               rho_weight: float) -> Path:
    bits = pack_mask_rows(draw)
    k, words = bits.shape
    body = bytearray()
    body += MASK_MAGIC
    body += struct.pack("<4I", k, int(draw.shape[1]), words, 0)
    body += struct.pack("<4f", float(centre[0]), float(centre[1]), float(centre[2]), float(radius))
    body += struct.pack("<4f", float(rho_weight), 0.0, 0.0, 0.0)
    body += np.ascontiguousarray(anchors, "<f4").tobytes() + np.ascontiguousarray(bits, "<u4").tobytes()
    body += struct.pack("<I", zlib.crc32(bytes(body)) & 0xFFFFFFFF)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(body))
    return path


def read_mask(path: Path) -> Dict[str, Any]:
    raw = Path(path).read_bytes()
    if raw[:8] != MASK_MAGIC or zlib.crc32(raw[:-4]) & 0xFFFFFFFF != struct.unpack("<I", raw[-4:])[0]:
        raise ValueError(f"{path}: not an idea 179 mask file, or CRC mismatch")
    k, u, words, _ = struct.unpack_from("<4I", raw, 8)
    cx, cy, cz, rad = struct.unpack_from("<4f", raw, 24)
    rw = struct.unpack_from("<f", raw, 40)[0]
    off = 56
    anchors = np.frombuffer(raw, "<f4", 3 * k, off).reshape(k, 3).copy()
    off += 12 * k
    bits = np.frombuffer(raw, "<u4", k * words, off).reshape(k, words).copy()
    draw = np.unpackbits(bits.view(np.uint8).reshape(k, words * 4), axis=1, bitorder="little")[:, :u].astype(bool)
    return {"anchors": anchors, "draw": draw, "centre": np.array([cx, cy, cz]), "radius": rad, "rho_weight": rw,
            "units": u}
