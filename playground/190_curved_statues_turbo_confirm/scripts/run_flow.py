"""
Idea 190: winner 183's timed flow, RE-TIMED with the laptop in Turbo mode. Re-timing only: this flow never trains,
labels or fits anything (no CPU or GPU training path exists here).

Plan in plain sentences: first the Windows power plan must read Turbo (playground/_shared/power_guard.py); otherwise the
run stops at once with INCOMPLETE and nothing is timed. Then the frozen inputs are checked: winner 183's full output
under winning_ideas/_output/183_curved_occlusion_statues/full, each file against winning_ideas/183_curved_occlusion_statues/
MANIFEST.sha256, and the tool's sha256 against 183's verdict. Then the 15 timing commands of 183's full run
(configs/commands_from_183.json) run one at a time, each with a timeout and a stall check; then the 5 profile commands
and the 5 screenshot commands run. Then the gate (configs/gate.yaml, option A, unchanged from 183) and the A/A control
are computed with 183's gate_math and idea 179's flow_math, and gate_summary.md puts the Turbo numbers beside 183's
Silent numbers. Holes (wrongly hidden parts) are reported only.

    python scripts/run_flow.py --quick     wiring and rates only: 2 meshes, 1 seed; ends INCOMPLETE (exit 3) and
                                           writes quick_projection.json
    python scripts/run_flow.py             the full run: refused without a quick projection made with this tool binary,
                                           and above configs/retime.json's limit
    python scripts/run_flow.py --describe-gate   the gate declaration as one JSON line; nothing runs
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import yaml

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
S179 = REPO / "playground" / "179_curved_occlusion_large_meshes" / "scripts"
S183 = REPO / "playground" / "183_curved_occlusion_statues" / "scripts"
SRC = REPO / "winning_ideas" / "_output" / "183_curved_occlusion_statues" / "full"   # read only
MANIFEST = REPO / "winning_ideas" / "183_curved_occlusion_statues" / "MANIFEST.sha256"  # read only
OUT_ROOT = REPO / "playground" / "_output" / IDEA.name
PLAN = ".ignore/implementation/plan_190_curved_statues_turbo_confirm.md"
for _p in (SHARED, S179, S183, SCRIPTS):  # each insert goes to the front: SCRIPTS ends first in sys.path
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import gate_math as GM  # noqa: E402  (183's, numpy only: safe for --describe-gate)
import power_guard  # noqa: E402  (_shared, standard library only)
import retime_core as RC  # noqa: E402  (this idea's pure helpers)
from pipeline import Pipeline, Params, Stage  # noqa: E402  (_shared/pipeline.py: light; declares PIPE only)

GATE: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
RETIME: Dict[str, Any] = json.loads((IDEA / "configs" / "retime.json").read_text(encoding="utf-8"))
COMMANDS: Dict[str, Any] = json.loads((IDEA / "configs" / "commands_from_183.json").read_text(encoding="utf-8"))
REQUIRED: List[str] = [str(m) for m in GATE["required_meshes"]]
SEEDS: List[int] = [int(s) for s in GATE["seeds"]]
AT_LEAST, OF = int(GATE["at_least"]), int(GATE["of"])
QUANTIFIER_PHRASE = f"at least {AT_LEAST} of {OF} large self-hiding meshes"
GATE_NAME = (f"idea 190: winner 183's gate option A in Turbo: field faster than the whole-mesh draw on "
             f"{QUANTIFIER_PHRASE}")
STAGE_ORDER = ["guard", "inputs", "timing", "profile", "screenshots", "gate"]
HEAVY_MODES = {"time", "profile", "shots"}


class Refused(Exception):
    """The full run may not start (no quick projection made with this tool binary, or it is above the limit)."""


class _Watch:
    """Stage watch: `last` is refreshed on every poll of a running command; mark() prints a progress line."""

    def __init__(self) -> None:
        self.last = time.time()

    def mark(self, text: str) -> None:
        self.last = time.time()
        print(f"[watch] {text}", flush=True)


WATCH = _Watch()
COOL: Any = None  # set by _run
FC_: Any = None  # idea 179's shared helpers (flow_common), set by _import_stack
PL: Any = None  # pipeline (provenance helpers), set by _import_stack
F179: Any = None  # idea 179's flow_math (A/A statistic), set by _import_stack


def _import_stack() -> None:
    """The shared helpers and idea 179's statistic. Called by main AFTER --describe-gate and the power check."""
    global FC_, PL, F179
    FC_ = importlib.import_module("flow_common")
    PL = importlib.import_module("pipeline")
    F179 = importlib.import_module("flow_math")


