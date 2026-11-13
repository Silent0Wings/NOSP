"""
Idea 96 - idea 95's size tiers with every merged mesh drawn: idea 95's question (per size tier, idea 89's network kept mesh
against its exact back-face kept mesh, N = 512 draws per GL_TIME_ELAPSED query on the RTX 3080, idea 89's far cap views)
on all 9 of idea 95's merged meshes, without idea 89's back-face hole demotion (owner round 48). Idea 95's finished run
(merge, datagen, labels, training, masks) is read, not re-run. Plan: .ignore/implementation/plan_occlusion_size_tiers_all_meshes.md.

How the reuse works. Idea 95's flow is loaded by path under a private name (it loads and rebinds ideas 79, 85, 89, 92 and
93), then these attributes are REBOUND. No file of another idea is edited:
    F95.IDEA, GATE, DECLARED, GATE_SPEC   this folder and this idea's gate (idea 95's summary stage reads them)
    F95.PANEL                             idea 95's merged meshes' path and sha256 (filled by bind())
    F92.IDEA79_ROOT, MS (bound)           idea 95's output root of the same mode (its masks, poses and datasets)
Idea 95's configs/size_tiers.json is used unchanged (the draw recipe, order seed 20261246, the A/A limits).

    source      the pins (idea 95's code and config, its state.json and every mask) and idea 95's recorded outputs
    draw_tool   idea 93's stage: idea 92's tool at its pin, then --self-check
    inputs      every gated merged mesh (closed share at least 50 %), its masks and far cap views; demotion reported only
    check       idea 95's stage: one shared direction set; idea 89's hole shares read (reported)
    draw        idea 92's stage: the tool with --draws 512 on the RTX 3080 (its header must name it), rows checked
    score       idea 95's stage: per tier, the pooled A/A control and the pooled worst-seed median with its joint CI
    summary     idea 95's stage with this idea's gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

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

import tiers_core as T  # noqa: E402  (this idea's gate)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "all_meshes.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow). A pin mismatch is not an
    import error (--list and --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F95 = _load("idea95_flow", CFG["idea95_flow"])
F92, F93, MS, Z, G = F95.F92, F95.F93, F95.MS, F95.Z, F95.G

GATE = T.GATE
DECLARED = T.DECLARED
GATE_SPEC = T.GATE_SPEC

# The rebinding (see the docstring). Idea 95's stage functions read these names at call time.
F95.IDEA, F95.GATE, F95.DECLARED, F95.GATE_SPEC = IDEA, GATE, DECLARED, GATE_SPEC

guarded = F95.guarded

# Idea 95's stages whose outputs this idea reads, and the keys it takes from each.
SOURCE_KEYS = {"merge": ("merged",), "costs": ("recorded",), "prepare": ("gated",), "train": ("trained",
               "prediction_provenance"), "measure": ("demoted",), "mesh_score": ("scores",)}


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def bind(ctx: Context) -> None:
    """Points idea 95's reused stages at idea 95's output root of this mode: the merged meshes, the mesh source's measured
    files and idea 92's root (the masks it reads). Run first in every reused stage, so a resumed run binds as a fresh one."""
    merged = ctx.out.get("merged", {})
    F95.PANEL["meshes"] = {m: {"path": e["path"], "sha256": e["sha256"]} for m, e in merged.items()}
    F92.IDEA79_ROOT = source_root(ctx)
    MS.bind(source_root(ctx), ctx.out.get("recorded", {}))


def reused(stage: Stage, name: str = "") -> Stage:
    """Another idea's stage, under this idea's name when its own would clash, with bind() run first."""
    @functools.wraps(stage.fn)
    def fn(ctx: Context):
        bind(ctx)
        return stage.fn(ctx)
    return Stage(name or stage.name, fn, stage.doc)


# -- stages ---------------------------------------------------------------------------------------------------------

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


