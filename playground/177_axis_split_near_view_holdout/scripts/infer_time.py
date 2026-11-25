"""
Idea 177: the deployed model on the CPU. Picks for scoring, and the inference timing.

Where inference runs (owner's rule: inference runs where its answer is used): the answer is one split plane for
the CPU tree builder and the network is small, so the ONNX file runs on the CPU with ONNX Runtime, one thread.
This is declared in configs/near_view.json ("cpu_network_work"). Training is never here: it is GPU only
(train_near_view.py).

  picks      model_rows(): the exported graph on a batch of test poses -> (view, axis, t) rows. Only picks leave;
             the cost of a pick is measured by nosp_pred_eval.
  timing     time_single_calls(): one view per call, as the builder would ask; median and 99th percentile over
             `calls` calls after a warm-up. Run alone by the flow (its own stage, nothing else running in it).
             No speed claim is made from it: it is the number a later timing idea must add.

  python infer_time.py --onnx M.onnx --poses poses.npy --calls 10000 --warmup 500 --out timing.json
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

INPUT_NAME = "camera_pose"
AXIS_OUTPUT, OFFSET_OUTPUT = "axis_logits", "split_offset"
AXIS_FAMILY = 0


def open_session(onnx_path: Path):
    """One CPU thread: the builder's own thread asks for the split, and one thread keeps the timing steady."""
    import onnxruntime as ort  # imported here so a missing runtime is the caller's INCOMPLETE

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(onnx_path), options, providers=["CPUExecutionProvider"])


def decode_rows(outputs: Dict[str, np.ndarray], view_ids: Sequence[int]) -> List[List[float]]:
    """Graph outputs -> root rows (viewId, family 0, axis, t, 0, 0): the largest axis logit and the offset head."""
    logits = np.asarray(outputs[AXIS_OUTPUT], np.float64)
    offsets = np.asarray(outputs[OFFSET_OUTPUT], np.float64).reshape(-1)
    if logits.shape != (len(view_ids), 3) or len(offsets) != len(view_ids):
        raise ValueError(f"outputs {logits.shape} and {offsets.shape} for {len(view_ids)} views")
    if not (np.isfinite(logits).all() and np.isfinite(offsets).all()):
        raise ValueError("the model returned a non-finite value")
    axes = logits.argmax(axis=1)
    return [[int(v), AXIS_FAMILY, int(a), float(min(max(t, 0.0), 1.0)), 0.0, 0.0]
            for v, a, t in zip(view_ids, axes, offsets)]


def time_single_calls(onnx_path: Path, poses: np.ndarray, calls: int, warmup: int) -> Dict[str, Any]:
    """Seconds per single-view call, measured with perf_counter around session.run only."""
    poses = np.ascontiguousarray(np.asarray(poses, np.float32))
    if poses.ndim != 2 or poses.shape[1] != 7 or not len(poses):
        raise ValueError(f"poses must be (N, 7), got {poses.shape}")
    if calls < 1 or warmup < 0:
        raise ValueError(f"calls {calls} and warmup {warmup}")
    session = open_session(onnx_path)
    names = [AXIS_OUTPUT, OFFSET_OUTPUT]
    singles = [poses[i:i + 1] for i in range(len(poses))]
    for i in range(warmup):
        session.run(names, {INPUT_NAME: singles[i % len(singles)]})
    seconds = np.empty(calls, np.float64)
    clock = time.perf_counter
    for i in range(calls):
        one = singles[i % len(singles)]
        t0 = clock()
        session.run(names, {INPUT_NAME: one})
        seconds[i] = clock() - t0
    ms = seconds * 1000.0
    return {"onnx": str(onnx_path), "device": "cpu", "provider": "CPUExecutionProvider", "threads": 1,
            "calls": int(calls), "warmup": int(warmup), "distinct_poses": int(len(poses)),
            "median_ms": float(np.median(ms)), "p99_ms": float(np.percentile(ms, 99)),
            "mean_ms": float(ms.mean()), "max_ms": float(ms.max())}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 177: CPU inference timing of one exported model")
    ap.add_argument("--onnx", type=Path, required=True)
    ap.add_argument("--poses", type=Path, required=True, help=".npy of (N, 7) normalized poses")
    ap.add_argument("--calls", type=int, default=10000)
    ap.add_argument("--warmup", type=int, default=500)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    got = time_single_calls(a.onnx, np.load(a.poses), a.calls, a.warmup)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(got, indent=2), encoding="utf-8")
    print(f"[infer_time] {got['calls']} single-view calls on the CPU: median {got['median_ms']:.4f} ms, "
          f"99th percentile {got['p99_ms']:.4f} ms", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
