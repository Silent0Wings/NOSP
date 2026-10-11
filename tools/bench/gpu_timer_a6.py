#!/usr/bin/env python3
"""A6 runner and analysis for gpu-timer-queries-demo (plan_gpu_timer_queries_demo.md
Stage 3, Item 2; todo `measure-and-close-a6`).

Python 3, STDLIB ONLY.

Matrix: 10k instances with --draw-cap 500 / 1000 / 2000 / all, plus 1k at the
default cap; every run uses --bench-gpu timer. Each configuration is repeated
--repeats times (default 3) in ABAB order: odd repeats walk the matrix forward,
even repeats backward, so drift does not line up with one configuration.

Each raw report is saved as <out>/<config>_r<k>.txt; analysis reads only those
files, so `--analyze-only <out>` re-analyses a finished run without the demo.

A6 closing rule -- PROPOSED, NOT YET CONFIRMED BY THE OWNER (todo
`linearity-criterion-declared`); it is fixed here, before any measurement:
  * per-draw cost = mean(GPU Bunnies) / bunnies-per-frame, per run, then the
    median over repeats per configuration (10k only);
  * LINEAR (A6 closed) when per-draw at cap 2000 <= 1.25 x per-draw at cap 500;
  * otherwise SUPERLINEAR (A6 escalated).
  The least-squares slope (ms per draw) and R^2 of GPU Bunnies vs draws over
  every 10k run are printed as context; they do not decide the verdict.
  VALIDITY (added 2026-10-11 after the RTX 3080 run): a GL_TIMESTAMP interval
  is elapsed GPU-timeline time, which includes time the GPU waits for the CPU
  to submit. A configuration whose GPU Bunnies <= its CPU Draw Submit is
  GPU-STARVED: the interval measures submission, not GPU work. If cap 500 or
  cap 2000 is starved, no A6 verdict is given (INVALID).

The script launches windowed GUI runs (about 15). It refuses to launch them
without --approved (standing rule: ask before long or windowed runs).

Hardware preflight (tools/bench/preflight.py, .ignore/HARDWARE_ENVIRONMENT_WARNING.md):
before any launch the machine checks run and are saved as <out>/preflight.md /
preflight.json; a FAIL stops the run (exit 4) unless --allow-preflight-fail is
given (then the record says so). --expect-gpu TEXT is required: every report's
GL renderer must contain it, otherwise the analysis fails (exit 1). Foreign CPU
load is also sampled DURING the matrix (--sample-interval, default 60 s, plus
one sample at the end); a sample above the machine's limit appends the FAIL to
preflight.md, writes <out>/LOAD_INVALID and exits 6.

Usage:
    python tools/bench/gpu_timer_a6.py --exe build/examples/spatial_indexing/nosp_neural_index_demo.exe
        --out .ignore/benchmark_results/gpu_timer_a6 --expect-gpu Radeon
        [--baseline-machine ID] [--frames 120] [--repeats 3] --approved
    python tools/bench/gpu_timer_a6.py --analyze-only .ignore/benchmark_results/gpu_timer_a6 [--expect-gpu TEXT]
Exit codes: 0 ok, 1 a run failed, a report did not parse or rendered on another GPU,
3 bad usage / not approved, 4 preflight FAIL, 6 measured under foreign load.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight  # noqa: E402  (same folder; stdlib only)

PER_DRAW_RATIO_LIMIT = 1.25  # PROPOSED A6 rule: cap 2000 vs cap 500 per-draw cost

# (name, instances, draw cap); "all" is passed through to --draw-cap.
CONFIGS = [
    ("10k_cap500", 10000, "500"),
    ("10k_cap1000", 10000, "1000"),
    ("10k_cap2000", 10000, "2000"),
    ("10k_capall", 10000, "all"),
    ("1k_cap2000", 1000, "2000"),
]

ROW_RE = r"^{name} +\| +([0-9.]+) \| +([0-9.]+) \| +([0-9.]+) \| +([0-9.]+)$"


def run_order(repeats):
    """ABAB order: forward on odd repeats, backward on even ones."""
    order = []
    for r in range(1, repeats + 1):
        configs = CONFIGS if r % 2 == 1 else list(reversed(CONFIGS))
        order.extend((r, c) for c in configs)
    return order


def parse_report(text):
    """Returns the numbers the A6 rule needs from one demo report, or raises ValueError."""
    def row(name):
        m = re.search(ROW_RE.format(name=re.escape(name)), text, re.MULTILINE)
        if not m:
            raise ValueError(f"row '{name}' missing")
        return [float(g) for g in m.groups()]  # mean, p50, p95, max

    draws = re.search(r"^draws per frame: bunnies ([0-9.]+)  no-cull ([0-9]+)$", text, re.MULTILINE)
    stalled = re.search(r"stalled reads ([0-9]+) ", text)
    if not draws or not stalled:
        raise ValueError("GPU timer header lines missing")
    return {
        "renderer": preflight.parse_report(text)["renderer"],
        "bunnies_ms": row("GPU Bunnies")[0],
        "submit_ms": row("Draw Submit")[0],
        "period_p50_ms": row("GPU Period")[1],
        "inframe_p50_ms": row("GPU In-Frame")[1],
        "total_p50_ms": row("Total Frame")[1],
        "poll_p50_ms": row("Poll CPU")[1],
        "draws": float(draws.group(1)),
        "stalled": int(stalled.group(1)),
    }


def least_squares(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return float("nan"), float("nan"), float("nan")
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    intercept = my - slope * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return slope, intercept, r2


def analyze(out_dir, expect_gpu=None):
    rows = {}
    failed = False
    for name, _, _ in CONFIGS:
        for path in sorted(out_dir.glob(f"{name}_r*.txt")):
            try:
                rows.setdefault(name, []).append(parse_report(path.read_text(encoding="utf-8")))
            except ValueError as e:
                print(f"{path}: {e}", file=sys.stderr)
                failed = True
    if not rows:
        print(f"no reports under {out_dir}", file=sys.stderr)
        return 1

    # One GPU for the whole matrix, and the intended one (P2 of the preflight).
    renderers = sorted({str(r["renderer"]) for runs in rows.values() for r in runs})
    print(f"renderer: {' | '.join(renderers)}")
    if len(renderers) != 1 or renderers[0] == "None":
        print("GPU check: the reports do not name exactly one GPU; no verdict", file=sys.stderr)
        failed = True
    elif expect_gpu and expect_gpu.lower() not in renderers[0].lower():
        print(f"GPU check: rendered on '{renderers[0]}', expected '{expect_gpu}'; no verdict", file=sys.stderr)
        return 1

    print("config       | runs | draws/frame | GPU Bunnies ms | CPU Submit ms | per-draw us | "
          "GPU Period p50 | Total p50 | stalled | bound")
    per_draw = {}
    starved = set()
    for name, _, _ in CONFIGS:
        runs = rows.get(name, [])
        if not runs:
            continue
        pd = statistics.median(r["bunnies_ms"] / r["draws"] * 1000.0 for r in runs if r["draws"] > 0)
        per_draw[name] = pd
        gpu = statistics.median(r["bunnies_ms"] for r in runs)
        cpu = statistics.median(r["submit_ms"] for r in runs)
        if gpu <= cpu:
            starved.add(name)
        print(f"{name:<12} | {len(runs):4d} | {statistics.median(r['draws'] for r in runs):11.1f} | "
              f"{gpu:14.4f} | {cpu:13.4f} | {pd:11.4f} | "
              f"{statistics.median(r['period_p50_ms'] for r in runs):14.4f} | "
              f"{statistics.median(r['total_p50_ms'] for r in runs):9.4f} | "
              f"{sum(r['stalled'] for r in runs):7d} | {'GPU-STARVED' if name in starved else 'gpu'}")

    xs, ys = [], []
    for name in ("10k_cap500", "10k_cap1000", "10k_cap2000", "10k_capall"):
        for r in rows.get(name, []):
            xs.append(r["draws"])
            ys.append(r["bunnies_ms"])
    if len(xs) >= 2:
        slope, intercept, r2 = least_squares(xs, ys)
        print(f"context (10k runs): GPU Bunnies = {intercept:.4f} + {slope * 1000.0:.4f} us x draws, R^2 {r2:.4f}")

    if starved & {"10k_cap500", "10k_cap2000"}:
        print("A6: INVALID -- GPU-STARVED at cap 500 / 2000 (GPU Bunnies <= CPU Draw Submit): the "
              "timestamp interval measures CPU submission, not GPU work; no verdict")
    elif "10k_cap500" in per_draw and "10k_cap2000" in per_draw:
        ratio = per_draw["10k_cap2000"] / per_draw["10k_cap500"]
        verdict = "LINEAR (A6 closed)" if ratio <= PER_DRAW_RATIO_LIMIT else "SUPERLINEAR (A6 escalated)"
        print(f"A6 (PROPOSED rule, per-draw cap2000 / cap500 <= {PER_DRAW_RATIO_LIMIT}): "
              f"ratio {ratio:.3f} -> {verdict}")
    else:
        print("A6: cap 500 and cap 2000 runs are both required; no verdict", file=sys.stderr)
        failed = True
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--approved", action="store_true", help="the owner approved the windowed runs")
    ap.add_argument("--analyze-only", type=Path, metavar="DIR")
    ap.add_argument("--expect-gpu", metavar="TEXT", help="substring of the GL renderer the runs must use")
    ap.add_argument("--baseline-machine", metavar="ID", help="machines.json id the runs must be on")
    ap.add_argument("--allow-preflight-fail", action="store_true",
                    help="run despite a preflight FAIL (recorded in preflight.md)")
    ap.add_argument("--sample-interval", type=float, default=60.0,
                    help="seconds between foreign-load samples during the matrix (default 60)")
    args = ap.parse_args()

    if args.analyze_only:
        return analyze(args.analyze_only, args.expect_gpu)
    if not args.exe or not args.out or not args.expect_gpu or args.frames <= 0 or args.repeats <= 0:
        ap.print_usage(sys.stderr)
        print("--exe, --out and --expect-gpu are required for a run", file=sys.stderr)
        return 3
    order = run_order(args.repeats)
    print(f"{len(order)} windowed runs of {args.frames} frames (+60 warm-up) each:")
    for r, (name, inst, cap) in order:
        print(f"  r{r} {name}: {args.exe} --bench-frames {args.frames} --instances {inst} "
              f"--draw-cap {cap} --bench-gpu timer")
    if not args.approved:
        print("not run: pass --approved once the owner has agreed to these runs", file=sys.stderr)
        return 3

    try:
        facts = preflight.collect()
    except RuntimeError as e:
        print(f"preflight: {e}", file=sys.stderr)
        return 3
    checks = preflight.run_checks(facts, preflight.load_machines(), baseline=args.baseline_machine,
                                  expect_gpu=args.expect_gpu)
    pf_failed = [c for c, s, _ in checks if s == "FAIL"]
    md = preflight.markdown(facts, checks)
    if pf_failed and args.allow_preflight_fail:
        md += f"\n**Ran despite preflight FAIL ({', '.join(pf_failed)}) with --allow-preflight-fail.**\n"
    print(md, end="")
    if pf_failed and not args.allow_preflight_fail:
        print(f"PREFLIGHT FAIL: {', '.join(pf_failed)} -- nothing launched "
              "(.ignore/HARDWARE_ENVIRONMENT_WARNING.md)", file=sys.stderr)
        return 4
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "preflight.md").write_text(md, encoding="utf-8")
    (args.out / "preflight.json").write_text(json.dumps({"facts": facts, "checks": [
        {"id": c, "status": s, "detail": d} for c, s, d in checks]}, indent=2), encoding="utf-8")
    marker = args.out / "LOAD_INVALID"
    marker.unlink(missing_ok=True)
    # Foreign load during the matrix (a job that starts mid-run passes the
    # preflight); each sample costs ~2.5 s of one core, hence a long interval.
    monitor = preflight.LoadMonitor(interval=args.sample_interval).start()
    for r, (name, inst, cap) in order:
        cmd = [str(args.exe), "--bench-frames", str(args.frames), "--instances", str(inst),
               "--draw-cap", cap, "--bench-gpu", "timer"]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        (args.out / f"{name}_r{r}.txt").write_text(
            "command: " + " ".join(cmd) + "\n" + proc.stdout + proc.stderr, encoding="utf-8")
        if proc.returncode != 0:
            monitor.stop()
            print(f"r{r} {name} exited {proc.returncode}:\n{proc.stderr}", file=sys.stderr)
            return 1
    samples = monitor.stop()
    during = preflight.check_during(samples, preflight.load_limit(facts, preflight.load_machines()))
    with open(args.out / "preflight.md", "a", encoding="utf-8") as f:
        f.write(f"\n### During the matrix\n\n| {during[0]} | {during[1]} | {during[2]} |\n")
    rc = analyze(args.out, args.expect_gpu)
    if during[1] == "FAIL":
        marker.write_text(during[2] + "\n", encoding="utf-8")
        print(f"LOAD INVALID: {during[2]} -- the numbers above were measured under foreign load "
              "and must not be cited", file=sys.stderr)
        return 6
    return rc


if __name__ == "__main__":
    sys.exit(main())