# -- the declared pipeline (what --describe-gate reads; the stages are run by this file's own runner) ---------------
def _gate_spec_obj() -> Any:
    """The gate as a GateSpec (the shared gate declaration integrity reads), built as idea 183 builds its own."""
    from gate_spec import Criterion, GateSpec  # _shared, pure

    return GateSpec(
        quantifier="at_least", at_least=AT_LEAST, unit=str(GATE["unit"]),
        criteria=(Criterion("med_whole", "<", 1.0), Criterion("hi_whole", "<", 1.0)),
        quantifier_phrase=QUANTIFIER_PHRASE, min_units=OF, model_scored=False,
        baseline="the whole-mesh draw (one draw call, hardware back-face culling), same tool, same rounds, every cost inside",
        min_views_full=int(GATE["held_views"]), min_seeds_full=len(SEEDS), notes=GATE_NAME)


def _gate_spec() -> Dict[str, Any]:
    return _gate_spec_obj().to_dict()


def _stage_not_run(name: str) -> Any:
    def stage(ctx: Any) -> Dict[str, Any]:
        raise RuntimeError(f"stage {name}: this flow runs through its own runner (run_flow.py), not PIPE.main()")
    return stage


PARAMS = Params(
    full=dict(meshes=list(REQUIRED), seeds=list(SEEDS), held_views=int(GATE["held_views"]), train_views=0,
              validation_views=0, D_sweep=[]),
    quick=dict(meshes=[str(m) for m in RETIME["quick"]["meshes"]], seeds=[int(s) for s in RETIME["quick"]["seeds"]],
               held_views=int(GATE["held_views"]), train_views=0, validation_views=0, D_sweep=[]),
)
STAGES = [
    Stage("guard", _stage_not_run("guard"), "power plan reads Turbo (seconds)"),
    Stage("inputs", _stage_not_run("inputs"), "tool sha256 against 183's verdict; every input against the winner's manifest"),
    Stage("timing", _stage_not_run("timing"), "the 15 timing commands of 183's full run, one at a time, Turbo"),
    Stage("profile", _stage_not_run("profile"), "the 5 cost-breakdown commands (reported)"),
    Stage("screenshots", _stage_not_run("screenshots"), "the 5 screenshot commands, 3 views per mesh"),
    Stage("gate", _stage_not_run("gate"), "the gate, the A/A check, the summary beside 183's Silent numbers, the verdict"),
]
PIPE = Pipeline(IDEA, gate=GATE_NAME, params=PARAMS, stages=STAGES, gate_spec=_gate_spec_obj(),
                timed_stages=["timing"])


def _describe() -> Dict[str, Any]:
    """The --describe-gate line: declarations only, no stage runs."""
    return PIPE.describe_gate()


# -- timing helpers: a stall watch, a timeout, one command at a time, and the thermal cooldown -----------------------
class Cooldown:
    """Idea 183's thermal rule, with this idea's values: after about 2 hours of heavy GPU work, idle 50 minutes unless
    the GPU is below 47 C. Idle time is kept in idle_total, outside the stage seconds."""

    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.limit_s = float(cfg["heavy_hours"]) * 3600.0
        self.idle_s = float(cfg["idle_minutes"]) * 60.0
        self.resume_c = float(cfg["resume_below_c"])
        self.heavy = 0.0
        self.idle_total = 0.0
        self.waits: List[Dict[str, Any]] = []

    def add(self, seconds: float) -> None:
        self.heavy += float(seconds)

    def before(self) -> None:
        if self.heavy < self.limit_s:
            return
        temp = gpu_temp()
        if temp is not None and temp < self.resume_c:
            self.waits.append({"after_heavy_s": self.heavy, "waited_s": 0.0, "gpu_c": temp, "reason": "below 47 C"})
            print(f"[cooldown] GPU at {temp:.0f} C: no idle wait", flush=True)
        else:
            t0 = time.time()
            print(f"[cooldown] {self.heavy / 3600:.1f} h of heavy GPU work: idling {self.idle_s / 60:.0f} minutes",
                  flush=True)
            while time.time() - t0 < self.idle_s:
                time.sleep(min(60.0, self.idle_s - (time.time() - t0)))
                WATCH.mark("cooldown: idle")
            waited = time.time() - t0
            self.idle_total += waited
            self.waits.append({"after_heavy_s": self.heavy, "waited_s": waited, "gpu_c": temp,
                               "reason": "idle 50 minutes"})
        self.heavy = 0.0


