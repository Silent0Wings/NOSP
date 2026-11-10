"""
Idea 85 - do architecture, clutter and interior scenes gain more from idea 75's pick than single objects do, on new meshes?
Plan: .ignore/implementation/plan_root_bvh_scene_type.md.

    prepare  the pinned manifest, 8 new meshes per type, nothing used by ideas 75, 78 or 81
    build    idea 81's stage: the pins, idea 80's tool and its --self-check
    measure  per mesh, cheapest first: disk check, dataset, poses, idea 75's tool on the 153 planes
    picks    per mesh: idea 76's kNN lookup tuned and fitted on training rows, for the cap views
    time     idea 81's stage: idea 80's tool on the cap views, cheapest first
    score    idea 81's stage: idea 80's scoring per mesh, and the A/A check (Incomplete when noisy or biased)
    summary  the statistic per category, the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
for _p in (_playground / "_shared", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
_sweep = _playground / "81_root_bvh_time_wider" / "scripts"
if str(_sweep) not in sys.path:
    sys.path.append(str(_sweep))

import scene_core as C  # noqa: E402
import sweep_core as S  # noqa: E402  (idea 81, pinned; it loads idea 80's and idea 78's flows by path)
import flow_common as fc  # type: ignore # noqa: E402
import stages as ST  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

F80, F78, T, K, BAR, KNN = S.F80, S.F78, S.T, S.K, S.BAR, S.KNN
W, BP = F78.W, F78.BP

BASE: Dict[str, Any] = json.loads((IDEA / "configs" / "scene.json").read_text(encoding="utf-8"))
SCENES: List[str] = list(BASE["scene_categories"])
SINGLES: List[str] = list(BASE["single_categories"])
ALL_TYPES: List[str] = SCENES + SINGLES
MANIFEST = fc.REPO / BASE["manifest"]

# Plan section 2, copied verbatim.
GATE = ("for every category (architecture, clutter, interior), on 8 new meshes of that category and 24 new single-object "
        "meshes (8 each of organic, thin and lowpoly), none used in ideas 75, 78 or 81, on the held-out unseen directions "
        "(cap_holdout): the median over the category's meshes of pooled median traversal time of idea 75's per-view pick "
        "/ pooled median traversal time of the default SAH tree, divided by the same median over the single-object "
        "meshes, < 1, and the upper end of its 95 % bootstrap CI over meshes < 1. An A/A control of two separate copies "
        "of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every "
        "mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.")

CRITERIA = (Criterion("median_ratio_vs_singles", "<", 1.0), Criterion("ci_upper_vs_singles", "<", 1.0))
GATE_SPEC = GateSpec(
    quantifier="every", unit="category",
    criteria=CRITERIA,
    quantifier_phrase="for every category (architecture, clutter, interior)",
    min_units=3,
    model_scored=False,
    baseline="the default SAH tree per mesh, then the median over 24 new single-object meshes, in time on the same cap views",
    notes="the statistic is a ratio of medians over meshes, with a CI over meshes; the A/A control is checked on every "
          "mesh before the gate; the same statistic against plain bvh-index and every per-mesh figure are reported, never gated")
DECLARED = "Gate declared before any code or run (plan_root_bvh_scene_type.md section 2)"
MESH_CRITERIA = (Criterion("ratio_vs_sah", "<", 1.0), Criterion("ci_upper_vs_sah", "<", 1.0))  # recorded per mesh, never decided on


def load_table() -> Dict[str, Any]:
    """The mesh table and each type's shortfall, from the manifest if it is there. Nothing is measured here."""
    entries = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.is_file() else []
    old = W.load_manifest(_playground / "78_root_bvh_wider_meshes" / "configs" / "meshes.json")
    table, short = C.select_new_meshes(entries, {e["name"] for e in old}, {e["uid"] for e in old}, ALL_TYPES,
                                       int(BASE["per_category"]), BASE["mesh_dir"])
    return {"table": table, "short": short}


