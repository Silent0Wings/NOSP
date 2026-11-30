"""Idea 231 -- pure helpers for the one-network arm of the onion cache (numpy only; no GPU, no tool, no files except
write_net and read_net).

  NET_MAGIC, NET_VERSION, NET_INPUTS  the constants of the net.bin file (plan 3.3)
  param_count                        the parameter count of plan 2.D (137,857 for 64, 32 and 4096 cells)
  forward                            the forward pass with the arithmetic of plan 3.3 (float32)
  write_net, read_net                the net.bin file of plan 3.3 (little endian; write returns the sha256)

A net dict has the keys cells, h1, h2, mean, std, w1, b1, w2, b2, w3, b3 (plan 3.8). Weights are stored as (out, in):
w1 (h1, 8), b1 (h1,), w2 (h2, h1), b2 (h2,), w3 (cells + 1, h2), b3 (cells + 1,). The last output is the level
(log10 of the stop level); the first `cells` outputs are the mask logits.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np

NET_MAGIC = 2312
NET_VERSION = 1
NET_INPUTS = 8
NET_HEAD_WORDS = 8
MAX_CELLS = 4096


def param_count(h1: int, h2: int, n_out: int) -> int:
    """The number of trained parameters: weights and biases of the three layers (the mean and deviation of the inputs
    are stored but not trained, so they are not counted). 64, 32 and 4097 outputs give 137,857."""
    h1, h2, n_out = int(h1), int(h2), int(n_out)
    if min(h1, h2, n_out) < 1:
        raise ValueError("the layer sizes must be 1 or more")
    return (NET_INPUTS * h1 + h1) + (h1 * h2 + h2) + (h2 * n_out + n_out)


def _shapes(net: Dict[str, Any]) -> Tuple[int, int, int]:
    """(cells, h1, h2) of a net dict after checking every array shape against the plan 3.3 layout."""
    cells = int(net["cells"])
    if not 1 <= cells <= MAX_CELLS:
        raise ValueError(f"cells must be 1..{MAX_CELLS}: {cells}")
    w1 = np.asarray(net["w1"])
    h1 = int(w1.shape[0]) if w1.ndim == 2 else -1
    if w1.shape != (h1, NET_INPUTS) or h1 < 1:
        raise ValueError(f"w1 must be (h1, {NET_INPUTS}): {w1.shape}")
    w2 = np.asarray(net["w2"])
    h2 = int(w2.shape[0]) if w2.ndim == 2 else -1
    if w2.shape != (h2, h1) or h2 < 1:
        raise ValueError(f"w2 must be (h2, h1): {w2.shape}")
    if np.asarray(net["b1"]).shape != (h1,) or np.asarray(net["b2"]).shape != (h2,):
        raise ValueError("b1 must be (h1,) and b2 (h2,)")
    if np.asarray(net["w3"]).shape != (cells + 1, h2) or np.asarray(net["b3"]).shape != (cells + 1,):
        raise ValueError("w3 must be (cells + 1, h2) and b3 (cells + 1,)")
    if np.asarray(net["mean"]).shape != (NET_INPUTS,) or np.asarray(net["std"]).shape != (NET_INPUTS,):
        raise ValueError(f"mean and std must be ({NET_INPUTS},)")
    return cells, h1, h2


def forward(net: Dict[str, Any], x: Any) -> np.ndarray:
    """The forward pass (plan 3.3): x[k] = (f[k] - mean[k]) / std[k]; ReLU after the first and the second layer; the
    outputs are the last layer, cells mask logits then the level. Input (8,) gives (cells + 1,); (rows, 8) gives
    (rows, cells + 1). float32 throughout."""
    _shapes(net)
    a = np.asarray(x, dtype=np.float32)
    single = a.ndim == 1
    if a.shape[-1] != NET_INPUTS:
        raise ValueError(f"the net takes {NET_INPUTS} features: {a.shape[-1]}")
    rows = a.reshape(-1, NET_INPUTS)
    mean = np.asarray(net["mean"], dtype=np.float32).reshape(NET_INPUTS)
    std = np.asarray(net["std"], dtype=np.float32).reshape(NET_INPUTS)
    z = (rows - mean) / std
    w1 = np.asarray(net["w1"], dtype=np.float32)
    w2 = np.asarray(net["w2"], dtype=np.float32)
    w3 = np.asarray(net["w3"], dtype=np.float32)
    h1 = np.maximum(z @ w1.T + np.asarray(net["b1"], dtype=np.float32), np.float32(0.0))
    h2 = np.maximum(h1 @ w2.T + np.asarray(net["b2"], dtype=np.float32), np.float32(0.0))
    out = (h2 @ w3.T + np.asarray(net["b3"], dtype=np.float32)).astype(np.float32)
    return out[0] if single else out.reshape(a.shape[:-1] + (out.shape[1],))


def _net_bytes(net: Dict[str, Any]) -> bytes:
    """The net.bin bytes (plan 3.3): the head, mean, std, then each layer row major, one row per output."""
    cells, h1, h2 = _shapes(net)
    mean = np.asarray(net["mean"], dtype=np.float32).reshape(NET_INPUTS)
    std = np.asarray(net["std"], dtype=np.float32).reshape(NET_INPUTS)
    if not np.all(np.isfinite(std)) or np.any(std <= 0.0):
        raise ValueError("every std must be finite and above 0")
    arrays = [mean, std]
    for name in ("w1", "b1", "w2", "b2", "w3", "b3"):
        arrays.append(np.asarray(net[name], dtype=np.float32))
    if any(not np.all(np.isfinite(a)) for a in arrays):
        raise ValueError("every value of the net must be finite")
    head = np.array([NET_MAGIC, NET_VERSION, NET_INPUTS, h1, h2, cells + 1, cells, 0], dtype="<i4")
    parts = [head] + [np.ascontiguousarray(a, dtype="<f4") for a in arrays]
    return b"".join(p.tobytes() for p in parts)


def write_net(path: Any, net: Dict[str, Any]) -> str:
    """Write net.bin (plan 3.3) and return its sha256 (hex)."""
    data = _net_bytes(net)
    Path(path).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _take(buf: bytes, pos: int, count: int) -> Tuple[np.ndarray, int]:
    """The next count float32 values of buf at pos, and the new position."""
    count = int(count)
    nbytes = 4 * count
    if pos + nbytes > len(buf):
        raise ValueError("the file is shorter than its head says")
    if count == 0:
        return np.zeros(0, dtype="<f4"), pos
    return np.frombuffer(buf, dtype="<f4", count=count, offset=pos).copy(), pos + nbytes


def read_net(path: Any, cells: Optional[int] = None) -> Dict[str, Any]:
    """Read net.bin written by write_net. Refuses a wrong magic, version, input count, a size that does not match the
    head, a cell count other than `cells` when given, a std that is not above 0, and a value that is not finite."""
    buf = Path(path).read_bytes()
    if len(buf) < 4 * NET_HEAD_WORDS:
        raise ValueError("the file is shorter than its head")
    head = np.frombuffer(buf, dtype="<i4", count=NET_HEAD_WORDS, offset=0).copy()
    if int(head[0]) != NET_MAGIC or int(head[1]) != NET_VERSION or int(head[2]) != NET_INPUTS:
        raise ValueError("not a net file of this version")
    h1, h2, n_out, n_cells = int(head[3]), int(head[4]), int(head[5]), int(head[6])
    if not 1 <= n_cells <= MAX_CELLS or n_out != n_cells + 1 or h1 < 1 or h2 < 1:
        raise ValueError("the net head holds a size out of range")
    if cells is not None and int(cells) != n_cells:
        raise ValueError(f"the net has {n_cells} cells, not {int(cells)}")
    expected = 4 * NET_HEAD_WORDS + 4 * (2 * NET_INPUTS + h1 * NET_INPUTS + h1 + h2 * h1 + h2 + n_out * h2 + n_out)
    if len(buf) != expected:
        raise ValueError("the file size does not match its head")
    pos = 4 * NET_HEAD_WORDS
    mean, pos = _take(buf, pos, NET_INPUTS)
    std, pos = _take(buf, pos, NET_INPUTS)
    w1, pos = _take(buf, pos, h1 * NET_INPUTS)
    b1, pos = _take(buf, pos, h1)
    w2, pos = _take(buf, pos, h2 * h1)
    b2, pos = _take(buf, pos, h2)
    w3, pos = _take(buf, pos, n_out * h2)
    b3, pos = _take(buf, pos, n_out)
    if pos != len(buf):
        raise ValueError("the file is longer than its head says")
    if not np.all(np.isfinite(std)) or np.any(std <= 0.0):
        raise ValueError("every std must be finite and above 0")
    for arr in (mean, w1, b1, w2, b2, w3, b3):
        if not np.all(np.isfinite(arr)):
            raise ValueError("a net value is not finite")
    return {"cells": n_cells, "h1": h1, "h2": h2, "mean": mean, "std": std,
            "w1": w1.reshape(h1, NET_INPUTS), "b1": b1, "w2": w2.reshape(h2, h1), "b2": b2,
            "w3": w3.reshape(n_out, h2), "b3": b3}
