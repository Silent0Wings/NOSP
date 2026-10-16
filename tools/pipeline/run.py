"""nosp pipeline orchestrator (pipeline-runner-orchestrator).

    python tools/pipeline/run.py [--stages a,b,..] [--views N] [--rays M] [--seed S]
        [--epochs E] [--radius-scales L] [--families F] [--replay-frames K]
        [--run-dir DIR] [--resume] [--force-train] [--visual STAGE] [--bin-dir DIR] [--python EXE]

Runs the 10 stages of tools/pipeline/stages.py in order, records every stage in
<run dir>/pipeline_manifest.json (manifest.py) and chains them by sha256.

Resume (--resume, same --run-dir): a stage is skipped ONLY when its fingerprint
(the expanded command lines + the sha256 of every input artifact + of every
tool it invokes) equals the recorded one AND every recorded output still hashes
to its recorded value. Anything else re-runs the stage and the reason is
recorded; downstream stages then see new input shas and re-run as well.

Exit codes (playground/PLAYGROUND_RULES.md):
  0 every selected stage done, no gate failed
  4 a gate FAILED (eval M2 gate, runtime-replay static gate, or the headroom
    audit's NOTHING TO LEARN, which stops the pipeline before train unless
    --force-train) -- recorded as data in the manifest, never silent
  3 INCOMPLETE: a selected stage's upstream stage has no record in this run
  1 ERROR: a tool exited unexpectedly, or a fingerprint / artifact check failed
  2 environment: missing tool, script, python or mesh; bad arguments
"""
from __future__ import annotations

import argparse
import hashlib
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from manifest import Manifest, fingerprint, sha256_file, utc_now  # noqa: E402
import stages as S  # noqa: E402

REPO = HERE.parents[1]
VISUAL_VIEWERS = {
    # stage -> the viewer the plan names; all four are built and handled in main.
    "orbit": "nosp_collection_viewer (collection-flow-viewer)",
    "collect": "nosp_collection_viewer (collection-flow-viewer)",
    "compare-families": "nosp_split_gallery --dataset (split-gallery-viewer)",
    "runtime-replay": "nosp_runtime_replay --visual (runtime-inference-replay-runner)",
}


def sha_path(p: Path) -> str:
    """sha256 of a file, or of a directory as the sorted (relative path, sha) list."""
    p = Path(p)
    if p.is_file():
        return sha256_file(p)
    if p.is_dir():
        h = hashlib.sha256()
        for f in sorted(x for x in p.rglob("*") if x.is_file()):
            h.update(f.relative_to(p).as_posix().encode("utf-8") + b"\0" + sha256_file(f).encode("ascii") + b"\n")
        return "dir:" + h.hexdigest()
    return ""


def shas(paths: List[Path]) -> Dict[str, str]:
    return {Path(p).as_posix(): sha_path(p) for p in paths}


