"""
Idea 111 - per-instance culling of many copies of one mesh (extends idea 37): the flow. Per size tier, on idea 96's 9 merged
meshes, the per-instance culling network's draw pass (its keep rule, then the instanced draw of the kept instances) against
the usual baseline (a CPU bounding-sphere test of every instance, then the same instanced draw), with idea 93's joint
whole-direction CI and a pooled A/A control.
Plan: .ignore/implementation/plan_instance_culling.md. DRAFT: the gate is PROPOSED and not yet confirmed by the owner.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 96's mesh names (Z.group_names), idea 95's
configs (the bucket geometry and image size) and the engine's gate_spec. Idea 100's camera features and trainer are read by
path when the train stage is wired.

    source      the pins (idea 96's code and config, idea 100's code, idea 93's pooled core) and idea 96's recorded outputs
    tool        idea 111's tool at its pin, then --self-check
    data        the synthetic instance layout (split_instances) and the camera path (split_views), written as CSV
    train       idea 100's trainer by path, one keep_prob model per seed (TODO(main session): not wired yet, so INCOMPLETE)
    timing      per mesh and seed: the tool with the learned arm and the baseline, rows checked (check_csv)
    score       per tier: the pooled ratio and the joint whole-direction CI; the pooled A/A control
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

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

import instance_culling_core as Q  # noqa: E402  (this idea's gate, layout, rules and checks)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "instance_culling.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95 = F96.F95
Z = F96.Z
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
TIERS = ("T100k", "T250k", "T500k")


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


def _tier_of(mesh: str) -> str:
    return mesh.split("_")[0]


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        problems = _pin_problems(CFG["pins"])
        for mode, run in CFG["source_runs"].items():
            if mode == ctx.mode and not run["root"]:
                problems.append(f"source_runs.{mode}.root is empty (idea 96's finished run is not pinned)")
        if problems:
            raise Incomplete("; ".join(problems))
        return {"pins": sorted(CFG["pins"])}
    return Stage("source", guarded(fn), "the pins (idea 96, idea 100, idea 93) and idea 96's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/111_instance_culling/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/instance_culling.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 111's tool at its pin, then its --self-check")


def data_stage() -> Stage:
    def fn(ctx: Context):
        inst = Q.split_instances(CFG["instance_seed"], CFG["instances"])
        views = Q.split_views(CFG["view_seed"], CFG["views"])
        inst_csv = ctx.stage_dir / "instances.csv"
        with inst_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["x", "y", "z", "scale", "radius"])
            for c, s, r in zip(inst["centres"], inst["scale"], inst["radius"]):
                w.writerow([f"{c[0]:.6f}", f"{c[1]:.6f}", f"{c[2]:.6f}", f"{s:.6f}", f"{r:.6f}"])
        pose_csv = ctx.stage_dir / "poses.csv"
        # TODO(main session): idea 89's held-out far cap views (cap_holdout, shells 2, 4, 8) replace this synthetic orbit.
        with pose_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["view", "ex", "ey", "ez", "tx", "ty", "tz", "fovy"])
            for v in range(CFG["views"]):
                e, t = views["eyes"][v], views["targets"][v]
                w.writerow([v, f"{e[0]:.6f}", f"{e[1]:.6f}", f"{e[2]:.6f}", f"{t[0]:.6f}", f"{t[1]:.6f}", f"{t[2]:.6f}",
                            f"{views['fovy'][v]:.4f}"])
        return {"instances": inst_csv.relative_to(ctx.root).as_posix(), "poses": pose_csv.relative_to(ctx.root).as_posix(),
                "instances_count": CFG["instances"], "views": CFG["views"]}
    return Stage("data", guarded(fn), "the synthetic instance layout and the camera path (fixed seeds), written as CSV")


def train_stage() -> Stage:
    def fn(ctx: Context):
        # TODO(main session): wire idea 100's train_nodes.py by path, one keep_prob model per seed in CFG network_seeds,
        # output ONNX "camera" (batch, 5) -> "keep_prob" (batch, instances). Until then the run stops here, INCOMPLETE.
        raise Incomplete("the per-instance network is not trained yet (train stage TODO(main session))")
    return Stage("train", guarded(fn), "idea 100's trainer by path, one keep_prob model per seed (not wired yet)")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        raise Incomplete("timing needs the train stage's keep_prob files (TODO(main session))")
    return Stage("timing", guarded(fn), "per mesh and seed: the tool with the learned arm and the baseline, rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        raise Incomplete("score needs the timing stage's CSVs (TODO(main session))")
    return Stage("score", guarded(fn), "per tier: pooled ratio, joint whole-direction CI, the pooled A/A control")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        raise Incomplete("summary needs the score stage (TODO(main session))")
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                          for rel in [*CFG["pins"], CFG["tool"]]}),
    # Full: idea 96's 9 merged meshes, all three network seeds, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["network_seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), data_stage(), train_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
