"""Collect MEASURED inputs for `nosp_benchmark --gate --inputs` (performance-acceptance-gate
`measured-inputs`, owner decision 2026-10-16).

Every metric is derived from a file this script hashes into the inputs JSON:
  inference_latency_p99_us  nearest-rank P99 of `inference_ms` over the frames where
                            inference ran (nosp_runtime_replay <prefix>_<path>_timing.csv
                            joined with <prefix>_<path>.csv on `frame`)
  composite_reduction_pct   (1 - sum(cost_tree) / sum(cost_sah)) * 100 over every frame
                            of the replay CSV (live tree vs SAH on the same rays)
  oracle_parity_pct         100 if CTest `baseline_static_partitioner` (4 backends vs the
                            BruteForceIndex oracle) passes, else 0
  steady_state_allocations  0 if CTest `zero_alloc_runtime_bridge` passes (its asserted
                            no-allocation regions), else 1 (meaning "at least one")
  box_tests, tri_tests      sum of box_tests_tree / tri_tests_tree over every frame of
                            <prefix>_<path>_counts.csv (the live tree on the frames'
                            rays). A replay from before that file existed has no counts:
                            the two metrics are omitted, so the gate reads "not measured"

  python tools/bench/collect_gate_inputs.py --replay-prefix OUT/replay --path slow_orbit
         --backend "Model 1 (<model>)" --ctest-dir build --out OUT/gate_inputs.json
"""
import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def entry(value, source: Path, note: str) -> dict:
    return {"value": value, "source": str(source.resolve()), "sha256": sha256(source), "note": note}


def replay_metrics(rows_csv: Path, timing_csv: Path, min_samples: int = 100):
    with open(rows_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with open(timing_csv, newline="", encoding="utf-8") as f:
        timing = {int(r["frame"]): float(r["inference_ms"]) for r in csv.DictReader(f)}
    if not rows:
        raise SystemExit(f"{rows_csv}: no frames")
    inf_us = sorted(timing[int(r["frame"])] * 1000.0 for r in rows if r["inference_ran"] == "1")
    if not inf_us:
        raise SystemExit(f"{rows_csv}: no frame ran inference (a baseline-only replay cannot measure latency)")
    if len(inf_us) < min_samples:
        raise SystemExit(f"{rows_csv}: only {len(inf_us)} inference frames; a P99 needs >= {min_samples} "
                         f"(run a longer replay, e.g. more --frames) -- gate-p99-cold-start")
    p99 = inf_us[max(0, math.ceil(0.99 * len(inf_us)) - 1)]
    tree = sum(float(r["cost_tree"]) for r in rows)
    sah = sum(float(r["cost_sah"]) for r in rows)
    return p99, (1.0 - tree / sah) * 100.0, len(inf_us), len(rows)


def replay_counts(counts_csv: Path, frames: int):
    """(box_tests, tri_tests) of the live tree over a replay; None when the file is absent."""
    if not counts_csv.is_file():
        return None
    with open(counts_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != frames:
        raise SystemExit(f"{counts_csv}: {len(rows)} frames, the replay CSV has {frames}")
    return sum(int(r["box_tests_tree"]) for r in rows), sum(int(r["tri_tests_tree"]) for r in rows)


def ctest(ctest_dir: Path, name: str, log: Path) -> bool:
    r = subprocess.run(["ctest", "--test-dir", str(ctest_dir), "-C", "Release", "-R", f"^{name}$",
                        "--output-on-failure"], capture_output=True, text=True)
    log.write_text(r.stdout + r.stderr, encoding="utf-8")
    if "No tests were found" in r.stdout:
        raise SystemExit(f"CTest {name} is not registered in {ctest_dir}")
    return r.returncode == 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--replay-prefix", required=True, help="the --out PREFIX given to nosp_runtime_replay")
    ap.add_argument("--path", default="slow_orbit", help="the replay path whose CSVs are read")
    ap.add_argument("--backend", required=True)
    ap.add_argument("--ctest-dir", default="build")
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-inference-samples", type=int, default=100,
                    help="refuse a P99 over fewer inference frames (default 100)")
    a = ap.parse_args(argv)

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows_csv = Path(f"{a.replay_prefix}_{a.path}.csv")
    timing_csv = Path(f"{a.replay_prefix}_{a.path}_timing.csv")
    counts_csv = Path(f"{a.replay_prefix}_{a.path}_counts.csv")
    p99, reduction, inferences, frames = replay_metrics(rows_csv, timing_csv, a.min_inference_samples)
    counts = replay_counts(counts_csv, frames)
    parity_log = out.parent / "ctest_baseline_static_partitioner.log"
    alloc_log = out.parent / "ctest_zero_alloc_runtime_bridge.log"
    parity_ok = ctest(Path(a.ctest_dir), "baseline_static_partitioner", parity_log)
    alloc_ok = ctest(Path(a.ctest_dir), "zero_alloc_runtime_bridge", alloc_log)

    doc = {
        "version": 1,
        "backend": a.backend,
        "metrics": {
            "inference_latency_p99_us": entry(round(p99, 3), timing_csv,
                                              f"nearest-rank P99 over {inferences} inference frames of "
                                              f"{frames} ({a.path}); joined with {rows_csv.name}"),
            "composite_reduction_pct": entry(round(reduction, 4), rows_csv,
                                             f"(1 - sum cost_tree / sum cost_sah) * 100 over {frames} frames"),
            "oracle_parity_pct": entry(100.0 if parity_ok else 0.0, parity_log,
                                       "CTest baseline_static_partitioner (4 backends vs BruteForceIndex)"),
            "steady_state_allocations": entry(0 if alloc_ok else 1, alloc_log,
                                              "CTest zero_alloc_runtime_bridge asserted no-alloc regions "
                                              "(1 = at least one)"),
        },
    }
    if counts is not None:
        doc["metrics"]["box_tests"] = entry(counts[0], counts_csv,
                                            f"sum of box_tests_tree over {frames} frames ({a.path})")
        doc["metrics"]["tri_tests"] = entry(counts[1], counts_csv,
                                            f"sum of tri_tests_tree over {frames} frames ({a.path})")
    out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(f"gate inputs -> {out}: p99 {p99:.1f} us, composite reduction {reduction:+.3f} %, "
          f"parity {'100' if parity_ok else '0'} %, allocations {'0' if alloc_ok else '>=1'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
