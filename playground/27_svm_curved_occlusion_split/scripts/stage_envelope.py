"""
Idea 27, U4 stage `09_envelope` (gate G-U4): per-node SH directional visibility
envelopes baked from the deployed conditional field.

  nosp_svm_surface envelope --meshes <list> --field <trained field>
                            --field-onnx <nosp_svm_surface.onnx> --views N --seed S
                            --out <stage dir> [--smoke]

bakes one `.nospenv` per mesh (icosphere level 4, held-out level 5) and writes
`envelope_report.json` with, per mesh: the held-out violation rate, the P / S
deltas against the field it was baked from (same views, same tau), the median
query time ratio against U2's pruned query, the share of pruned clusters
pruned at INTERNAL nodes, the normal-cone comparison and AC power. This module
only turns that report into G-U4 rows; it never computes a number itself
(PLAYGROUND_RULES rule 9).

Prerequisite (plan §5 phase map): U4 runs only after a G2c PASS or a G-U3 PASS.
Without either, the stage records `NOT_REACHED` with the blocking gates instead
of measuring anything, and the flow continues to the summary.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Stage  # noqa: E402

TOOL = "nosp_svm_surface.exe"
OWNER = "svm-curved-occlusion-split (U1 CLI + U4 envelope mode)"
PRIMARY = "dragon_res1"
REQUIRED = ("bunny", "dragon_res4")

# Thresholds are the PROPOSED Stage 0 values; configs/gate.yaml freezes them.
GU4_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("held_out_violation_pct", "<=", 0.1),
              Criterion("fidelity_dP_pp", "<=", 0.5),
              Criterion("fidelity_dS_pp", "<=", 0.5),
              Criterion("internal_prune_share", ">=", 0.30),
              Criterion("culls_more_than_cone", "==", 1)),
    quantifier_phrase="on every required mesh",
    required_units=REQUIRED,
    baseline="the conditional field the envelopes were baked from; normal-cone culling",
    min_views_full=256, min_seeds_full=1)

GU4_TIME_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("query_time_ratio_vs_u2", "<=", 0.25),
              Criterion("ac_power", "==", 1)),
    quantifier_phrase="query time <= 0.25x U2 on the primary workload",
    required_units=(PRIMARY,),
    baseline="U2 conservative surface-pruned query", min_seeds_full=1)


def _verdict(ctx: Context, key: str) -> Optional[str]:
    value = ctx.out.get(key)
    if isinstance(value, dict):
        return value.get("verdict")
    return value if isinstance(value, str) else None


def _field_paths(ctx: Context) -> List[Path]:
    field = ctx.out.get("field_path") or ctx.out.get("field_params")
    onnx = ctx.out.get("field_onnx") or ctx.out.get("onnx_path")
    if not field or not onnx:
        raise Incomplete("09_envelope needs the deployed field and its ONNX from 03_train/04_export "
                         "(ctx.out['field_path'], ctx.out['field_onnx'])")
    return [Path(field), Path(onnx)]


def _rows(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for mesh in report.get("meshes", []):
        rows.append({
            "unit": mesh.get("name"),
            "held_out_violation_pct": mesh.get("held_out_violation_pct"),
            "fidelity_dP_pp": mesh.get("fidelity_dP_pp"),
            "fidelity_dS_pp": mesh.get("fidelity_dS_pp"),
            "internal_prune_share": mesh.get("internal_prune_share"),
            "culls_more_than_cone": mesh.get("culls_more_than_cone"),
            "query_time_ratio_vs_u2": mesh.get("query_time_ratio_vs_u2"),
            "ac_power": report.get("ac_power"),
            "views": mesh.get("views"),
        })
    return rows


def envelope_stage(name: str = "envelope") -> Stage:
    def fn(ctx: Context):
        g2c, gu3 = _verdict(ctx, "g2c"), _verdict(ctx, "gu3")
        if g2c != "PASS" and gu3 != "PASS":
            return {"gu4": {"verdict": "NOT_REACHED",
                            "detail": f"U4 needs a G2c PASS or a G-U3 PASS (G2c={g2c}, G-U3={gu3})"}}
        exe = S.require_binary(TOOL, OWNER)
        field, onnx = _field_paths(ctx)
        meshes = str(ctx.p.get("envelope_meshes", f"bunny,dragon_res4,{PRIMARY}"))
        args = [exe, "envelope", "--meshes", meshes, "--field", field, "--field-onnx", onnx,
                "--views", ctx.p.get("envelope_views", 256), "--seed", ctx.p.get("seed", 0),
                "--out", ctx.stage_dir]
        if ctx.mode == "quick":
            args.append("--smoke")
        fc.run(args, log=ctx.stage_dir / f"{name}.log")
        report_path = ctx.stage_dir / "envelope_report.json"
        if not report_path.is_file():
            raise Incomplete(f"{TOOL} envelope wrote no envelope_report.json")
        rows = _rows(json.loads(report_path.read_text(encoding="utf-8")))
        required_rows = [r for r in rows if r["unit"] in REQUIRED]
        quality = GU4_SPEC.evaluate(required_rows,
                                    expected=None if ctx.mode == "full" else len(required_rows))
        timing = GU4_TIME_SPEC.evaluate([r for r in rows if r["unit"] == PRIMARY], expected=1)
        verdict = "PASS" if quality.verdict == "PASS" and timing.verdict == "PASS" else "FAIL"
        return {"gu4_rows": rows,
                "gu4": {"verdict": verdict,
                        "detail": f"quality: {quality.detail}; time: {timing.detail}"},
                "gu4_report": str(report_path)}
    return Stage(name, fn, "G-U4: baked SH envelopes vs the field, U2 and normal-cone culling")
