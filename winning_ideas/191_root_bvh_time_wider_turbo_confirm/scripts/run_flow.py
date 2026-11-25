"""
Idea 191: winner 81's timing sweep, RE-TIMED with the laptop in Turbo mode. Timing only: nothing is trained, fitted or
labelled here, and no GPU or network is used.

Plan in plain sentences. First the Windows power plan must read Turbo (playground/_shared/power_guard.py); otherwise the
run stops with INCOMPLETE and nothing is timed. Then the frozen inputs are checked: 81's picks and timing files under
winning_ideas/_output/81_root_bvh_time_wider/full (each against winning_ideas/81_root_bvh_time_wider/MANIFEST.sha256),
the playground copies of 81's code (against the same manifest), the meshes and poses files (against the hashes in
configs/commands_from_81.json), the tool (against 81's verdict), the pins of ideas 80, 78, 77, 73, 76, 56 and 75, the
tool's --self-check, and each command against the frozen header. Then the 26 timing commands run one at a time, in
81's order, each with a timeout and a stall check. Then the counted parity: the tool's rejections and counted costs
against the record, and the composite and rejected columns against the frozen timing.csv, exactly. Then the power plan
is read again, the scores come from idea 80's scoring through 81's sweep_core, and the A/A control and 81's gate
(GateSpec, unchanged) decide the verdict. Holes (wrongly hidden parts) do not apply to this idea.

    python -B scripts/run_flow.py --quick    wiring and rates only: 2 meshes, 5 timed rounds; ends INCOMPLETE by design
                                             and writes quick_projection.json
    python -B scripts/run_flow.py            the full run: refused without a quick projection made with this tool
                                             binary, and above configs/retime.json's limit of 45 minutes
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
P81 = REPO / "playground" / "81_root_bvh_time_wider"
SRC = REPO / "winning_ideas" / "_output" / "81_root_bvh_time_wider" / "full"  # read only
MANIFEST = REPO / "winning_ideas" / "81_root_bvh_time_wider" / "MANIFEST.sha256"  # read only
OUT_ROOT = REPO / "playground" / "_output" / IDEA.name
COMMANDS_FILE = IDEA / "configs" / "commands_from_81.json"
PLAN = ".ignore/implementation/plan_191_root_bvh_time_wider_turbo_confirm.md"
EXIT = {"PASS": 0, "FAIL": 4, "INCOMPLETE": 3, "ERROR": 1}
RECORDED_RAYS = 64
for _p in (SHARED, SCRIPTS):  # each insert goes to the front
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import power_guard  # noqa: E402  (_shared, standard library only)
import retime191_core as RC  # noqa: E402  (this idea's pure helpers)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Params, Pipeline, Stage  # noqa: E402  (_shared/pipeline.py: light; declares PIPE only)

RETIME: Dict[str, Any] = json.loads((IDEA / "configs" / "retime.json").read_text(encoding="utf-8"))
GATE_TEXT: str = (  # an exact copy of winner 81's GATE (81 run_flow.py, lines 28-34); equality checked on import
    "for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, "
    "whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): "
    "pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, "
    "and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of "
    "the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; "
    "if it does not, the verdict is INCOMPLETE, recorded BLOCKED."
)
FC: Any = None        # playground/_shared/flow_common, set by _import_stack
PL: Any = None        # playground/_shared/pipeline (provenance helpers and Incomplete), set by _import_stack
S: Any = None         # playground/81 sweep_core, imported by path (scoring, A/A, pins)
F80: Any = None       # idea 80's flow, reached through sweep_core (timing, parity, scoring)
R81: Any = None       # playground/81 run_flow, imported by path (the gate declaration only)
GATE_SPEC: Any = None


class Refused(Exception):
    """The full run may not start (no quick projection made with this tool binary, or above the limit)."""


def _gate_spec_obj() -> Any:
    """The gate as a GateSpec, with the fields of 81's GATE_SPEC (declared here as literals; equality checked on import)."""
    return GateSpec(
        quantifier="every", unit="mesh",
        criteria=(Criterion("ratio_vs_sah", "<", 1.0), Criterion("ci_upper_vs_sah", "<", 1.0)),
        quantifier_phrase="for every mesh in the pre-listed set of 26 meshes",
        min_units=26, model_scored=False,
        baseline="default SAH tree, timed on the same cap views and rays in the same rounds",
        notes=("pooled median traversal time of the per-view pick over the default SAH; the A/A control is checked "
               "before the gate; pick against plain bvh-index, counted against time and memory are reported beside it, "
               "never gated"))


