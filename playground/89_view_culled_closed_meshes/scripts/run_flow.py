"""
Idea 89 - view-culled closed meshes: idea 79's recipe (view-culled imposter buckets) run on the closed meshes already on
disk, idea 72's nine and the 72 Objaverse meshes of ideas 78 and 85. Idea 79's stages are called here, not copied.
Plan: .ignore/implementation/plan_view_culled_closed_meshes.md (sections 2 to 5).

How the reuse works. Idea 79's stage functions look up their module's globals when they run. This file loads idea 79's
run_flow.py by path under the private name "idea79_flow" (M79), then REBINDS these module attributes. Idea 79's files are
never edited:
    M79.BAR                    closed_source (the mesh source: idea 73's bar_core interface over the wider pool)
    M79.PANEL                  the mesh entries: idea 72's from panel.json, the Objaverse ones from closed.json
    M79.CFG                    idea 79's buckets.json, with this idea's pins and joined_root
    M79.GATE, GATE_SPEC, DECLARED   this idea's gate
    M79.IDEA                   this folder, so the summary names this idea
A change to idea 79's files changes this idea's runs; the pins in closed.json catch it.

Stages:
    sources   new, first: each mesh's cost matrix (and dataset, poses for an Objaverse mesh), sha256-checked against
              closed.json, then the cost matrix copied to this idea's sources folder (joined and plain)
    pins .. score   idea 79's stages, unchanged, over the pool
    shells    new, reported only: per far shell, back-face hit rays per view and the margin arm against each net arm
    summary   idea 79's summary, over this idea's gate

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
_scripts = Path(__file__).resolve().parent
for _p in (_shared, _scripts):  # inserted at the front: this idea's own scripts win on a name clash
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import closed_source as CS  # type: ignore # noqa: E402  (this idea's mesh pool; reads configs only at import)


def load_by_path(name: str, path: Path) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # before exec: dataclasses look their module up by name
    spec.loader.exec_module(module)
    return module


M79 = load_by_path("idea79_flow", _playground / "79_view_culled_imposter_buckets" / "scripts" / "run_flow.py")

CLOSED = CS.CLOSED
IDEA72 = CS.IDEA72
CFG: Dict[str, Any] = {**M79.CFG, "pins": CLOSED["pins"], "joined_root": CLOSED["sources_dir"]}
# Idea 72's radius scales by shell index ("0.4,0.6,1,2,4,8"), so the shells report can name the far shells 2, 4 and 8.
SHELL_SCALES = (0.4, 0.6, 1.0, 2.0, 4.0, 8.0)

# The sentence of plan section 2, verbatim (declared before any code or run; owner round 35, 2026-11-10). One string,
# split across literals only for line length.
GATE = ("for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85, at least 5 gated "
        "meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and "
        "8: pooled cost of the network arm (the exact back-face triangles plus the groups the network calls hidden) / "
        "pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below "
        "bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static "
        "root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of "
        "those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, "
        "land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read "
        "before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a "
        "view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the "
        "run INCOMPLETE.")

DECLARED = ("Gate declared before any code or run (plan_view_culled_closed_meshes.md section 2, owner round 35, "
            "2026-11-10)")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0),
              Criterion("ci_upper", "<", 1.0),
              Criterion("ratio_vs_bvh_index", "<", 1.0),
              Criterion("ratio_vs_best_fixed", "<", 1.0),
              Criterion("ratio_vs_backface", "<", 1.0),
              Criterion("worst_view_hole_share", "<=", 0.10)),
    quantifier_phrase="for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85",
    min_units=int(CFG["min_meshes"]),
    model_scored=True,
    baseline="the default SAH tree (ratio_vs_sah); plain bvh-index on the same cap views and rays (ratio_vs_bvh_index); "
             "the better of the two fixed-plane arms, each chosen on training views (ratio_vs_best_fixed: the best "
             "constant over SAH trees and the best static root over bvh-index); the exact back-face arm "
             "(ratio_vs_backface); the panel figures of idea 72's meshes are reported, never gated",
    min_views_full=CS.DIRECTIONS, min_seeds_full=3,
    notes="counted composite (node tests x 1.0 + triangle tests x 1.2); CI upper over whole directions; each criterion "
          "is the worst of 3 seeds; gated views are the cap directions at shells 2, 4 and 8; a hole is a ray that hits "
          "the full mesh on a removed triangle; a mesh is gated at a closed share of at least min_closed_share and is "
          "demoted when its back-face arm has holes above the tolerance; the Objaverse meshes have a two-member stand-in "
          "panel (plain bvh-index, default SAH), reported only; the beside-gate meshes, the arm bytes, the interleaved "
          "split, the measured arm and the shells report are reported, never gated")


def _panel_entries() -> Dict[str, Any]:
    """Mesh entries for mesh_args (path and sha256): idea 72's nine from panel.json (rungholt is not one of them), then
    the Objaverse meshes of closed.json. A null entry is the tools' own SHA-checked bunny."""
    panel = json.loads((fc.REPO / CFG["mesh_config"]).read_text(encoding="utf-8"))["meshes"]
    entries: Dict[str, Any] = {name: panel[name] for name in IDEA72}
    entries.update(CLOSED["meshes"])
    return {"meshes": entries}


