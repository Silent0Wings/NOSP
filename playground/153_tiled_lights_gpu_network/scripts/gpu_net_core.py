"""
Idea 153 (idea 140's tile light lists, the network evaluated on the GPU): pure functions and the GPU trainer. numpy only
at import; torch is imported inside the functions that train or run a network. Idea 106's core is loaded by path for its
view draws, its file writers and its header and row checks; nothing of another idea is edited.
Plan: .ignore/implementation/plan_tiled_lights_gpu_network.md.

    GATE, DECLARED, GATE_SPEC            the gate sentence (PROPOSED, the owner confirms), its tag, its GateSpec
    camera_basis, exact_masks            the view basis and the exact (views, tiles, lights) lists (float64 reference)
    view_inputs, tile_uv                 the network's 6 view inputs and 2 tile inputs (the tool computes the same)
    split_views, split_offsets           seeded training / calibration views on a mesh's far shells (idea 106's draws)
    train_tile_net                       one network of one mesh and seed, trained on the GPU (gpu_train.resolve_device)
    net_logits, gpu_logits               the forward in numpy (CPU reference) and in torch on the training device
    write_net, read_net                  the tool's network file ("X153")
    choose_logit_threshold, dropped_share, log_range   the calibration (idea 140's rules, copied)
    read_time_csv, header_problems, rows_problems, arm_stats, read_singles, read_phases   the tool's files
    network_rows, scale_seconds, stage_estimates        the estimate stage
    room, pooled_share, unearned_reasons, pin_problems  the reported numbers and the pins
"""
from __future__ import annotations

import csv
import importlib.util
import math
import re
import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_HERE = Path(__file__).resolve()
PLAYGROUND = _HERE.parents[2]
_SHARED = PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

CORE106 = PLAYGROUND / "106_tiled_light_lists" / "scripts" / "tiled_light_lists_core.py"