def _describe() -> Dict[str, Any]:
    """The gate declaration as the pipeline reports it. Imports nothing of idea 81."""
    return PIPE.describe_gate()


def _stage_not_run(name: str) -> Any:
    def stage(ctx: Any) -> Dict[str, Any]:
        raise RuntimeError(f"stage {name}: this flow runs through its own runner (run_flow.py), not PIPE.main()")
    return stage


PARAMS = Params(
    full=dict(units=26, cap_views=216),
    quick=dict(units=[str(u) for u in RETIME["quick"]["units"]], cap_views=216),
)
STAGES = [
    Stage("guard", _stage_not_run("guard"), "power plan reads Turbo (seconds)"),
    Stage("inputs", _stage_not_run("inputs"), "frozen inputs hashed against the manifest; pins; the tool's self-check"),
    Stage("timing", _stage_not_run("timing"), "the 26 timing commands of 81's full run, one at a time, in Turbo"),
    Stage("parity", _stage_not_run("parity"), "counted parity against the record; composite and rejected exact"),
    Stage("gate", _stage_not_run("gate"), "scores, the A/A control, 81's gate declared here, the verdict"),
]
GATE_SPEC = _gate_spec_obj()
PIPE = Pipeline(IDEA, gate=GATE_TEXT, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=["timing"])


def load_by_path(name: str, path: Path) -> Any:
    """Import a file of another idea under a private name, without running its main block."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _import_stack() -> None:
    """The shared helpers, 81's sweep_core and run_flow (by path, read as they are). Called after the power check."""
    global FC, PL, S, F80, R81, GATE_TEXT, GATE_SPEC
    FC = importlib.import_module("flow_common")
    PL = importlib.import_module("pipeline")
    S = load_by_path("idea81_sweep_core", P81 / "scripts" / "sweep_core.py")
    F80 = S.F80
    R81 = load_by_path("idea81_run_flow", P81 / "scripts" / "run_flow.py")
    if GATE_TEXT != R81.GATE or GATE_SPEC.to_dict() != R81.GATE_SPEC.to_dict():
        raise RuntimeError("the gate copy differs from winner 81's")


def _code_problems() -> List[str]:
    """Other ideas' code is hashed before it is imported: 81's copies against the manifest, and every pin of 81's
    sweep.json (the files of ideas 80, 78, 77, 73, 76, 56 and 75 and the tool) against its sha256."""
    problems = RC.check_code(RC.load_manifest(MANIFEST), P81)
    pins = json.loads((P81 / "configs" / "sweep.json").read_text(encoding="utf-8"))["pins"]
    for rel, want in pins.items():
        path = REPO / rel
        if not path.is_file():
            problems.append(f"pinned file missing: {rel}")
        elif not want:
            problems.append(f"pinned file has no pin: {rel}")
        elif RC.sha256_file(path) != want:
            problems.append(f"pinned file changed: {rel}")
    return problems


# -- running one command, with a timeout and a stall check -----------------------------------------------------------
def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def run_watched(cmd: Sequence[Any], *, log: Path, timeout_s: float, stall_s: float) -> int:
    """One command with its output in `log`. The timeout and the stall check (no new output for stall_s) kill it and
    raise StepFailed. Returns the exit code."""
    args = [str(c) for c in cmd]
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen(args, cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT)
        t0 = time.time()
        last, moved = -1, t0
        while proc.poll() is None:
            try:
                proc.wait(timeout=2.0)  # returns the moment the command ends, so the wait is not counted late
            except subprocess.TimeoutExpired:
                pass
            now = time.time()
            size = log.stat().st_size
            if size != last:
                last, moved = size, now
            if now - t0 > timeout_s:
                _kill(proc)
                raise FC.StepFailed(f"timeout after {timeout_s:.0f} s: {Path(args[0]).name}")
            if now - moved > stall_s:
                _kill(proc)
                raise FC.StepFailed(f"stall: no new output for {stall_s:.0f} s: {Path(args[0]).name}")
    tail = "\n".join(log.read_bytes().decode("utf-8", errors="replace").strip().splitlines()[-6:])
    if tail:
        print(tail, flush=True)
    return int(proc.returncode)