def tool_versions(python: Path) -> Dict[str, str]:
    v = {"orchestrator_python": platform.python_version()}
    try:
        v["git_sha"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(REPO), capture_output=True,
                                      text=True).stdout.strip()
        v["git_dirty"] = str(bool(subprocess.run(["git", "status", "--porcelain"], cwd=str(REPO),
                                                 capture_output=True, text=True).stdout.strip()))
    except OSError:
        pass
    probe = ("import json,platform\nout={'python':platform.python_version()}\n"
             "for m in ('torch','onnx','onnxruntime','numpy'):\n"
             "    try:\n        out[m]=__import__(m).__version__\n    except Exception:\n        out[m]=''\n"
             "print(json.dumps(out))")
    try:
        r = subprocess.run([str(python), "-c", probe], capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            import json
            v.update({f"venv_{k}": val for k, val in json.loads(r.stdout).items()})
    except (OSError, subprocess.TimeoutExpired):
        pass
    return v


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="nosp_pipeline", description=__doc__.split("\n\n")[0])
    p.add_argument("--stages", default=",".join(S.STAGE_NAMES),
                   help="comma-separated subset, in pipeline order (default: all 10)")
    p.add_argument("--views", type=int, default=1000)
    p.add_argument("--rays", type=int, default=64)
    p.add_argument("--seed", type=int, default=1337)
    p.add_argument("--epochs", type=int, default=200)
    p.add_argument("--radius-scales", default="", help="e.g. 0.4,0.6,1,2,4,8 (default: fixed radius)")
    p.add_argument("--families", default="", help="extra split families for collect, e.g. camera_frame,pca")
    p.add_argument("--replay-frames", type=int, default=300)
    p.add_argument("--run-dir", type=Path, default=None,
                   help="default .ignore/pipeline_runs/<UTC stamp>; must be fresh unless --resume")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--force-train", action="store_true", help="train even after NOTHING TO LEARN (recorded)")
    p.add_argument("--min-headroom-pct", type=float, default=None,
                   help="forwarded to nosp_headroom_audit (default: the tool's own, 1.0)")
    p.add_argument("--visual", default="", help="after the run, open the viewer of this stage's outputs")
    p.add_argument("--visual-smoke", type=int, default=0,
                   help="with --visual: close the viewer after N frames (headless check)")
    p.add_argument("--bin-dir", type=Path, default=REPO / "build" / "bin")
    p.add_argument("--python", type=Path, default=REPO / "tools" / "training" / ".venv" / "Scripts" / "python.exe")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        args = parse_args(argv)
    except SystemExit as e:
        return S.EXIT_ENV if e.code not in (0, None) else 0
    selected = [s.strip() for s in args.stages.split(",") if s.strip()]
    unknown = [s for s in selected if s not in S.STAGE_NAMES]
    if unknown:
        print(f"nosp_pipeline: unknown stage(s) {unknown}; known: {S.STAGE_NAMES}", file=sys.stderr)
        return S.EXIT_ENV
    if args.visual and args.visual not in S.STAGE_NAMES:
        print(f"nosp_pipeline: --visual {args.visual}: unknown stage", file=sys.stderr)
        return S.EXIT_ENV
    if not args.python.is_file():
        print(f"nosp_pipeline: python not found: {args.python} (create tools/training/.venv)", file=sys.stderr)
        return S.EXIT_ENV

    run_dir = args.run_dir or (REPO / ".ignore" / "pipeline_runs" /
                               datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    run_dir = Path(run_dir).resolve()
    if args.resume:
        try:
            man = Manifest.load(run_dir)
        except (OSError, ValueError) as e:
            print(f"nosp_pipeline: --resume needs an existing manifest in {run_dir}: {e}", file=sys.stderr)
            return S.EXIT_ENV
    else:
        if (run_dir / "pipeline_manifest.json").exists():
            print(f"nosp_pipeline: {run_dir} already holds a run; pass --resume or a fresh --run-dir",
                  file=sys.stderr)
            return S.EXIT_ENV
        run_dir.mkdir(parents=True, exist_ok=True)
        man = Manifest(run_dir)
    man.data["args"] = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}
    man.data["tool_versions"] = tool_versions(args.python)
    man.data["started_utc"] = utc_now()
    man.save()

    ctx = S.Context(repo=REPO, run_dir=run_dir, bin_dir=args.bin_dir.resolve(), python=args.python.resolve(),
                    views=args.views, rays=args.rays, seed=args.seed, epochs=args.epochs,
                    radius_scales=args.radius_scales, families=args.families, replay_frames=args.replay_frames,
                    force_train=args.force_train, min_headroom_pct=args.min_headroom_pct, artifacts={})
    print(f"nosp_pipeline: run dir {run_dir}")

    done: Dict[str, str] = {}   # stage -> status in THIS invocation or a valid earlier record
    exit_code = S.EXIT_PASS
    gate_failed = False
    stopped_by = ""
    for stage in S.STAGES:
        rec = man.stage(stage.name)
        if stage.name not in selected:
            # Not selected: an earlier record (same run dir) still provides its artifacts,
            # but only if they are intact.
            if rec and rec.get("status") in ("ran", "resumed", "skipped", "gate_fail"):
                bad = [p for p, h in rec.get("outputs", {}).items() if sha_path(Path(p)) != h]
                if bad:
                    print(f"nosp_pipeline: {stage.name}: recorded output changed since it ran: {bad[0]}",
                          file=sys.stderr)
                    exit_code = S.EXIT_ERROR
                    break
                ctx.artifacts.update({k: Path(v) for k, v in rec.get("artifacts", {}).items()})
                done[stage.name] = rec["status"]
            continue
        if stopped_by:
            man.set_stage(stage.name, {"status": "not_run", "reason": f"stopped by {stopped_by}"})
            continue
        missing = [d for d in stage.deps if d not in done]
        if missing:
            msg = f"{stage.name} needs upstream stage(s) {missing}, which have no record in {run_dir}"
            print(f"nosp_pipeline: {msg}", file=sys.stderr)
            man.set_stage(stage.name, {"status": "failed", "reason": msg, "exit_code": S.EXIT_INCOMPLETE})
            exit_code = S.EXIT_INCOMPLETE
            break

        print(f"[{stage.name}]")
        try:
            plan = stage.plan(ctx)
            inputs = shas(plan.inputs)
            # The orchestrator's own code decides each stage's verdict, so it is
            # part of every stage's fingerprint (an edited gate re-runs the stage).
            tools = shas(plan.tools + sorted(HERE.glob("*.py")))
            fp = fingerprint(plan.commands, inputs, tools)
            why = "no earlier record"
            if rec:
                if rec.get("fingerprint") != fp:
                    changed = [k for k in set(inputs) | set(rec.get("inputs", {}))
                               if inputs.get(k) != rec.get("inputs", {}).get(k)]
                    tchanged = [k for k in set(tools) | set(rec.get("tools", {}))
                                if tools.get(k) != rec.get("tools", {}).get(k)]
                    why = ("fingerprint changed: " + ", ".join(
                        [f"input {Path(k).name}" for k in changed] + [f"tool {Path(k).name}" for k in tchanged]
                        or ["command line"]))
                elif rec.get("status") not in ("ran", "resumed", "skipped", "gate_fail"):
                    why = f"earlier status {rec.get('status')}"
                else:
                    bad = [p for p, h in rec.get("outputs", {}).items() if sha_path(Path(p)) != h]
                    why = f"output changed since it ran: {Path(bad[0]).name}" if bad else ""
            if args.resume and rec and why == "":
                ctx.artifacts.update({k: Path(v) for k, v in rec.get("artifacts", {}).items()})
                rec = dict(rec)
                rec["status_before_resume"] = rec.get("status")
                status = rec["status"] if rec["status"] in ("skipped", "gate_fail") else "resumed"
                rec["status"] = status
                man.set_stage(stage.name, rec)
                done[stage.name] = status
                print(f"  resumed (fingerprint and outputs unchanged)")
                if status == "gate_fail":
                    gate_failed = True
                    if stage.name == "audit-headroom":
                        stopped_by = stage.name
                continue
            started = utc_now()
            t0 = time.monotonic()
            outcome = stage.run(ctx, plan)
            artifacts = {k: Path(v) for k, v in plan.outputs.items()}
            ctx.artifacts.update(artifacts)
            record = {
                "status": outcome.status, "verdict": outcome.verdict, "reason": outcome.reason,
                "commands": plan.commands, "exit_codes": outcome.exit_codes,
                "started_utc": started, "finished_utc": utc_now(), "seconds": round(time.monotonic() - t0, 3),
                "inputs": inputs, "tools": tools, "fingerprint": fp,
                "outputs": shas(list(artifacts.values())), "artifacts": {k: v.as_posix() for k, v in artifacts.items()},
                "metrics": outcome.metrics, "rerun_reason": why if rec else "",
            }
            man.set_stage(stage.name, record)
            done[stage.name] = outcome.status
            print(f"  {outcome.status}" + (f" ({outcome.verdict})" if outcome.verdict else "") +
                  (f": {outcome.reason}" if outcome.reason else ""))
            if outcome.status == "gate_fail":
                gate_failed = True
            if outcome.stop:
                stopped_by = stage.name
        except S.StageError as e:
            print(f"nosp_pipeline: {stage.name}: {e}", file=sys.stderr)
            man.set_stage(stage.name, {"status": "failed", "reason": str(e), "exit_code": e.code,
                                       "finished_utc": utc_now()})
            exit_code = e.code
            break

    if exit_code == S.EXIT_PASS and gate_failed:
        exit_code = S.EXIT_FAIL
    verdict = {S.EXIT_PASS: "PASS", S.EXIT_FAIL: "FAIL", S.EXIT_INCOMPLETE: "INCOMPLETE",
               S.EXIT_ERROR: "ERROR", S.EXIT_ENV: "ENV"}[exit_code]
    man.data.update({"exit_code": exit_code, "verdict": verdict, "finished_utc": utc_now()})
    man.save()
    print(f"nosp_pipeline: {verdict} (exit {exit_code}) -> {man.path}")

    if args.visual and exit_code in (S.EXIT_PASS, S.EXIT_FAIL):
        if args.visual == "runtime-replay":
            # The replay player re-measures the rows on this run's ONNX (the same
            # RunReplay as the stage) and plays them; --visual-smoke N closes it
            # after N frames (headless CI).
            if "onnx" not in ctx.artifacts or args.visual not in done:
                print("nosp_pipeline: --visual runtime-replay needs this run's export and runtime-replay records",
                      file=sys.stderr)
                return S.EXIT_INCOMPLETE
            cmd = [str(ctx.exe("nosp_runtime_replay")), "--model", str(ctx.artifacts["onnx"]),
                   "--out", str(run_dir / "visual" / "replay"), "--frames", str(args.replay_frames),
                   "--rays", str(args.rays), "--visual"]
            if args.visual_smoke > 0:
                cmd += ["--smoke", str(args.visual_smoke)]
            (run_dir / "visual").mkdir(exist_ok=True)
            print("  $ " + subprocess.list2cmdline(cmd))
            code = subprocess.run(cmd, cwd=str(REPO)).returncode
            man.data["visual"] = {"stage": args.visual, "command": cmd, "exit_code": code, "finished_utc": utc_now()}
            man.save()
            if code != 0:
                print(f"nosp_pipeline: --visual runtime-replay exited {code}", file=sys.stderr)
                return S.EXIT_ERROR
            return exit_code
        if args.visual in ("orbit", "collect", "compare-families"):
            # The collection viewer replays this run's dataset (orbit: the same poses,
            # regenerated from the dataset's provenance, so it needs collect too);
            # compare-families opens the split gallery on the same dataset.
            if "dataset" not in ctx.artifacts:
                print("nosp_pipeline: --visual orbit / collect needs this run's collect record", file=sys.stderr)
                return S.EXIT_INCOMPLETE
            tool = "nosp_split_gallery" if args.visual == "compare-families" else "nosp_collection_viewer"
            cmd = [str(ctx.exe(tool)), "--dataset", str(ctx.artifacts["dataset"])]
            if args.visual_smoke > 0:
                cmd += ["--smoke", str(args.visual_smoke)]
            print("  $ " + subprocess.list2cmdline(cmd))
            code = subprocess.run(cmd, cwd=str(REPO)).returncode
            man.data["visual"] = {"stage": args.visual, "command": cmd, "exit_code": code, "finished_utc": utc_now()}
            man.save()
            if code != 0:
                print(f"nosp_pipeline: --visual {args.visual} exited {code}", file=sys.stderr)
                return S.EXIT_ERROR
            return exit_code
        viewer = VISUAL_VIEWERS.get(args.visual)
        print(f"nosp_pipeline: --visual {args.visual}: the viewer is not built yet: "
              f"{viewer or 'no viewer is planned for this stage'}", file=sys.stderr)
        return S.EXIT_ENV
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
