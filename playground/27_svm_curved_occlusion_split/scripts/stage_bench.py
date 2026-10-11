"""
Idea 27, U2 stage `07_bench` (gate G3c): net frame time of drawing only the
surface-pruned front part against the strong baseline.

  nosp_svm_surface bench --mesh <name> --field <trained .nospfield> --rings 4
                         --trials 30 --out <stage dir> [--smoke]

(the bench body is src/benchmark/SurfaceCullRenderBench.cpp, dispatched as a
mode of nosp_svm_surface because the core source glob forbids a second main())

writes `bench_report.json`. Arms (plan §5 Stage 2 Item 8, back-face culling ON
in every arm): (a) full unsorted; (b) full, cluster-sorted front-to-back, early-Z
(the G3c baseline); (d) U2 front part including coefficient + query time.
Arms (c) planar, (e) kNN lookup and (f) oracle need idea-19 / U1b artefacts and
are reported as `unavailable` until those exist (never filled in by hand).

G3c PASS on the single pre-registered primary workload (dragon_res1, 4 held-out
rings): the bootstrap 95 % CI of (b) - (d) frame time lies entirely above 0 and
the run was on AC power. Secondary workloads cannot rescue a primary FAIL.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Stage  # noqa: E402

TOOL = "nosp_svm_surface.exe"
OWNER = "svm-curved-occlusion-split (U1 CLI + U2 `bench` mode)"
PRIMARY = "dragon_res1"

G3C_SPEC = GateSpec(
    quantifier="every", unit="workload",
    criteria=(Criterion("saved_ms_ci_low", ">", 0.0),
              Criterion("ac_power", "==", 1)),
    quantifier_phrase="on the single pre-registered primary workload",
    required_units=(PRIMARY,),
    baseline="full draw, cluster-sorted front-to-back, early-Z, back-face culled",
    min_seeds_full=1)


def _primary_row(report: Dict[str, Any]) -> Dict[str, Any]:
    arms = report.get("arms", {})
    saved = report.get("saved_b_minus_d", {})
    saved_a = report.get("saved_a_minus_d", {})
    return {"unit": report.get("workload"),
            # Context, not gated: smoke on dragon_res1 (2026-10-11) measured the unsorted
            # single draw (a) FASTER than the sorted per-cluster baseline (b).
            "saved_vs_a_ms_ci_low": saved_a.get("ci95_low_ms"),
            "saved_ms_median": saved.get("median_ms"),
            "saved_ms_ci_low": saved.get("ci95_low_ms"),
            "saved_ms_ci_high": saved.get("ci95_high_ms"),
            "trials": report.get("trials"),
            "ac_power": report.get("ac_power"),
            "arms_unavailable": [k for k, v in arms.items() if v.get("status") != "measured"]}


def bench_stage(name: str = "bench") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(TOOL, OWNER)
        mesh = ctx.p.get("bench_mesh", PRIMARY)
        field = ctx.out.get("field_path")
        if not field and ctx.out.get("field_dir"):
            field = str(Path(ctx.out["field_dir"]) / f"{mesh}.nospfield")
        if not field or not Path(field).is_file():
            raise Incomplete("07_bench needs the trained conditional field (U1b) for arm (d)")
        args = [exe, "bench", "--mesh", mesh, "--field", field,
                "--rings", ctx.p.get("bench_rings", 4), "--trials", ctx.p.get("bench_trials", 30),
                "--out", ctx.stage_dir]
        if ctx.mode == "quick":
            args.append("--smoke")
        fc.run(args, log=ctx.stage_dir / f"{name}.log")
        report_path = ctx.stage_dir / "bench_report.json"
        if not report_path.is_file():
            raise Incomplete(f"{TOOL} wrote no bench_report.json")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if ctx.mode == "quick":
            # A smoke run checks the plumbing only; it is never a G3c measurement.
            return {"g3c_smoke": str(report_path)}
        row = _primary_row(report)
        result = G3C_SPEC.evaluate([row], expected=1)
        return {"g3c_row": row, "g3c": {"verdict": result.verdict, "detail": result.detail},
                "g3c_report": str(report_path)}
    return Stage(name, fn, "G3c: (b) - (d) frame time CI > 0 on dragon_res1, AC power")
