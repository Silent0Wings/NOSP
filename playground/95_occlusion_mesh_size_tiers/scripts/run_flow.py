"""
Idea 95 - the occlusion mesh across mesh sizes: idea 93's pooled GPU draw question (the kept mesh of idea 89's network arm
against that of its exact back-face arm, N = 512 draws per GL_TIME_ELAPSED query on the RTX 3080, idea 89's far cap views)
asked once per size tier, on merged meshes of about 100k, 250k and 500k triangles built from idea 89's gated Objaverse
meshes. Plan: .ignore/implementation/plan_occlusion_mesh_size_tiers.md (sections 2 to 4).

How the reuse works. The flows of ideas 79, 85, 89, 92 and 93 are loaded by path under private names (each is called
run_flow.py), then these module attributes are REBOUND, as idea 89 does with idea 79's. No file of theirs is edited:
    M79.IDEA, BAR, PANEL, CFG       this folder; mesh_source; the merged meshes' path and sha256 (filled by bind());
                                    idea 79's buckets.json with this idea's pins and sources folder
    M79.GATE, GATE_SPEC, DECLARED   idea 89's per-mesh gate (idea 79's score stage reads its criteria), reported only
    F85.CFG["meshes"]               the merged meshes (path, sha256, triangles, tier as the category), filled by bind()
    F92.CFG, TOOL, MS, PANEL, IDEA79_ROOT   this config, idea 92's recorded tool, mesh_source, the merged entries, this
                                    run's output root (the draw reads the masks this run trained)
    F93.CFG, TOOL                   this config and the same tool, for idea 93's tool stage (its pin check)
The pins in configs/size_tiers.json catch a change to any of those files.

    pins, tool    idea 79's stages: sha256 of every reused file (an empty pin is INCOMPLETE); idea 79's tool --self-check
    draw_tool     idea 93's stage: idea 92's tool at its pin, then --self-check (no rebuild), before hours of datagen
    merge         the member lists (seed 20261246), the merged .obj files, their sha256 against merged_pins, a manifest
    costs         idea 85's measure stage on the merged meshes: dataset (cached per file), poses, idea 75's cost matrix
    sources       the cost matrix's shape (idea 89's check), copied where idea 79's score stage reads it; digests recorded
    prepare .. mesh_score   idea 79's stages over the merged meshes, as idea 89 runs them (a gated mesh failing the
                  precheck ends a full run FAIL, idea 79's own rule)
    mesh_summary  idea 79's summary of idea 89's per-mesh gate, reported only (its decision is dropped)
    inputs        this run's gated, not demoted merged meshes, masks and far cap views; a short tier is INCOMPLETE
    check         before the draw: one shared direction set; idea 89's hole shares read (reported)
    draw          idea 92's stage: the tool with --draws 512 on the RTX 3080 (its header must name it), rows checked
    score         per tier: idea 93's pooled A/A control and pooled worst-seed median with its joint CI; reported figures
    summary       the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import functools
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

# This idea's own modules first: another idea's folder, inserted on sys.path by the loads below, cannot shadow them.
import size_core as Z  # noqa: E402  (this idea's pure rules: the gate, the tiers, the member lists, the grid)
import mesh_merge as MM  # noqa: E402  (this idea's merger)
import mesh_source as MS  # noqa: E402  (this idea's mesh source, idea 89's closed_source interface over this run)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "size_tiers.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow). A pin mismatch is not an
    import error (--list and --describe-gate still work): the pins stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


# Idea 89's flow loads idea 79's and rebinds it; idea 93's loads idea 92's and points it at idea 93's config. Every
# rebinding below comes after all the loads, so this idea's values are the last ones written.
F89 = _load("idea89_flow", CFG["flows"]["idea89"])
M79 = F89.M79
F85 = _load("idea85_flow", CFG["flows"]["idea85"])
F93 = _load("idea93_flow", CFG["flows"]["idea93"])
F92, P = F93.F92, F93.P
G, K, BAR = F92.G, F92.K, F92.BAR

GATE = Z.GATE
DECLARED = Z.DECLARED
GATE_SPEC = Z.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
CFG79: Dict[str, Any] = {**M79.CFG, "pins": CFG["pins"], "joined_root": CFG["sources_dir"]}
PANEL: Dict[str, Any] = {"meshes": {}}  # the merged meshes' path and sha256, filled by bind()

# The rebinding (see the docstring). The reused stage functions read these names at call time.
M79.IDEA = IDEA
M79.BAR = MS
M79.PANEL = PANEL
M79.CFG = CFG79
M79.GATE, M79.GATE_SPEC = F89.GATE, F89.GATE_SPEC
M79.DECLARED = ("Idea 89's per-mesh gate on idea 95's merged meshes, reported only; idea 95 decides per size tier in its "
                "own summary (plan_occlusion_mesh_size_tiers.md section 2)")
F92.CFG, F92.TOOL, F92.MS, F92.PANEL = CFG, TOOL, MS, PANEL
F93.CFG, F93.TOOL = CFG, TOOL

guarded = M79.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def bind(ctx: Context) -> None:
    """Points the reused stages at this run's merged meshes: idea 79's and idea 92's mesh entries, idea 85's mesh table
    (from the merge stage's outputs), the mesh source's measured files (from the costs stage's), idea 92's root. Run first
    in every reused stage, so a resumed run binds as a fresh one does."""
    merged = ctx.out.get("merged", {})
    PANEL["meshes"] = {m: {"path": e["path"], "sha256": e["sha256"]} for m, e in merged.items()}
    F85.CFG = {**F85.CFG, "meshes": {m: {"path": e["path"], "sha256": e["sha256"], "triangles": int(e["triangles"]),
                                         "category": e["tier"]} for m, e in merged.items()}}
    F92.IDEA79_ROOT = ctx.root
    MS.bind(ctx.root, ctx.out.get("recorded", {}))


def reused(stage: Stage, name: str = "") -> Stage:
    """Another idea's stage, under this idea's name when its own would clash, with bind() run first."""
    @functools.wraps(stage.fn)
    def fn(ctx: Context):
        bind(ctx)
        return stage.fn(ctx)
    return Stage(name or stage.name, fn, stage.doc)


# -- stages ---------------------------------------------------------------------------------------------------------

def members_of_idea89() -> Dict[str, Any]:
    """Idea 89's gated, not demoted Objaverse meshes (plan section 3): (triangles, closed triangles) from its prepare
    stage's topology, and each one's .obj entry (path, sha256) from its closed.json."""
    state_path = fc.REPO / CFG["source_output"] / "state.json"
    if not state_path.is_file():
        raise Incomplete(f"idea 89's full run is not on disk ({state_path} is missing); its gated meshes are the members")
    stages = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
    if not all(s in stages for s in ("prepare", "measure")):
        raise Incomplete("idea 89's state.json lacks its prepare or measure stage")
    prep, demoted = stages["prepare"]["outputs"], stages["measure"]["outputs"]["demoted"]
    table = json.loads((fc.REPO / CFG["member_table"]).read_text(encoding="utf-8"))["meshes"]
    names = [m for m in prep["gated"] if m not in demoted and m in table and m not in CFG["left_out"]]
    topo = {m: prep["meshes"][m]["topology"] for m in names}
    return {"counts": {m: (int(topo[m]["triangles"]), int(topo[m]["closed_triangles"])) for m in names},
            "files": {m: table[m] for m in names}}


def merge_stage() -> Stage:
    def fn(ctx: Context):
        if [tuple(t.values()) for t in CFG["tiers"]] != [tuple(t) for t in Z.TIERS]:
            raise fc.StepFailed(f"configs/size_tiers.json tiers {CFG['tiers']} differ from size_core.TIERS {Z.TIERS}")
        src = members_of_idea89()
        groups = Z.draw_groups(src["counts"], seed=int(CFG["merge_seed"]))
        short = Z.tier_shortfalls({g: e["tier"] for g, e in groups.items()}, list(groups)) if ctx.mode == "full" else []
        if short:
            raise fc.StepFailed("the member draw left a tier short: " + "; ".join(short))
        digests: Dict[str, str] = {}
        merged: Dict[str, Any] = {}
        pending: Dict[str, str] = {}
        changed: List[str] = []
        for name in ctx.p["mesh_names"]:
            group = groups[name]
            paths = []
            for member in group["members"]:
                path = fc.REPO / src["files"][member]["path"]
                if not path.is_file():
                    raise Incomplete(f"{name}: the member file {path} is missing")
                if member not in digests:
                    digests[member] = fc.sha256_file(path)
                if digests[member] != src["files"][member]["sha256"]:
                    raise fc.StepFailed(f"{member}: sha256 {digests[member]}, idea 89 pinned {src['files'][member]['sha256']}")
                paths.append(path)
            out = ctx.stage_dir / f"{name}.obj"
            made = MM.merge_obj(paths, out, gap=float(CFG["merge_gap"]))
            counted = [src["counts"][m][0] for m in group["members"]]
            if made["member_triangles"] != counted:
                raise fc.StepFailed(f"{name}: the merger reads {made['member_triangles']} triangles per member, idea 89's "
                                    f"tool {counted}")
            if group["tier"] != Z.QUICK_TIER and Z.tier_of(made["triangles"]) != group["tier"]:
                raise fc.StepFailed(f"{name}: {made['triangles']} triangles, outside its tier {group['tier']}")
            pin = str(CFG["merged_pins"].get(name, ""))
            if not pin:
                pending[name] = made["sha256"]
            elif pin != made["sha256"]:
                changed.append(f"{name} is {made['sha256']}, pinned {pin}")
            merged[name] = {"path": out.relative_to(fc.REPO).as_posix(), "sha256": made["sha256"], "tier": group["tier"],
                            "triangles": made["triangles"], "vertices": made["vertices"], "members": group["members"],
                            "closed_triangles": group["closed_triangles"],
                            "closed_share": group["closed_triangles"] / made["triangles"]}
            print(f"  {name}: {len(group['members'])} members, {made['triangles']} triangles, closed share "
                  f"{merged[name]['closed_share']:.4f}, tier {group['tier']}")
        manifest = ctx.stage_dir / "manifest.json"
        manifest.write_text(json.dumps({"seed": int(CFG["merge_seed"]), "gap": float(CFG["merge_gap"]),
                                        "member_sha256": digests, "merged": merged}, indent=1), encoding="utf-8")
        if changed:
            raise fc.StepFailed("merged meshes differ from configs/size_tiers.json merged_pins: " + "; ".join(changed))
        if pending:
            raise Incomplete("configs/size_tiers.json merged_pins are not recorded yet; digests to paste: "
                             + json.dumps(pending, sort_keys=True))
        ctx.metrics["meshes_merged"] = len(merged)
        return {"merged": merged, "manifest": manifest.relative_to(ctx.root).as_posix()}
    return Stage("merge", guarded(fn), "member lists from a fixed seed, the merged .obj files and their sha256 pins, a manifest")


def sources_stage() -> Stage:
    """Idea 89's sources stage checks pins of files that finished runs of other ideas wrote; here the files are this run's
    own (the costs stage's), so no pin can be recorded before the run. The digests are recorded, the merged file is
    checked against the merge manifest, and the shape check and copy are idea 89's."""
    def fn(ctx: Context):
        bind(ctx)
        found: Dict[str, Dict[str, str]] = {}
        copied: Dict[str, str] = {}
        for mesh in ctx.p["mesh_names"]:
            dataset, poses = MS.measured_files(mesh)
            files = {"costs": MS.cost_source(mesh), "dataset": dataset, "poses": poses,
                     "mesh": fc.REPO / ctx.out["merged"][mesh]["path"]}
            for key, path in files.items():
                if not path.is_file():
                    raise Incomplete(f"{mesh}: the {key} file {path} is missing")
            found[mesh] = {f"{key}_sha256": fc.sha256_file(path) for key, path in files.items()}
            if found[mesh]["mesh_sha256"] != ctx.out["merged"][mesh]["sha256"]:
                raise fc.StepFailed(f"{mesh}: the merged file changed since the merge stage")
            with np.load(files["costs"]) as z:
                joined, plain = np.asarray(z["joined"]), np.asarray(z["plain"])
            if joined.shape != (MS.VIEWS, MS.CANDIDATES) or plain.shape != (MS.VIEWS,):
                raise fc.StepFailed(f"{mesh}: joined is {joined.shape} and plain {plain.shape}, expected "
                                    f"{(MS.VIEWS, MS.CANDIDATES)} and {(MS.VIEWS,)}")
            dest = MS.sources_dir() / mesh / "joined.npz"
            dest.parent.mkdir(parents=True, exist_ok=True)
            np.savez(dest, joined=joined, plain=plain)
            copied[mesh] = M79._rel(ctx, dest)
        return {"sources": found, "copied": copied}
    return Stage("sources", guarded(fn), "each merged mesh's cost matrix checked for shape and copied where idea 79's "
                                         "score stage reads it; digests recorded")


def mesh_summary_stage() -> Stage:
    inner = M79.summary_stage()

    def fn(ctx: Context):
        bind(ctx)
        out = dict(inner.fn(ctx) or {})
        decision = out.pop("_decision", None) or {}
        return {"mesh_report": decision.get("report"), "mesh_gate": decision.get("verdict")}
    return Stage("mesh_summary", fn, "idea 79's summary of idea 89's per-mesh gate on the merged meshes, reported only "
                                     "(its decision is dropped)")


def closure_stage() -> Stage:
    """Right after idea 79's prepare: idea 79's tool's closed triangles per merged mesh against the merger's sum of idea 89's
    member counts. The tool welds vertices bit-exactly, and moving members onto the grid rounds some vertices together or
    apart, so the two differ by a few percent (full run 1: 0.1 % to 4.2 %). The difference is reported; the tool's own
    count is what idea 89's rule reads, so the stage ends the run only when a merged mesh is not gated by it (the closed
    share below min_closed_share), before hours of labels and training (audit S2; owner round 47)."""
    def fn(ctx: Context):
        prep, merged = ctx.out["meshes"], ctx.out["merged"]
        report: Dict[str, Any] = {}
        for m in merged:
            tool, members = int(prep[m]["topology"]["closed_triangles"]), int(merged[m]["closed_triangles"])
            report[m] = {"tool": tool, "members": members, "relative_difference": (tool - members) / max(members, 1),
                         "closed_share": float(prep[m]["closed_share"]), "gated": bool(prep[m]["gated"])}
            print(f"  {m}: closed triangles tool {tool}, members {members} ({100.0 * report[m]['relative_difference']:+.2f} %), "
                  f"closed share {report[m]['closed_share']:.4f}, {'gated' if report[m]['gated'] else 'NOT gated'}")
        open_ = [m for m, r in report.items() if not r["gated"]]
        if open_:
            raise Incomplete("merged meshes not gated by idea 89's closed-share rule after merging (BLOCKED): "
                             + ", ".join(open_))
        path = ctx.stage_dir / "closure.json"
        path.write_text(json.dumps(report, indent=1), encoding="utf-8")
        return {"closure": str(path)}
    return Stage("closure", guarded(fn), "idea 79's closed triangles per merged mesh against the members' sum (reported); "
                                         "a merged mesh not gated ends the run")


def inputs_stage() -> Stage:
    """Idea 92's inputs stage reads idea 89's finished run and needs 35 meshes; this one reads this run's outputs."""
    def fn(ctx: Context):
        bind(ctx)
        prep, trained, demoted, merged = ctx.out["meshes"], ctx.out["trained"], ctx.out["demoted"], ctx.out["merged"]
        mismatch = G.config_mismatches(CFG, CFG79, G.GEOMETRY_KEYS)
        if mismatch:
            raise fc.StepFailed("configs/size_tiers.json does not match idea 79's buckets.json: " + "; ".join(mismatch))
        recount = [m for m in ctx.out["gated"] if int(prep[m]["triangles"]) != int(merged[m]["triangles"])]
        if recount:
            raise fc.StepFailed(f"idea 79's tool and the merger count different triangles on {recount}")
        kept = [m for m in ctx.out["gated"] if m not in demoted]
        short = Z.tier_shortfalls({m: e["tier"] for m, e in merged.items()}, kept) if ctx.mode == "full" else []
        if short:
            raise Incomplete("a tier has fewer than 3 merged meshes kept by idea 89's rules (BLOCKED): " + "; ".join(short))
        order = sorted(kept, key=lambda m: (int(prep[m]["triangles"]), m))
        if not order:
            raise Incomplete("no merged mesh is gated and not demoted")
        meshes: Dict[str, Any] = {}
        used: set = set()
        for mesh in order:
            info = prep[mesh]
            masks: Dict[str, str] = {}
            for s in ctx.p["seeds"]:
                rec = trained.get(mesh, {}).get(str(s))
                if rec is None or not (ctx.root / rec["mask"]).is_file():
                    raise Incomplete(f"{mesh}: no mask on disk for seed {s}")
                masks[str(s)] = str(ctx.root / rec["mask"])
                used.add(rec["mask"])
            data = MS.load_mesh(mesh)
            cap_far = G.far_rows(data.cap_rows, data.shell_id, CFG["far_shell_indices"])
            if cap_far.size == 0:
                raise Incomplete(f"{mesh}: no cap view lies at the far shells")
            meshes[mesh] = {"triangles": int(info["triangles"]), "fovy": float(info["fovy"]), "tier": merged[mesh]["tier"],
                            "rig_centre": [float(v) for v in info["rig_centre"]],
                            "distances": [float(v) for v in info["distances"]],
                            "mesh_args": [str(a) for a in M79.mesh_args(mesh)], "masks": masks,
                            "poses": str(MS.PANEL_DIR / mesh / "poses.csv"), "cap_far_rows": [int(v) for v in cap_far],
                            "direction_id": [int(v) for v in np.asarray(data.direction_id)[cap_far]],
                            "closed_share": float(info["closed_share"])}
            print(f"  {mesh}: {info['triangles']} triangles ({merged[mesh]['tier']}), {len(cap_far)} far cap views")
        provenance = [p for p in ctx.out.get("prediction_provenance", []) if p.get("csv") in used]
        if not provenance:
            raise Incomplete("this run's train stage records no prediction provenance for the masks used here")
        ctx.metrics["meshes_selected"] = len(order)
        # "meshes" now holds the draw entries idea 92's draw stage reads; idea 79's stages, which read its prepare
        # entries under the same key, all run before this one.
        return {"meshes": meshes, "order": order, "prediction_provenance": provenance}
    return Stage("inputs", guarded(fn), "this run's gated, not demoted merged meshes, masks and far cap views; a short "
                                        "tier is INCOMPLETE")


def check_stage() -> Stage:
    def fn(ctx: Context):
        order = list(ctx.out["order"])
        ids = np.unique(np.asarray(ctx.out["meshes"][order[0]]["direction_id"], np.int64))
        differ = [m for m in order
                  if not np.array_equal(np.unique(np.asarray(ctx.out["meshes"][m]["direction_id"], np.int64)), ids)]
        if differ:
            raise Incomplete(f"the joint bootstrap needs one shared direction set; these meshes differ from {order[0]}'s: "
                             + ", ".join(differ))
        try:
            path = Path(ctx.out["scores"])  # idea 79's scores.json (mesh_score); this idea's own score writes tier_scores
            gated = json.loads(path.read_text(encoding="utf-8"))["gated"]
            shares = {m: float(gated[m]["gate"]["worst_view_hole_share"]) for m in order}
            holes = F93.hole_meshes(path, float(CFG["hole_limit"]), order)
        except (OSError, KeyError, ValueError) as exc:
            raise Incomplete(f"idea 79's scores of this run (for the reported hole shares) cannot be read: {exc}") from exc
        print(f"  {len(order)} meshes share {ids.size} directions; {len(holes)} over idea 89's hole limit (reported)")
        return {"direction_ids": [int(v) for v in ids], "hole_shares": shares, "hole_meshes": holes}
    return Stage("check", guarded(fn), "before the draw: one shared direction set; idea 89's hole shares read (reported)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info, draw = ctx.out["meshes"][mesh], ctx.out["drawn"][mesh]
            renderer = G.renderer_problem(draw["header"], CFG["renderer_required"])  # idea 92's draw checks it too
            if renderer:
                problems.append(f"{mesh}: {renderer}")
            _, rows = G.read_draw_csv(ctx.root / draw["draw"])
            # Idea 92's tool keeps every uploaded slot resident and never checks for GPU out-of-memory; an evicted buffer
            # would time arms partly over PCIe (audit S1). Resident bytes: the last upload of each (entry, arm) slot.
            with open(ctx.root / draw["upload"], encoding="utf-8", newline="") as f:
                slots = {(r["entry"], r["arm"]): int(r["kept_triangles"]) for r in csv.DictReader(f)}
            vram_gb = sum(slots.values()) * float(CFG["bytes_per_triangle"]) / 1e9
            if vram_gb > float(CFG["vram_limit_gb"]):
                problems.append(f"{mesh}: {vram_gb:.2f} GB of kept meshes resident on the GPU, above "
                                f"{float(CFG['vram_limit_gb']):.1f} GB")
            directions = np.asarray(info["direction_id"], np.int64)
            sums[mesh] = F93.mesh_sums(rows, info["cap_far_rows"], directions, ids, seeds)
            per_mesh[mesh] = F92.score_mesh(mesh, rows, [], info["cap_far_rows"], directions, seeds, half, limit)
            per_mesh[mesh]["resident_gb"] = vram_gb
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        nets = [G.net_arm(s) for s in seeds]

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            # The tier's own pooled A/A control and gate statistic, over the tier's meshes only (plan section 2).
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(nets, "backface", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"net_vs_full": pooled(nets, "full", meshes),
                                        "backface_vs_full": pooled(["backface"], "full", meshes)}}
            ctx.metrics[f"median_ratio_vs_backface_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_backface_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled net/back-face {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"],
               "hole_meshes": ctx.out["hole_meshes"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint "
                                       "CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, shares = scores["units"], scores["per_mesh"], scores["hole_shares"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_backface": u["gate"]["median"],
                         "ci_upper_vs_backface": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        merged = ctx.out["merged"]
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | triangles | net / back-face (pooled, worst seed) | CI lower | CI upper | half-width "
                 "| A/A full_b / full | A/A half-width | gate |", "|---|---:|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            tri = sorted(int(merged[m]["triangles"]) for m in u["meshes"])
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {tri[0]} to {tri[-1]} | {_f(g['median'])} | "
                         f"{_f(g['ci_lower'])} | {_f(g['ci_upper'])} | {100.0 * g['half_width']:.3f} % | "
                         f"{_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). N = {CFG['draws']} draws per query, order "
                  f"seed {CFG['order_seed']}.", "", "## Per tier, reported with the gate", "",
                  "| tier | net / full (worst seed) | CI upper | back-face / full | CI upper |", "|---|---:|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['net_vs_full']['median'])} | {_f(r['net_vs_full']['ci_upper'])} | "
                         f"{_f(r['backface_vs_full']['median'])} | {_f(r['backface_vs_full']['ci_upper'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | members | triangles | closed share | net/back-face (worst seed) | CI upper | A/A ratio "
                  "| kept triangles: full, back-face, net (mean of seeds) | idea 89's worst hole share |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s, kept = per_mesh[m], per_mesh[m]["kept_triangles"]
                net = np.mean([kept[G.net_arm(x)] for x in ctx.p["seeds"]])
                lines.append(f"| {m} | {unit} | {len(merged[m]['members'])} | {merged[m]['triangles']} | "
                             f"{_f(merged[m]['closed_share'])} | {_f(s['gate']['ratio_vs_backface'])} | "
                             f"{_f(s['gate']['ci_upper_vs_backface'])} | {_f(s['control']['ratio'])} | "
                             f"{kept['full']:.0f}, {kept['backface']:.0f}, {net:.0f} | {_f(shares[m])} |")
        lines += ["", "Member lists, sha256 and the grid: the merge stage's manifest.json. Idea 89's per-mesh gate on these "
                  "meshes: the mesh_summary stage's gate_summary.md (reported).", "",
                  "## What this does not say", "",
                  "- A merged mesh is a scene of separate objects on a grid (unit-sized, 10 % gaps), not one large model.",
                  "- A pooled median per tier says the typical mesh of that tier draws faster; it does not say every mesh does.",
                  "- Idea 93's per-mesh figures on its 10 largest meshes were seen before this gate.",
                  "- As idea 92: one laptop and GPU model (RTX 3080 Laptop, 8 GB), the default material, a fixed 1024 x "
                  "1024 target, hot buffers.",
                  "- Holes are reported as raw data, not a caveat (owner round 45).",
                  f"- Quick runs merge the two smallest members, use one seed and {CFG['quick_repeats']} timed rounds, "
                  "and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params (as idea 89's), so a resumed run cannot skip `pins` onto
    # changed code. Directions stay at 32 in quick mode too: idea 92's tool reads the masks with idea 79's full geometry.
    common=dict(config=CFG, warmup=int(CFG["warmup"]), directions=int(CFG79["directions"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in CFG["pins"]}),
    # Full: 3 merged meshes per tier, all three seeds, 20 timed rounds of N = 512 draws.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Z.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), steps=int(CFG79["train"]["steps"]), repeats=int(CFG["repeats"])),
    # Quick: the two smallest members merged, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), steps=int(CFG79["train"]["quick_steps"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [reused(M79.pins_stage()), reused(M79.tool_stage()), reused(F93.tool_stage(), "draw_tool"), merge_stage(),
          reused(F85.measure_stage(), "costs"), sources_stage(), reused(M79.prepare_stage()), closure_stage(),
          reused(M79.labels_stage()),
          reused(M79.precheck_stage()), reused(M79.train_stage()), reused(M79.measure_stage()),
          reused(M79.score_stage(), "mesh_score"), mesh_summary_stage(), inputs_stage(), check_stage(),
          reused(F92.draw_stage()), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
