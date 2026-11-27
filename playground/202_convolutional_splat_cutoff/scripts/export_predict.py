"""Idea 202 export, prediction CSVs and inference timing helpers.

Top level imports numpy and the standard library only. torch and onnxruntime are imported inside the functions that
need them, so the pure parts can be tested without them.

  export_onnx        the trained head to ONNX: input "features" (batch, 30), output "cells" (batch, 2, 8, 8), dynamic batch
  torch_cells        the same head run by torch on CPU (for the parity check only)
  run_batch1         ONNX Runtime, one view per call
  parity_max_abs     largest absolute difference between torch and ONNX Runtime outputs
  write_prediction_csv  the evaluator's columns: view_id, t_scalar_pred, t_grid_pred_00 .. t_grid_pred_63
  time_us, pct_stats, timed_whole, batched_stats: timing with warm-up excluded; each timing is repeated and the median
                     over the repeats is kept
  cuda_available     torch sees a CUDA device (the GPU rows are torch on CUDA; ONNX Runtime CUDA is an optional extra)
  torch_cuda_net     the trained head on the CUDA device (inference only)
  time_torch_cuda    GPU rows: torch on CUDA, torch.cuda.synchronize() around each timed call, batch 1 and batched
  gpu_session        an ONNX Runtime session on the CUDA provider, or None when it is not installed (optional extra row)
  fine_ks, own_k_rule  the own k rule (calibration views only, fixed before any run)
  check_disjoint     the four index sets (train, selection, calibration, test) must not share a view
"""
from __future__ import annotations

import csv
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

INPUT = "features"
OUTPUT = "cells"
GRID_CELLS = 64
GRID_SIDE = 8


def write_prediction_csv(path: Path, view_id: Sequence[int], t_scalar: Sequence[float],
                         t_grid: Optional[np.ndarray] = None) -> None:
    """One row per view in the evaluator's format (9 significant digits, as idea 185 writes it). Without t_grid only the
    scalar column is written (the evaluator reads pred_scalar for those arms)."""
    n = len(view_id)
    header = ["view_id", "t_scalar_pred"]
    if t_grid is not None:
        g = np.asarray(t_grid, dtype=np.float64)
        if g.shape != (n, GRID_CELLS):
            raise ValueError(f"t_grid must be ({n}, {GRID_CELLS}), got {g.shape}")
        header += [f"t_grid_pred_{i:02d}" for i in range(GRID_CELLS)]
    with Path(path).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for k in range(n):
            row = [int(view_id[k]), f"{float(t_scalar[k]):.9g}"]
            if t_grid is not None:
                row += [f"{float(v):.9g}" for v in g[k]]
            w.writerow(row)