_LOADED = load_table()
TABLE: Dict[str, Dict[str, Any]] = _LOADED["table"]
SHORT: Dict[str, int] = _LOADED["short"]
# The shape idea 81's stages read: one 64-ray unit per mesh, under this idea's own order seed.
CFG: Dict[str, Any] = {**BASE, "meshes": TABLE,
                       "units": {m: {"mesh": m, "rays": int(BASE["rays"]), "seed": int(BASE["order_seed"])} for m in TABLE}}


# -- pure rules (tested without binaries) ------------------------------------------------------------------------

def manifest_problem(digest: str, pin: str, short: Mapping[str, int]) -> str:
    """What stops the flow before anything is measured, or an empty string."""
    if not pin:
        return f"configs/scene.json has no manifest_sha256 (the manifest's sha256 is {digest}); fetch, then pin it"
    if digest != pin:
        raise fc.StepFailed(f"the manifest's sha256 is {digest}, pinned {pin}")
    if short:
        return "too few new meshes: " + ", ".join(f"{c} is short by {n}" for c, n in short.items())
    return ""


def category_rows(scores: Mapping[str, Mapping[str, Any]], key: str, resamples: int, seed: int, level: float) -> List[Dict[str, Any]]:
    """One row per scene category: the statistic of `key` against the single-object meshes present in `scores`."""
    single = [float(s[key]) for s in scores.values() if s["category"] in SINGLES]
    rows: List[Dict[str, Any]] = []
    single_draws = K.split_bootstrap_draws(max(len(single), 1), resamples, seed)
    for i, category in enumerate(SCENES):
        values = [float(s[key]) for s in scores.values() if s["category"] == category]
        draws = K.split_bootstrap_draws(max(len(values), 1), resamples, seed + 1 + i)
        stat = C.median_ratio_statistic(values, single, draws, single_draws, level)
        rows.append({"unit": category, "meshes": len(values), "single_meshes": len(single), **stat,
                     "median_ratio_vs_singles": stat["ratio"], "ci_upper_vs_singles": stat["ci_upper"]})
    return rows


def row_count_problem(rows: Sequence[Mapping[str, Any]], per_category: int, single_types: int) -> str:
    """A full run's rows must each rest on all their meshes; what is wrong, or an empty string."""
    wrong = [r["unit"] for r in rows if r["meshes"] != per_category or r["single_meshes"] != per_category * single_types]
    return f"these categories do not rest on all their meshes: {wrong}" if wrong else ""