def _limit(stage: str, seconds: float, limit: float) -> None:
    if seconds > limit:
        raise FC.StepFailed(f"stage {stage} took {seconds:.0f} s, above its {limit:.0f} s limit")


# -- verdict, provenance, projection -----------------------------------------------------------------------------------
def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def _decided(run_dir: Path) -> bool:
    vf = Path(run_dir) / "verdict.json"
    try:
        return json.loads(vf.read_text(encoding="utf-8")).get("verdict") in ("PASS", "FAIL")
    except (OSError, ValueError):
        return False


def _verdict(mode: str, run_dir: Path, verdict: str, detail: str, **kw: Any) -> int:
    """Writes verdict.json. A decided PASS or FAIL already there is archived first."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    vf = run_dir / "verdict.json"
    if _decided(run_dir):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        vf.rename(run_dir / f"verdict.superseded-{stamp}.json")
    if FC is None:  # before the imports (a refusal): a plain verdict.json with the core fields
        vf.write_text(json.dumps({"idea": IDEA.name, "verdict": verdict, "exit_code": EXIT[verdict],
                                  "gate": GATE_TEXT, "mode": mode, "detail": detail}, indent=2), encoding="utf-8")
        print(f"\nVERDICT: {verdict} (exit {EXIT[verdict]}) -> {vf}", flush=True)
        return EXIT[verdict]
    return FC.write_verdict(IDEA, verdict, gate=GATE_TEXT, mode=mode, detail=detail, reports_dir=run_dir, **kw)


def _refuse(mode: str, run_dir: Path, msg: str) -> int:
    if _decided(run_dir):
        print(f"REFUSED: {msg}. The decided verdict in {run_dir} is kept (not overwritten).", flush=True)
        return 3
    print(f"REFUSED: {msg}", flush=True)
    return _verdict(mode, run_dir, "INCOMPLETE", msg)


def _check_projection(cmds: Dict[str, Any]) -> Dict[str, Any]:
    """The full run is refused unless a quick run made with this tool binary projects a time within the limit."""
    pf = OUT_ROOT / "quick" / "quick_projection.json"
    if not pf.is_file():
        raise Refused("no quick run's projection exists (run run_all.bat --quick first)")
    proj = json.loads(pf.read_text(encoding="utf-8"))
    problem = RC.refusal(proj, cmds["tool_sha256_now"], float(RETIME["limit_minutes"]))
    if problem:
        raise Refused(problem)
    return proj


def _provenance(seconds: Dict[str, float], guard: Dict[str, Any], cmds: Dict[str, Any],
                again: Dict[str, Any]) -> Dict[str, Any]:
    """The evidence check_integrity.bat verifies, shaped as the shared pipeline's provenance."""
    h = PL.code_hashes(IDEA)
    code_sha = hashlib.sha256((h["flow_sha256"] + h["shared_sha256"]).encode()).hexdigest()
    stages = [{"name": k, "status": "ran", "code_sha256": code_sha, "seconds": round(float(v), 3)}
              for k, v in seconds.items() if k != "total_work"]
    return {**h, **PL._git_state(), "hardware": PL._hardware(), "binaries": list(FC.BINARY_LEDGER),
            "stages": stages,
            "gate_spec": GATE_SPEC.to_dict(),
            "units": {"views": 216, "units": len(cmds["time"])},
            "tool_sha256": cmds["tool_sha256_now"], "power_plan": guard.get("plan"),
            "power_plan_required": guard.get("required"), "power_plan_after_timing": again.get("plan"),
            "record_power_plan": RETIME["record"]["power_plan"], "plan": PLAN}


