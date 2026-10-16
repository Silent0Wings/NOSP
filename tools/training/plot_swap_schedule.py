#!/usr/bin/env python3
"""
Plots for the path segment swap scheduler (tools/training/plot_swap_schedule.py).

    python tools/training/plot_swap_schedule.py DIR [--out DIR/plots]

Reads whatever is present in DIR and writes PNGs (default DIR/plots/):

  timeline_<regime>.png   path timeline per regime from trace_<regime>.csv (written by
                          nosp_swap_scheduler eval), searched in DIR and its
                          subdirectories; first run only (run == 0). One row per
                          policy (oracle, network, greedy, lookup), frames on x, the
                          resident tree as a colored band, stall frames in red.
                          Columns: policy, run, frame, segment, resident_tree, cost,
                          stall (0/1).
  cost_heatmap.png        cross-cost heat map from cost_matrix.nospscm, columns
                          ordered by bucket group (bucket.nospswb), value
                          d(i, s) = c[i, s] / c[s, s] - 1; medoid rows marked.
  regret_vs_lambda.png    oracle reduction vs the best single bucket tree and vs
                          the whole-path tree, per regime, from gate1.json. Expected
                          shape: {"cells": [{"regime", "lambda", "sum_oracle_J",
                          "sum_best_single_J", "sum_whole_path_J", ...}, ...]}.

A panel whose inputs are missing (or whose file does not match the expected
layout) is skipped with a printed note; the script exits 0 unless DIR is missing.
The 3D path trail is not produced here (it belongs to the raylib replay visual).

Layouts (little-endian): .nospscm per include/nosp/spatial/SegmentCostMatrix.hpp,
.nospswb per include/nosp/spatial/SwapBucket.hpp. Both end in a CRC32 (zlib)
that is checked before any value is used.
"""
from __future__ import annotations

import argparse
import csv
import json
import struct
import sys
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

NSCM_MAGIC = b"NOSPSCM\x00"
NSWB_MAGIC = b"NOSPSWB\x00"
PROV_BYTES = 144
ENTRY_BYTES = 32
POLICIES = ("oracle", "network", "greedy", "lookup")
WHOLE_PATH_MEDOID = 0xFFFFFFFF


class LayoutError(ValueError):
    """A file that does not match its documented layout or fails its CRC."""


def _check_crc(data: bytes, what: str) -> None:
    stored = struct.unpack_from("<I", data, len(data) - 4)[0]
    crc = zlib.crc32(data[:-4]) & 0xFFFFFFFF
    if crc != stored:
        raise LayoutError(f"{what}: CRC mismatch")


def read_cost_matrix(path: Path) -> Tuple[int, np.ndarray]:
    """Returns (N, c) with c[i, s] row-major [tree i][segment s]."""
    data = path.read_bytes()
    if len(data) < 176 + 4 or data[:8] != NSCM_MAGIC:
        raise LayoutError(f"{path}: not a .nospscm file")
    version, n = struct.unpack_from("<II", data, 8)
    if version != 1:
        raise LayoutError(f"{path}: version {version}")
    if len(data) != 176 + 8 * n * n + 4:
        raise LayoutError(f"{path}: size {len(data)} does not match N={n}")
    _check_crc(data, str(path))
    c = np.frombuffer(data, dtype="<f8", count=n * n, offset=176).reshape(n, n).copy()
    return int(n), c


def read_bucket(path: Path) -> Dict[str, object]:
    """Returns k, n, medoid candidate per schedulable tree, group per segment, and cost (k+1, n)."""
    data = path.read_bytes()
    if len(data) < 168 + 4 or data[:8] != NSWB_MAGIC:
        raise LayoutError(f"{path}: not a .nospswb file")
    version, k, n = struct.unpack_from("<III", data, 8)
    if version != 1:
        raise LayoutError(f"{path}: version {version}")
    entries_at = 168
    group_at = entries_at + ENTRY_BYTES * (k + 1)
    cost_at = group_at + 4 * n
    header_crc_at = cost_at + 8 * (k + 1) * n
    if header_crc_at + 4 > len(data):
        raise LayoutError(f"{path}: truncated header block")
    stored = struct.unpack_from("<I", data, header_crc_at)[0]
    if zlib.crc32(data[:header_crc_at]) & 0xFFFFFFFF != stored:
        raise LayoutError(f"{path}: header CRC mismatch")
    medoids = []
    for e in range(k + 1):
        seg, _flags = struct.unpack_from("<II", data, entries_at + ENTRY_BYTES * e)
        medoids.append(None if seg == WHOLE_PATH_MEDOID else int(seg))
    group = np.frombuffer(data, dtype="<u4", count=n, offset=group_at).astype(np.int64).copy()
    cost = np.frombuffer(data, dtype="<f8", count=(k + 1) * n, offset=cost_at).reshape(k + 1, n).copy()
    return {"k": int(k), "n": int(n), "medoids": medoids, "group": group, "cost": cost}


