"""
Idea 88 - do scene types gain more from idea 75's pick than single objects do, with one A/A control per type?
Plan: .ignore/implementation/plan_scene_type_pooled_control.md. Reuses idea 85's meshes, costs and picks (copied, never
re-measured), idea 81's timing stages and idea 80's tool.

    prepare  idea 85's picks and poses for each mesh, copied after a sha256 check against configs/pooled.json
    build    idea 81's stage: the pins, idea 80's tool and its --self-check
    time     idea 81's stage: idea 80's tool on the cap views, cheapest first
    score    idea 80's scoring per mesh, no per-mesh A/A stop: every figure is kept and reported
    summary  the A/A control per type (read first), then the statistic per category, the gate (GateSpec), gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
for _p in (_playground / "_shared", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
# Appended, not inserted: idea 81's folder holds a run_flow.py too, and this idea's own must win.
_sweep = _playground / "81_root_bvh_time_wider" / "scripts"
if str(_sweep) not in sys.path:
    sys.path.append(str(_sweep))

import pooled_core as P  # noqa: E402
import sweep_core as S  # noqa: E402  (idea 81, pinned; it loads idea 80's and idea 78's flows by path)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

# Idea 85's flow, loaded by path under a private name: its meshes, its statistic, its gate rows. Pinned, never edited.
F85 = S.load_by_path("idea85_flow", _playground / "85_root_bvh_scene_type" / "scripts" / "run_flow.py")
K, BAR = S.K, S.BAR

POOLED: Dict[str, Any] = json.loads((IDEA / "configs" / "pooled.json").read_text(encoding="utf-8"))
# Idea 85's config without its pins (idea 88 pins its own list), then this idea's own keys.
BASE: Dict[str, Any] = {**{k: v for k, v in F85.BASE.items() if k != "pins"}, **POOLED}
SCENES: List[str] = F85.SCENES
SINGLES: List[str] = F85.SINGLES
ALL_TYPES: List[str] = F85.ALL_TYPES
TABLE: Dict[str, Dict[str, Any]] = F85.TABLE
SOURCE = fc.REPO / BASE["source_output"]
# The shape idea 81's stages read: one 64-ray unit per mesh, under this idea's own order seed.
CFG: Dict[str, Any] = {**BASE, "meshes": TABLE,
                       "units": {m: {"mesh": m, "rays": int(BASE["rays"]), "seed": int(BASE["order_seed"])} for m in TABLE}}

# Plan section 2, copied verbatim.
GATE = ("for every category (architecture, clutter, interior), on idea 85's 8 new meshes of that category and its 24 new "
        "single-object meshes (8 each of organic, thin and lowpoly), on the held-out unseen directions (cap_holdout): the "
        "median over the category's meshes of pooled median traversal time of idea 75's per-view pick / pooled median "
        "traversal time of the default SAH tree, divided by the same median over the single-object meshes, < 1, and the "
        "upper end of its 95 % bootstrap CI over meshes < 1. For each of the six types, the median over its 8 meshes of the "
        "A/A ratio of two separate copies of the default SAH tree must be within 0.25 % of 1, with a 95 % bootstrap CI over "
        "meshes of half-width at most 0.5 %; if any type fails this, the verdict is INCOMPLETE, recorded BLOCKED.")

CRITERIA = (Criterion("median_ratio_vs_singles", "<", 1.0), Criterion("ci_upper_vs_singles", "<", 1.0))
GATE_SPEC = GateSpec(
    quantifier="every", unit="category",
    criteria=CRITERIA,
    quantifier_phrase="for every category (architecture, clutter, interior)",
    min_units=3,
    model_scored=False,
    baseline="the default SAH tree per mesh, with its A/A control pooled per type, then the median over 24 new "
             "single-object meshes, in time on the same cap views",
    notes="the statistic is a ratio of medians over meshes, with a CI over meshes; the A/A control is pooled per type and "
          "read before the gate; the same statistic against plain bvh-index and every per-mesh figure are reported, never gated")
DECLARED = "Gate declared before any code or run (plan_scene_type_pooled_control.md section 2)"
MESH_CRITERIA = (Criterion("ratio_vs_sah", "<", 1.0), Criterion("ci_upper_vs_sah", "<", 1.0))  # recorded per mesh, never decided on


# -- pure rules (tested without binaries) ------------------------------------------------------------------------

def over_mesh_rule(scores: Mapping[str, Mapping[str, Any]], scene_type: str) -> int:
    """How many of a type's meshes fail idea 85's per-mesh A/A rule. Reported, never a stop."""
    own = {m: s for m, s in scores.items() if s["category"] == scene_type}
    return len(S.aa_problems(own, float(BASE["aa_half_width_max"]), float(BASE["aa_ratio_max"])))


# -- stages ------------------------------------------------------------------------------------------------------

def prepare_stage() -> Stage:
    def fn(ctx: Context):
        if not F85.MANIFEST.is_file():
            raise Incomplete(f"{F85.BASE['manifest']} is missing; idea 85's meshes cannot be checked")
        digest = fc.sha256_file(F85.MANIFEST)
        if digest != F85.BASE["manifest_sha256"]:
            raise fc.StepFailed(f"the manifest's sha256 is {digest}, idea 85 pinned {F85.BASE['manifest_sha256']}")
        if not ctx.p["units"]:
            raise Incomplete("no mesh in idea 85's table")
        if ctx.mode == "full" and F85.SHORT:
            raise Incomplete("too few new meshes in idea 85's table: " + ", ".join(f"{c} is short by {n}" for c, n in F85.SHORT.items()))
        state_path = SOURCE / "state.json"
        if not state_path.is_file():
            raise Incomplete(f"{BASE['source_output']}/state.json is missing; idea 85's full run has to be there")
        stages = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
        picked_src = stages.get("picks", {}).get("outputs", {}).get("picked", {})
        sources: Dict[str, Dict[str, Any]] = {}
        computed: Dict[str, Dict[str, str]] = {}
        for mesh in ctx.p["units"]:
            if mesh not in picked_src:
                raise Incomplete(f"{mesh}: idea 85 has no picked record in its state.json")
            src = picked_src[mesh]
            picks_file = SOURCE / src["dir"] / "picks.npz"
            poses_file = SOURCE / "03_measure" / mesh / "poses.csv"
            if not picks_file.is_file() or not poses_file.is_file():
                raise Incomplete(f"{mesh}: picks.npz or poses.csv is missing under {BASE['source_output']}")
            sources[mesh] = src
            computed[mesh] = {"picks_sha256": fc.sha256_file(picks_file), "poses_sha256": fc.sha256_file(poses_file)}
        recorded: Dict[str, Any] = BASE["recorded"]
        unpinned = [m for m in ctx.p["units"] if not recorded.get(m, {}).get("picks_sha256") or not recorded.get(m, {}).get("poses_sha256")]
        if not recorded or unpinned:
            raise Incomplete("configs/pooled.json has no digests for " + (f"{len(unpinned)} meshes" if recorded else "any mesh")
                             + f"; pin these computed digests: {json.dumps(computed, sort_keys=True)}")
        for mesh in ctx.p["units"]:
            for key in ("picks_sha256", "poses_sha256"):
                if computed[mesh][key] != recorded[mesh][key]:
                    raise fc.StepFailed(f"{mesh}: {key} is {computed[mesh][key]}, pinned {recorded[mesh][key]}")
        picked: Dict[str, Any] = {}
        for mesh in ctx.p["units"]:
            S.mesh_args(CFG["meshes"][mesh])  # a missing or changed mesh file stops here
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SOURCE / sources[mesh]["dir"] / "picks.npz", folder / "picks.npz")
            shutil.copy2(SOURCE / "03_measure" / mesh / "poses.csv", folder / "poses.csv")
            picked[mesh] = {**sources[mesh], "dir": folder.relative_to(ctx.root).as_posix(),
                            "poses": str((folder / "poses.csv").resolve()), "source_dir": sources[mesh]["dir"]}
        ctx.metrics["meshes"] = len(picked)
        return {"picked": picked}
    return Stage("prepare", fn, "idea 85's picks and poses, copied after a sha256 check, and each mesh file checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        S.check_pins(CFG["pins"])  # a resumed run skips `build`
        scores: Dict[str, Any] = {}
        for name in ctx.out["measured"]:
            unit, timing = CFG["units"][name], ctx.out["measured"][name]
            s = S.F80.score_mesh(unit["mesh"], ctx.out["picked"][unit["mesh"]], timing, ctx.root)
            scores[name] = S.scale_ray_columns(s, int(timing["rays"]))
            scores[name]["category"] = CFG["meshes"][unit["mesh"]].get("category", "")
        for name, s in scores.items():
            for c in MESH_CRITERIA:
                ctx.metrics[f"{c.metric}_{name}"] = round(float(s[c.metric]), 9)
            ctx.metrics[f"aa_ratio_{name}"] = round(float(s["aa_ratio"]), 9)
            ctx.metrics[f"aa_half_width_{name}"] = round(float(s["aa_half_width"]), 9)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # No per-mesh stop: the control is pooled per type in the summary, and every mesh's figures are kept.
        return {"scores": str(path)}
    return Stage("score", fn, "idea 80's per-mesh scoring, every A/A figure kept, no per-mesh stop")


def control_lines(controls: List[Dict[str, Any]], scores: Mapping[str, Mapping[str, Any]]) -> List[str]:
    lines = ["## The A/A control per type (read first)", "",
             "Median of the type's meshes' A/A ratios, with a 95 % percentile CI over those meshes. A type fails when its median "
             "is more than 0.25 % from 1 or its CI half-width is above 0.5 %.", "",
             "| type | meshes | median A/A | CI lower | CI upper | half-width | fails | meshes over idea 85's per-mesh rule |",
             "|---|---:|---:|---:|---:|---:|---|---:|"]
    for c in controls:
        lines.append(f"| {c['type']} | {c['meshes']} | {c['median']:.4f} | {c['ci_lower']:.4f} | {c['ci_upper']:.4f} | "
                     f"{100.0 * c['half_width']:.3f} % | {'FAIL' if c['fails'] else 'pass'} | {over_mesh_rule(scores, c['type'])} |")
    return lines


def mesh_lines(scores: Mapping[str, Mapping[str, Any]]) -> List[str]:
    lines = ["## Every mesh (reported, not gated)", "",
             "| mesh | type | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | "
             "distinct picked | rejected picks | Pearson r | usable trees MB | picked trees MB |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in sorted(scores, key=lambda n: (ALL_TYPES.index(scores[n]["category"]), scores[n]["ratio_vs_sah"])):
        s = scores[m]
        lines.append(f"| {m} | {s['category']} | {s['ratio_vs_sah']:.4f} | {s['ci_upper_vs_sah']:.4f} | {s['ratio_vs_plain']:.4f} | "
                     f"{s['ci_upper_vs_plain']:.4f} | {s['counted_ratio_vs_sah']:.4f} | {s['aa_ratio']:.4f} | "
                     f"{100.0 * s['aa_half_width']:.3f} % | {s['distinct_picked_trees']} | {s['rejected_picks']} | "
                     f"{s['delta_pearson_r']:.3f} | {s['usable_tree_bytes'] / 1048576.0:.2f} | {s['distinct_picked_bytes'] / 1048576.0:.2f} |")
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        # The control first: one per type, drawn with idea 56's bootstrap, seeded per type from idea 85's CI seed.
        resamples, level = int(BASE["control_resamples"]), BAR.CI_LEVEL
        seed = BAR.CI_SEED + int(BASE["control_seed_offset"])

        def draws_for(i: int, n: int):
            return K.split_bootstrap_draws(n, resamples, seed + i)

        controls = P.type_controls(scores, ALL_TYPES, draws_for, level, float(BASE["aa_ratio_max"]), float(BASE["aa_half_width_max"]))
        for c in controls:
            for key in ("median", "ci_lower", "ci_upper", "half_width"):
                ctx.metrics[f"control_{key}_{c['type']}"] = round(float(c[key]), 9)
        if ctx.mode == "full":
            short = [c["type"] for c in controls if c["meshes"] != int(BASE["per_category"])]
            if short or len(controls) != len(ALL_TYPES):
                raise fc.StepFailed(f"the control does not rest on {BASE['per_category']} meshes of every type: {short or 'a type has no mesh'}")
        failing = P.failing_types(controls)
        report = ctx.stage_dir / "gate_summary.md"
        head = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", ""]
        if ctx.mode == "full" and failing:
            lines = head + control_lines(controls, scores) + [""] + mesh_lines(scores) + [
                "", f"The A/A control fails for {', '.join(failing)}. No gate is read.", ""]
            report.write_text("\n".join(lines), encoding="utf-8")
            print("\n".join(lines))
            raise Incomplete(f"the A/A control fails for these types: {', '.join(failing)}; see {report.name}")

        rows = F85.category_rows(scores, "ratio_vs_sah", BAR.CI_RESAMPLES, BAR.CI_SEED, BAR.CI_LEVEL)
        problem = F85.row_count_problem(rows, int(BASE["per_category"]), len(SINGLES)) if ctx.mode == "full" else ""
        if problem:
            raise fc.StepFailed(problem)
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        plain_rows = F85.category_rows(scores, "ratio_vs_plain", BAR.CI_RESAMPLES, BAR.CI_SEED, BAR.CI_LEVEL)
        lines = head + control_lines(controls, scores) + [
            "", "The statistic is the category's median time ratio over the single-object meshes' median. Below 1 means the "
            "category gains more.", "",
            "| category | meshes | single-object meshes | median pick/SAH | single-object median | statistic | CI upper | gate |",
            "|---|---:|---:|---:|---:|---:|---:|---|"]
        for r in rows:
            ok = "pass" if GATE_SPEC.unit_passes(r) else "fail"
            lines.append(f"| {r['unit']} | {r['meshes']} | {r['single_meshes']} | {r['median_category']:.4f} | "
                         f"{r['median_singles']:.4f} | {r['ratio']:.4f} | {r['ci_upper']:.4f} | {ok} |")
        lines += ["", "## The same statistic against plain bvh-index (reported, not gated)", "",
                  "This isolates the pick from `bvh-index` itself.", "",
                  "| category | median pick/plain | single-object median | statistic | CI lower | CI upper |", "|---|---:|---:|---:|---:|---:|"]
        for r in plain_rows:
            lines.append(f"| {r['unit']} | {r['median_category']:.4f} | {r['median_singles']:.4f} | {r['ratio']:.4f} | "
                         f"{r['ci_lower']:.4f} | {r['ci_upper']:.4f} |")
        lines += ["", "## Median per type (reported, not gated)", "",
                  "| type | meshes | pick/SAH | pick/plain | counted against time, Pearson r |", "|---|---:|---:|---:|---:|"]
        for t in F85.type_medians(scores):
            lines.append(f"| {t['type']} | {t['meshes']} | {t['ratio_vs_sah']:.4f} | {t['ratio_vs_plain']:.4f} | {t['delta_pearson_r']:.3f} |")
        lines += [""] + mesh_lines(scores) + ["", "## What this does not say", "",
                  "- A PASS is about the whole method. The plain bvh-index table says how much of it is the pick.",
                  "- Category labels come from Objaverse tags and are approximate. All views are exterior.",
                  "- Traversal only, one thread, one laptop, 153 prebuilt trees per mesh.",
                  "- The three categories share one single-object group, so their comparisons are not independent.",
                  "- The control is pooled per type: one biased mesh can hide inside its type's median. Its own figures are shown above.",
                  "- Quick runs time one mesh per type with 5 rounds, each type's control rests on that one mesh, and are never a verdict.", ""]
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "the A/A control per type, the statistic per category, gate_summary.md, PASS/FAIL (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(units=sorted(TABLE), repeats=int(BASE["repeats"]), expected_units=len(SCENES)),
    # Quick: the cheapest mesh of each type, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(units=F85.C.cheapest_per_category(TABLE, ALL_TYPES), repeats=int(BASE["quick_repeats"]), expected_units=len(SCENES)),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[prepare_stage(), S.build_stage(CFG), S.time_stage(CFG), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