def _load(name: str, path: Path) -> Any:
    """A file of another idea under a private name, loaded once (never edited, never copied)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name]


Q106 = _load("idea106_core", CORE106)

# -- the gate (PROPOSED 2026-11-18, before any run; the owner confirms) ------------------------------------------------------

ROOM_MIN = 0.02          # the pre-check: under this room in any tier the flow ends INCOMPLETE
NET_SHARE_MIN = 0.5      # a PASS is unearned when the network pass serves fewer of a tier's held-out views than this

GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes with idea 106's "
        "synthetic light set (128 point lights), on that mesh's held-out far cap views with idea 106's seeded per-view light "
        "offsets (the scenes, lights, views and offsets idea 140 ran, read from its recorded run and pinned), taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the time per view of the "
        "network arm (the frame's camera data built and uploaded, then one compute pass on the GPU: the network evaluated "
        "for all 256 tiles from weights in a GPU buffer, each candidate light tested exactly, the per-tile lists written to "
        "the GPU buffers the shading reads; outside the trained range the exact pass; wall time of the calls up to glFinish, "
        "so the inference, the submission and the GPU work are all inside) / the same of the binned light assignment on the "
        "GPU (idea 148's boundary planes and bit sets, one compute pass, the same camera upload and the same buffers) < 1, "
        "and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled "
        "jointly across the tier's meshes, < 1, and the same two conditions against the plain exact tile-light pass on the "
        "GPU (every light against every tile). Per tier, a pooled A/A control (the binned pass timed twice) must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if "
        "the renderer is not the RTX 3080, if there is no GL 4.3 context, or if a network decides nothing (the same list on "
        "every held-out view, or every exact pair kept or every exact pair dropped on every view), the verdict is "
        "INCOMPLETE, recorded BLOCKED. A pre-check runs first, before any training: the exact pass, the binned pass and an "
        "oracle pass (the finished lists only copied on the GPU) are timed on the same views; if the room, 1 - oracle / the "
        "faster baseline pooled per tier, is under 2 % in any tier, the flow ends INCOMPLETE with that reading. A PASS is "
        "recorded unearned when a tier's network arm, timed as single calls each followed by glFinish (p50), is not faster "
        "than both baselines timed the same way, or when the network pass serves fewer than half of the tier's held-out "
        "views. The holes (pairs of the exact list the network's list misses), the time per decision as p50 / p95 / p99, "
        "the GPU timer-query times, the CPU submission time and the oracle are reported only, never gated.")
DECLARED = ("PROPOSED 2026-11-18 before any run (owner request: idea 140 fixed, the network evaluated on the GPU, the "
            "inference inside the gate, against the binned baseline); NOT declared: the owner confirms "
            "(plan_tiled_lights_gpu_network.md section 2)")
UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_binned", "<", 1.0), Criterion("ci_upper_vs_binned", "<", 1.0),
              Criterion("median_ratio_vs_exact", "<", 1.0), Criterion("ci_upper_vs_exact", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the binned light assignment on the GPU (idea 148's boundary planes and bit sets, one compute pass) and the "
             "plain exact tile-light pass on the GPU, each with the same camera upload and the same hand-off buffers, on the "
             "same held-out views, timed in the same rounds",
    notes="one row per size tier: the median over the tier's 3 merged meshes of the pooled worst-seed ratio (network arm) / "
          "(baseline), for each of the two baselines, with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control "
          "(binned_b / binned) is read before the gate. The network's weight files are recorded with their sha256 "
          "(prediction_provenance); the holes are counted and reported, never a criterion")

LIGHTS = Q106.LIGHTS
WORLD_UP = np.array([0.0, 1.0, 0.0])
VIEW_INPUTS = 6
TILE_INPUTS = 2
INPUTS = VIEW_INPUTS + TILE_INPUTS
NDC_CLAMP = 8.0
NEG = -3.4e38  # the keep-everything logit threshold (finite, so the tool's parser takes it)
POS = 3.4e38   # the keep-nothing logit threshold


# -- the tile test (float64 reference of the tool's planes and separable rule) ----------------------------------------------

def camera_basis(cameras: Any, width: int, height: int) -> Dict[str, np.ndarray]:
    """Idea 106's MakeView for camera rows (V, 7) px, py, pz, tx, ty, tz, fovy degrees: eye, unit forward, right, up (V, 3)
    and the half extents of the image plane (V,). ValueError for a view axis of no length or along the world up."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    eye = cam[:, :3]
    fwd = cam[:, 3:6] - eye
    n = np.linalg.norm(fwd, axis=1)
    if not (n > 0.0).all():
        raise ValueError("a camera target is at its eye")
    fwd = fwd / n[:, None]
    right = np.cross(fwd, WORLD_UP[None, :])
    rn = np.linalg.norm(right, axis=1)
    if not (rn > 0.0).all():
        raise ValueError("a view axis is along the world up")
    right = right / rn[:, None]
    tan_y = np.tan(np.radians(cam[:, 6]) / 2.0)
    return {"eye": eye, "forward": fwd, "right": right, "up": np.cross(right, fwd), "tan_y": tan_y,
            "tan_x": tan_y * float(width) / float(height)}


def exact_masks(cameras: Any, offsets: Any, lights: Any, width: int, height: int, tile: int) -> np.ndarray:
    """(V, tiles, L) bool: the exact tile lists of every view by the separable rule (column set AND row set), float64.
    `offsets` (V, 3) move every light of a view. ValueError unless the image is whole tiles."""
    if width % tile or height % tile:
        raise ValueError(f"the {width} x {height} image is not a whole number of {tile} px tiles")
    across, down = width // tile, height // tile
    b = camera_basis(cameras, width, height)
    lt = np.asarray(lights, np.float64).reshape(-1, 4)
    off = np.asarray(offsets, np.float64).reshape(-1, 3)
    if off.shape[0] != b["eye"].shape[0]:
        raise ValueError("one offset per camera row is needed")
    d = lt[None, :, :3] + off[:, None, :] - b["eye"][:, None, :]                      # (V, L, 3)
    r = lt[None, None, :, 3]                                                          # (1, 1, L)
    ax = (2.0 * np.arange(across + 1) * tile / float(width) - 1.0)[None, :] * b["tan_x"][:, None]   # (V, across + 1)
    by = (1.0 - 2.0 * np.arange(down + 1) * tile / float(height))[None, :] * b["tan_y"][:, None]
    nx = b["right"][:, None, :] - b["forward"][:, None, :] * ax[:, :, None]
    ny = b["forward"][:, None, :] * by[:, :, None] - b["up"][:, None, :]
    nx /= np.linalg.norm(nx, axis=2, keepdims=True)
    ny /= np.linalg.norm(ny, axis=2, keepdims=True)
    sx = np.einsum("vpc,vlc->vpl", nx, d)                                             # (V, across + 1, L)
    sy = np.einsum("vpc,vlc->vpl", ny, d)
    col = (sx[:, :-1, :] >= -r) & (sx[:, 1:, :] <= r)                                 # (V, across, L)
    row = (sy[:, :-1, :] >= -r) & (sy[:, 1:, :] <= r)                                 # (V, down, L)
    return (row[:, :, None, :] & col[:, None, :, :]).reshape(off.shape[0], across * down, lt.shape[0])