def read_eval_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def plot_timeline(rows: List[Dict[str, str]], regime: str, out: Path, k: int) -> None:
    """One band row per policy; color = resident tree; red x = stall frame."""
    present = [p for p in POLICIES if any(r.get("policy") == p for r in rows)]
    if not present:
        print(f"[plot] timeline_{regime}: no policy rows; skipped")
        return
    cmap = plt.get_cmap("tab10")
    fig, ax = plt.subplots(figsize=(10, 0.6 * len(present) + 1.5))
    for y, policy in enumerate(present):
        pr = [r for r in rows if r.get("policy") == policy]
        pr.sort(key=lambda r: int(r["frame"]))
        frames = np.array([int(r["frame"]) for r in pr])
        trees = np.array([int(r["resident_tree"]) for r in pr])
        stalls = np.array([int(r.get("stall", "0") or 0) for r in pr], dtype=bool)
        for t in range(k):
            mask = trees == t
            if mask.any():
                ax.scatter(frames[mask], np.full(mask.sum(), y), marker="s", s=6,
                           color=cmap(t % 10), linewidths=0)
        if stalls.any():
            ax.scatter(frames[stalls], np.full(stalls.sum(), y), marker="x", s=12, color="red", linewidths=0.8)
    ax.set_yticks(range(len(present)))
    ax.set_yticklabels(present)
    ax.set_xlabel("frame")
    ax.set_title(f"Resident tree per frame ({regime}); red x = stall frame")
    handles = [plt.Line2D([0], [0], marker="s", color="w", markerfacecolor=cmap(t % 10), markersize=8,
                          label=f"tree {t}") for t in range(k)]
    ax.legend(handles=handles, loc="upper right", fontsize=7, ncol=k)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    print(f"[plot] wrote {out}")


def plot_cost_heatmap(n: int, c: np.ndarray, bucket: Dict[str, object], out: Path) -> None:
    group = bucket["group"]
    medoids = bucket["medoids"]
    diag = np.diag(c).copy()
    diag[diag == 0.0] = np.nan
    rel = c / diag[None, :] - 1.0  # d(i, s) = c[i, s] / c[s, s] - 1 (asymmetric dissimilarity)
    order = np.argsort(group, kind="stable")
    mat = rel[:, order]
    vmax = float(np.nanpercentile(mat, 99)) if np.isfinite(mat).any() else 1.0
    vmax = max(vmax, 1e-9)
    fig, ax = plt.subplots(figsize=(10, 6))
    im = ax.imshow(mat, aspect="auto", cmap="magma", vmin=0.0, vmax=vmax, interpolation="nearest")
    boundaries = np.flatnonzero(np.diff(group[order])) + 0.5
    for b in boundaries:
        ax.axvline(b, color="white", linewidth=0.6)
    for kk, med in enumerate(medoids[:-1]):
        if med is not None and 0 <= med < n:
            ax.axhline(med, color="cyan", linewidth=0.6, linestyle="--")
            ax.text(-0.5, med, f"k{kk}", color="cyan", fontsize=7, va="center", ha="right")
    ax.set_xlabel("segment (ordered by bucket group)")
    ax.set_ylabel("candidate tree i")
    ax.set_title("Cross-cost d(i, s) = c[i,s]/c[s,s] - 1; white = group boundary, cyan = medoid")
    fig.colorbar(im, ax=ax, label="relative extra cost (clipped at p99)")
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    print(f"[plot] wrote {out}")


