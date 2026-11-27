"""
Idea 218: the sine model file read by the tool's `sine` arm (cpp/src/nosp_x218_sine_field.cpp, LoadSine).

Idea 204's network (sine.npz: W0 (H x 7), b0, W1 (H x H), b1, W2 (1 x H), b2, and the planar pair pa, pb) is written
as one little-endian binary file (version 2). H is the width of the two hidden layers: 64 (idea 204's networks, about
19 KB) or 32 (the small set, about 5 KB). The tool has one shader build per width.
    magic      8 bytes  b"X218SIN2"
    version    uint32   2
    hidden     uint32   H (64 or 32)
    inputs     uint32   7
    units      uint32   the number of cells the model was trained for
    units_crc  uint32   crc32 of the cell centres as float32 (idea 179's field_core.units_hash)
    w0, tau, a, b0, rho_min, rho_max, centre x, centre y, centre z, radius    ten float32
    W0 (H x 7, row-major, out x in), b0 (H), W1 (H x H), b1 (H), W2 (H), b2 (1)   float32
The tool draws the whole statue when the cells or the frame (centre, radius) differ from the mesh it loaded.

The forward pass here is idea 204's (sine_core.torch_features and forward_torch, and f = a * eta + b0 - o):
    inputs   [x~ (3), omega (3), rho - ln 6 (1)]
    layer 1  h1 = sin(w0 * (W0 . inputs + b0))        the camera part c = W0[:, 3:7] . [omega, rho - ln 6] + b0 is the
                                                      host's work per rescoring; the cell part W0[:, 0:3] . x~ the GPU's
    layer 2  h2 = sin(w0 * (W1 . h1 + b1))
    output   o  = W2 . h2 + b2
    field    f  = a * (omega . x~) + b0 - o           drawn when f >= tau
numpy only: importing this file never touches the GPU.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

MAGIC = b"X218SIN2"
VERSION = 2
HIDDEN = 64                 # idea 204's width
WIDTHS = (32, 64)           # the widths the tool has a shader build for
INPUTS = 7
RHO_CENTRE = math.log(6.0)
_HEADER = struct.Struct("<8s5I10f")
HEADER_BYTES = _HEADER.size


def floats_for(hidden: int) -> int:
    """float32 numbers of a network of this width: W0, b0, W1, b1, W2, b2."""
    h = int(hidden)
    return h * INPUTS + h + h * h + h + h + 1


FLOATS = floats_for(HIDDEN)


def layout(hidden: int) -> Dict[str, int]:
    """Offsets (in vec4) of the network's parts in the tool's GPU buffer (the tool's SineLayoutOf and the shader's
    OFF_ constants): Wx, W1 (H rows of H / 4 vec4), b1, W2, b2, and the size."""
    h = int(hidden)
    if h not in WIDTHS:
        raise ValueError(f"no shader build for width {h}")
    quads = h // 4
    w1 = h
    b1 = w1 + h * quads
    w2 = b1 + quads
    b2 = w2 + quads
    return {"wx": 0, "w1": w1, "b1": b1, "w2": w2, "b2": b2, "vec4s": b2 + 1, "quads": quads}


def pack_model(layers: Sequence[Tuple[np.ndarray, np.ndarray]], planar: Sequence[float], w0: float, tau: float,
               rho_min: float, rho_max: float, centre: Sequence[float], radius: float, units: int,
               units_crc: int) -> bytes:
    """The bytes of the model file. layers: [(W0, b0), (W1, b1), (W2, b2)] as idea 204 stores them (W: out x in).
    The width is read from W0 and must be one the tool has a shader build for (WIDTHS)."""
    if len(layers) != 3:
        raise ValueError("the sine model has two hidden layers and one output (3 layers)")
    (W0, b0), (W1, b1), (W2, b2) = layers
    W0 = np.asarray(W0, np.float32)
    b0 = np.asarray(b0, np.float32).reshape(-1)
    W1 = np.asarray(W1, np.float32)
    b1 = np.asarray(b1, np.float32).reshape(-1)
    W2 = np.asarray(W2, np.float32).reshape(-1)
    b2 = np.asarray(b2, np.float32).reshape(-1)
    hidden = int(W0.shape[0]) if W0.ndim == 2 else -1
    if hidden not in WIDTHS:
        raise ValueError(f"unexpected width {hidden}: the tool has shader builds for {WIDTHS}")
    if W0.shape != (hidden, INPUTS) or b0.size != hidden or W1.shape != (hidden, hidden) or b1.size != hidden:
        raise ValueError(f"unexpected shapes: W0 {W0.shape}, b0 {b0.shape}, W1 {W1.shape}, b1 {b1.shape}")
    if W2.size != hidden or b2.size != 1:
        raise ValueError(f"unexpected output layer: W2 {W2.size}, b2 {b2.size}")
    if len(centre) != 3 or not float(radius) > 0.0:
        raise ValueError("the frame needs a centre of 3 numbers and a positive radius")
    if not float(rho_max) >= float(rho_min):
        raise ValueError("the distance range is empty")
    if int(units) <= 0:
        raise ValueError("the number of cells must be positive")
    head_vals = [float(w0), float(tau), float(planar[0]), float(planar[1]), float(rho_min), float(rho_max),
                 float(centre[0]), float(centre[1]), float(centre[2]), float(radius)]
    body = np.concatenate([W0.ravel(), b0, W1.ravel(), b1, W2, b2]).astype("<f4")
    if not (np.all(np.isfinite(body)) and all(math.isfinite(v) for v in head_vals)):
        raise ValueError("the sine model holds a non-finite value")
    head = _HEADER.pack(MAGIC, VERSION, hidden, INPUTS, int(units), int(units_crc) & 0xFFFFFFFF, *head_vals)
    return head + body.tobytes()


def unpack_model(raw: bytes) -> Dict[str, Any]:
    """Reads the bytes back. Raises on a wrong magic, version, width, size or non-finite value."""
    if len(raw) < HEADER_BYTES:
        raise ValueError(f"sine model: {len(raw)} bytes, shorter than its header")
    magic, version, hidden, inputs, units, units_crc, w0, tau, a, b0, rho_min, rho_max, cx, cy, cz, radius = \
        _HEADER.unpack_from(raw, 0)
    if magic != MAGIC or version != VERSION or hidden not in WIDTHS or inputs != INPUTS:
        raise ValueError("sine model: wrong magic, version or shape")
    n = floats_for(hidden)
    if len(raw) != HEADER_BYTES + 4 * n:
        raise ValueError(f"sine model: {len(raw)} bytes, expected {HEADER_BYTES + 4 * n}")
    arr = np.frombuffer(raw, dtype="<f4", count=n, offset=HEADER_BYTES).astype(np.float64)
    if not np.all(np.isfinite(arr)):
        raise ValueError("sine model: a non-finite value")
    o = 0
    W0 = arr[o:o + hidden * INPUTS].reshape(hidden, INPUTS); o += hidden * INPUTS
    B0 = arr[o:o + hidden]; o += hidden
    W1 = arr[o:o + hidden * hidden].reshape(hidden, hidden); o += hidden * hidden
    B1 = arr[o:o + hidden]; o += hidden
    W2 = arr[o:o + hidden]; o += hidden
    B2 = arr[o:o + 1]
    return {"w0": float(w0), "tau": float(tau), "a": float(a), "b0": float(b0), "rho_min": float(rho_min),
            "rho_max": float(rho_max), "centre": [float(cx), float(cy), float(cz)], "radius": float(radius),
            "units": int(units), "units_crc": int(units_crc), "hidden": int(hidden),
            "W0": W0, "B0": B0, "W1": W1, "B1": B1, "W2": W2, "B2": B2}


def camera_part(model: Dict[str, Any], omega: np.ndarray, rho: np.ndarray) -> np.ndarray:
    """c (V, 64): the first layer's camera part, the host's work per rescoring (the tool's SineCoefficients)."""
    om = np.atleast_2d(np.asarray(omega, np.float64))
    r = np.atleast_1d(np.asarray(rho, np.float64))
    feat = np.concatenate([om, (r - RHO_CENTRE)[:, None]], axis=1)          # (V, 4): omega, rho - ln 6
    return feat @ np.asarray(model["W0"])[:, 3:7].T + np.asarray(model["B0"])


def forward(model: Dict[str, Any], xn: np.ndarray, omega: np.ndarray, rho: np.ndarray, chunk_views: int = 8) -> np.ndarray:
    """f (V, U) in float64 for cells xn (U, 3), camera directions omega (V, 3) and log distances rho (V,), with the
    planar term: f = a * omega . xn + b0 - o. The same arithmetic as the shader (sine_score.comp), from the float32
    numbers of the file. Views go through in pieces of chunk_views so a large statue does not fill the memory."""
    xn = np.asarray(xn, np.float64)
    om = np.atleast_2d(np.asarray(omega, np.float64))
    W0, W1, B1, W2, B2 = (np.asarray(model[k]) for k in ("W0", "W1", "B1", "W2", "B2"))
    w0 = float(model["w0"])
    c = camera_part(model, om, rho)                                          # (V, 64)
    cell = xn @ W0[:, 0:3].T                                                 # (U, 64)
    out = np.empty((om.shape[0], xn.shape[0]), np.float64)
    step = max(1, int(chunk_views))
    for s in range(0, om.shape[0], step):
        h1 = np.sin(w0 * (cell[None, :, :] + c[s:s + step, None, :]))        # (v, U, 64)
        h2 = np.sin(w0 * (h1 @ W1.T + B1))                                   # (v, U, 64)
        o = h2 @ W2 + B2[0]                                                  # (v, U)
        out[s:s + step] = float(model["a"]) * (om[s:s + step] @ xn.T) + float(model["b0"]) - o
    return out


def parity(reference: np.ndarray, got: np.ndarray, tau: float, max_abs: float,
           drawn: Optional[np.ndarray] = None) -> Dict[str, Any]:
    """Compares scores of the same views and cells: `reference` (numpy forward of the exported model) and `got` (the
    tool's GPU scores, FP32). A cell within max_abs of the threshold in the reference may fall on either side
    (a boundary cell); any other cell whose drawn / hidden answer differs is a differing cell. `drawn` (optional):
    the drawn flags of the tool's TIMED program (its draw commands); when given, the differing cells are counted
    against those flags, the answer the frame really uses."""
    ref = np.asarray(reference, np.float64)
    g = np.asarray(got, np.float64)
    if ref.shape != g.shape or ref.size == 0:
        raise ValueError(f"score shapes differ or are empty: {ref.shape} against {g.shape}")
    if not np.all(np.isfinite(g)):
        raise ValueError("the tool's scores hold a non-finite value (a view outside the trained distances?)")
    diff = np.abs(ref - g)
    boundary = np.abs(ref - float(tau)) <= float(max_abs)
    answer = (g >= float(tau)) if drawn is None else np.asarray(drawn, bool)
    if answer.shape != ref.shape:
        raise ValueError(f"the drawn flags {answer.shape} are not of the scores' shape {ref.shape}")
    differ = ((ref >= float(tau)) != answer) & ~boundary
    return {"max_abs": float(diff.max()), "mean_abs": float(diff.mean()), "cells": int(ref.size),
            "boundary_cells": int(boundary.sum()), "differing_cells": int(differ.sum()),
            "differing_share": float(differ.sum()) / float(ref.size), "tolerance": float(max_abs),
            "answer_from": "scores" if drawn is None else "draw commands"}


def parity_ok(p: Dict[str, Any], max_abs: float, max_differing_share: float) -> bool:
    """The flow's rule: the largest score difference within max_abs AND the differing cells within the share."""
    return float(p["max_abs"]) <= float(max_abs) and float(p["differing_share"]) <= float(max_differing_share)


def read_scores(prefix: Path, views: int, units: int) -> Tuple[np.ndarray, np.ndarray]:
    """The tool's --mode sine_scores files: (scores (V, U) float32, drawn (V, U) bool)."""
    scores = np.fromfile(f"{prefix}_scores.bin", "<f4")
    drawn = np.fromfile(f"{prefix}_drawn.bin", np.uint8)
    if scores.size != views * units or drawn.size != views * units:
        raise ValueError(f"{prefix}: {scores.size} scores and {drawn.size} flags for {views} views x {units} cells")
    return scores.reshape(views, units), drawn.reshape(views, units) != 0


def write_model(path: Path, layers: Sequence[Tuple[np.ndarray, np.ndarray]], planar: Sequence[float], w0: float,
                tau: float, rho_min: float, rho_max: float, centre: Sequence[float], radius: float, units: int,
                units_crc: int) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pack_model(layers, planar, w0, tau, rho_min, rho_max, centre, radius, units, units_crc))
    return path


def read_npz(path: Path) -> Tuple[list, Tuple[float, float]]:
    """Idea 204's sine.npz: (layers, (a, b0)). Keys W0..W2, b0..b2, pa, pb."""
    data = np.load(str(path))
    n = len([k for k in data.files if k.startswith("W")])
    if n != 3:
        raise ValueError(f"{path}: {n} weight layers, expected 3")
    return [(data[f"W{i}"], data[f"b{i}"]) for i in range(n)], (float(data["pa"]), float(data["pb"]))