PANEL = _panel_entries()

# The rebinding (see the docstring). Idea 79's stage functions read these names at call time.
M79.IDEA = IDEA
M79.BAR = CS
M79.PANEL = PANEL
M79.CFG = CFG
M79.GATE = GATE
M79.GATE_SPEC = GATE_SPEC
M79.DECLARED = DECLARED

guarded = M79.guarded


# -- stages ------------------------------------------------------------------------------------------------

def source_files(mesh: str) -> Dict[str, Path]:
    """The files the sources stage reads for one mesh: its cost matrix; for an Objaverse mesh also its dataset and poses."""
    files: Dict[str, Path] = {"costs": CS.cost_source(mesh)}
    if mesh not in IDEA72:
        dataset, poses = CS.objaverse_info(mesh)
        files.update(dataset=dataset, poses=poses)
    return files


def sources_stage() -> Stage:
    """Digests of every mesh's source files, against the pins in closed.json (missing pins: INCOMPLETE, with every digest
    printed as JSON so the main session can paste them; a changed digest: StepFailed). Then the cost matrix's joined and
    plain arrays are written to this idea's sources folder, where idea 79's score stage and the panel stand-in read them."""
    def fn(ctx: Context):
        names = [str(m) for m in ctx.p["mesh_names"]]
        files = {mesh: source_files(mesh) for mesh in names}
        for mesh in names:
            for key, path in files[mesh].items():
                if not path.is_file():
                    raise Incomplete(f"{mesh}: the {key} file {path} is missing; the flow cannot pin or copy it")
        found: Dict[str, Dict[str, str]] = {}
        for mesh in names:
            found[mesh] = {f"{key}_sha256": fc.sha256_file(path) for key, path in files[mesh].items()}
            if mesh not in IDEA72:
                mesh_file = fc.REPO / CLOSED["meshes"][mesh]["path"]
                if not mesh_file.is_file():
                    raise Incomplete(f"{mesh}: the mesh file {mesh_file} is missing")
                found[mesh]["mesh_sha256"] = fc.sha256_file(mesh_file)
        pending = CS.missing_source_pins(CLOSED["sources"], names)
        pending += [f"{mesh}: sha256 of its mesh file not pinned in closed.json meshes"
                    for mesh in names if mesh not in IDEA72 and not CLOSED["meshes"][mesh].get("sha256")]
        if pending:
            raise Incomplete("closed.json pins are missing: " + "; ".join(pending) + ". Digests found, to paste into "
                             "closed.json: " + json.dumps(found, sort_keys=True))
        changed: List[str] = []
        for mesh in names:
            for key, digest in found[mesh].items():
                pinned = CLOSED["meshes"][mesh]["sha256"] if key == "mesh_sha256" else CLOSED["sources"][mesh][key]
                if digest != pinned:
                    changed.append(f"{mesh} {key} is {digest}, pinned {pinned}")
        if changed:
            raise fc.StepFailed("sources: digests differ from closed.json: " + "; ".join(changed))
        copied: Dict[str, str] = {}
        for mesh in names:
            with np.load(files[mesh]["costs"]) as z:
                joined = np.asarray(z["joined"])
                plain = np.asarray(z["plain"])
            if joined.shape != (CS.VIEWS, CS.CANDIDATES) or plain.shape != (CS.VIEWS,):
                raise fc.StepFailed(f"{mesh}: joined is {joined.shape} and plain {plain.shape}, expected "
                                    f"{(CS.VIEWS, CS.CANDIDATES)} and {(CS.VIEWS,)}")
            dest = CS.sources_dir() / mesh / "joined.npz"
            dest.parent.mkdir(parents=True, exist_ok=True)
            np.savez(dest, joined=joined, plain=plain)
            copied[mesh] = M79._rel(ctx, dest)
        return {"sources": found, "copied": copied}
    return Stage("sources", guarded(fn), "sha256 of each mesh's cost matrix (and dataset, poses, mesh file for an "
                                         "Objaverse mesh) against closed.json; the cost matrix copied to this idea")