def gpu_temp() -> Optional[float]:
    """GPU temperature in C from nvidia-smi, or None when it cannot be read."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=30).stdout
        return float(out.strip().splitlines()[0])
    except Exception:
        return None


def gpu_name() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                             text=True, timeout=30).stdout
        return out.strip().splitlines()[0]
    except Exception:
        return ""


def _clock() -> Tuple[float, float]:
    return time.time(), COOL.idle_total


def _work(mark: Tuple[float, float]) -> float:
    """Seconds of work since `mark`, with any cooldown idle inside that span taken out."""
    t0, idle0 = mark
    return (time.time() - t0) - (COOL.idle_total - idle0)


def _mode_of(cmd: Sequence[str]) -> str:
    for i, c in enumerate(cmd[:-1]):
        if c == "--mode":
            return str(cmd[i + 1])
    return ""


def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _popen_watch(cmd: List[str], cwd: Optional[Path], log: Path, timeout_min: float,
                 stall_s: float) -> Tuple[int, str]:
    """Run one command with its output in `log`. Its timeout and stall check decide (StepFailed)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None, stdout=fh, stderr=subprocess.STDOUT)
        t0 = time.time()
        last, moved = -1, time.time()
        while proc.poll() is None:
            time.sleep(2.0)
            now = time.time()
            WATCH.last = now
            size = log.stat().st_size
            if size != last:
                last, moved = size, now
            if now - t0 > timeout_min * 60.0:
                _kill(proc)
                raise FC_.StepFailed(f"timeout after {timeout_min:.0f} minutes: {Path(cmd[0]).name}")
            if now - moved > stall_s:
                _kill(proc)
                raise FC_.StepFailed(f"stall: no new output for {stall_s:.0f} s: {Path(cmd[0]).name}")
    text = log.read_bytes().decode("utf-8", errors="replace")
    tail = "\n".join(text.strip().splitlines()[-12:])
    if tail:
        print(tail, flush=True)
    return int(proc.returncode), text


def timed_run(cmd: Sequence[Any], *, cwd: Optional[Path] = None, log: Path) -> subprocess.CompletedProcess:
    """One external command: its timeout (retime.json, by --mode), its stall check, the cooldown for heavy modes, and
    the binary ledger. Raises StepFailed on a non-zero exit."""
    cmd = [str(c) for c in cmd]
    mode = _mode_of(cmd)
    timeout = float(RETIME["timeouts_minutes"].get(mode, 15))
    heavy = mode in HEAVY_MODES
    if heavy:
        COOL.before()
    FC_._record_binary(cmd[0])
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    t0 = time.time()
    rc, text = _popen_watch(cmd, cwd or REPO, Path(log), timeout, float(RETIME["stall_seconds"]))
    if heavy:
        COOL.add(time.time() - t0)
    print(f"  -> exit {rc} ({time.time() - t0:.1f}s)", flush=True)
    if rc != 0:
        raise FC_.StepFailed(f"command failed with exit {rc}: {' '.join(cmd)}")
    return subprocess.CompletedProcess(cmd, rc, stdout=text, stderr="")