def plot_regret_vs_lambda(gate: Dict[str, object], out: Path) -> None:
    # gate1.json as `nosp_swap_scheduler gate1` writes it: one "cells" row per
    # (regime, lambda) with pooled sums sum_oracle_J / sum_best_single_J / sum_whole_path_J.
    cells = gate.get("cells")
    if not isinstance(cells, list) or not cells:
        print("[plot] regret_vs_lambda: gate1.json has no 'cells' list; skipped")
        return
    keys = {"regime", "lambda", "sum_oracle_J", "sum_best_single_J", "sum_whole_path_J"}
    if not all(isinstance(r, dict) and keys <= set(r) for r in cells):
        print("[plot] regret_vs_lambda: gate1.json cells lack the expected keys; skipped")
        return
    fig, ax = plt.subplots(figsize=(8, 5))
    regimes = sorted({str(r["regime"]) for r in cells})
    for i, regime in enumerate(regimes):
        rows = sorted((r for r in cells if str(r["regime"]) == regime), key=lambda r: float(r["lambda"]))
        lam = np.array([float(r["lambda"]) for r in rows])
        oj = np.array([float(r["sum_oracle_J"]) for r in rows])
        bs = np.array([float(r["sum_best_single_J"]) for r in rows])
        wp = np.array([float(r["sum_whole_path_J"]) for r in rows])
        with np.errstate(divide="ignore", invalid="ignore"):
            red_bs = 100.0 * (bs - oj) / bs
            red_wp = 100.0 * (wp - oj) / wp
        ax.plot(lam, red_bs, marker="o", color=f"C{i}", label=f"{regime}: vs best single tree")
        ax.plot(lam, red_wp, marker="s", linestyle="--", color=f"C{i}", label=f"{regime}: vs whole-path tree")
    ax.axhline(1.0, color="grey", linewidth=0.8, linestyle=":")
    ax.set_xscale("symlog")  # the sweep includes lambda = 0 (free swaps)
    ax.set_xlabel("lambda (swap cost weight)")
    ax.set_ylabel("oracle J reduction (%)")
    ax.set_title("Oracle reduction vs lambda per regime (dotted line = 1 % Gate 1 threshold)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    print(f"[plot] wrote {out}")


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="plot_swap_schedule", description=__doc__.split("\n\n")[0])
    p.add_argument("dir", help="swap scheduler output directory")
    p.add_argument("--out", default=None, help="PNG directory (default DIR/plots)")
    args = p.parse_args(argv)
    root = Path(args.dir)
    if not root.is_dir():
        print(f"[plot] {root} is not a directory", file=sys.stderr)
        return 2
    out_dir = Path(args.out) if args.out else root / "plots"
    out_dir.mkdir(parents=True, exist_ok=True)

    k = 5
    bucket_path = root / "bucket.nospswb"
    bucket = None
    if bucket_path.is_file():
        try:
            bucket = read_bucket(bucket_path)
            k = int(bucket["k"])
        except (LayoutError, struct.error, ValueError) as exc:
            print(f"[plot] bucket.nospswb unreadable: {exc}; bucket-dependent panels skipped")
    else:
        print("[plot] bucket.nospswb missing; heat map skipped")

    cm_path = root / "cost_matrix.nospscm"
    if cm_path.is_file():
        try:
            n, c = read_cost_matrix(cm_path)
            if bucket is not None and int(bucket["n"]) == n:
                plot_cost_heatmap(n, c, bucket, out_dir / "cost_heatmap.png")
            else:
                print("[plot] cost_heatmap: bucket missing or its N differs from the cost matrix; skipped")
        except (LayoutError, struct.error, ValueError) as exc:
            print(f"[plot] cost_matrix.nospscm unreadable: {exc}; heat map skipped")
    else:
        print("[plot] cost_matrix.nospscm missing; heat map skipped")

    # trace_<regime>.csv (nosp_swap_scheduler eval): one row per replayed frame; the
    # timeline shows the first run (run == 0) of every policy found in DIR and its subdirs.
    traces = sorted(root.rglob("trace_*.csv"))
    if not traces:
        print("[plot] no trace_<regime>.csv; timeline panels skipped")
    by_regime: Dict[str, List[Dict[str, str]]] = {}
    for tr in traces:
        regime = tr.stem[len("trace_"):]
        by_regime.setdefault(regime, []).extend(r for r in read_eval_csv(tr) if r.get("run") == "0")
    for regime, rows in sorted(by_regime.items()):
        plot_timeline(rows, regime, out_dir / f"timeline_{regime}.png", k)

    gate_path = root / "gate1.json"
    if gate_path.is_file():
        try:
            gate = json.loads(gate_path.read_text(encoding="utf-8"))
            plot_regret_vs_lambda(gate, out_dir / "regret_vs_lambda.png")
        except (ValueError, TypeError) as exc:
            print(f"[plot] gate1.json unreadable: {exc}; regret panel skipped")
    else:
        print("[plot] gate1.json missing; regret panel skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
