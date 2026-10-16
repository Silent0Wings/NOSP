"""
Idea 27, U2 stage `06_query` (gate G-Q): the surface-pruned cluster-BVH query.

  nosp_svm_surface query --meshes a,b,c --field-dir <trained fields> --views N --seed S
                         --taus frozen,q25,q75 --cluster N --out <stage dir> [--smoke]

(`frozen` = the field file's tau; `qNN` = the NN-th percentile of the view's flat f)

writes `query_report.json` (per mesh: parity against U1's flat evaluation, CPU
query times, AC power) and `bound_tightness.csv`. This module turns that report
into G-Q rows; it never computes a number itself (PLAYGROUND_RULES rule 9).

G-Q (plan_svm_curved_occlusion_split.md Stage 0; decision A4, 2026-10-16, PROPOSED):
  * parity: on every mesh, the pruned set equals the flat set on 100 % of views and taus,
    outside the float tie band |f - tau| <= tieBand. The gate reads the report's
    `set_mismatches`, which counts the Lipschitz arm against U1's flat set and both
    arms (Lipschitz and NodeDeviation) against SurfacePrunedQuery::QueryFlat. The report
    has no NodeDeviation-only set key, so this shared key is the one that covers the
    NodeDeviation arm. The resolve fraction is read from the `_dev` key (context only);
  * time: NOT gated. The pruned/flat query-time ratio (median CPU query time, coefficients
    + traversal, over coefficients + GEMV + frustum, AC power) is reported as context
    only (gq_time, never a PASS/FAIL contributor); the speed claim is carried by G-U4.

A failed G-Q does not stop the flow: U3 and U4 have their own prerequisites
(plan §5 phase map), so the rows are handed to the summary stage instead of
raising GateFailed here.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Stage  # noqa: E402

TOOL = "nosp_svm_surface.exe"
OWNER = "svm-curved-occlusion-split (U1 CLI + U2 query mode)"
PRIMARY = "dragon_res1"

# A vacuous row (0 views) would pass set_mismatches == 0 trivially, so the view count is gated too.
GQ_MIN_VIEWS = 256
GQ_PARITY_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("set_mismatches", "==", 0), Criterion("views", ">=", GQ_MIN_VIEWS)),
    quantifier_phrase="on every mesh, the pruned set equals the flat set on 100 % of views and taus",
    baseline="U1 flat evaluation (EvaluateUnits + shared frustum test) and SurfacePrunedQuery::QueryFlat",
    min_views_full=GQ_MIN_VIEWS, min_seeds_full=1,
    notes="ties inside the float band |f - tau| <= tieBand are counted separately")

# Decision A4 (2026-10-16, PROPOSED): the time half is NOT a GateSpec. Its rows are context
# only (gq_time below, verdict CONTEXT); the speed claim is carried by G-U4.


def _field_args(ctx: Context, meshes: str) -> List[str]:
    """`--field-dir DIR` (DIR/<mesh>.nospfield, one trained field per mesh) or,
    for a single mesh, `--field FILE`."""
    if ctx.out.get("field_dir"):
        return ["--field-dir", str(ctx.out["field_dir"])]
    if ctx.out.get("field_path") and "," not in meshes:
        return ["--field", str(ctx.out["field_path"])]
    raise Incomplete("06_query needs the trained conditional field(s) from 03_train/04_export "
                     "(ctx.out['field_dir'] with <mesh>.nospfield); U1b has not produced them")


def _rows(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for mesh in report.get("meshes", []):
        flat = mesh.get("flat_ms_median")

        def over_flat(key: str):
            value = mesh.get(key)
            if isinstance(flat, (int, float)) and flat > 0 and isinstance(value, (int, float)):
                return value / flat
            return None

        rows.append({
            "unit": mesh.get("name"),
            # Gated (parity half): the shared set-mismatch key, see the module docstring.
            "set_mismatches": mesh.get("set_mismatches"),
            "tie_band_clusters": mesh.get("tie_band_clusters"),
            "views": mesh.get("views"),
            "ac_power": report.get("ac_power"),
            # Context (decision A4): the NodeDeviation bound, the arm the G-Q parity is decided on.
            "internal_resolve_fraction_dev": mesh.get("internal_resolve_fraction_dev"),
            "pruned_dev_over_flat_time": over_flat("pruned_dev_ms_median"),
            # Context only, never gated (plan §4.6 Lipschitz bound): time ratio and resolve fraction.
            "pruned_over_flat_time": over_flat("pruned_ms_median"),
            "internal_resolve_fraction_lipschitz": mesh.get("internal_resolve_fraction"),
            "masked_over_flat_time": over_flat("masked_ms_median"),
            "binned_disagreement_median": mesh.get("binned_disagreement_median"),
        })
    return rows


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


def query_stage(name: str = "query") -> Stage:
    def fn(ctx: Context):
        exe = _exe(ctx)
        meshes = str(ctx.p.get("query_meshes", f"bunny,dragon_res4,{PRIMARY}"))
        args = [exe, "query", "--meshes", meshes, *_field_args(ctx, meshes),
                "--views", ctx.p.get("query_views", 256), "--seed", ctx.p["orbit_seed"],
                "--taus", ctx.p.get("query_taus", "frozen,q25,q75"), "--cluster", ctx.p["cluster"],
                "--out", ctx.stage_dir]
        if ctx.mode == "quick":
            args.append("--smoke")
        fc.run(args, log=ctx.stage_dir / f"{name}.log")
        report_path = ctx.stage_dir / "query_report.json"
        if not report_path.is_file():
            raise Incomplete(f"{TOOL} query wrote no query_report.json")
        rows = _rows(_json(report_path))
        if ctx.mode == "quick":
            # A smoke run checks the plumbing only; it is never a G-Q measurement (rule 5).
            smoke = "quick mode: smoke only, never a G-Q measurement"
            return {"gq_rows": rows, "gq_report": str(report_path),
                    "gq_parity": {"verdict": "NOT_REACHED", "detail": smoke},
                    "gq_time": {"verdict": "CONTEXT", "detail": smoke}}
        # Every requested mesh must be measured: a missing mesh is a FAIL, never a PASS.
        requested = len([m for m in meshes.split(",") if m])
        parity = GQ_PARITY_SPEC.evaluate(rows, expected=requested)
        # Context only (decision A4): the pruned/flat time rows are in gq_rows and never decide.
        time_context = {"verdict": "CONTEXT",
                        "detail": "context only, not gated (decision A4, 2026-10-16): pruned/flat time "
                                  "rows are in gq_rows; the speed claim is carried by G-U4"}
        return {"gq_rows": rows,
                "gq_parity": {"verdict": parity.verdict, "detail": parity.detail},
                "gq_time": time_context,
                "gq_report": str(report_path)}
    return Stage(name, fn, "G-Q parity: pruned set == flat set on every mesh (NodeDeviation); time is context only")
