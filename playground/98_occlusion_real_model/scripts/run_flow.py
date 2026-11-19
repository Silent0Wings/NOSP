"""
Idea 98 - the occlusion mesh on one real model: idea 96's question (idea 89's network kept mesh against its exact back-face
kept mesh, N = 512 draws per GL_TIME_ELAPSED query on the RTX 3080, idea 89's far cap views) on one single Objaverse model
of 200k to 300k triangles, picked before any run by scripts/select_model.py (configs/model_selection.json). Idea 95's
recipe runs on it unchanged (idea 85's datagen, idea 79's labels, training and masks, idea 89's sources and measure), with
idea 92's draw; idea 89's back-face hole demotion and idea 95's 3-per-tier rule are not applied (owner round 49 item 4).
Plan: .ignore/implementation/plan_occlusion_real_model.md.

How the reuse works. Idea 95's flow is loaded by path under a private name (it loads and rebinds ideas 79, 85, 89, 92 and
93), then these attributes are REBOUND, as idea 95 does with idea 79's. No file of another idea is edited:
    F95.IDEA, M79.IDEA, M79.DECLARED   this folder; idea 79's summary note (idea 89's per-mesh gate, reported only)
    M79.CFG["joined_root"], MS.SIZES   this run's sources folder (idea 95's would be written otherwise)
    M79.CFG["min_meshes"]              1 (idea 79's is 5; the gate has one model)
    MS.MESHES                          the one model's name (idea 95's mesh source refuses any other name)
    F92.CFG                            idea 95's config with this idea's order seed 20261249 (F93.CFG keeps idea 95's; its
                                       tool stage reads only the tool and the pins)
Idea 95's bind() (run before every reused stage) points the stages at this run's output root.

    pins, tool, draw_tool   idea 79's and idea 93's stages (idea 95's pins; the tools at their pins, --self-check)
    model       the chosen model: this idea's pins, the file's sha256, idea 95's merge entry for one mesh
    costs .. mesh_summary   idea 95's stages, unchanged, on the one model
    inputs      the model's masks and far cap views; idea 89's demotion reported only
    check       idea 95's stage: idea 89's hole share read (reported)
    draw        idea 92's stage: the tool with --draws 512 on the RTX 3080 (its header must name it), rows checked
    score       idea 92's per-mesh statistic: worst-seed net / back-face with its whole-direction CI, the A/A control
    summary     the gate (GateSpec, one row) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import real_core as R  # noqa: E402  (this idea's gate)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "real_model.json").read_text(encoding="utf-8"))
MODEL: Dict[str, Any] = CFG["model"]
NAME: str = MODEL["name"]


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow). A pin mismatch is not an
    import error (--list and --describe-gate still work): the model stage ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F95 = _load("idea95_flow", CFG["idea95_flow"])
M79, F85, F92, F93, MS, G, K, BAR = F95.M79, F95.F85, F95.F92, F95.F93, F95.MS, F95.G, F95.K, F95.BAR

GATE = R.GATE
DECLARED = R.DECLARED
GATE_SPEC = R.GATE_SPEC

# The rebinding (see the docstring). The reused stage functions read these names at call time.
F95.IDEA = IDEA
M79.IDEA = IDEA
M79.DECLARED = ("Idea 89's per-mesh gate on idea 98's real model, reported only; idea 98 decides in its own summary "
                "(plan_occlusion_real_model.md section 2)")
# min_meshes 1: idea 79's prepare and summary stop a full run under 5 gated meshes (audit S1); the gate has one model.
M79.CFG = {**M79.CFG, "joined_root": CFG["sources_dir"], "min_meshes": 1}
MS.SIZES = {**MS.SIZES, "sources_dir": CFG["sources_dir"]}
MS.MESHES = (NAME,)
F92.CFG = {**F95.CFG, "order_seed": int(CFG["order_seed"])}

guarded = F95.guarded
reused = F95.reused


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _pin_problems(pins: Dict[str, str]) -> List[str]:
    out: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            out.append(f"{rel} is not pinned")
        elif not path.is_file():
            out.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            out.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return out


# -- stages ---------------------------------------------------------------------------------------------------------

def model_stage() -> Stage:
    """The chosen model in the shape of idea 95's merge outputs (one mesh, one member), after the pins of idea 95's code
    and config and the model file itself. Its closed triangles are the selection's (idea 79's tool), so idea 95's closure
    stage compares the tool with itself."""
    def fn(ctx: Context):
        if not MODEL.get("sha256"):
            raise Incomplete("configs/real_model.json has no model yet; run scripts/select_model.py (plan section 3)")
        problems = _pin_problems({**CFG["pins"], MODEL["path"]: MODEL["sha256"]})
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        merged = {NAME: {"path": MODEL["path"], "sha256": MODEL["sha256"], "tier": CFG["tier"],
                         "triangles": int(MODEL["triangles"]), "vertices": None, "members": [MODEL["uid"]],
                         "closed_triangles": int(MODEL["closed_triangles"]),
                         "closed_share": int(MODEL["closed_triangles"]) / int(MODEL["triangles"])}}
        print(f"  {NAME}: {MODEL['triangles']} triangles, closed share {merged[NAME]['closed_share']:.4f} "
              f"(Objaverse {MODEL['uid']}, {MODEL['license']})")
        ctx.metrics["model_triangles"] = int(MODEL["triangles"])
        return {"merged": merged}
    return Stage("model", guarded(fn), "the chosen model, its pins and sha256, as idea 95's merge entry for one mesh")


def mesh_summary_stage() -> Stage:
    """Idea 95's mesh_summary (idea 79's summary of idea 89's per-mesh gate), reported only. Idea 79's summary stops a full
    run when no gated mesh is left undemoted, which enforces idea 89's hole demotion (audit S1, round 49 item 4): that
    stop is caught and recorded as reported, never a verdict."""
    inner = F95.mesh_summary_stage()

    def fn(ctx: Context):
        F95.bind(ctx)
        try:
            return inner.fn(ctx)
        except Incomplete as exc:
            print(f"  idea 79's summary stopped ({exc}); reported only, the run goes on (round 49 item 4)")
            return {"mesh_report": None, "mesh_gate": f"not decided: {exc}"}
    return Stage("mesh_summary", fn, inner.doc)


def inputs_stage() -> Stage:
    """Idea 95's inputs stage for the one model, without idea 89's demotion and without the 3-per-tier rule."""
    def fn(ctx: Context):
        F95.bind(ctx)
        prep, trained, merged = ctx.out["meshes"], ctx.out["trained"], ctx.out["merged"]
        mismatch = G.config_mismatches(F92.CFG, M79.CFG, G.GEOMETRY_KEYS)
        if mismatch:
            raise fc.StepFailed("idea 95's configs/size_tiers.json does not match idea 79's buckets.json: " + "; ".join(mismatch))
        if NAME not in ctx.out["gated"]:
            raise Incomplete(f"{NAME} is not gated by idea 79's closed-share rule (BLOCKED)")
        if int(prep[NAME]["triangles"]) != int(merged[NAME]["triangles"]):
            raise fc.StepFailed(f"idea 79's tool counts {prep[NAME]['triangles']} triangles, the selection "
                                f"{merged[NAME]['triangles']}")
        info = prep[NAME]
        masks: Dict[str, str] = {}
        used: set = set()
        for s in ctx.p["seeds"]:
            rec = trained.get(NAME, {}).get(str(s))
            if rec is None or not (ctx.root / rec["mask"]).is_file():
                raise Incomplete(f"{NAME}: no mask on disk for seed {s}")
            masks[str(s)] = str(ctx.root / rec["mask"])
            used.add(rec["mask"])
        data = MS.load_mesh(NAME)
        cap_far = G.far_rows(data.cap_rows, data.shell_id, F95.CFG["far_shell_indices"])
        if cap_far.size == 0:
            raise Incomplete(f"{NAME}: no cap view lies at the far shells")
        meshes = {NAME: {"triangles": int(info["triangles"]), "fovy": float(info["fovy"]), "tier": CFG["tier"],
                         "rig_centre": [float(v) for v in info["rig_centre"]],
                         "distances": [float(v) for v in info["distances"]],
                         "mesh_args": [str(a) for a in M79.mesh_args(NAME)], "masks": masks,
                         "poses": str(MS.PANEL_DIR / NAME / "poses.csv"), "cap_far_rows": [int(v) for v in cap_far],
                         "direction_id": [int(v) for v in np.asarray(data.direction_id)[cap_far]],
                         "closed_share": float(info["closed_share"]),
                         "demoted_by_idea89": NAME in ctx.out["demoted"]}}
        print(f"  {NAME}: {info['triangles']} triangles, {len(cap_far)} far cap views"
              + (" (idea 89 would demote it; drawn here)" if NAME in ctx.out["demoted"] else ""))
        provenance = [p for p in ctx.out.get("prediction_provenance", []) if p.get("csv") in used]
        if not provenance:
            raise Incomplete("this run's train stage records no prediction provenance for the masks used here")
        # "meshes" now holds the draw entries idea 92's draw stage reads; idea 79's stages, which read its prepare
        # entries under the same key, all run before this one.
        return {"meshes": meshes, "order": [NAME], "prediction_provenance": provenance}
    return Stage("inputs", guarded(fn), "the model's masks and far cap views; idea 89's demotion reported only")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        half, limit = float(F95.CFG["aa_half_width_max"]), float(F95.CFG["aa_ratio_max"])
        info, draw = ctx.out["meshes"][NAME], ctx.out["drawn"][NAME]
        problems: List[str] = []
        renderer = G.renderer_problem(draw["header"], F95.CFG["renderer_required"])
        if renderer:
            problems.append(f"{NAME}: {renderer}")
        _, rows = G.read_draw_csv(ctx.root / draw["draw"])
        _, uploads = G.read_upload_csv(ctx.root / draw["upload"])
        # Idea 92's tool keeps every uploaded slot resident and never checks for GPU out-of-memory (idea 95's audit S1).
        with open(ctx.root / draw["upload"], encoding="utf-8", newline="") as f:
            slots = {(r["entry"], r["arm"]): int(r["kept_triangles"]) for r in csv.DictReader(f)}
        vram_gb = sum(slots.values()) * float(F95.CFG["bytes_per_triangle"]) / 1e9
        if vram_gb > float(F95.CFG["vram_limit_gb"]):
            problems.append(f"{NAME}: {vram_gb:.2f} GB of kept meshes resident, above {F95.CFG['vram_limit_gb']} GB")
        directions = np.asarray(info["direction_id"], np.int64)
        s = F92.score_mesh(NAME, rows, uploads, info["cap_far_rows"], directions, seeds, half, limit)
        s["resident_gb"] = vram_gb
        s["hole_share"] = ctx.out["hole_shares"].get(NAME)
        problems += s["control_problems"]
        ctx.metrics["ratio_vs_backface"] = round(float(s["gate"]["ratio_vs_backface"]), 9)
        ctx.metrics["ci_upper_vs_backface"] = round(float(s["gate"]["ci_upper_vs_backface"]), 9)
        ctx.metrics["aa_ratio"] = round(float(s["control"]["ratio"]), 9)
        ctx.metrics["aa_half_width"] = round(float(s["control"]["half_width"]), 9)
        print(f"  {NAME}: worst-seed net / back-face {_f(s['gate']['ratio_vs_backface'])} (CI upper "
              f"{_f(s['gate']['ci_upper_vs_backface'])}), A/A {_f(s['control']['ratio'])} half-width "
              f"{100.0 * s['control']['half_width']:.3f} %")
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({NAME: s}, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"model_scores": str(path)}
    return Stage("score", guarded(fn), "idea 92's per-mesh statistic: worst-seed net / back-face, its whole-direction CI, "
                                       "the A/A control")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        s = json.loads(Path(ctx.out["model_scores"]).read_text(encoding="utf-8"))[NAME]
        g, c = s["gate"], s["control"]
        if not (np.isfinite(g["ratio_vs_backface"]) and np.isfinite(g["ci_upper_vs_backface"])):
            raise fc.StepFailed("the statistic is not finite; no verdict is read from it")
        rows = [{"unit": NAME, "ratio_vs_backface": g["ratio_vs_backface"], "ci_upper_vs_backface": g["ci_upper_vs_backface"]}]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        # Idea 92's worst-of-seeds row holds the ratio and CI upper only; the CI lower is the worst seed's own.
        worst = max(s["per_seed"], key=lambda p: p["ratio_vs_backface"])
        kept = s["kept_triangles"]
        net = np.mean([kept[G.net_arm(x)] for x in ctx.p["seeds"]])
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} ({result.detail}).", "",
                 "| model | triangles | closed share | net / back-face (worst seed) | CI lower | CI upper | A/A full_b / full "
                 "| A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---:|---|",
                 f"| {NAME} | {MODEL['triangles']} | {_f(ctx.out['merged'][NAME]['closed_share'])} | "
                 f"{_f(g['ratio_vs_backface'])} | {_f(worst['ci_lower_vs_backface'])} | {_f(g['ci_upper_vs_backface'])} | "
                 f"{_f(c['ratio'])} | {100.0 * c['half_width']:.3f} % | {'pass' if GATE_SPEC.unit_passes(rows[0]) else 'fail'} |",
                 "", f"CI: 95 % percentile bootstrap over whole cap directions ({BAR.CI_RESAMPLES} resamples, seed "
                 f"{BAR.CI_SEED}). N = {F92.CFG['draws']} draws per query, order seed {F92.CFG['order_seed']}.", "",
                 "## Reported, never gated", "",
                 f"- Per seed: " + "; ".join(f"seed {p['seed']} net / back-face {_f(p['ratio_vs_backface'])}, net / full "
                                             f"{_f(p['ratio_vs_full'])}" for p in s["per_seed"]),
                 f"- Back-face / full: {_f(s['backface_vs_full']['ratio'])}.",
                 f"- Kept triangles (mean over views): full {kept['full']:.0f}, back-face {kept['backface']:.0f}, net "
                 f"{net:.0f}.",
                 f"- Idea 89's worst-view hole share: {_f(s.get('hole_share'))}; demoted by idea 89's rule: "
                 f"{ctx.out['meshes'][NAME]['demoted_by_idea89']} (not applied here).",
                 f"- Resident kept meshes: {s['resident_gb']:.2f} GB.", "",
                 "## What this does not say", "",
                 "- One model, one laptop GPU (RTX 3080 Laptop, 8 GB), the default material, a fixed 1024 x 1024 target.",
                 "- GPU draw time only; idea 97 counts the per-view pick.",
                 f"- Objaverse {MODEL['uid']} ({MODEL['license']}, {MODEL.get('author', '')}); credit in "
                 "external/downloads/objaverse_98/ATTRIBUTION.md.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `model` onto changed code.
    # Directions stay at 32 in quick mode too: idea 92's tool reads the masks with idea 79's full geometry.
    common=dict(config=CFG, config95=F95.CFG, warmup=int(F95.CFG["warmup"]), directions=int(M79.CFG["directions"]),
                mesh_names=[NAME], units=[NAME],
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], *F95.CFG["pins"]]}),
    # Full: the model, all three seeds, 20 timed rounds of N = 512 draws.
    full=dict(expected_units=R.UNITS_EXPECTED, seeds=list(F95.CFG["seeds"]), steps=int(M79.CFG["train"]["steps"]),
              repeats=int(F95.CFG["repeats"])),
    # Quick: the same model (its datagen is cached for the full run), one seed, idea 79's quick steps, 3 timed rounds.
    # It proves the wiring and is never a verdict.
    quick=dict(expected_units=1, seeds=list(F95.CFG["quick_seeds"]), steps=int(M79.CFG["train"]["quick_steps"]),
               repeats=int(F95.CFG["quick_repeats"])),
)

STAGES = [reused(M79.pins_stage()), reused(M79.tool_stage()), reused(F93.tool_stage(), "draw_tool"), model_stage(),
          reused(F85.measure_stage(), "costs"), F95.sources_stage(), reused(M79.prepare_stage()), F95.closure_stage(),
          reused(M79.labels_stage()), reused(M79.precheck_stage()), reused(M79.train_stage()), reused(M79.measure_stage()),
          reused(M79.score_stage(), "mesh_score"), mesh_summary_stage(), inputs_stage(), reused(F95.check_stage()),
          reused(F92.draw_stage()), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