# -- the run -----------------------------------------------------------------------------------------------------------
def _run(mode: str, RUN: Path, guard: Dict[str, Any]) -> int:
    quick = mode == "quick"
    if not COMMANDS_FILE.is_file():
        raise PL.Incomplete("configs/commands_from_81.json is missing: run scripts/make_commands.py once first")
    cmds = json.loads(COMMANDS_FILE.read_text(encoding="utf-8"))
    CFG = R81.CFG  # 81's sweep.json as its run_flow loaded it; check_code() proves it is the recorded file
    seconds: Dict[str, float] = {}
    incomplete: List[str] = []
    t_start = time.time()
    for d in ("01_guard", "02_inputs", "02_picks", "03_time", "logs", "04_score"):
        (RUN / d).mkdir(parents=True, exist_ok=True)
    _write_json(RUN / "01_guard" / "guard.json", guard)
    if not quick:
        _check_projection(cmds)  # raises Refused

    # -- inputs ------------------------------------------------------------------------------------------------------
    t0 = time.time()
    manifest = RC.load_manifest(MANIFEST)
    problems = RC.check_inputs(cmds, manifest, SRC, REPO, quick=quick) + RC.check_code(manifest, P81)
    _write_json(RUN / "02_inputs" / "inputs.json", {"problems": problems, "manifest_entries": len(manifest)})
    if problems:
        raise FC.StepFailed("inputs: " + "; ".join(problems))
    S.check_pins(CFG["pins"])  # an unpinned file raises Incomplete; a changed one raises StepFailed
    tool = REPO / cmds["tool"]
    FC._record_binary(str(tool))
    rc = run_watched([tool, "--self-check", "--bucket", CFG["bucket"], "--bins", CFG["bins"]],
                     log=RUN / "logs" / "self_check.log", timeout_s=60.0, stall_s=float(RETIME["stall_seconds"]))
    if rc != 0:
        raise FC.StepFailed(f"the tool's --self-check exited {rc}")
    seconds["inputs"] = time.time() - t0
    _limit("inputs", seconds["inputs"], float(RETIME["stage_limit_seconds"]["inputs"]))

    # -- timing: one command at a time, in 81's order; parity and the counted columns checked per command -----------
    t0 = time.time()
    parity_s = 0.0
    measured: Dict[str, Dict[str, Any]] = {}
    entries = [e for e in cmds["time"] if (not quick or e["key"] in RETIME["quick"]["units"])]
    if not entries:
        raise PL.Incomplete("no timing commands selected")
    timing_limit = float(RETIME["stage_limit_seconds"]["timing"])
    for e in entries:
        if time.time() - t0 > timing_limit:
            raise FC.StepFailed(f"stage timing passed its {timing_limit:.0f} s limit before this command")
        unit, mesh, seed, rays = e["key"], e["mesh"], int(e["seed"]), int(e["rays"])
        F80.check_free_space(shutil.disk_usage(RUN).free, float(CFG["min_free_gb"]), unit)
        dst = RUN / "02_picks" / mesh
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / "02_picks" / mesh / "picks.npz", dst / "picks.npz")
        copied = RC.sha256_file(dst / "picks.npz")
        if copied != manifest[RC.WINNER_PREFIX + f"02_picks/{mesh}/picks.npz"]:
            raise FC.StepFailed(f"{mesh}: the copied picks.npz differs from the manifest")
        folder = RUN / "03_time" / unit
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / "timing.csv"
        args = RC.expand(e["args"], REPO, SRC, out=out)
        if quick:
            args = RC.with_repeats(args, int(RETIME["quick"]["repeats"]))
        timeout = max(float(RETIME["timeout"]["floor_seconds"]),
                      float(RETIME["timeout"]["per_command_factor"]) * float(e["frozen_seconds"]))
        print(f"[timing] {unit} ({e['triangles']} triangles, timeout {timeout:.0f} s)", flush=True)
        t1 = time.time()
        rc = run_watched(args, log=RUN / "logs" / f"time_{unit}.log", timeout_s=timeout,
                         stall_s=float(RETIME["stall_seconds"]))
        secs = time.time() - t1
        if rc == 3:
            raise PL.Incomplete(f"{unit}: not on AC power; plug in and re-run")
        if rc != 0:
            raise FC.StepFailed(f"{unit}: the tool exited {rc}")
        header = F80.R.header_problems(F80.T.read_header(out), seed)
        if header:
            raise FC.StepFailed(f"{unit}: timing.csv header: " + "; ".join(header))
        t2 = time.time()
        rows = F80.T.read_timing(out)
        with np.load(dst / "picks.npz") as z:
            cap = np.asarray(z["cap"], np.int64)
            tool_rejected = F80.T.by_arm(rows, cap.tolist(), "rejected")["pick"] > 0.5
            if not np.array_equal(tool_rejected, np.asarray(z["rejected"], bool)):
                raise FC.StepFailed(f"{unit}: the tool's rejected planes differ from the record")
            parity: Dict[str, float] = {}
            if rays == RECORDED_RAYS:
                composite = F80.T.by_arm(rows, cap.tolist(), "composite")
                f32, same = float(CFG["parity_float32_tolerance"]), float(CFG["parity_same_code_tolerance"])
                parity = {"sah": F80.check_parity(unit, "sah", composite["sah"], np.asarray(z["sah_cap"]), f32),
                          "sah_b": F80.check_parity(unit, "sah_b", composite["sah_b"], np.asarray(z["sah_cap"]), f32),
                          "plain": F80.check_parity(unit, "plain", composite["plain"], np.asarray(z["plain_cap"]), f32),
                          "pick": F80.check_parity(unit, "pick", composite["pick"], np.asarray(z["pick_cost"]), same)}
        diffs = RC.compare_counted(out, SRC / "03_time" / mesh / "timing.csv")
        if diffs:
            raise FC.StepFailed(f"{unit}: counted columns differ from the frozen timing.csv: " + "; ".join(diffs[:5]))
        parity_s += time.time() - t2
        measured[unit] = {"dir": f"03_time/{unit}", "seconds": round(secs, 1),
                          "repeats": int(RC.arg_value(args, "--repeats") or 0), "parity": parity,
                          "views": int(len(cap)), "rays": rays, "seed": seed}
        print(f"  {unit}: {secs:.1f} s", flush=True)
    seconds["timing"] = time.time() - t0
    seconds["parity"] = parity_s
    _limit("parity", parity_s, float(RETIME["stage_limit_seconds"]["parity"]))
    again = power_guard.check(mode)  # the plan is read again after the timing
    if not again["ok"]:
        incomplete.append(f"power plan after timing: {again['message']}")

    # -- score: idea 80's per-unit scoring through 81's sweep_core, then the A/A control and the gate --------------------
    t0 = time.time()
    scores: Dict[str, Dict[str, Any]] = {}
    for e in entries:
        unit, mesh = e["key"], e["mesh"]
        pk = cmds["picks"][mesh]
        picks_info = {"dir": pk["dir"], "knn": pk["knn"], "fit_predict_ms_per_view": pk["fit_predict_ms_per_view"],
                      "rejected_picks": pk["rejected_picks"], "recorded_ratio": pk["recorded_ratio"]}
        s = F80.score_mesh(mesh, picks_info, measured[unit], RUN)
        s = S.scale_ray_columns(s, int(e["rays"]))
        s["category"] = CFG["meshes"][mesh].get("category", "")
        scores[unit] = s
    _write_json(RUN / "04_score" / "scores.json", scores)
    aa_bad = S.aa_problems(scores, float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"]))
    if aa_bad:
        incomplete.append("A/A control blocked: " + "; ".join(aa_bad))
    result = None
    if not quick:
        rows_gate = [{"unit": u, **{k: s[k] for k in R81.ROW_KEYS}} for u, s in scores.items()]
        result = GATE_SPEC.evaluate(rows_gate, expected=len(CFG["units"]))
    seconds["gate"] = time.time() - t0
    _limit("gate", seconds["gate"], float(RETIME["stage_limit_seconds"]["gate"]))
    if quick:
        verdict = "INCOMPLETE"
        reason = "quick run: wiring and rates only, never a verdict" + ("; " + "; ".join(incomplete) if incomplete else "")
    elif incomplete:
        verdict, reason = "INCOMPLETE", "; ".join(incomplete)
    else:
        verdict, reason = result.verdict, result.detail
    seconds["total_work"] = time.time() - t_start

    # -- the quick projection (quick run only) and the summary -----------------------------------------------------------
    if quick:
        proj = RC.projection(cmds["frozen_seconds"], {u: measured[u]["seconds"] for u in measured},
                             RETIME["quick"]["units"], warmup=int(CFG["warmup"]),
                             quick_repeats=int(RETIME["quick"]["repeats"]), full_repeats=int(CFG["repeats"]),
                             low=float(RETIME["projection"]["low"]), high=float(RETIME["projection"]["high"]))
        proj["tool_sha256"] = cmds["tool_sha256_now"]
        _write_json(RUN / "quick_projection.json", proj)
        print(f"quick projection of the full run: {proj['minutes']:.0f} minutes "
              f"(band {proj['low']:.0f} to {proj['high']:.0f})", flush=True)
    record = json.loads((SRC / "04_score" / "scores.json").read_text(encoding="utf-8"))
    summary_rows = []
    for e in entries:
        unit = e["key"]
        s, r = scores[unit], record.get(unit, {})
        summary_rows.append({"unit": unit, "triangles": e["triangles"], "turbo_ratio": s["ratio_vs_sah"],
                             "turbo_hi": s["ci_upper_vs_sah"],
                             "turbo_pass": GATE_SPEC.unit_passes({"unit": unit, **{k: s[k] for k in R81.ROW_KEYS}}),
                             "record_ratio": r.get("ratio_vs_sah"), "record_hi": r.get("ci_upper_vs_sah"),
                             "fit_ms": cmds["picks"][e["mesh"]]["fit_predict_ms_per_view"]})
    aa_rows = {u: {"ratio": s["aa_ratio"], "aa_abs_error": abs(float(s["aa_ratio"]) - 1.0),
                   "aa_halfwidth": s["aa_half_width"],
                   "ok": abs(float(s["aa_ratio"]) - 1.0) <= float(CFG["aa_ratio_max"])
                   and float(s["aa_half_width"]) <= float(CFG["aa_half_width_max"])} for u, s in scores.items()}
    data = {"mode": mode, "verdict": verdict, "reason": reason, "power_plan": guard.get("plan"),
            "record_power_plan": RETIME["record"]["power_plan"], "gate_name": GATE_TEXT,
            "passed": result.passed if result else None, "total": result.total if result else None,
            "rows": summary_rows, "aa": aa_rows, "incomplete": incomplete}
    (RUN / "gate_summary.md").write_text(RC.summary_md(data), encoding="utf-8")
    _write_json(RUN / "run.json", {"mode": mode, "plan": PLAN, "power_plan": guard.get("plan"),
                                   "power_plan_required": guard.get("required"),
                                   "power_plan_after_timing": again.get("plan"), "units": [e["key"] for e in entries],
                                   "stage_seconds": seconds, "measured": measured, "verdict": verdict,
                                   "reason": reason, "incomplete": incomplete})
    key_metrics = {f"{u}_ratio_vs_sah": float(s["ratio_vs_sah"]) for u, s in scores.items()}
    return _verdict(mode, RUN, verdict, reason, passed=result.passed if result else None,
                    total=result.total if result else None, key_metrics=key_metrics,
                    report=str(RUN / "gate_summary.md"), provenance=_provenance(seconds, guard, cmds, again))


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 191: winner 81's timing sweep, re-timed with the laptop in Turbo")
    ap.add_argument("--quick", action="store_true", help="wiring and rates only: ends INCOMPLETE by design")
    ap.add_argument("--describe-gate", action="store_true",
                    help="print the gate (81's GateSpec and this flow's stages) as one JSON line and exit")
    a = ap.parse_args(argv)
    if a.describe_gate:  # after the code hash check, before the power check; nothing is timed
        problems = _code_problems()
        if problems:
            print(json.dumps({"idea": IDEA.name, "verdict": "ERROR", "detail": problems}), flush=True)
            return EXIT["ERROR"]
        print(json.dumps(_describe(), default=str), flush=True)
        return 0
    mode = "quick" if a.quick else "full"
    run_dir = OUT_ROOT / mode
    guard = power_guard.check(mode)  # FIRST: a wrong power plan costs seconds, nothing else runs before it
    if not guard["ok"]:
        print(guard["message"], flush=True)
        return _refuse(mode, run_dir, f"refused: {guard['message']}")
    if os.environ.get("NOSP_ALLOW_POWER_PLAN") or guard.get("override"):
        return _verdict(mode, run_dir, "INCOMPLETE",
                        "a power plan override is set (NOSP_ALLOW_POWER_PLAN): not a Turbo run")
    problems = _code_problems()  # other ideas' code is hashed before any import of it
    if problems:
        return _verdict(mode, run_dir, "ERROR", "code: " + "; ".join(problems))
    try:
        _import_stack()
        return _run(mode, run_dir, guard)
    except Refused as exc:
        return _refuse(mode, run_dir, f"refused: {exc}")
    except Exception as exc:  # a stop by the shared helpers (Incomplete) is INCOMPLETE; anything else is an ERROR
        traceback.print_exc()
        if type(exc).__name__ == "Incomplete":
            return _verdict(mode, run_dir, "INCOMPLETE", str(exc))
        return _verdict(mode, run_dir, "ERROR", f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
