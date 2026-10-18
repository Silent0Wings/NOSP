"""
Idea 11 — variant B of `partitioner-gradient`: cell = a K x K x K centroid chunk
of the mesh, each chunk with its own structure bucket (K in {2, 3, 4} swept).

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Gate (fixed in README.md before any result): **Gate 1 rows for variant B** —
for every K in {2, 3, 4} and BOTH workloads, the net oracle gain with the
chunk-box dispatch overhead charged must clear 1 % on at least one depth level,
so that the tournament's omit-the-worst rule can rank B against A and C.
If every pair is NOTHING TO LEARN (net gain < 1 % on every depth level),
per-view structure switching has no value for this decomposition and the idea
closes as a recorded FAIL (exit 4), never an ERROR or an unhandled exception.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Params, Pipeline, Stage  # noqa: E402

GATE = (
    "Gate 1 (variant B rows): for every K in {2,3,4} and both workloads, net oracle "
    "gain with the chunk-box dispatch overhead charged >= 1 % on at least one depth level"
)

EXE = fc.BIN / S.GRADIENT_BIN
WORKLOADS = ("W_ray", "W_cull")
NET_GAIN_MIN = 0.01  # 1 % threshold


def _json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise fc.StepFailed(f"{what}: cannot read {path}: {exc}") from exc


def layout_tests(ctx: Context):
    """Variant B's own suite: `tests/spatial/test_mesh_chunk_layout.cpp`.

    This is a precondition, not the gate: a failure here means the deliverable
    does not work, so the flow ends as ERROR rather than FAIL.
    """
    report = ctx.stage_dir / "layout_tests.md"
    fc.run([fc.PY, IDEA / "scripts" / "check_mesh_chunk_layout.py", "--report", report],
           log=ctx.stage_dir / "layout_tests.log")

    text = report.read_text(encoding="utf-8")
    # The child script picks and runs the suite binary itself, so fc.run cannot see it:
    # record the one its report names (integrity-ledger-bypass-09-11).
    binary_match = re.search(r"- binary: `([^`]+)`", text)
    if not binary_match:
        raise fc.StepFailed("layout_tests report names no binary")
    fc._record_binary(binary_match.group(1))
    checks_match = re.search(r"- checks: (-?\d+)", text)
    failures_match = re.search(r"- failures: (-?\d+)", text)
    checks = int(checks_match.group(1)) if checks_match else -1
    failures = int(failures_match.group(1)) if failures_match else -1
    ctx.metrics["layout_checks"] = checks
    ctx.metrics["layout_failures"] = failures
    if failures != 0:
        raise fc.StepFailed(f"layout_tests failed: {failures} failures in {checks} checks")
    return {"layout_report": str(report), "layout_checks": checks, "layout_failures": failures}


def collection_stage(name: str = "collect") -> Stage:
    """Run `nosp_partitioner_gradient --variant mesh-chunks --chunks 2,3,4 --workload both`."""
    def fn(ctx: Context):
        p = ctx.p
        smoke = bool(p.get("smoke"))
        flags = list(S.GRADIENT_COLLECT_FLAGS)
        if not smoke:
            flags.remove("--smoke")
        ok_codes = S.gradient_preflight(ctx, name, flags, EXE)

        out = ctx.stage_dir
        cmd: List = [EXE, "--variant", "mesh-chunks", "--chunks", str(p["ks"]),
                     "--workload", "both", "--out", out]
        for flag, key in (("--radius-scales", "radius_scales"), ("--directions", "directions"),
                          ("--rays", "rays"), ("--look-offsets", "look_offsets"),
                          ("--look-azimuths", "look_azimuths"), ("--seed", "seed")):
            if p.get(key) is not None:
                cmd += [flag, str(p[key])]
        if smoke:
            cmd.append("--smoke")

        proc = fc.run(cmd, log=ctx.stage_dir / f"{name}.log",
                      ok_codes=tuple(sorted({0, *ok_codes})))

        ks = [k.strip() for k in str(p["ks"]).split(",") if k.strip()]
        expected_files = ("manifest.json", "bucket_table.json", "cells.csv", "costs.csv", "records.bin")
        for k in ks:
            k_dir = out / f"k{k}"
            if not k_dir.is_dir():
                raise fc.StepFailed(f"{name}: missing expected chunk directory {k_dir}")
            missing = [f for f in expected_files if not (k_dir / f).is_file()]
            if missing:
                raise fc.StepFailed(f"{name}: {k_dir} is missing {missing}")

        return {"dataset": str(out), f"{name}_dir": str(out), f"{name}_exit": int(proc.returncode)}
    return Stage(name, fn, "collect partitioner-gradient dataset for K in {2,3,4} across both workloads")


def tournament_stage(name: str = "tournament") -> Stage:
    """Run `nosp_partitioner_gradient --tournament <stage_dir> --out <stage_dir>`."""
    def fn(ctx: Context):
        S.gradient_preflight(ctx, name, flags=("--tournament", "--out"), exe=EXE)
        dataset_dir = Path(ctx.out["dataset"])
        out_dir = ctx.stage_dir

        cmd = [EXE, "--tournament", dataset_dir, "--out", out_dir]
        proc = fc.run(cmd, log=ctx.stage_dir / "tournament.log")

        json_path = out_dir / "tournament.json"
        md_path = out_dir / "tournament.md"
        if not json_path.is_file() or not md_path.is_file():
            raise fc.StepFailed(f"{name}: tournament failed to produce tournament.json/md in {out_dir}")

        report = _json(json_path, name)
        print("----- tournament.md -----\n"
              + md_path.read_text(encoding="utf-8")
              + "\n-------------------------", flush=True)
        return {"tournament_json": str(json_path), "tournament_md": str(md_path), "tournament": report}
    return Stage(name, fn, "run Gate 1 tournament across swept chunk variants")


def gate1_decision_stage(name: str = "gate1_decision") -> Stage:
    """Evaluate Gate 1 tournament results and record decision."""
    def fn(ctx: Context):
        t_data: Dict[str, Any] = ctx.out["tournament"]
        rows: List[Dict[str, Any]] = t_data.get("rows", [])
        outcomes: List[Dict[str, Any]] = t_data.get("outcomes", [])
        all_nothing: bool = bool(t_data.get("allNothingToLearn", False))
        recommendation: str = t_data.get("recommendation", "none")

        expected_ks = [f"k{k.strip()}" for k in str(ctx.p["ks"]).split(",") if k.strip()]
        variants_present = sorted({r.get("variant") for r in rows})
        workloads_present = sorted({r.get("workload") for r in rows})

        # Check completeness
        missing_ks = [k for k in expected_ks if k not in variants_present]
        missing_workloads = [w for w in WORKLOADS if w not in workloads_present]

        rows_complete = (len(missing_ks) == 0 and len(missing_workloads) == 0)

        # Check which pairs survive
        surviving = [o["variant"] + "/" + o["workload"] for o in outcomes
                     if not o.get("nothingToLearn", False) and not o.get("dropped", False)]
        passed_pairs = len(surviving)

        # Record metrics
        for row in rows:
            v = row.get("variant")
            w = row.get("workload")
            depth = row.get("depthLevel")
            if depth == -1 or depth == "pooled":
                ctx.metrics[f"netGainPct_pooled_{v}_{w}"] = round(float(row.get("netGainPct", 0.0)), 6)
                ctx.metrics[f"viewDepIndex_pooled_{v}_{w}"] = round(float(row.get("viewDependenceIndex", 0.0)), 6)
                ctx.metrics[f"memoryBytes_{v}"] = int(row.get("memoryBytes", 0))

        report_path = ctx.stage_dir / "gate1_decision.md"
        lines = [
            "# Gate 1 Decision — Partitioner Gradient Variant B (Mesh Chunks)",
            "",
            f"- **Gate:** {GATE}",
            f"- **Rows complete:** {'Yes' if rows_complete else 'No'}",
            f"- **Variants evaluated:** {', '.join(variants_present)}",
            f"- **Workloads evaluated:** {', '.join(workloads_present)}",
            f"- **Surviving pairs (cleared >= 1% net gain):** {len(surviving)} ({', '.join(surviving) if surviving else 'none'})",
            f"- **All Nothing To Learn:** {'Yes' if all_nothing else 'No'}",
            f"- **Recommendation:** {recommendation}",
            "",
            "## Outcomes",
            "",
        ]
        for o in outcomes:
            lines.append(f"- **{o.get('variant')} / {o.get('workload')}**: pooled net gain {o.get('pooledNetGainPct'):.4f}% — "
                         f"{'NOTHING TO LEARN' if o.get('nothingToLearn') else ('DROPPED' if o.get('dropped') else 'KEPT')}")

        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # The declared gate quantifies over EVERY (K, workload) pair. The code before
        # 2026-10-10 passed when ANY pair survived (passed_pairs > 0), contradicting
        # it (playground-issue-idea-11); the GateSpec makes the declared reading binding.
        pair_rows = [{"unit": f"{k}/{w}", "survives": f"{k}/{w}" in surviving,
                      "rowsComplete": rows_complete}
                     for k in expected_ks for w in WORKLOADS]
        result = GATE_SPEC.evaluate(pair_rows, expected=len(expected_ks) * len(WORKLOADS))
        if not rows_complete:
            note = f"incomplete rows: missing K variants {missing_ks}, missing workloads {missing_workloads}"
        else:
            note = (f"{passed_pairs} pair(s) survive (>= 1% net gain on some depth level): "
                    f"{', '.join(surviving) or 'none'}; recommended {recommendation}")

        return {
            **ctx.decide_gate(result, report=report_path.relative_to(ctx.root).as_posix(), note=note),
            "gate1_report": str(report_path),
            "rowsComplete": rows_complete,
            "allNothingToLearn": all_nothing,
        }
    return Stage(name, fn, "evaluate tournament outcomes against Gate 1 criteria")


GATE_SPEC = GateSpec(
    quantifier="every", unit="K x workload",
    criteria=(Criterion("survives", ">=", 1), Criterion("rowsComplete", ">=", 1)),
    quantifier_phrase="for every K in {2,3,4} and both workloads",
    min_units=6, min_seeds_full=1,
    baseline="global best single structure (chunk-box dispatch overhead charged)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(ks="2,3,4", look_offsets="0", look_azimuths=4, seed=1337),
        full=dict(radius_scales="0.4,0.6,1,2,4,8", directions=64, rays=32),
        quick=dict(radius_scales="0.6,2", directions=16, rays=16, smoke=True),
    ),
    stages=[
        Stage("layout_tests", layout_tests, "variant B suite: chunking, parity, separability, overhead, no-alloc"),
        collection_stage("collection"),
        tournament_stage("tournament"),
        gate1_decision_stage("gate1_decision"),
    ],
)

if __name__ == "__main__":
    PIPE.main()
