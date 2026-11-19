"""
Idea 27, U3 stage `08_occluders` (gate G-U3): lossless two-pass occlusion culling
whose pass-1 occluders come from eight sources, the curved SVM field among them.

  nosp_svm_surface occluders --mesh <m> --labels <labels_cluster.nospvis>
                             --field <trained cap_holdout .nospfield> --out-dir <dir> [--smoke]
  nosp_svm_surface bench_twopass --mesh dragon_res1 --field <F> --tau <tuned tau>
                                 --depth-fraction <tuned q> --out <dir> [--smoke]

(the bench body is src/benchmark/TwoPassOcclusionBench.cpp, dispatched as a mode
because the core source glob forbids a second main())

`occluders` writes `occluders_summary.json` + `occluders_frames.csv` (CPU counts on
the exact ID-buffer raster, every frame diffed against the full render), and
`bench_twopass` writes `bench_twopass_report.json` (GPU wall clock, glFinish-
serialised, AC power recorded). This module only turns those reports into G-U3
rows; it never computes a number itself (PLAYGROUND_RULES rule 9).

G-U3 (plan_svm_curved_occlusion_split.md Stage 0), on every mesh:
  * on every mesh, P = 0 on 100 % of frames (lossy_frames == 0, exact);
  * W_cold and W_jump (decision A3, 2026-10-16, PROPOSED): the curved margin captures
    >= 0.5 of the oracle margin, capture = curved margin / oracle margin, where
    curved margin = median E(curved) - max(median E(depth), median E(planar)) and
    oracle margin = median E(oracle) - the same max. An oracle margin missing or below
    0.01 (1 pp, decision 2026-10-16, PROPOSED) leaves the row NOT_REACHED: too small to
    grade a capture share;
  * W_ring: median E(hybrid) >= median E(temporal) - 0.01;
  * GPU (primary dragon_res1, AC power): temporal - curved or temporal - hybrid
    frame time on W_jump, Bonferroni best-of-two: the gated value is the larger of the two
    arms' 97.5 % CI lower bounds (ci975_low_ms); a missing 97.5 % CI is NOT_REACHED, never
    a fall back to the 95 % CI (on every mesh, the single pre-registered primary mesh, the 97.5 % CI (Bonferroni, curved or hybrid) of the W_jump saving lies above 0).

Prerequisite (plan §5 phase map): G3c-pre, the field's held-out ROC-AUC >= 0.90,
reported by U1's eval stage. U3 does NOT depend on G1c. When G3c-pre is FAIL the
rows are reported `not reached`, never computed on an unqualified field.

A failed G-U3 does not stop the flow (U4 may still run on a G2c PASS), so the rows
are handed to the summary stage instead of raising GateFailed here.
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Stage  # noqa: E402

TOOL = "nosp_svm_surface.exe"
OWNER = "svm-curved-occlusion-split (U1 CLI + U3 occluders mode)"
GPU_PRIMARY = "dragon_res1"
COUNT_MESHES = "bunny,dragon_res4"

# Decision A3 (2026-10-16, PROPOSED): mirrors gate.yaml gu3_oracle_capture_min.
GU3_CAPTURE_MIN = 0.5
# Decision 2026-10-16 (PROPOSED): mirrors gate.yaml gu3_min_oracle_margin (1 pp).
GU3_MIN_ORACLE_MARGIN = 0.01
_GU3_LOSSLESS = Criterion("lossy_frames", "==", 0)
_GU3_RING = Criterion("hybrid_minus_temporal_W_ring", ">=", -0.01)
_GU3_CAPTURE = (Criterion("capture_W_cold", ">=", GU3_CAPTURE_MIN),
                Criterion("capture_W_jump", ">=", GU3_CAPTURE_MIN))

GU3_COUNTS_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(_GU3_LOSSLESS, *_GU3_CAPTURE, _GU3_RING),
    quantifier_phrase="on every mesh, P = 0 on 100 % of frames",
    baseline="depth heuristic and constant planar cut (tuned on training-region val views); "
             "temporal two-phase occluders on W_ring; the oracle sets the margin ceiling",
    min_seeds_full=1,
    notes="E = visible clusters / drawn clusters; curved margin = median E(curved) - "
          "max(median E(depth), median E(planar)); oracle margin = the same with median E(oracle); "
          "capture = curved margin / oracle margin (NOT_REACHED when the oracle margin is <= 0)")

# The hard criteria alone: a lossy frame or a ring regression is a FAIL whatever the margins say.
GU3_HARD_SPEC = replace(GU3_COUNTS_SPEC, criteria=(_GU3_LOSSLESS, _GU3_RING))

GU3_GPU_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("saved_ci975_low_ms", ">", 0.0),
              Criterion("ac_power", "==", 1)),
    quantifier_phrase="on every mesh, the single pre-registered primary mesh, the 97.5 % CI (Bonferroni, curved or hybrid) of the W_jump saving lies above 0",
    required_units=(GPU_PRIMARY,),
    baseline="two-pass with temporal (previous-frame) occluders", min_seeds_full=1)


def _path_for(ctx: Context, key: str, mesh: str) -> str | None:
    """ctx.out[key] is either one path (single mesh) or {mesh: path}."""
    value = ctx.out.get(key)
    if isinstance(value, dict):
        return value.get(mesh)
    if isinstance(value, str) and "," not in str(ctx.p.get("occluder_meshes", COUNT_MESHES)):
        return value
    return None


def _field_for(ctx: Context, mesh: str) -> str:
    if ctx.out.get("field_dir"):
        return str(Path(ctx.out["field_dir"]) / f"{mesh}.nospfield")
    path = _path_for(ctx, "field_path", mesh)
    if path:
        return path
    raise Incomplete("08_occluders needs the trained cap_holdout field(s) from 03_train/04_export "
                     "(ctx.out['field_dir'] with <mesh>.nospfield); U1b has not produced them")


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise fc.StepFailed(f"cannot read {path}: {exc}") from exc


def _prerequisite(ctx: Context) -> str | None:
    """None only when G3c-pre is PASS, else the reason it is not reached (absent counts as not PASS)."""
    pre = ctx.out.get("g3c_pre")
    verdict = pre.get("verdict") if isinstance(pre, dict) else None
    if verdict != "PASS":
        detail = pre.get("detail", "") if isinstance(pre, dict) else "not measured"
        return f"G3c-pre {verdict or 'NOT_REACHED'}: {detail}"
    return None


def _median(arm: Dict[str, Any]) -> float | None:
    if not isinstance(arm, dict) or arm.get("status") != "measured":
        return None
    v = arm.get("median_E")
    return float(v) if isinstance(v, (int, float)) else None


def _count_row(mesh: str, summary: Dict[str, Any]) -> Dict[str, Any]:
    arms = summary.get("arms", {})
    # Legacy: the tool's own retired 5 pp rule (decision A3). Context only, never a flow verdict.
    row: Dict[str, Any] = {"unit": mesh, "lossy_frames": summary.get("lossy_frames"),
                           "raster_failures": summary.get("raster_failures"),
                           "tool_gate_legacy_5pp": summary.get("gate_g_u3_counts")}
    not_gradable: List[str] = []
    for w in ("W_cold", "W_jump"):
        a = arms.get(w, {})
        curved, depth, planar = _median(a.get("curved")), _median(a.get("depth_heuristic")), _median(a.get("planar"))
        oracle = _median(a.get("oracle"))
        # Without BOTH depth and planar there is no baseline to margin against: the curved and
        # oracle margins are None (never a max over the one that happens to be present).
        best = max(depth, planar) if depth is not None and planar is not None else None
        row[f"curved_margin_{w}"] = curved - best if curved is not None and best is not None else None
        # Context (never gated, but it sets the gate): the oracle's margin is the ceiling any source can reach.
        row[f"oracle_margin_{w}"] = oracle - best if oracle is not None and best is not None else None
        # Decision A3: the gated quantity is the capture share, not a fixed margin.
        cm, om = row[f"curved_margin_{w}"], row[f"oracle_margin_{w}"]
        row[f"capture_{w}"] = None
        if best is None:
            not_gradable.append(f"{w}: depth or planar median E missing: no margin baseline")
        elif cm is None:
            not_gradable.append(f"{w}: curved median E missing")
        elif om is None:
            not_gradable.append(f"{w}: oracle margin missing: nothing to capture")
        elif om < GU3_MIN_ORACLE_MARGIN:
            not_gradable.append(f"{w}: oracle margin < {GU3_MIN_ORACLE_MARGIN:g}: too small to grade a capture share")
        else:
            row[f"capture_{w}"] = cm / om
    row["capture_not_gradable"] = "; ".join(not_gradable) or None
    ring = arms.get("W_ring", {})
    hybrid, temporal = _median(ring.get("hybrid_temporal_curved")), _median(ring.get("temporal"))
    row["hybrid_minus_temporal_W_ring"] = hybrid - temporal if hybrid is not None and temporal is not None else None
    for w in ("W_cold", "W_jump", "W_ring"):
        for name in ("none", "temporal", "depth_heuristic", "planar", "curved", "knn_lookup", "oracle",
                     "hybrid_temporal_curved"):
            row[f"E_{w}_{name}"] = _median(arms.get(w, {}).get(name))
    return row


def _exe(ctx: Context) -> Path:
    """The binary run_flow.exe() resolved (NOSP_SVM_SURFACE_EXE, else build/bin), published by the phase."""
    if ctx.out.get("svm_exe"):
        return Path(ctx.out["svm_exe"])
    return S.require_binary(TOOL, OWNER)


def occluders_stage(name: str = "occluders") -> Stage:
    def fn(ctx: Context):
        reason = _prerequisite(ctx)
        if reason:
            return {"gu3_counts": {"verdict": "NOT_REACHED", "detail": reason}, "gu3_rows": []}
        exe = _exe(ctx)
        meshes = [m for m in str(ctx.p.get("occluder_meshes", COUNT_MESHES)).split(",") if m]
        rows: List[Dict[str, Any]] = []
        reports: Dict[str, str] = {}
        tuned: Dict[str, Any] = {}
        for mesh in meshes:
            out = ctx.stage_dir / mesh
            args = [exe, "occluders", "--mesh", mesh, "--out-dir", out, "--field", _field_for(ctx, mesh)]
            labels = _path_for(ctx, "labels_cluster", mesh)
            if labels:
                args += ["--labels", labels]
            if ctx.mode == "quick":
                args.append("--smoke")
            fc.run(args, log=ctx.stage_dir / f"{name}_{mesh}.log")
            path = out / "occluders_summary.json"
            if not path.is_file():
                raise Incomplete(f"{TOOL} occluders wrote no occluders_summary.json for {mesh}")
            summary = _json(path)
            rows.append(_count_row(mesh, summary))
            reports[mesh] = str(path)
            tuned[mesh] = summary.get("tuning", {})
        expected = len(meshes)
        # Verdict order: hard FAIL > graded capture FAIL > NOT_REACHED (ungradable rows) > counts spec.
        hard = GU3_HARD_SPEC.evaluate(rows, expected=expected)
        result = GU3_COUNTS_SPEC.evaluate(rows, expected=expected)
        below = []
        for r in rows:
            for w in ("W_cold", "W_jump"):
                c = r.get(f"capture_{w}")
                if isinstance(c, (int, float)) and c < GU3_CAPTURE_MIN:
                    below.append(f"{r['unit']} {w}: capture {c:.3f} < {GU3_CAPTURE_MIN:g}")
        ungradable = [f"{r['unit']}: {r['capture_not_gradable']}" for r in rows if r.get("capture_not_gradable")]
        if hard.verdict == "FAIL":
            verdict, detail = "FAIL", hard.detail
        elif below:
            verdict, detail = "FAIL", "; ".join(below)
        elif ungradable:
            # A row whose margin cannot be captured is not decided, never filled in (rule 9).
            verdict, detail = "NOT_REACHED", "; ".join(ungradable)
        else:
            verdict, detail = result.verdict, result.detail
        if ctx.mode == "quick":
            # A smoke run checks the plumbing only; it is never a G-U3 measurement (rule 5).
            counts = {"verdict": "NOT_REACHED", "detail": "quick mode: smoke only, never a G-U3 measurement"}
        else:
            counts = {"verdict": verdict, "detail": detail}
        return {"gu3_rows": rows, "gu3_reports": reports, "gu3_tuning": tuned, "gu3_counts": counts}
    return Stage(name, fn, "G-U3 counts: lossless two-pass; curved occluders capture >= 0.5 of the oracle margin "
                           "over depth/planar on W_cold and W_jump")


def bench_twopass_stage(name: str = "bench_twopass") -> Stage:
    def fn(ctx: Context):
        reason = _prerequisite(ctx)
        if reason:
            return {"gu3_gpu": {"verdict": "NOT_REACHED", "detail": reason}}
        exe = _exe(ctx)
        mesh = str(ctx.p.get("twopass_mesh", GPU_PRIMARY))
        args = [exe, "bench_twopass", "--mesh", mesh, "--field", _field_for(ctx, mesh), "--out", ctx.stage_dir]
        # Tuned parameters come from the counts stage of the SAME mesh when it ran there.
        tuning = (ctx.out.get("gu3_tuning") or {}).get(mesh, {})
        if isinstance(tuning.get("curved_tau"), (int, float)):
            args += ["--tau", tuning["curved_tau"]]
        if isinstance(tuning.get("depth_fraction"), (int, float)):
            args += ["--depth-fraction", tuning["depth_fraction"]]
        if ctx.mode == "quick":
            args.append("--smoke")
        fc.run(args, log=ctx.stage_dir / f"{name}.log")
        path = ctx.stage_dir / "bench_twopass_report.json"
        if not path.is_file():
            raise Incomplete(f"{TOOL} bench_twopass wrote no bench_twopass_report.json")
        report = _json(path)
        curved = report.get("saved_temporal_minus_curved_W_jump", {})
        hybrid = report.get("saved_temporal_minus_hybrid_W_jump", {})
        # Bonferroni best-of-two: the gated value is the larger 97.5 % lower bound of the two arms.
        # A missing 97.5 % bound is never replaced by the 95 % one (context column only).
        lows975 = [v.get("ci975_low_ms") for v in (curved, hybrid)]
        lows95 = [v.get("ci95_low_ms") for v in (curved, hybrid) if isinstance(v.get("ci95_low_ms"), (int, float))]
        ci975_ok = all(isinstance(x, (int, float)) for x in lows975)
        row = {"unit": mesh, "saved_ci975_low_ms": max(lows975) if ci975_ok else None,
               "saved_ci95_low_ms": max(lows95) if lows95 else None,
               "ac_power": report.get("ac_power"),
               "image_mismatch": {k: v.get("gpu_image_mismatch_pixels") for k, v in report.get("arms", {}).items()}}
        if not ci975_ok:
            result = None
            ci_detail = "97.5 % CI missing: Bonferroni best-of-two cannot be graded"
        else:
            result = GU3_GPU_SPEC.evaluate([row], expected=1)
        if ctx.mode == "quick":
            # A smoke run checks the plumbing only; it is never a G-U3 measurement (rule 5).
            gpu = {"verdict": "NOT_REACHED", "detail": "quick mode: smoke only, never a G-U3 measurement"}
        elif result is None:
            gpu = {"verdict": "NOT_REACHED", "detail": ci_detail}
        else:
            gpu = {"verdict": result.verdict, "detail": result.detail}
        return {"gu3_gpu_row": row, "gu3_gpu_report": str(path), "gu3_gpu": gpu}
    return Stage(name, fn, "G-U3 GPU: two-pass with curved/hybrid occluders beats temporal on W_jump (AC)")