# -- the network's inputs ---------------------------------------------------------------------------------------------------

def view_inputs(cameras: Any, balls: Any, radius: float, width: int, height: int) -> np.ndarray:
    """(V, 6) float32, the tool's ViewInputs: unit(eye - ball) (3), log(|eye - ball| / radius) (1), and the ball centre's
    position on the image in normalised device coordinates (x right, y up, clamped to [-8, 8]). `balls` (V, 3) or (3,) is
    the light set centre of each view. ValueError for an eye at its ball or a bad radius."""
    if not (float(radius) > 0.0):
        raise ValueError("radius must be positive")
    b = camera_basis(cameras, width, height)
    ball = np.broadcast_to(np.asarray(balls, np.float64).reshape(-1, 3), b["eye"].shape)
    d = b["eye"] - ball
    r = np.linalg.norm(d, axis=1)
    if not (r > 0.0).all():
        raise ValueError("a camera eye lies at its light ball's centre")
    bx = -np.einsum("vc,vc->v", d, b["right"])
    by = -np.einsum("vc,vc->v", d, b["up"])
    bz = np.maximum(-np.einsum("vc,vc->v", d, b["forward"]), 1e-6 * r)
    out = np.empty((d.shape[0], VIEW_INPUTS), np.float64)
    out[:, 0:3] = d / r[:, None]
    out[:, 3] = np.log(r / float(radius))
    out[:, 4] = np.clip(bx / (bz * b["tan_x"]), -NDC_CLAMP, NDC_CLAMP)
    out[:, 5] = np.clip(by / (bz * b["tan_y"]), -NDC_CLAMP, NDC_CLAMP)
    return out.astype(np.float32)


def tile_uv(width: int, height: int, tile: int) -> np.ndarray:
    """(tiles, 2) float32 tile centres u, v in [0, 1], row-major (the tool's TileUV)."""
    if width % tile or height % tile:
        raise ValueError(f"the {width} x {height} image is not a whole number of {tile} px tiles")
    across, down = width // tile, height // tile
    u = (np.arange(across) + 0.5) * tile / float(width)
    v = (np.arange(down) + 0.5) * tile / float(height)
    return np.stack([np.tile(u, down), np.repeat(v, across)], axis=1).astype(np.float32)


def log_range(logr: Any, margin: float = 0.0) -> Tuple[float, float]:
    """(lo, hi) of the training views' log distances, widened by `margin` on both sides."""
    a = np.asarray(logr, np.float64).reshape(-1)
    if a.size == 0:
        raise ValueError("no training view")
    return float(a.min()) - float(margin), float(a.max()) + float(margin)


# -- seeded views (rule 9: random draws only inside split_* and train_* functions) -------------------------------------------

def split_views(seed: int, count: int, centre: Sequence[float], distances: Sequence[float]) -> np.ndarray:
    """(count, 7) camera rows on a mesh's far shells, idea 106's draw (cap directions, the target at the centre)."""
    return Q106.split_views(int(seed), int(count), centre, distances)


def split_offsets(seed: int, count: int, radius: float, share: float) -> np.ndarray:
    """(count, 3) light ball offsets per view, idea 106's draw."""
    return Q106.split_view_offsets(int(seed), int(count), float(radius), float(share))


# -- the network file and the CPU forward -----------------------------------------------------------------------------------

_NET_HEAD = struct.Struct("<4s5i")