def source_stage() -> Stage:
    """Idea 95's finished run of the same mode, read: every pinned file (idea 95's code, config, state.json and masks, and
    idea 95's own pins) checked, then the outputs of its merge to mesh_score stages taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        problems = _pin_problems({**CFG["pins"], **F95.CFG["pins"], state_rel: run["state_sha256"], **run["mask_pins"]})
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in list(SOURCE_KEYS) + ["mesh_summary"] if s not in stages]
        if missing:
            raise Incomplete(f"idea 95's {ctx.mode} run lacks its stages {missing}")
        out: Dict[str, Any] = {}
        for stage, keys in SOURCE_KEYS.items():
            for key in keys:
                out[key] = stages[stage]["outputs"][key]
        out["prep"] = stages["prepare"]["outputs"]["meshes"]
        names = list(ctx.p["mesh_names"])
        if sorted(out["merged"]) != sorted(names):
            raise fc.StepFailed(f"idea 95's merged meshes {sorted(out['merged'])} differ from {sorted(names)}")
        print(f"  idea 95's {ctx.mode} run: {len(names)} merged meshes, {len(run['mask_pins'])} masks pinned, demoted "
              f"there (reported here): {sorted(out['demoted']) or 'none'}")
        return out
    return Stage("source", guarded(fn), "the pins and idea 95's recorded outputs (merge to mesh_score), read, not re-run")


def inputs_stage() -> Stage:
    """Idea 95's inputs stage without idea 89's demotion: every merged mesh idea 79's prepare gated (closed share at least
    50 %), with idea 95's masks; a short tier is INCOMPLETE."""
    def fn(ctx: Context):
        bind(ctx)
        root = source_root(ctx)
        prep, trained, merged = ctx.out["prep"], ctx.out["trained"], ctx.out["merged"]
        recount = [m for m in ctx.out["gated"] if int(prep[m]["triangles"]) != int(merged[m]["triangles"])]
        if recount:
            raise fc.StepFailed(f"idea 79's tool and the merger count different triangles on {recount}")
        kept = list(ctx.out["gated"])
        short = Z.tier_shortfalls({m: e["tier"] for m, e in merged.items()}, kept) if ctx.mode == "full" else []
        if short:
            raise Incomplete("a tier has fewer than 3 gated merged meshes (BLOCKED): " + "; ".join(short))
        order = sorted(kept, key=lambda m: (int(prep[m]["triangles"]), m))
        if not order:
            raise Incomplete("no merged mesh is gated")
        meshes: Dict[str, Any] = {}
        used: set = set()
        for mesh in order:
            info = prep[mesh]
            masks: Dict[str, str] = {}
            for s in ctx.p["seeds"]:
                rec = trained.get(mesh, {}).get(str(s))
                if rec is None or not (root / rec["mask"]).is_file():
                    raise Incomplete(f"{mesh}: no mask on disk for seed {s}")
                masks[str(s)] = str(root / rec["mask"])
                used.add(rec["mask"])
            data = MS.load_mesh(mesh)
            cap_far = G.far_rows(data.cap_rows, data.shell_id, F95.CFG["far_shell_indices"])
            if cap_far.size == 0:
                raise Incomplete(f"{mesh}: no cap view lies at the far shells")
            meshes[mesh] = {"triangles": int(info["triangles"]), "fovy": float(info["fovy"]), "tier": merged[mesh]["tier"],
                            "rig_centre": [float(v) for v in info["rig_centre"]],
                            "distances": [float(v) for v in info["distances"]],
                            "mesh_args": [str(a) for a in F95.M79.mesh_args(mesh)], "masks": masks,
                            "poses": str(MS.PANEL_DIR / mesh / "poses.csv"), "cap_far_rows": [int(v) for v in cap_far],
                            "direction_id": [int(v) for v in np.asarray(data.direction_id)[cap_far]],
                            "closed_share": float(info["closed_share"]),
                            "demoted_by_idea89": mesh in ctx.out["demoted"]}
            print(f"  {mesh}: {info['triangles']} triangles ({merged[mesh]['tier']}), {len(cap_far)} far cap views"
                  + (" (idea 89 would demote it; drawn here)" if mesh in ctx.out["demoted"] else ""))
        provenance = [p for p in ctx.out.get("prediction_provenance", []) if p.get("csv") in used]
        if not provenance:
            raise Incomplete("idea 95's train stage records no prediction provenance for the masks used here")
        ctx.metrics["meshes_selected"] = len(order)
        return {"meshes": meshes, "order": order, "prediction_provenance": provenance}
    return Stage("inputs", guarded(fn), "every gated merged mesh, idea 95's masks and far cap views; idea 89's demotion "
                                        "reported only; a short tier is INCOMPLETE")


def summary_stage() -> Stage:
    """Idea 95's summary writes gate_summary.md with this idea's gate (rebound above); its decision is dropped and the
    verdict is decided here, from the same tier rows, so this idea's own file holds the GateSpec decision."""
    inner = F95.summary_stage()

    def fn(ctx: Context):
        bind(ctx)
        out = dict(inner.fn(ctx) or {})
        report = (out.pop("_decision", None) or {}).get("report")
        units = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))["units"]
        rows = [{"unit": unit, "median_ratio_vs_backface": u["gate"]["median"],
                 "ci_upper_vs_backface": u["gate"]["ci_upper"]} for unit, u in units.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        return ctx.decide_gate(result, report=report, note=DECLARED)
    return Stage("summary", guarded(fn), inner.doc)


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=F95.CFG, warmup=int(F95.CFG["warmup"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in CFG["pins"]}),
    # Full: idea 95's 9 merged meshes, all three seeds, 20 timed rounds of N = 512 draws.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=T.UNITS_EXPECTED,
              seeds=list(F95.CFG["seeds"]), repeats=int(F95.CFG["repeats"])),
    # Quick: idea 95's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(F95.CFG["quick_seeds"]), repeats=int(F95.CFG["quick_repeats"])),
)

STAGES = [source_stage(), reused(F93.tool_stage(), "draw_tool"), inputs_stage(), reused(F95.check_stage()),
          reused(F92.draw_stage()), reused(F95.score_stage()), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
