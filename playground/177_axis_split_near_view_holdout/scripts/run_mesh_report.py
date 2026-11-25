"""
Idea 177: the same flow on a mesh that is REPORTED ONLY (bunny, dragon_res3). No gate, no verdict.json.

The gate is declared on high_depth_complexity alone (run_all.bat -> run_flow.py). The plan asks for the same
measurement on two real meshes beside it, as a second queue line. This driver runs the flow's own stage functions
(near_view_stages.py) in order on one mesh and writes the band report to

    playground/_output/177_axis_split_near_view_holdout/meshes/<mesh>/mesh_report.md

It cannot change the gated verdict: it writes nothing under full/ or quick/. Nothing is resumed (the dataset is
cached; every other stage runs again). The same rules hold: training on CUDA only, a time limit and a stall check
on every command (limits "mesh_report" in configs/near_view.json).

Collection time on a large mesh is not known in advance, so a 200-direction collection is timed first and the
whole one is extrapolated from it; over the collection limit the driver stops (exit 5) and the owner is asked.

  python run_mesh_report.py --mesh bunny|dragon_res3 [--quick] [--skip-probe]
Exit: 0 report written (or nothing to learn), 1 error, 3 incomplete, 5 the collection estimate is over its limit.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import near_view_stages as V  # noqa: E402
from near_view_stages import GateFailed, Incomplete, fc  # noqa: E402

STAGES = (("dataset", V.stage_dataset), ("split", V.stage_split), ("headroom", V.stage_headroom),
          ("train", V.stage_train), ("predict", V.stage_predict), ("score", V.stage_score),
          ("infer_time", V.stage_infer_time))
SEEDS = [1337, 2024, 7, 11, 23, 42, 99, 314]
PROBE_DIRECTIONS = 200
EXIT_OVER_LIMIT = 5


class MeshContext:
    """The fields of pipeline.Context that the stage functions read, for a run outside the pipeline."""

    def __init__(self, mesh: str, params: Dict[str, Any], mode: str, root: Path):
        self.idea, self.mode, self.p = V.IDEA, mode, params
        self.dataset_override: Optional[Path] = None
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.stage_dir = self.root
        self.out: Dict[str, Any] = {}
        self.metrics: Dict[str, float] = {}

    def enter_stage(self, index: int, name: str) -> Path:
        self.stage_dir = self.root / f"{index:02d}_{name}"
        self.stage_dir.mkdir(parents=True, exist_ok=True)
        return self.stage_dir


def params_for(mesh: str, quick: bool) -> Dict[str, Any]:
    base = dict(mesh=mesh, shells=V.CFG["collection"]["shells"], datagen_seed=V.CFG["collection"]["datagen_seed"])
    if quick:
        return {**base, "views": 240, "rays": 16, "seeds": SEEDS[:2], "bootstrap_resamples": 200, "limits_key": "quick"}
    return {**base, "views": 4000, "rays": 64, "seeds": SEEDS, "bootstrap_resamples": 10000, "limits_key": "mesh_report"}


def collection_estimate_s(mesh: str, params: Dict[str, Any], root: Path) -> float:
    """Seconds the whole collection should take, from a timed 200-direction collection of the same mesh and rays."""
    probe = MeshContext(mesh, {**params, "views": PROBE_DIRECTIONS}, "full", root / "00_probe")
    probe.enter_stage(0, "collect")
    t0 = time.monotonic()
    got = V.stage_dataset(probe)
    seconds = float(got.get("collect_seconds") or 0.0)
    if seconds <= 0.0:  # the probe dataset was cached: its time is unknown
        print(f"probe dataset reused ({time.monotonic() - t0:.1f} s); no collection estimate from it")
        return float("nan")
    return seconds * float(params["views"]) / PROBE_DIRECTIONS


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 177: the near-view measurement on a reported-only mesh")
    ap.add_argument("--mesh", required=True, choices=[m for m, info in V.CFG["meshes"].items() if not info["gated"]])
    ap.add_argument("--quick", action="store_true", help="wiring only: 240 directions, 16 x 16 rays, 2 seeds, 3 epochs")
    ap.add_argument("--skip-probe", action="store_true", help="do not time a 200-direction collection first")
    a = ap.parse_args(argv)
    params = params_for(a.mesh, a.quick)
    root = fc.OUTPUT / V.IDEA.name / "meshes" / (a.mesh + ("_quick" if a.quick else ""))
    ctx = MeshContext(a.mesh, params, "quick" if a.quick else "full", root)
    try:
        if not a.quick and not a.skip_probe:
            estimate = collection_estimate_s(a.mesh, params, root)
            allowed = float(V.CFG["limits_s"]["mesh_report"]["collect"][0])
            print(f"collection estimate for {a.mesh}: {estimate / 60.0:.0f} min (limit {allowed / 60.0:.0f} min)", flush=True)
            if estimate > allowed:
                print("the collection estimate is over its limit: stopped, ask the owner", file=sys.stderr)
                return EXIT_OVER_LIMIT
        for i, (name, fn) in enumerate(STAGES, start=1):
            fc.banner(f"[{i}/{len(STAGES) + 1}] {name} ({a.mesh}, reported only)")
            ctx.enter_stage(i, name)
            ctx.out.update(fn(ctx) or {})
        fc.banner(f"[{len(STAGES) + 1}/{len(STAGES) + 1}] report ({a.mesh}, reported only)")
        ctx.enter_stage(len(STAGES) + 1, "report")
        report = V.build_report(ctx)
        text = "\n".join(report["lines"]).replace(
            "VERDICT_LINE", f"**Reported only: no gate is declared on {a.mesh}.** The gate's three checks are shown per "
                            "seed for reading; they decide nothing here.")
        (root / "mesh_report.md").write_text(text, encoding="utf-8")
        (root / "mesh_report.json").write_text(json.dumps({"mesh": a.mesh, "mode": ctx.mode, "metrics": ctx.metrics,
                                                          "rows": report["rows"], "works": report["works"]}, indent=2),
                                               encoding="utf-8")
        print(text)
        print(f"\nREPORT (no verdict): {root / 'mesh_report.md'}")
        return 0
    except GateFailed as exc:
        note = f"# {V.IDEA.name} - {a.mesh} (reported only)\n\nNothing to learn: {exc.detail}\n"
        (root / "mesh_report.md").write_text(note, encoding="utf-8")
        print(note)
        return 0
    except Incomplete as exc:
        print(f"INCOMPLETE: {exc}", file=sys.stderr)
        return 3
    except fc.StepFailed as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