def write_net(path: Any, w0: Any, b0: Any, w1: Any, b1: Any) -> Path:
    """The tool's weight file: "X153", version 1, 6, 2, hidden, outputs, then W0 (H, 8), b0, W1 (L, H), b1 as float32."""
    w0 = np.asarray(w0, np.float32)
    b0 = np.asarray(b0, np.float32).reshape(-1)
    w1 = np.asarray(w1, np.float32)
    b1 = np.asarray(b1, np.float32).reshape(-1)
    if w0.ndim != 2 or w0.shape != (b0.size, INPUTS) or w1.ndim != 2 or w1.shape != (b1.size, b0.size):
        raise ValueError(f"shapes {w0.shape}, {b0.shape}, {w1.shape}, {b1.shape} are not one hidden layer on {INPUTS} inputs")
    if not all(np.isfinite(a).all() for a in (w0, b0, w1, b1)):
        raise ValueError("a weight is not finite")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(_NET_HEAD.pack(b"X153", 1, VIEW_INPUTS, TILE_INPUTS, b0.size, b1.size)
                    + w0.tobytes() + b0.tobytes() + w1.tobytes() + b1.tobytes())
    return out


def read_net(path: Any) -> Dict[str, np.ndarray]:
    raw = Path(path).read_bytes()
    if len(raw) < _NET_HEAD.size:
        raise ValueError(f"{path}: too short")
    magic, version, vi, ti, hidden, outputs = _NET_HEAD.unpack_from(raw)
    if magic != b"X153" or version != 1 or vi != VIEW_INPUTS or ti != TILE_INPUTS or hidden < 1 or outputs < 1:
        raise ValueError(f"{path}: not an X153 network file")
    sizes = [hidden * INPUTS, hidden, outputs * hidden, outputs]
    if len(raw) != _NET_HEAD.size + 4 * sum(sizes):
        raise ValueError(f"{path}: {len(raw)} bytes, its header asks for {_NET_HEAD.size + 4 * sum(sizes)}")
    parts = np.split(np.frombuffer(raw, np.float32, offset=_NET_HEAD.size), np.cumsum(sizes)[:-1])
    return {"w0": parts[0].reshape(hidden, INPUTS).copy(), "b0": parts[1].copy(),
            "w1": parts[2].reshape(outputs, hidden).copy(), "b1": parts[3].copy()}


def net_from_state_dict(state: Mapping[str, Any]) -> Dict[str, np.ndarray]:
    """The weights of gpu_train.build_mlp(8, [H], L) (keys 0.weight, 0.bias, 2.weight, 2.bias) as numpy float32."""
    def arr(key: str) -> np.ndarray:
        x = state[key]
        return np.asarray(x.detach().cpu().numpy() if hasattr(x, "detach") else x, np.float32)
    return {"w0": arr("0.weight"), "b0": arr("0.bias"), "w1": arr("2.weight"), "b1": arr("2.bias")}


def net_logits(net: Mapping[str, np.ndarray], views: Any, uv: Any) -> np.ndarray:
    """(V, tiles, L) float32 logits on the CPU (the reference of the GPU paths): relu(x W0^T + b0) W1^T + b1."""
    vx = np.asarray(views, np.float32).reshape(-1, VIEW_INPUTS)
    tu = np.asarray(uv, np.float32).reshape(-1, TILE_INPUTS)
    hv = vx @ net["w0"][:, :VIEW_INPUTS].T                                   # (V, H)
    ht = tu @ net["w0"][:, VIEW_INPUTS:].T + net["b0"]                       # (T, H)
    h = np.maximum(hv[:, None, :] + ht[None, :, :], 0.0)
    return (h @ net["w1"].T + net["b1"]).astype(np.float32)


def gpu_logits(net: Mapping[str, np.ndarray], views: Any, uv: Any, device: Mapping[str, Any],
               batch_views: int = 256) -> np.ndarray:
    """net_logits on the training device, in batches of `batch_views` views (each tiles rows); returned on the CPU."""
    import torch

    dev = torch.device(device["device"])
    w0 = torch.from_numpy(np.asarray(net["w0"], np.float32)).to(dev)
    b0 = torch.from_numpy(np.asarray(net["b0"], np.float32)).to(dev)
    w1 = torch.from_numpy(np.asarray(net["w1"], np.float32)).to(dev)
    b1 = torch.from_numpy(np.asarray(net["b1"], np.float32)).to(dev)
    vx = torch.from_numpy(np.asarray(views, np.float32).reshape(-1, VIEW_INPUTS)).to(dev)
    tu = torch.from_numpy(np.asarray(uv, np.float32).reshape(-1, TILE_INPUTS)).to(dev)
    ht = tu @ w0[:, VIEW_INPUTS:].T + b0
    out: List[np.ndarray] = []
    with torch.no_grad():
        for i in range(0, vx.shape[0], max(1, int(batch_views))):
            hv = vx[i:i + int(batch_views)] @ w0[:, :VIEW_INPUTS].T
            h = torch.relu(hv[:, None, :] + ht[None, :, :])
            out.append((h @ w1.T + b1).float().cpu().numpy())
    return np.concatenate(out, axis=0)


