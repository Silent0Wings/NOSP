"""
Idea 27, U2 stage `07_bench` (gate G3c): net frame time of drawing only the
surface-pruned front part against the strong baseline.

  nosp_svm_surface bench --mesh <name> --field <trained .nospfield> --rings 4
                         --trials 30 --out <stage dir> [--smoke]

(the bench body is src/benchmark/SurfaceCullRenderBench.cpp, dispatched as a
mode of nosp_svm_surface because the core source glob forbids a second main())

writes `bench_report.json`. Arms (plan §5 Stage 2 Item 8, back-face culling ON
in every arm): (a) full unsorted single draw; (b) full, cluster-sorted front-to-back,
early-Z; (d) U2 front part including coefficient + query time. The G3c baseline is
the faster lossless arm per workload, min(a, b) by median_ms (decision A2, 2026-10-16,
PROPOSED); its saving is read from the CI of the matching `saved_<arm>_minus_d` block.
Arms (c) planar, (e) kNN lookup and (f) oracle need idea-19 / U1b artefacts and
are reported as `unavailable` until those exist (never filled in by hand).

G3c PASS on every workload, the single pre-registered primary workload (dragon_res1,
4 held-out rings): the bootstrap 95 % CI of (faster of a, b) - (d) frame time lies
entirely above 0 and the run was on AC power. Secondary workloads cannot rescue a
primary FAIL. A missing arm (a, b or d) makes the row NOT_REACHED with its reason;
no substitute number is ever used.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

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
    quantifier_phrase="on every workload, the single pre-registered primary workload",
    required_units=(PRIMARY,),
    baseline="faster lossless arm per workload, by median_ms: full unsorted single draw (a) or "
             "full cluster-sorted front-to-back early-Z draw (b); back-face culled (decision A2, PROPOSED)",
    min_seeds_full=1)


def _measured_median(arms: Dict[str, Any], key: str) -> Optional[float]:
    arm = arms.get(key)
    if not isinstance(arm, dict) or arm.get("status") != "measured":
        return None
    v = arm.get("median_ms")
    return float(v) if isinstance(v, (int, float)) else None


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _primary_row(report: Dict[str, Any]) -> Dict[str, Any]:
    arms = report.get("arms", {})
    saved_a = report.get("saved_a_minus_d", {})
    med_a = _measured_median(arms, "a")
    med_b = _measured_median(arms, "b")
    row: Dict[str, Any] = {
        "unit": report.get("workload"),
        "a_median_ms": med_a,
        "b_median_ms": med_b,
        # Context, not gated: the saving against the unsorted single draw (a) alone.
        # Smoke on dragon_res1 (2026-10-11) measured (a) FASTER than the sorted baseline (b).
        "saved_vs_a_ms_ci_low": saved_a.get("ci95_low_ms"),
        "trials": report.get("trials"),
        "ac_power": report.get("ac_power"),
        "arms_unavailable": [k for k, v in arms.items() if v.get("status") != "measured"],
        "baseline_arm": None, "baseline_ms": None,
        "saved_ms_median": None, "saved_ms_ci_low": None, "saved_ms_ci_high": None,
        "not_gradable_reason": None}
    # The baseline is the faster of the two lossless arms (a, b) on this workload. A missing
    # arm is never replaced by a number: the row is NOT_REACHED with the reason.
    missing = [k for k, v in (("a", med_a), ("b", med_b)) if v is None]
    if missing:
        row["not_gradable_reason"] = f"baseline arm(s) not measured: {missing}"
        return row
    if _measured_median(arms, "d") is None:
        row["not_gradable_reason"] = "arm (d) not measured"
        return row
    base = "a" if med_a <= med_b else "b"
    saved = report.get(f"saved_{base}_minus_d", {})
    if not (_is_number(saved.get("ci95_low_ms")) and _is_number(saved.get("ci95_high_ms"))):
        row["not_gradable_reason"] = f"saved_{base}_minus_d has no bootstrap CI"
        return row
    row.update({"baseline_arm": base, "baseline_ms": min(med_a, med_b),
                "saved_ms_median": saved.get("median_ms"),
                "saved_ms_ci_low": saved.get("ci95_low_ms"),
                "saved_ms_ci_high": saved.get("ci95_high_ms")})
    return row


def _exe(ctx: Context) -> Path:
    """The binary run_flow.exe() resolved (NOSP_SVM_SURFACE_EXE, else build/bin), published by the phase."""
    if ctx.out.get("svm_exe"):
        return Path(ctx.out["svm_exe"])
    return S.require_binary(TOOL, OWNER)


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise fc.StepFailed(f"cannot read {path}: {exc}") from exc


def bench_stage(name: str = "bench") -> Stage:
    def fn(ctx: Context):
        exe = _exe(ctx)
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
        report = _json(report_path)
        if ctx.mode == "quick":
            # A smoke run checks the plumbing only; it is never a G3c measurement (rule 5).
            return {"g3c_smoke": str(report_path),
                    "g3c": {"verdict": "NOT_REACHED",
                            "detail": "quick mode: smoke only, never a G3c measurement"}}
        row = _primary_row(report)
        if row["not_gradable_reason"]:
            return {"g3c_row": row, "g3c_report": str(report_path),
                    "g3c": {"verdict": "NOT_REACHED", "detail": row["not_gradable_reason"]}}
        result = G3C_SPEC.evaluate([row], expected=1)
        return {"g3c_row": row, "g3c": {"verdict": result.verdict, "detail": result.detail},
                "g3c_report": str(report_path)}
    return Stage(name, fn, "G3c: faster of (a), (b) minus (d) frame time CI > 0 on dragon_res1, AC power")