def type_medians(scores: Mapping[str, Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Per scene type: its mesh count and the median of pick / SAH, pick / plain and the Pearson r. Types with no mesh are left out."""
    out: List[Dict[str, Any]] = []
    for category in ALL_TYPES:
        own = [s for s in scores.values() if s["category"] == category]
        if own:
            out.append({"type": category, "meshes": len(own),
                        **{k: float(np.median([float(s[k]) for s in own])) for k in ("ratio_vs_sah", "ratio_vs_plain", "delta_pearson_r")}})
    return out


# -- stages ------------------------------------------------------------------------------------------------------

def prepare_stage() -> Stage:
    def fn(ctx: Context):
        if not MANIFEST.is_file():
            raise Incomplete(f"{BASE['manifest']} is missing; run tools/meshes/fetch_objaverse.py --per-category 12")
        problem = manifest_problem(fc.sha256_file(MANIFEST), str(BASE["manifest_sha256"]), SHORT)
        if problem:
            raise Incomplete(problem)
        for mesh in ctx.p["units"]:
            S.mesh_args(CFG["meshes"][mesh])  # a missing or changed mesh stops here
        ctx.metrics["meshes"] = len(ctx.p["units"])
        return {"meshes_selected": len(ctx.p["units"])}
    return Stage("prepare", fn, "the pinned manifest, then 8 new meshes per type, each file checked by sha256")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        gen = ST.require_binary("nosp_datagen.exe", "nosp_datagen (dataset and pose generator)")
        if not F78.TOOL.is_file():
            raise Incomplete(f"{F78.TOOL.name} is not built (idea 75, cpp/build_tool.bat)")
        views, shells, rays, seed = int(BASE["directions"]), BASE["shells"], int(BASE["rays"]), int(BASE["datagen_seed"])
        want = views * len(shells.split(","))
        threads = max(1, os.cpu_count() or 1)
        measured: Dict[str, Any] = {}
        for mesh in sorted(ctx.p["units"], key=lambda m: (CFG["meshes"][m]["triangles"], m)):
            entry = CFG["meshes"][mesh]
            problem = W.disk_problem(shutil.disk_usage(ctx.stage_dir).free, float(BASE["min_free_gb"]), mesh)
            if problem is not None:
                raise Incomplete(problem)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            args = S.mesh_args(entry)
            t0 = time.time()
            tag = W.dataset_tag(mesh, views, rays, seed, shells, entry["sha256"])
            dataset = fc.ensure_dataset(ST.CACHE / f"{tag}.nospds", views=views, radius_scales=shells, rays=rays, seed=seed,
                                        existing=None, log_dir=folder, extra_args=[str(a) for a in args])
            poses = folder / "poses.csv"
            fc.run([gen, "--dump-poses", poses, *args, "--views", str(views), "--radius-scales", shells, "--seed", str(seed)],
                   log=folder / "dump_poses.log")
            if not poses.is_file() or BP.read_pose_count(poses) != want:
                raise fc.StepFailed(f"{mesh}: the pose list does not hold {want} poses")
            prefix = folder / "x75"
            fc.run([F78.TOOL, "--poses", poses, "--out", prefix, *args, "--rays", rays, "--bucket", BASE["bucket"],
                    "--bins", BASE["bins"], "--ct", BASE["ct"], "--ci", BASE["ci"], "--threads", threads], log=folder / "tool.log")
            costs = F78.R.read_costs_bin(Path(f"{prefix}_costs.bin"), want)
            plain = F78.R.read_plain_csv(Path(f"{prefix}_plain.csv"), want)
            np.savez(folder / "costs.npz", joined=F78.R.joined_matrix(costs), plain=plain)
            measured[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "dataset": Path(dataset).as_posix(),
                              "seconds": round(time.time() - t0, 1), "category": entry["category"]}
            print(f"  {mesh}: {measured[mesh]['seconds']} s")
        ctx.metrics["meshes_measured"] = len(measured)
        return {"recorded": measured}
    return Stage("measure", fn, "per mesh, cheapest first: disk check, dataset, poses, idea 75's tool on the 153 planes")


def picks_stage() -> Stage:
    def fn(ctx: Context):
        picked: Dict[str, Any] = {}
        for mesh, info in ctx.out["recorded"].items():
            folder = ctx.root / info["dir"]
            data = W.load_wider_mesh(Path(info["dataset"]), folder / "poses.csv", mesh)
            with np.load(folder / "costs.npz") as z:
                joined, plain = np.asarray(z["joined"], np.float64), np.asarray(z["plain"], np.float64)
            cap, train = np.asarray(data.cap_rows, np.int64), np.asarray(data.train_rows, np.int64)
            if len(cap) != int(BASE["cap_views"]):
                raise fc.StepFailed(f"{mesh}: {len(cap)} cap views, the plan says {BASE['cap_views']}")
            priced = F80.priced_matrix(joined, plain)
            params = KNN.tune(data, priced, F78.CFG["knn_grid"])
            picks = np.asarray(KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"]), np.int64)
            seconds = []
            for _ in range(int(BASE["fit_predict_repeats"])):
                t0 = time.perf_counter()
                KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"])
                seconds.append(time.perf_counter() - t0)
            rejected = ~np.isfinite(joined[cap, picks])
            sah = np.asarray(data.sah, np.float64)
            out = ctx.stage_dir / mesh
            out.mkdir(parents=True, exist_ok=True)
            np.savez(out / "picks.npz", cap=cap, picks=picks, rejected=rejected, sah_cap=sah[cap], plain_cap=plain[cap],
                     pick_cost=F80.pick_costs(joined, plain, cap, picks), direction_id=np.asarray(data.direction_id)[cap])
            picked[mesh] = {"dir": out.relative_to(ctx.root).as_posix(), "poses": str(folder / "poses.csv"),
                            "knn": {k: params[k] for k in ("k", "beta", "lam")},
                            "fit_predict_ms_per_view": 1000.0 * statistics.median(seconds) / len(cap),
                            "rejected_picks": int(rejected.sum())}
        return {"picked": picked}
    return Stage("picks", fn, "per mesh: idea 76's kNN lookup tuned and fitted on training rows, for the cap views")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        resamples, seed, level = BAR.CI_RESAMPLES, BAR.CI_SEED, BAR.CI_LEVEL
        rows = category_rows(scores, "ratio_vs_sah", resamples, seed, level)
        problem = row_count_problem(rows, int(BASE["per_category"]), len(SINGLES)) if ctx.mode == "full" else ""
        if problem:
            raise fc.StepFailed(problem)
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        plain_rows = category_rows(scores, "ratio_vs_plain", resamples, seed, level)
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "The statistic is the category's median time ratio over the single-object meshes' median. Below 1 means the "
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
        for t in type_medians(scores):
            lines.append(f"| {t['type']} | {t['meshes']} | {t['ratio_vs_sah']:.4f} | {t['ratio_vs_plain']:.4f} | {t['delta_pearson_r']:.3f} |")
        lines += ["", "## Every mesh (reported, not gated)", "",
                  "| mesh | type | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | "
                  "distinct picked | rejected picks | Pearson r | usable trees MB | picked trees MB |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for m in sorted(scores, key=lambda n: (ALL_TYPES.index(scores[n]["category"]), scores[n]["ratio_vs_sah"])):
            s = scores[m]
            lines.append(f"| {m} | {s['category']} | {s['ratio_vs_sah']:.4f} | {s['ci_upper_vs_sah']:.4f} | {s['ratio_vs_plain']:.4f} | "
                         f"{s['ci_upper_vs_plain']:.4f} | {s['counted_ratio_vs_sah']:.4f} | {s['aa_ratio']:.4f} | "
                         f"{100.0 * s['aa_half_width']:.3f} % | {s['distinct_picked_trees']} | {s['rejected_picks']} | "
                         f"{s['delta_pearson_r']:.3f} | {s['usable_tree_bytes'] / 1048576.0:.2f} | {s['distinct_picked_bytes'] / 1048576.0:.2f} |")
        lines += ["", "## What this does not say", "",
                  "- A PASS is about the whole method. The plain bvh-index table says how much of it is the pick.",
                  "- Category labels come from Objaverse tags and are approximate. All views are exterior.",
                  "- Traversal only, one thread, one laptop, 153 prebuilt trees per mesh.",
                  "- The three categories share one single-object group, so their comparisons are not independent.",
                  "- Quick runs time one mesh per type with 5 rounds and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "the statistic per category, gate_summary.md, PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(units=sorted(TABLE), repeats=int(BASE["repeats"]), expected_units=len(SCENES)),
    # Quick: the cheapest mesh of each type, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(units=C.cheapest_per_category(TABLE, ALL_TYPES), repeats=int(BASE["quick_repeats"]), expected_units=len(SCENES)),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[prepare_stage(), S.build_stage(CFG), measure_stage(), picks_stage(), S.time_stage(CFG),
            S.score_stage(CFG, MESH_CRITERIA), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
