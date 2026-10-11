"""
Idea 27, U2 stage `06_query` (gate G-Q): the surface-pruned cluster-BVH query.

  nosp_svm_surface query --meshes a,b,c --field-dir <trained fields> --views N --seed S
                         --taus frozen,q25,q75 --out <stage dir> [--smoke]

(`frozen` = the field file's tau; `qNN` = the NN-th percentile of the view's flat f)

writes `query_report.json` (per mesh: parity against U1's flat evaluation, CPU
query times, AC power) and `bound_tightness.csv`. This module turns that report
into G-Q rows; it never computes a number itself (PLAYGROUND_RULES rule 9).

G-Q (plan_svm_curved_occlusion_split.md Stage 0):
  * parity: on EVERY mesh the conservative pruned set equals the flat set on 100 %
    of (view, tau) pairs, outside the float tie band |f - tau| <= tieBand;
  * time: on the pre-registered primary workload (dragon_res1) the median
    pruned query time (coefficients + traversal) is below the flat time
    (coefficients + GEMV + frustum), measured on AC power.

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

GQ_PARITY_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("set_mismatches", "==", 0),),
    quantifier_phrase="on 100 % of views",
    baseline="U1 flat evaluation (EvaluateUnits + shared frustum test)",
    min_views_full=256, min_seeds_full=1,
    notes="ties inside the float band |f - tau| <= tieBand are counted separately")

GQ_TIME_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("pruned_over_flat_time", "<", 1.0),
              Criterion("ac_power", "==", 1)),
    quantifier_phrase="median CPU query time (coeffs + traversal) < flat",
    required_units=(PRIMARY,),
    baseline="flat GEMV over every cluster + frustum", min_seeds_full=1)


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

        ratio = over_flat("pruned_ms_median")  # gated: the plan's Lipschitz bound (§4.6)
        rows.append({
            "unit": mesh.get("name"),
            "set_mismatches": mesh.get("set_mismatches"),
            "tie_band_clusters": mesh.get("tie_band_clusters"),
            "views": mesh.get("views"),
            "pruned_over_flat_time": ratio,
            "ac_power": report.get("ac_power"),
            "internal_resolve_fraction": mesh.get("internal_resolve_fraction"),
            # Context only (deviation from plan §4.6, never gated): the tighter
            # per-node feature-deviation bound, same set by construction.
            "pruned_dev_over_flat_time": over_flat("pruned_dev_ms_median"),
            "internal_resolve_fraction_dev": mesh.get("internal_resolve_fraction_dev"),
            "masked_over_flat_time": over_flat("masked_ms_median"),
            "binned_disagreement_median": mesh.get("binned_disagreement_median"),
        })
    return rows


def query_stage(name: str = "query") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(TOOL, OWNER)
        meshes = str(ctx.p.get("query_meshes", f"bunny,dragon_res4,{PRIMARY}"))
        args = [exe, "query", "--meshes", meshes, *_field_args(ctx, meshes),
                "--views", ctx.p.get("query_views", 256), "--seed", ctx.p.get("seed", 0),
                "--taus", ctx.p.get("query_taus", "frozen,q25,q75"), "--out", ctx.stage_dir]
        if ctx.mode == "quick":
            args.append("--smoke")
        fc.run(args, log=ctx.stage_dir / f"{name}.log")
        report_path = ctx.stage_dir / "query_report.json"
        if not report_path.is_file():
            raise Incomplete(f"{TOOL} query wrote no query_report.json")
        rows = _rows(json.loads(report_path.read_text(encoding="utf-8")))
        expected = None if ctx.mode == "full" else len(rows)
        parity = GQ_PARITY_SPEC.evaluate(rows, expected=expected)
        timing = GQ_TIME_SPEC.evaluate([r for r in rows if r["unit"] == PRIMARY], expected=1)
        return {"gq_rows": rows,
                "gq_parity": {"verdict": parity.verdict, "detail": parity.detail},
                "gq_time": {"verdict": timing.verdict, "detail": timing.detail},
                "gq_report": str(report_path)}
    return Stage(name, fn, "G-Q: conservative pruned query == flat set; faster on dragon_res1 (AC)")