# -- training on the GPU ----------------------------------------------------------------------------------------------------

def train_tile_net(views: Any, uv: Any, labels: Any, seed: int, *, hidden: int, epochs: int, batch: int,
                   learning_rate: float, max_pos_weight: float, device: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """One network of one mesh and seed: 8 inputs -> hidden (ReLU) -> one logit per light, BCE with the label-balance
    positive weight (idea 106's recipe), Adam, minibatches of `batch` (view, tile) rows drawn on the device.

    views (V, 6) float32, uv (T, 2) float32, labels (V, T, L) 0/1 (uint8 or bool). The data stay on the device as views,
    tiles and uint8 labels; a batch gathers its rows there. device: a gpu_train.resolve_device() record (CUDA, or the CPU
    only with NOSP_ALLOW_CPU_TRAIN=1). Returns {"net" (numpy weights), "device", "device_name", "seconds", "rows",
    "steps", "first_loss", "final_loss"}."""
    import torch
    import gpu_train  # type: ignore

    info = dict(device or gpu_train.resolve_device())
    dev = torch.device(info["device"])
    vx_np = np.asarray(views, np.float32).reshape(-1, VIEW_INPUTS)
    uv_np = np.asarray(uv, np.float32).reshape(-1, TILE_INPUTS)
    y_np = np.asarray(labels).astype(np.uint8)
    if y_np.ndim != 3 or y_np.shape[:2] != (vx_np.shape[0], uv_np.shape[0]):
        raise ValueError(f"labels {y_np.shape} are not (views {vx_np.shape[0]}, tiles {uv_np.shape[0]}, lights)")
    n_views, n_tiles, n_out = y_np.shape
    rows = n_views * n_tiles
    with gpu_train.numeric_mode(dev.type):
        gpu_train.train_seed_everything(int(seed))
        net = gpu_train.build_mlp(INPUTS, [int(hidden)], n_out).to(dev)
        vx = torch.from_numpy(vx_np).to(dev)
        tu = torch.from_numpy(uv_np).to(dev)
        y = torch.from_numpy(y_np).to(dev).reshape(rows, n_out)
        pos = y.float().mean(dim=0).clamp(min=1e-6)
        loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=((1.0 - pos) / pos).clamp(max=float(max_pos_weight)))
        opt = torch.optim.Adam(net.parameters(), lr=float(learning_rate))
        gen = torch.Generator(device=dev).manual_seed(int(seed))
        first = final = None
        steps = 0
        t0 = gpu_train.synced_clock(dev.type)
        for _epoch in range(int(epochs)):
            perm = torch.randperm(rows, generator=gen, device=dev)
            for i in range(0, rows, int(batch)):
                idx = perm[i:i + int(batch)]
                x = torch.cat([vx[idx // n_tiles], tu[idx % n_tiles]], dim=1)
                opt.zero_grad(set_to_none=True)
                loss = loss_fn(net(x), y[idx].float())
                loss.backward()
                opt.step()
                steps += 1
                if first is None:
                    first = loss.detach()
                final = loss.detach()
        seconds = gpu_train.synced_clock(dev.type) - t0
        state = {k: v.detach().cpu() for k, v in net.state_dict().items()}
    return {"net": net_from_state_dict(state), "device": info["device"], "device_name": info["device_name"],
            "torch_build": info.get("torch_build", ""), "cpu_fallback": bool(info.get("cpu_fallback", False)),
            "seconds": float(seconds), "rows": int(rows) * int(epochs), "steps": int(steps),
            "first_loss": float(first) if first is not None else float("nan"),
            "final_loss": float(final) if final is not None else float("nan")}


# -- the calibration (idea 140's rules, copied) -----------------------------------------------------------------------------

def choose_logit_threshold(scores: Any, visible: Any, budget: float) -> float:
    """The largest threshold z whose list (pairs with score >= z) drops at most `budget` of the visible pairs. The dropped
    count only grows with z and changes only at a visible score, so the candidates are NEG and the sorted visible scores.
    NEG (keep everything) always qualifies. With no visible pair the largest score is returned."""
    s = np.asarray(scores)
    vis = np.asarray(visible, bool)
    if float(budget) < 0.0:
        raise ValueError("budget must not be negative")
    if s.shape != vis.shape or s.ndim < 1:
        raise ValueError(f"scores {s.shape} and visible {vis.shape} must have one shape")
    sv = np.sort(s[vis].astype(np.float64))
    if sv.size == 0:
        return float(s.max()) if s.size else NEG
    allowed = float(budget) * sv.size
    candidates = np.unique(np.concatenate([[NEG], sv]))
    lo, hi = 0, candidates.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if int(np.searchsorted(sv, candidates[mid], side="left")) <= allowed:
            lo = mid
        else:
            hi = mid - 1
    return float(candidates[lo])


def threshold_text(z: float) -> str:
    """The threshold as the tool's argument: the float32 value written so strtof reads it back exactly."""
    return repr(float(np.float32(min(max(float(z), NEG), POS))))


def dropped_share(scores: Any, visible: Any, z: float) -> float:
    """The share of visible pairs whose score is below z (the holes of the list at threshold z)."""
    s = np.asarray(scores)
    vis = np.asarray(visible, bool)
    total = int(vis.sum())
    return float((s[vis] < float(z)).sum()) / total if total else 0.0


def candidate_share(scores: Any, z: float) -> float:
    """The share of all pairs the network keeps as candidates (score >= z): the pairs the pass still tests exactly."""
    s = np.asarray(scores)
    return float((s >= float(z)).mean()) if s.size else 0.0


# -- the tool's files -------------------------------------------------------------------------------------------------------

COLUMNS = ["view", "arm", "kept_pairs", "lit_tiles", "missed", "extra", "list_hash", "median_ns", "min_ns", "gpu_median_ns",
           "path", "ref_diff"]
PATHS = ("exact", "binned", "oracle", "net")
_TOKEN = re.compile(r"(\w+)=(\S+)")


def read_time_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_lights.csv of the tool: (header, rows). ValueError for other columns, a bad number or an unknown path."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with Path(path).open("r", encoding="utf-8") as fh:
        for line in fh:
            s = line.rstrip("\r\n")
            if s.startswith("#"):
                text = s[1:].strip()
                if text.startswith("renderer=") or text.startswith("vendor="):
                    key, _, value = text.partition("=")
                    header[key] = value
                else:
                    header.update({k: v for k, v in _TOKEN.findall(text)})
            elif s.strip():
                body.append(s)
    if not body or [c.strip() for c in body[0].split(",")] != COLUMNS:
        raise ValueError(f"{path}: the columns are not {','.join(COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for line in body[1:]:
        parts = line.split(",")
        if len(parts) != len(COLUMNS):
            raise ValueError(f"{path}: a row with {len(parts)} fields: {line!r}")
        r = dict(zip(COLUMNS, parts))
        if r["path"] not in PATHS:
            raise ValueError(f"{path}: unknown path {r['path']!r}")
        rows.append({"view": int(r["view"]), "arm": r["arm"], "kept_pairs": int(r["kept_pairs"]),
                     "lit_tiles": int(r["lit_tiles"]), "missed": int(r["missed"]), "extra": int(r["extra"]),
                     "list_hash": int(r["list_hash"], 16), "median_ns": float(r["median_ns"]),
                     "min_ns": float(r["min_ns"]), "gpu_median_ns": float(r["gpu_median_ns"]), "path": r["path"],
                     "ref_diff": int(r["ref_diff"])})
    return header, rows


def header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, inner: int,
                    profile_reps: int, allow_battery: bool = False) -> List[str]:
    """Every header problem except the renderer (checked by the flow): idea 106's checks, the profile setting and GL 4.3."""
    problems = list(Q106.header_problems(header, order_seed=order_seed, warmup=warmup, repeats=repeats, inner=inner,
                                         allow_battery=allow_battery))
    if str(header.get("profile_reps")) != str(int(profile_reps)):
        problems.append(f"profile_reps {header.get('profile_reps')!r}, expected {int(profile_reps)}")
    try:
        version = (int(header.get("gl_major", 0)), int(header.get("gl_minor", 0)))
    except ValueError:
        version = (0, 0)
    if version < (4, 3):
        problems.append(f"GL {version[0]}.{version[1]}: the compute passes need 4.3")
    return problems


def rows_problems(rows: Sequence[Mapping[str, Any]], views: int, arms: Sequence[str]) -> List[str]:
    return list(Q106.rows_problems(rows, views, arms))


def arm_stats(rows: Sequence[Mapping[str, Any]], arm: str, views: int) -> Dict[str, Any]:
    """Per-view arrays of one arm in view order: kept, missed, extra, ref_diff (int64), hash (uint64), median and gpu
    (float64, ns per call), and the path per view (list). ValueError unless the arm has exactly one row per view."""
    by_view: Dict[int, Mapping[str, Any]] = {}
    for r in rows:
        if r["arm"] != arm:
            continue
        v = int(r["view"])
        if v in by_view:
            raise ValueError(f"arm {arm!r} repeats view {v}")
        by_view[v] = r
    if sorted(by_view) != list(range(int(views))):
        raise ValueError(f"arm {arm!r} does not cover views 0..{int(views) - 1}")
    order = range(int(views))
    out: Dict[str, Any] = {name: np.asarray([by_view[v][col] for v in order], np.int64)
                           for name, col in (("kept", "kept_pairs"), ("missed", "missed"), ("extra", "extra"),
                                             ("ref_diff", "ref_diff"))}
    out["hash"] = np.asarray([by_view[v]["list_hash"] for v in order], np.uint64)
    out["median"] = np.asarray([by_view[v]["median_ns"] for v in order], np.float64)
    out["gpu"] = np.asarray([by_view[v]["gpu_median_ns"] for v in order], np.float64)
    out["path"] = [str(by_view[v]["path"]) for v in order]
    return out


SINGLE_COLUMNS = ["arm", "calls", "p50_ns", "p95_ns", "p99_ns", "mean_ns"]
PHASE_COLUMNS = ["view", "arm", "path", "reps", "submit_ns", "single_ns"]


def read_singles(path: Any) -> Dict[str, Dict[str, float]]:
    """PREFIX_singles.csv: per arm, the single-call times (each call followed by glFinish) as p50 / p95 / p99 / mean ns."""
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]
    reader = csv.DictReader(lines)
    if reader.fieldnames != SINGLE_COLUMNS:
        raise ValueError(f"{path}: the columns are not {','.join(SINGLE_COLUMNS)}")
    return {r["arm"]: {c: float(r[c]) for c in SINGLE_COLUMNS[1:]} for r in reader}


def read_phases(path: Any) -> List[Dict[str, Any]]:
    """PREFIX_phases_view.csv: one row per (view, arm) of the profile pass (CPU submission and whole single call, ns)."""
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]
    reader = csv.DictReader(lines)
    if reader.fieldnames != PHASE_COLUMNS:
        raise ValueError(f"{path}: the columns are not {','.join(PHASE_COLUMNS)}")
    return [{"view": int(r["view"]), "arm": r["arm"], "path": r["path"], "reps": int(r["reps"]),
             "submit_ns": float(r["submit_ns"]), "single_ns": float(r["single_ns"])} for r in reader]


def phase_means(phases: Sequence[Mapping[str, Any]], arm: str) -> Dict[str, float]:
    mine = [r for r in phases if r["arm"] == arm]
    return {c: (float(np.mean([r[c] for r in mine])) if mine else float("nan")) for c in ("submit_ns", "single_ns")}


def undecided_problems(nets: Mapping[str, Mapping[str, Any]], exact: Mapping[str, Any]) -> List[str]:
    """The network-must-decide guard of one mesh: a reason per network arm whose list, over the views its network served,
    is the same on every view, or keeps every exact pair on every view, or drops every exact pair on every view."""
    problems: List[str] = []
    exact_kept = np.asarray(exact["kept"], np.int64)
    for name, s in nets.items():
        served = np.asarray([p == "net" for p in s["path"]], bool)
        if not served.any():
            problems.append(f"{name}: the network pass served no held-out view")
            continue
        kept = np.asarray(s["kept"], np.int64)[served]
        want = exact_kept[served]
        hashes = np.asarray(s["hash"], np.uint64)[served]
        if hashes.size > 1 and np.unique(hashes).size == 1:
            problems.append(f"{name}: the same list on all {hashes.size} held-out views it served")
        if (kept == want).all():
            problems.append(f"{name}: keeps every exact pair on every view (the threshold decides nothing)")
        if (kept == 0).all() and (want > 0).any():
            problems.append(f"{name}: drops every exact pair on every view")
    return problems


# -- the estimate stage -----------------------------------------------------------------------------------------------------

def network_rows(*, meshes: int, seeds: int, tiles: int, train_views: int, epochs: int, calibrate_views: int,
                 held_views: int, warmup: int, repeats: int, inner: int, profile_reps: int) -> Dict[str, int]:
    """Network rows (one row = the network evaluated for one tile of one view) of every stage that runs a network."""
    per_view_calls = (int(warmup) + int(repeats)) * int(inner) + int(profile_reps) + 2
    return {"train": int(meshes) * int(seeds) * int(train_views) * int(tiles) * int(epochs),
            "calibrate": int(meshes) * int(seeds) * int(calibrate_views) * int(tiles),
            "time": int(meshes) * int(seeds) * int(held_views) * int(tiles) * per_view_calls}


def scale_seconds(quick_seconds: float, quick_rows: float, full_rows: float) -> float:
    """A linear scale of a quick stage's seconds to the full stage's rows (fixed per-mesh costs scale with it: an over-
    estimate for the fixed part of a larger mesh count, never an under-estimate of the per-row part)."""
    if not (float(quick_rows) > 0.0):
        return float("nan")
    return float(quick_seconds) * float(full_rows) / float(quick_rows)


def stage_estimates(quick_seconds: Mapping[str, float], quick_work: Mapping[str, float],
                    full_work: Mapping[str, float]) -> Dict[str, float]:
    """Seconds per stage of the full run, scaled from the quick run: {stage: seconds}; NaN for a stage the quick run lacks."""
    return {stage: scale_seconds(quick_seconds.get(stage, float("nan")), quick_work.get(stage, 0.0), work)
            for stage, work in full_work.items()}


def over_budget(estimates: Mapping[str, float], minutes: float) -> List[str]:
    return [f"{stage}: about {sec / 60.0:.1f} min, over the {float(minutes):.0f} min budget of a stage"
            for stage, sec in estimates.items() if np.isfinite(sec) and sec > 60.0 * float(minutes)]


# -- the reported numbers ---------------------------------------------------------------------------------------------------

def room(ratio_oracle_vs_baseline: float) -> float:
    """The room left for any method that writes the lists: 1 - oracle / baseline (NaN stays NaN)."""
    return 1.0 - float(ratio_oracle_vs_baseline)


def pooled_share(num: Any, den: Any) -> float:
    d = float(np.sum(np.asarray(den, np.float64)))
    return float(np.sum(np.asarray(num, np.float64))) / d if d > 0.0 else float("nan")


def net_share(paths: Sequence[str]) -> float:
    """The share of views the network pass served (path 'net'; the rest fell back to the exact pass)."""
    return float(np.mean([p == "net" for p in paths])) if len(paths) else float("nan")


def unearned_reasons(single_net: float, single_binned: float, single_exact: float, share: float,
                     share_min: float = NET_SHARE_MIN) -> List[str]:
    """Why a tier's PASS would be unearned: single calls (p50) not faster than both baselines, or too few views served."""
    out: List[str] = []
    best = min(float(single_binned), float(single_exact))
    if not (np.isfinite(single_net) and np.isfinite(best) and single_net < best):
        out.append(f"single calls: the network arm's p50 is {single_net / 1000.0:.2f} us, the faster baseline's "
                   f"{best / 1000.0:.2f} us")
    if not (np.isfinite(share) and share >= float(share_min)):
        out.append(f"the network pass serves {100.0 * share:.1f} % of the held-out views")
    return out


# -- the pins ---------------------------------------------------------------------------------------------------------------

def pin_problems(pins: Mapping[str, str], digest_of: Any) -> Tuple[List[str], List[str]]:
    """(unpinned, broken) for `pins` (path -> sha256); `digest_of(path)` returns the current sha256 or '' when missing."""
    unpinned: List[str] = []
    broken: List[str] = []
    for rel, want in pins.items():
        have = digest_of(rel)
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not have:
            broken.append(f"{rel} is missing")
        elif have != want:
            broken.append(f"{rel} is {have}, pinned {want}")
    return unpinned, broken


def wall_clock() -> float:
    return time.perf_counter()