def shells_stage() -> Stage:
    """Reported, never gated. Per gated mesh and far shell index (CFG far_shell_indices, the shell_id of a view): the mean
    and the lowest back-face hit rays per view on the held-out cap views of that shell, and the margin arm's pooled cost
    over each net arm's pooled cost on the same views, per seed. Uses idea 79's bucket_core names: read_views_csv, far_rows,
    view_positions, arm_cost; ArmViews fields view, hit_rays."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        report: Dict[str, Any] = {}
        for mesh in ctx.out["gated"]:
            data = CS.load_mesh(mesh)
            prefix = ctx.root / ctx.out["results"][mesh]
            arms = M79.BC.read_views_csv(Path(f"{prefix}_views.csv"))
            back = arms["backface"]
            per_shell: Dict[str, Any] = {}
            for shell in CFG["far_shell_indices"]:
                rows = M79.BC.far_rows(data.cap_rows, data.shell_id, [int(shell)])
                hits = np.asarray(back.hit_rays, np.float64)[M79.BC.view_positions(back, rows)]
                margin_pooled = M79._mean(M79.BC.arm_cost(arms["margin"], rows))
                per_shell[str(shell)] = {
                    "shell_index": int(shell), "radius_scale": float(SHELL_SCALES[int(shell)]),
                    "views": int(rows.size),
                    "backface_hit_rays_mean": M79._mean(hits),
                    "backface_hit_rays_min": float(np.min(hits)) if hits.size else math.nan,
                    "margin_vs_net": {str(s): M79._ratio(margin_pooled,
                                                         M79._mean(M79.BC.arm_cost(arms[f"net_seed{s}"], rows)))
                                      for s in seeds}}
            report[mesh] = per_shell
            print(f"  {mesh}: far shells {sorted(per_shell)} reported (back-face hit rays, margin against each net arm)")
        path = ctx.stage_dir / "shells.json"
        path.write_text(json.dumps({"gated": report}, indent=1, default=float), encoding="utf-8")
        return {"shells": str(path)}
    return Stage("shells", guarded(fn), "per far shell: back-face hit rays per view on cap rows; the margin arm against "
                                        "each net arm (reported only)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The digests of every pinned file (idea 79's code among them) are part of the params, so the pipeline's fingerprint
        # changes when any of them does, and a resumed run cannot skip `pins` onto changed code.
        common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                               for rel in CFG["pins"]}),
        full=dict(mesh_names=list(CS.MESHES), expected_units=int(CFG["min_meshes"]),
                  directions=int(CFG["directions"]), seeds=list(CFG["seeds"]), steps=int(CFG["train"]["steps"])),
        quick=dict(mesh_names=CS.quick_names(CLOSED), expected_units=1, directions=int(CFG["quick_directions"]),
                   seeds=list(CFG["quick_seeds"]), steps=int(CFG["train"]["quick_steps"])),
    ),
    stages=[sources_stage(), M79.pins_stage(), M79.tool_stage(), M79.prepare_stage(), M79.labels_stage(),
            M79.precheck_stage(), M79.train_stage(), M79.measure_stage(), M79.score_stage(), shells_stage(),
            M79.summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