def split_cells(out: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(N, 2, 8, 8) -> cutoff (N, 64) and margin (N, 64), row-major cells, float64."""
    a = np.asarray(out, dtype=np.float64)
    n = a.shape[0]
    return a[:, 0].reshape(n, GRID_CELLS), a[:, 1].reshape(n, GRID_CELLS)


def arm_grid(cutoff: np.ndarray, margin: np.ndarray, k: float) -> np.ndarray:
    """Final cutoff of one arm: clip(cutoff + k * margin, 0, 1), per cell. k is a multiplier and must be finite, >= 0."""
    kk = float(k)
    if not np.isfinite(kk) or kk < 0.0:
        raise ValueError(f"multiplier k must be a finite number >= 0, got {k}")
    return np.clip(np.asarray(cutoff, dtype=np.float64) + kk * np.asarray(margin, dtype=np.float64), 0.0, 1.0)


def _load_net(weights: Path, cfg: Dict[str, Any], n_in: int):
    import torch
    import conv_model as CM

    net = CM.ConvCutoffHead(n_in=n_in, stem_hidden=int(cfg["stem_hidden"]), base=int(cfg["base_channels"]),
                            mid=int(cfg["mid_channels"]), last=int(cfg["last_channels"]))
    net.load_state_dict(torch.load(str(weights), map_location="cpu"))
    net.eval()
    return net


def export_onnx(weights: Path, cfg: Dict[str, Any], path: Path, n_in: int = 30) -> None:
    """Trained weights (CPU) to ONNX. Dynamic batch axis; opset 17; the legacy exporter (as idea 185)."""
    import torch

    net = _load_net(Path(weights), cfg, n_in)
    dummy = torch.zeros((1, n_in), dtype=torch.float32)
    torch.onnx.export(net, (dummy,), str(path), input_names=[INPUT], output_names=[OUTPUT],
                      dynamic_axes={INPUT: {0: "batch"}, OUTPUT: {0: "batch"}}, opset_version=17, dynamo=False)


def torch_cells(weights: Path, cfg: Dict[str, Any], feats: np.ndarray, n_in: int = 30) -> np.ndarray:
    import torch

    net = _load_net(Path(weights), cfg, n_in)
    with torch.no_grad():
        y = net(torch.from_numpy(np.ascontiguousarray(feats, dtype=np.float32)))
    return y.numpy().astype(np.float64)


def session(path: Path, providers: Sequence[str]):
    import onnxruntime as ort

    return ort.InferenceSession(str(path), providers=list(providers))


def cuda_available() -> bool:
    """True when torch sees a CUDA device. Used to stop the run at the source stage, before any work."""
    try:
        import torch
    except ImportError:
        return False
    return bool(torch.cuda.is_available())


def torch_cuda_net(weights: Path, cfg: Dict[str, Any], n_in: int = 30):
    """The trained head on the CUDA device, eval mode, inference only."""
    return _load_net(Path(weights), cfg, n_in).to("cuda")


def _sync_timed(fn: Callable[[], Any]) -> float:
    """Wall time of fn in microseconds, with torch.cuda.synchronize() before and after, so queued GPU work is counted."""
    import torch

    torch.cuda.synchronize()
    t0 = time.perf_counter_ns()
    fn()
    torch.cuda.synchronize()
    return (time.perf_counter_ns() - t0) / 1000.0


def time_torch_cuda(net, feats: np.ndarray, warmup: int, passes: int, reps: int = 5) -> Dict[str, Any]:
    """GPU rows: the head on CUDA, transfers included (inputs to the device, outputs back to the host). Warm-up calls are
    not timed. Batch 1: one view per call, each call timed, median over `passes` repeats. Batched: all views in one call,
    per view, median over `reps` calls after one warm-up call."""
    import torch

    feats = np.ascontiguousarray(feats, dtype=np.float32)

    def one(k: int) -> None:
        x = torch.from_numpy(feats[k:k + 1]).to("cuda")
        with torch.no_grad():
            y = net(x)
        y.cpu()

    def whole() -> float:
        def body() -> None:
            x = torch.from_numpy(feats).to("cuda")
            with torch.no_grad():
                y = net(x)
            y.cpu()
        return _sync_timed(body)

    batch1 = pct_stats(time_us(lambda k: _sync_timed(lambda: one(k)), range(feats.shape[0]), warmup, passes), passes)
    batched = batched_stats(whole, int(feats.shape[0]), reps)
    return {"method": f"torch {torch.__version__} on cuda (torch.cuda.synchronize around each timed call; "
                      "transfers included)", "batch1": batch1, "batched": batched}


def gpu_session(path: Path):
    """Optional extra row: an ONNX Runtime session on CUDA, or None when the provider is not installed (or did not load).
    Its absence is reported, never an error."""
    import onnxruntime as ort

    if "CUDAExecutionProvider" not in ort.get_available_providers():
        return None
    sess = ort.InferenceSession(str(path), providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    if "CUDAExecutionProvider" not in sess.get_providers():
        return None
    return sess


def run_batch1(sess, feats: np.ndarray) -> np.ndarray:
    rows = [sess.run([OUTPUT], {INPUT: feats[i:i + 1]})[0][0] for i in range(feats.shape[0])]
    return np.asarray(rows, dtype=np.float64)


def parity_max_abs(torch_out: np.ndarray, ort_out: np.ndarray) -> float:
    a = np.asarray(torch_out, dtype=np.float64)
    b = np.asarray(ort_out, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError(f"shapes differ: {a.shape} vs {b.shape}")
    return float(np.max(np.abs(a - b)))


def time_us(fn: Callable[[int], Any], items: Iterable[int], warmup: int, passes: int) -> List[float]:
    """Per-item wall time in microseconds. The first `warmup` items are a warm-up and not timed. The whole list is then
    timed `passes` times; each item keeps the median over the passes."""
    seq = [int(i) for i in items]
    for i in seq[:max(0, int(warmup))]:
        fn(i)
    rows: List[List[float]] = []
    for _ in range(int(passes)):
        row: List[float] = []
        for i in seq:
            t0 = time.perf_counter_ns()
            fn(i)
            row.append((time.perf_counter_ns() - t0) / 1000.0)
        rows.append(row)
    return [float(v) for v in np.median(np.asarray(rows, dtype=np.float64), axis=0)]


def pct_stats(us: Sequence[float], passes: int) -> Dict[str, Any]:
    a = np.asarray(us, dtype=np.float64)
    return {"poses": int(a.size), "passes": int(passes), "p50_us": float(np.percentile(a, 50)),
            "p95_us": float(np.percentile(a, 95)), "mean_us": float(a.mean())}


def timed_whole(fn: Callable[[], Any]) -> float:
    t0 = time.perf_counter_ns()
    fn()
    return (time.perf_counter_ns() - t0) / 1000.0


def batched_stats(whole: Callable[[], float], n: int, reps: int = 5) -> Dict[str, Any]:
    """One call over all n views, timed `reps` times after one warm-up call; per view, in microseconds."""
    whole()
    per = np.asarray([whole() for _ in range(int(reps))], dtype=np.float64) / float(n)
    return {"views": int(n), "reps": int(reps), "per_view_p50_us": float(np.median(per)),
            "per_view_min_us": float(per.min())}


def fine_ks(lo: float, hi: float, step: float) -> List[float]:
    """The own-k grid lo, lo + step, ..., hi (both ends included), rounded to 6 decimals."""
    if not (step > 0.0 and hi >= lo >= 0.0):
        raise ValueError(f"bad k grid: lo {lo}, hi {hi}, step {step}")
    n = int(round((hi - lo) / step))
    return [round(lo + i * step, 6) for i in range(n + 1)]


def own_k_rule(cut: np.ndarray, mar: np.ndarray, target: np.ndarray, ks: Sequence[float],
               share: float) -> Dict[str, Any]:
    """The own k: the smallest k in `ks` for which at least `share` of the views have every cell covered, i.e.
    cutoff + k * margin >= target for all 64 cells. Inputs are the CALIBRATION views only (the caller passes them).
    Returns {"own_k": k or None, "share_covered": fraction at own_k (or at the largest k when None), "table": [[k, frac]]}.
    """
    c = np.asarray(cut, dtype=np.float64)
    m = np.asarray(mar, dtype=np.float64)
    t = np.asarray(target, dtype=np.float64)
    if not (c.shape == m.shape == t.shape) or c.ndim != 2:
        raise ValueError(f"cut, margin and target must share one (views, cells) shape, got {c.shape}, {m.shape}, {t.shape}")
    if c.shape[0] == 0:
        raise ValueError("no calibration views")
    table: List[List[float]] = []
    found: Optional[float] = None
    frac_at = 0.0
    for k in sorted(float(v) for v in ks):
        covered = np.all(c + k * m >= t - 1e-12, axis=1)
        frac = float(np.mean(covered))
        table.append([k, frac])
        if found is None and frac >= float(share) - 1e-12:
            found = k
            frac_at = frac
            break
    if found is None and table:
        frac_at = table[-1][1]
    return {"own_k": found, "share_covered": frac_at, "share_required": float(share), "table": table}


def check_disjoint(named: Dict[str, Sequence[int]]) -> List[str]:
    """Problems for index sets that must be pairwise disjoint (train, selection, calibration, test). Empty list when fine."""
    names = list(named)
    problems: List[str] = []
    sets = {k: set(int(v) for v in named[k]) for k in names}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            common = sets[a] & sets[b]
            if common:
                problems.append(f"{a} and {b} share {len(common)} view(s), for example {min(common)}")
    return problems