# -- verdict, provenance, quick projection --------------------------------------------------------------------------
def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def _existing_verdict(run_dir: Path) -> Optional[Dict[str, Any]]:
    vf = Path(run_dir) / "verdict.json"
    if not vf.is_file():
        return None
    try:
        return json.loads(vf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _verdict(mode: str, run_dir: Path, verdict: str, detail: str, **kw: Any) -> int:
    """Writes verdict.json. A decided PASS/FAIL already there is archived first as verdict.superseded-<utc>.json."""
    existing = _existing_verdict(run_dir)
    if GM.is_decided(existing):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        (Path(run_dir) / "verdict.json").rename(Path(run_dir) / f"verdict.superseded-{stamp}.json")
    if FC_ is None:  # before the imports (a refusal): a plain verdict.json with the core fields
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        (Path(run_dir) / "verdict.json").write_text(json.dumps(
            {"idea": IDEA.name, "verdict": verdict, "exit_code": GM.EXIT[verdict], "gate": GATE_NAME, "mode": mode,
             "detail": detail, "passed": kw.get("passed"), "total": kw.get("total")}, indent=2), encoding="utf-8")
        print(f"\nVERDICT: {verdict} (exit {GM.EXIT[verdict]}) -> {Path(run_dir) / 'verdict.json'}", flush=True)
        return GM.EXIT[verdict]
    return FC_.write_verdict(IDEA, verdict, gate=GATE_NAME, mode=mode, detail=detail, reports_dir=run_dir, **kw)


def _silent_values() -> Dict[str, Dict[str, float]]:
    """183's Silent worst-seed medians, from the frozen winner's verdict.json key_metrics (`<mesh>_worst_median`)."""
    try:
        km = json.loads((SRC / "verdict.json").read_text(encoding="utf-8")).get("key_metrics", {})
    except (OSError, ValueError):
        return {}
    suffix = "_worst_median"
    return {k[: -len(suffix)]: {"worst_median": float(v)} for k, v in km.items() if k.endswith(suffix)}


def _silent_timing() -> Dict[str, Dict[str, Any]]:
    """183's Silent timing rows by key, from the frozen winner's run.json (read only; used for the time estimate and
    the triangle check only)."""
    try:
        rows = json.loads((SRC / "run.json").read_text(encoding="utf-8")).get("timing", [])
        return {str(r["key"]): r for r in rows}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _provenance(seconds: Dict[str, float], guard: Dict[str, Any], n_seeds: int) -> Dict[str, Any]:
    """The evidence check_integrity.bat verifies, shaped as pipeline.Pipeline._provenance."""
    h = PL.code_hashes(IDEA)
    code_sha = hashlib.sha256((h["flow_sha256"] + h["shared_sha256"]).encode()).hexdigest()
    stages = [{"name": k, "status": "ran", "code_sha256": code_sha, "seconds": round(float(v), 3)}
              for k, v in seconds.items() if k != "total_work"]
    return {**h, **PL._git_state(), "hardware": PL._hardware(),
            "binaries": list(FC_.BINARY_LEDGER),
            "stages": stages,
            "gate_spec": _gate_spec(),
            "units": {"views": int(GATE["held_views"]), "seeds": n_seeds},
            "tool_sha256": COMMANDS["tool_sha256_now"],
            "power_plan": guard.get("plan"), "power_plan_required": guard.get("required"),
            "plan": PLAN}


def _check_projection() -> Dict[str, Any]:
    """The full run is refused unless a quick run made with this tool binary projects a time within the limit."""
    pf = OUT_ROOT / "quick" / "quick_projection.json"
    if not pf.is_file():
        raise Refused("no quick run's projection exists (run run_all.bat --quick first)")
    proj = json.loads(pf.read_text(encoding="utf-8"))
    if proj.get("tool_sha256") != COMMANDS["tool_sha256_now"]:
        raise Refused("the quick projection was made with another tool binary")
    limit = float(RETIME["limit_minutes"])
    if float(proj["minutes"]) > limit:
        raise Refused(f"the projected full run ({proj['minutes']:.0f} minutes) is above the limit of {limit:.0f} minutes")
    return proj


def write_quick_projection(RUN: Path, timing_rows: List[Dict[str, Any]], seconds: Dict[str, float],
                           meshes: Sequence[str]) -> Dict[str, Any]:
    """The full run's minutes, projected from this quick run's measured rates (work time only, cooldown idle excluded).
    Each full timing command takes 183's Silent rounds time for that command, scaled by the ratio of this quick run's
    Turbo/Silent rate (warm-up rounds counted on both sides). With no Silent record, each command falls back to its own
    mesh's measured rate here, else the quick run's mean rate (no size scaling). Profile and screenshot seconds are
    scaled by mesh count. Read the result as plus or minus a third (0.8x to 1.5x)."""
    per_mesh: Dict[str, Optional[float]] = {}
    for m in meshes:
        rows = [r for r in timing_rows if r["mesh"] == m]
        num = sum(r["rounds_ms"] for r in rows)
        den = sum(len(r["arms"]) * r["views"] * r["repeats"] for r in rows)
        per_mesh[m] = num / den if den else None
    all_num = sum(r["rounds_ms"] for r in timing_rows)
    all_den = sum(len(r["arms"]) * r["views"] * r["repeats"] for r in timing_rows)
    mean_rate = all_num / max(all_den, 1)
    silent = _silent_timing()
    full_cmd = {e["key"]: e for e in COMMANDS["time"]}
    q_rate = s_rate = 0.0
    for r in timing_rows:  # the tool's rounds time covers the warm-up rounds too
        s, e = silent.get(r["key"]), full_cmd.get(r["key"])
        if s is None or e is None:
            continue
        q_rate += r["rounds_ms"] / (len(r["arms"]) * r["views"] * (r["warmup"] + r["repeats"]))
        s_rate += s["rounds_ms"] / (len(s["arms"]) * s["views"]
                                    * (int(RC.arg_value(e["args"], "--warmup") or 0) + s["repeats"]))
    if s_rate > 0 and all(e["key"] in silent for e in COMMANDS["time"]):
        timing_ms = (q_rate / s_rate) * sum(float(silent[e["key"]]["rounds_ms"]) for e in COMMANDS["time"])
    else:  # no Silent record: the mesh's own rate when measured here, else the mean (no size scaling)
        timing_ms = 0.0
        for e in COMMANDS["time"]:
            rate = per_mesh.get(e["mesh"]) or mean_rate
            timing_ms += rate * len(RC.arm_names(e["args"])) * int(GATE["held_views"]) * int(RC.arg_value(e["args"], "--repeats") or 0)
    n_q = max(len(meshes), 1)
    other_s = (seconds.get("profile", 0.0) + seconds.get("screenshots", 0.0)) / n_q * len(REQUIRED)
    timing_min = timing_ms / 60000.0
    other_min = other_s / 60.0
    minutes = timing_min + other_min
    out = {"minutes": minutes, "low": minutes * 0.8, "high": minutes * 1.5, "timing_minutes": timing_min,
           "other_minutes": other_min, "tool_sha256": COMMANDS["tool_sha256_now"],
           "per_mesh_rate_ms": per_mesh, "mean_rate_ms": mean_rate,
           "basis": ("183's Silent rounds time per command, scaled by the Turbo/Silent rate measured in this quick run "
                     "(warm-up rounds counted); profile and screenshot seconds scaled by mesh count")}
    _write_json(RUN / "quick_projection.json", out)
    print(f"quick projection of the full run: {minutes:.0f} minutes (band {out['low']:.0f} to {out['high']:.0f})",
          flush=True)
    return out


# -- the run --------------------------------------------------------------------------------------------------------
def _run(mode: str, RUN: Path, guard: Dict[str, Any]) -> int:
    global COOL
    quick = mode == "quick"
    COOL = Cooldown(RETIME["cooldown"])
    t_start = time.time()
    seconds: Dict[str, float] = {}
    incomplete: List[str] = []
    if quick:
        meshes = [str(m) for m in RETIME["quick"]["meshes"]]
        seeds = [int(s) for s in RETIME["quick"]["seeds"]]
    else:
        meshes, seeds = list(REQUIRED), list(SEEDS)
    for d in ("01_guard", "02_inputs", "timing", "logs", "pictures"):
        (RUN / d).mkdir(parents=True, exist_ok=True)

    # -- guard (the check already passed in main; its record is written here) ------------------------------------
    mk = _clock()
    _write_json(RUN / "01_guard" / "guard.json", guard)
    seconds["guard"] = _work(mk)
    if not quick:
        _check_projection()  # raises Refused

    # -- inputs ----------------------------------------------------------------------------------------------------------
    mk = _clock()
    manifest = RC.load_manifest(MANIFEST)
    problems = RC.check_inputs(COMMANDS, manifest, SRC, REPO)
    _write_json(RUN / "02_inputs" / "inputs.json", {"problems": problems, "manifest_entries": len(manifest),
                                                    "tool": COMMANDS["tool"],
                                                    "tool_sha256": COMMANDS["tool_sha256_now"]})
    seconds["inputs"] = _work(mk)
    if problems:
        return _verdict(mode, RUN, "ERROR", "inputs: " + "; ".join(problems))

    # -- timing: one command at a time (183's full run commands, the output prefix differs) ------------------------------
    mk = _clock()
    timing_rows: List[Dict[str, Any]] = []
    silent_timing = _silent_timing()
    per_run: Dict[str, Dict[str, Dict[str, Dict[str, float]]]] = {}
    stats_by: Dict[str, Dict[str, Dict[str, Dict[str, float]]]] = {}
    for e in RC.select(COMMANDS["time"], meshes, seeds):
        key, m, seed = e["key"], e["mesh"], str(e["seed"])
        prefix = RUN / "timing" / key
        args = RC.expand(e["args"], REPO, SRC, out=prefix)
        if quick:
            args = RC.with_rounds(args, int(RETIME["quick"]["warmup"]), int(RETIME["quick"]["repeats"]))
        WATCH.mark(f"timing {key}")
        proc = timed_run(args, cwd=REPO, log=RUN / "logs" / f"time_{key}.log")
        ms = RC.lines(proc.stdout, "TIME_MS")
        if len(ms) != 1:
            raise FC_.StepFailed(f"{key}: expected one TIME_MS line, found {len(ms)}")
        run = RC.read_samples(Path(f"{prefix}_samples.csv"))
        stats = RC.read_stats(Path(f"{prefix}_stats.csv"))
        arm_names = RC.arm_names(e["args"])
        if GATE["renderer_required"] not in run["meta"].get("renderer", ""):
            incomplete.append(f"{key}: rendered on {run['meta'].get('renderer', '?')}")
        n_views = len({r["view"] for r in run["rows"]})
        if n_views != int(GATE["held_views"]):
            raise FC_.StepFailed(f"{key}: {n_views} views timed, the gate needs {GATE['held_views']}")
        reps = int(RC.arg_value(args, "--repeats") or 0)
        counts = {n: sum(1 for r in run["rows"] if r["arm"] == n) for n in arm_names}
        if any(c != n_views * reps for c in counts.values()):
            raise FC_.StepFailed(f"{key}: timed rows do not match the views and rounds")
        unusable = [n for n in arm_names if run["arms"].get(n, {}).get("usable") != "1"]
        if unusable:
            incomplete.append(f"{key}: a model fell back to the whole mesh ({', '.join(unusable)})")
        fb = stats.get("field", {}).get("fallback_frames", 0.0)
        if fb:
            incomplete.append(f"{key}: the gated arm had {fb:.0f} fallback frames")
        tri = int(run["meta"].get("triangles", "0") or 0)
        if tri <= 0:
            raise FC_.StepFailed(f"{key}: no triangle count in the samples meta")
        if key in silent_timing and int(silent_timing[key].get("triangles", -1)) != tri:
            raise FC_.StepFailed(f"{key}: {tri} triangles, winner 183 timed {silent_timing[key].get('triangles')}")
        per_run.setdefault(m, {})[seed] = RC.per_view_frame(run["rows"])
        stats_by.setdefault(m, {})[seed] = {arm: GM.arm_stats_row(v, tri) for arm, v in stats.items()}
        timing_rows.append({"key": key, "mesh": m, "seed": int(seed), "arms": arm_names, "views": n_views,
                            "repeats": reps, "warmup": int(RC.arg_value(args, "--warmup") or 0),
                            "rounds_ms": float(RC.kv(ms[0])["rounds"]), "triangles": tri})
    seconds["timing"] = _work(mk)
    again = power_guard.check(mode)  # the plan is read again after the timing: a change during it is INCOMPLETE
    if not again["ok"]:
        incomplete.append(f"power plan after timing: {again['message']}")

    # -- profile: the cost breakdown per mesh (reported) -----------------------------------------------------------------
    mk = _clock()
    breakdown: Dict[str, List[Dict[str, float]]] = {}
    for e in RC.select(COMMANDS["profile"], meshes):
        args = RC.expand(e["args"], REPO, SRC)
        proc = timed_run(args, cwd=REPO, log=RUN / "logs" / f"profile_{e['mesh']}.log")
        breakdown[e["mesh"]] = GM.parse_profile(proc.stdout.splitlines())
    seconds["profile"] = _work(mk)

    # -- screenshots: whole, field, stored masks at 3 views (to be read before the result is accepted) ----------------
    mk = _clock()
    pictures: Dict[str, List[str]] = {}
    for e in RC.select(COMMANDS["shots"], meshes, seeds):
        key = e["key"]
        rows_file = RUN / "pictures" / f"{key}_rows.txt"
        rows_file.write_text("".join(f"{int(i)}\n" for i in e["rows"]), encoding="utf-8")
        out = RUN / "pictures" / f"{key}_timed"
        args = RC.expand(e["args"], REPO, SRC, out=out, rows=rows_file)
        proc = timed_run(args, cwd=REPO, log=RUN / "logs" / f"shots_{key}.log")
        files = [RC.kv(ln).get("file", "") for ln in RC.lines(proc.stdout, "SHOT")]
        pictures[key] = [f for f in files if f]
    _write_json(RUN / "pictures" / "pictures.json", pictures)
    seconds["screenshots"] = _work(mk)

    # -- reported stored-mask ratios (never gated) and holes (reported only) ----------------------------------------------
    mk = _clock()
    reported: Dict[str, Dict[str, Dict[str, float]]] = {}
    for m in meshes:
        rat: Dict[str, Dict[str, float]] = {}
        for seed, per in per_run[m].items():
            pairs = {"stored_mask/whole": ("stored_mask", "whole"), "field/stored_mask": ("field", "stored_mask")}
            if "stored_mask_wide" in per:
                pairs["stored_mask_wide/whole"] = ("stored_mask_wide", "whole")
                pairs["field/stored_mask_wide"] = ("field", "stored_mask_wide")
            for label, (num, den) in pairs.items():
                rat.setdefault(label, {})[seed] = float(np.median(GM.ratios(per[num], per[den])))
        reported[m] = rat
    holes = {m: {s: {arm: {k: v[k] for k in ("skipped_share", "wrong_px_share")} for arm, v in arms.items()}
                 for s, arms in stats_by[m].items()} for m in meshes}

    # -- gate ------------------------------------------------------------------------------------------------------------
    B = int(RETIME["statistics"]["bootstrap_resamples"])
    BS = int(RETIME["statistics"]["bootstrap_seed"])
    AA_E, AA_H = float(RETIME["statistics"]["aa_max_error"]), float(RETIME["statistics"]["aa_max_halfwidth"])
    cells: Dict[str, Dict[str, Any]] = {}
    mesh_pass: Dict[str, Optional[bool]] = {}
    pooled: Dict[str, List[float]] = {}
    for m in meshes:
        per_seed = {s: GM.ratios(per["field"], per["whole"]) for s, per in per_run[m].items()}
        cells[m] = GM.seed_cell(per_seed, B, BS, f"gate|{m}", expected_seeds=None if quick else len(SEEDS))
        mesh_pass[m] = GM.mesh_passes(cells[m])
        pooled[m] = [r for per in per_run[m].values() for r in GM.ratios(per["whole_b"], per["whole"])]
    aa = F179.aa_check(pooled, B, BS, AA_E, AA_H)  # idea 179's statistic: the mean ratio, error |mean - 1|
    errors: List[str] = []
    gate = None
    if not quick:
        missing = [m for m in REQUIRED if m not in cells]
        if missing:
            errors.append(f"no timing for {', '.join(missing)}")
        else:
            gate = GM.gate_pass(mesh_pass, AT_LEAST, OF, REQUIRED)
    for m in meshes:
        if not aa[m]["ok"]:
            incomplete.append(f"A/A control outside its limits at {m} (error {aa[m]['aa_abs_error']:.5f}, "
                              f"half-width {aa[m]['aa_halfwidth']:.5f})")
    verdict, reason = GM.verdict(errors=errors, incomplete=incomplete, quick=quick, gate=gate)
    seconds["gate"] = _work(mk)
    seconds["total_work"] = time.time() - t_start - COOL.idle_total

    tri_map = {r["mesh"]: r["triangles"] for r in timing_rows}
    run = {"mode": mode, "plan": PLAN, "power_plan": guard.get("plan"), "power_plan_required": guard.get("required"),
           "meshes": meshes, "seeds": seeds, "held_views": int(GATE["held_views"]), "stage_seconds": seconds,
           "timing": timing_rows, "cooldown_waits": COOL.waits, "gpu": gpu_name(), "verdict": verdict,
           "reason": reason, "incomplete": incomplete, "pictures": pictures,
           "power_plan_after_timing": again.get("plan")}
    _write_json(RUN / "run.json", run)
    if quick:
        write_quick_projection(RUN, timing_rows, seconds, meshes)

    silent = _silent_values()
    data = {"mode": mode, "verdict": verdict, "reason": reason, "power_plan": guard.get("plan"),
            "gate_name": GATE_NAME, "gate": gate,
            "meshes": [{"mesh": m, "triangles": tri_map.get(m), "cell": cells[m], "pass": mesh_pass[m]}
                       for m in meshes],
            "compare": RC.compare_rows(cells, silent), "aa": aa, "reported_ratios": reported,
            "incomplete": incomplete, "screenshots": [f for files in pictures.values() for f in files]}
    (RUN / "gate_summary.md").write_text(RC.summary_md(data), encoding="utf-8")
    key_metrics = {f"{m}_worst_median": float(cells[m]["worst_median"]) for m in meshes}
    prov = _provenance(seconds, guard, len(seeds))
    return _verdict(mode, RUN, verdict, reason, passed=(gate or {}).get("passed"), total=(gate or {}).get("total"),
                    key_metrics=key_metrics, report=str(RUN / "gate_summary.md"), provenance=prov)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 190: winner 183's timed flow, re-timed with the laptop in Turbo")
    ap.add_argument("--quick", action="store_true", help="wiring and rates only: ends INCOMPLETE by design")
    ap.add_argument("--describe-gate", action="store_true",
                    help="print the gate (GateSpec and stages) as one JSON line and exit; no stage runs")
    a = ap.parse_args(argv)
    if a.describe_gate:  # before the power check and before any import of the shared runtime helpers
        print(json.dumps(_describe(), default=str), flush=True)
        return 0
    mode = "quick" if a.quick else "full"
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        print("NOSP_ALLOW_CPU_TRAIN is set: refused (this flow trains nothing, and CPU training is never allowed)",
              flush=True)
        return 1
    run_dir = OUT_ROOT / mode
    guard = power_guard.check(mode)  # FIRST: a wrong power plan costs seconds, nothing else runs before it
    if not guard["ok"]:
        print(guard["message"], flush=True)
        refusal = f"refused: {guard['message']}"
        if GM.refusal_action(_existing_verdict(run_dir)) == "keep":
            print(f"REFUSED: {refusal}. The decided verdict in {run_dir} is kept (not overwritten).", flush=True)
            return 3
        return _verdict(mode, run_dir, "INCOMPLETE", refusal)
    try:
        _import_stack()  # an import error is an ERROR verdict below, not a bare traceback
        return _run(mode, run_dir, guard)
    except Refused as exc:
        if GM.refusal_action(_existing_verdict(run_dir)) == "keep":
            print(f"REFUSED: {exc}. The decided verdict in {run_dir} is kept (not overwritten).", flush=True)
            return 3
        print(f"REFUSED: {exc}", flush=True)
        return _verdict(mode, run_dir, "INCOMPLETE", f"refused: {exc}")
    except Exception as exc:  # the tool's own refusals (renderer, fallback) are reported as INCOMPLETE above
        traceback.print_exc()
        if type(exc).__name__ == "Incomplete":
            return _verdict(mode, run_dir, "INCOMPLETE", str(exc))
        return _verdict(mode, run_dir, "ERROR", f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
