"""
Idea 183 step 2: the TIMED flow. Idea 179's curved occlusion field on large statues, against the whole-mesh draw, timed with
idea 179's own tool. Nothing of idea 179 is edited or copied: its stages, helpers and tool are called by import
(scripts/statue_skip_share.py does the same for step 1).

Gate (configs/gate.yaml, CONFIRMED option A): PASS when arm `field` is faster than `whole` on at least 4 of the 5 large
self-hiding meshes (armadillo, happy_buddha, lucy_2m5, thai_statue_2m5, dragon_res1). A mesh passes when, for every seed,
the median ratio is below 1 with the bootstrap upper end below 1 (worst seed's median; largest upper end over seeds).
The A/A twin whole_b uses idea 179's own statistic (flow_math.aa_check). The stored mask and the widened stored mask are
timed and REPORTED beside the field, never gated. Holes are reported only.

    python scripts/run_flow.py --quick     wiring and rates only: 2 meshes, 1 seed; ends INCOMPLETE (exit 3)
    python scripts/run_flow.py             the full run (refused without a quick run made with this tool binary, and above
                                           configs/timed.json's limit)

Stages, in order: prepare -> source, tool, labels, headroom, train, check (idea 179's stages, CUDA only) -> share, equal
(idea 179's skip-share and step 1's equal-quality stage, per mesh and seed) -> widen (stored mask widened to k) -> timing
(idea 179's tool, `--mode time`, shuffled rounds) -> profile (`--mode profile`, reported) -> screenshots (`--mode shots`,
3 views) -> holes (reported) -> gate and summary.

Every external command goes through `timed_run`: a timeout (configs/timed.json, about 2 times the estimate) and a stall
watch (no new output for `stall_seconds`). Heavy GPU time is counted once; after about 2 hours the flow idles 50 minutes
unless the GPU is below 47 C. Idle time is kept out of the stage seconds and so out of the quick projection.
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
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import yaml

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
GATE: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
SPEC: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "statues.yaml").read_text(encoding="utf-8"))
TIMED: Dict[str, Any] = json.loads((IDEA / "configs" / "timed.json").read_text(encoding="utf-8"))
IDEA179 = REPO / SPEC["idea179"]
S179 = IDEA179 / "scripts"
SHARED = REPO / "playground" / "_shared"
OUT_ROOT = REPO / "playground" / "_output" / IDEA.name
LOG_DIR = OUT_ROOT / "logs"
for _p in (SHARED, S179, SCRIPTS):          # SCRIPTS ends first in sys.path, so `import run_flow` never means idea 179's
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import gate_math as GM  # noqa: E402  (numpy only: safe for --describe-gate)


def _load_179_flow() -> Any:
    """Idea 179's run_flow.py, loaded under its own name (its module-level code only reads its config and imports)."""
    spec = importlib.util.spec_from_file_location("x179_run_flow", S179 / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["x179_run_flow"] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _import_stack() -> None:
    """The heavy modules (idea 179's helpers, the pipeline, the CUDA trainers). Called by main AFTER --describe-gate is
    handled, so describing the gate never imports them."""
    global FC_, PL, F179, SSH, SS, EQ, FCORE, TG, REP
    FC_ = importlib.import_module("flow_common")  # idea 179's shared helpers
    PL = importlib.import_module("pipeline")  # provenance helpers, Incomplete
    F179 = importlib.import_module("flow_math")  # idea 179's A/A statistic (aa_check)
    SSH = importlib.import_module("statue_skip_share")  # step 1: install_mesh, equal_stage, gpu_state
    SS = importlib.import_module("skip_share")  # idea 179's skip-share check: _Context, _Watch, _share_stage
    EQ = importlib.import_module("equal_quality")
    FCORE = importlib.import_module("field_core")  # idea 179's
    TG = importlib.import_module("field_train_gpu")  # idea 179's CUDA trainers
    REP = importlib.import_module("report")


_OPT0 = GATE["options"][GATE["confirmed_option"]]
_UNIT_WORDS = str(GATE["unit"]).split()  # ["large", "self-hiding", "mesh"]
_PLURAL = _UNIT_WORDS[-1] + ("es" if _UNIT_WORDS[-1].endswith("h") else "s")  # "meshes"
QUANTIFIER_PHRASE = (f"at least {int(_OPT0['at_least'])} of {int(_OPT0['of'])} "
                     f"{' '.join(_UNIT_WORDS[:-1] + [_PLURAL])}")  # "at least 4 of 5 large self-hiding meshes"
GATE_NAME = f"option {GATE['confirmed_option']}: field faster than the whole-mesh draw on {QUANTIFIER_PHRASE}"
from pipeline import Pipeline, Params, Stage  # noqa: E402  (_shared/pipeline.py: light; declares PIPE only)
OPT = GATE["options"][GATE["confirmed_option"]]
FULL = GATE["full_run"]
REQUIRED: List[str] = list(FULL["meshes"])
SEEDS: List[int] = [int(s) for s in FULL["seeds"]]
TIMEOUT_KEY = {"time": "timing_per_mesh_seed", "check": "check", "shots": "shots", "labels": "labels",
               "profile": "profile"}
HEAVY_MODES = {"time", "check", "shots", "profile", "labels"}
STAGE_ORDER = ["prepare", "source", "tool", "labels", "headroom", "train", "check", "share", "equal", "widen", "timing",
               "profile", "screenshots", "holes", "gate"]
FULL_ARMS = 5  # whole, whole_b, field, stored_mask, stored_mask_wide (every seed, as gate.yaml's full_run says)
REFERENCE_SHARE = SPEC.get("reference", {})
STEP1 = OUT_ROOT / "skip_share"

FC_: Any = None  # idea 179's flow_common, set by _import_stack (None until the imports succeed)
WATCH: Any = None
COOL: "Cooldown" = None  # type: ignore[assignment]


class Refused(Exception):
    """The full run may not start (no quick run made with this binary, or its projection is above the limit)."""


class Cooldown:
    """idea 179's thermal rule, in this flow: after about 2 hours of heavy GPU work, idle 50 minutes unless the GPU is
    below 47 C (nvidia-smi, through step 1's gpu_state). Idle time is kept in idle_total, outside the stage seconds."""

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
        temp = SSH.gpu_state().get("temperature_c")
        if temp is not None and temp < self.resume_c:
            self.waits.append({"after_heavy_s": self.heavy, "waited_s": 0.0, "gpu_c": temp, "reason": "below 47 C"})
            print(f"[cooldown] GPU at {temp:.0f} C: no idle wait", flush=True)
        else:
            t0 = time.time()
            print(f"[cooldown] {self.heavy / 3600:.1f} h of heavy GPU work: idling {self.idle_s / 60:.0f} minutes", flush=True)
            while time.time() - t0 < self.idle_s:
                time.sleep(min(60.0, self.idle_s - (time.time() - t0)))
                WATCH.mark("cooldown: idle")
            waited = time.time() - t0
            self.idle_total += waited
            self.waits.append({"after_heavy_s": self.heavy, "waited_s": waited, "gpu_c": temp, "reason": "idle 50 minutes"})
        self.heavy = 0.0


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


def _popen_watch(cmd: List[str], cwd: Optional[Path], log: Path, timeout_min: float, stall_s: float) -> Tuple[int, str]:
    """Run one command, its output to `log`. Its own timeout and stall check decide (StepFailed). The flow's stage watch
    is refreshed on every poll, so the watch thread never ends the process while a command is being watched."""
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


def timed_run(cmd: Sequence[Any], *, cwd: Optional[Path] = None, log: Optional[Path] = None,
              ok_codes: Sequence[int] = (0,)) -> subprocess.CompletedProcess:
    """idea 179's flow_common.run with a timeout and a stall check. Installed over FC_.run for this process only, so every
    command idea 179's stages issue (labels, check, shots, time) goes through it. Idea 179's files are unchanged."""
    cmd = [str(c) for c in cmd]
    mode = _mode_of(cmd)
    timeout = float(TIMED["timeouts_minutes"][TIMEOUT_KEY.get(mode, "tool_start")])
    heavy = mode in HEAVY_MODES
    if heavy:
        COOL.before()
    FC_._record_binary(cmd[0])
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    t0 = time.time()
    rc, text = _popen_watch(cmd, cwd or REPO, Path(log) if log else LOG_DIR / "cmd.log",
                            timeout, float(TIMED["stall_seconds"]))
    if heavy:
        COOL.add(time.time() - t0)
    print(f"  -> exit {rc} ({time.time() - t0:.1f}s)", flush=True)
    if rc not in ok_codes:
        raise FC_.StepFailed(f"command failed with exit {rc}: {' '.join(cmd)}")
    return subprocess.CompletedProcess(cmd, rc, stdout=text, stderr="")


def gpu_name() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                             text=True, timeout=30).stdout
        return out.strip().splitlines()[0]
    except Exception:
        return ""


def tri_of(mesh: str) -> Tuple[int, int]:
    """(triangles, units) of a mesh from idea 183's step 1 records (the same records estimate.py reads)."""
    rel = REFERENCE_SHARE.get(mesh)
    path = REPO / rel if rel else STEP1 / mesh / "skip_share.json"
    rec = json.loads(path.read_text(encoding="utf-8"))
    return int(rec["triangles"]), int(rec["units"])


def make_params(RF: Any, quick: bool) -> Dict[str, Any]:
    p = dict(RF.PARAMS.resolve(quick))
    if quick:
        q = TIMED["quick"]
        meshes, seeds = list(q["meshes"]), [int(s) for s in q["seeds"]]
        p.update(train_views=int(q["train_views"]), validation_views=int(q["validation_views"]),
                 held_views=int(q["held_views"]))
    else:
        meshes, seeds = list(REQUIRED), list(SEEDS)
        p.update(train_views=int(TIMED["train_views_larger"] if TIMED["use_larger_train_views"] else TIMED["train_views"]),
                 validation_views=int(TIMED["validation_views"]), held_views=int(FULL["held_views"]))
    p.update(meshes=meshes, seeds=seeds, D_sweep=[])
    return p


def widened_mask(ctx: Any, RF: Any, mesh: str, seed: int, k: int) -> Path:
    """The stored mask widened to k: a unit is drawn by an anchor when ANY of that anchor's k nearest anchors (itself
    included) saw it. The tool's mask arm then picks the nearest anchor as before. This is an APPROXIMATION of step 1's
    equal-quality rule, which unions the camera's own k nearest views (the tool has no such arm). Reported as a choice."""
    info = ctx.out["meshes"][mesh]
    rw = float(RF.CFG["rho_weight"])
    train = RF._load_labels(ctx, mesh, "train")
    anchors, _ = FCORE.split_anchor_validation(len(train.eyes), int(ctx.p["validation_views"]), int(seed))
    eyes = train.eyes[anchors]
    omega, rho = FCORE.view_terms(eyes, info["rig"], info["unit"])
    draw = train.visible()[anchors]
    order = EQ.nearest_order(omega, rho, omega, rho, rw, k)
    wide = np.zeros_like(draw)
    for a in range(len(order)):
        wide[a] = draw[order[a]].any(axis=0)
    path = ctx.root / ctx.out["models"][mesh][str(seed)]["dir"] / f"mask_wide_k{k}.x183m.bin"
    FCORE.write_mask(path, eyes.astype(np.float32), wide, info["rig"], info["unit"], rw)
    return path


def _keep(root: Path, dest: Path, names: Sequence[str]) -> None:
    """The share and equal stages write their records at the run root for every mesh and seed; copy them into the
    stage folder of that call so each one survives the next."""
    for n in names:
        src = root / n
        if src.is_file():
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest / n)


def _arm_stats(stats: Dict[str, Dict[str, float]], triangles: int) -> Dict[str, Dict[str, float]]:
    """Per arm of a timed run, from the stats pass (sums over views): triangles drawn per frame, the share of the mesh
    skipped, and the wrongly hidden pixels as a share of the covered pixels (reported only)."""
    out: Dict[str, Dict[str, float]] = {}
    for arm, s in stats.items():
        out[arm] = GM.arm_stats_row(s, triangles)
    return out


def _lines(text: str, prefix: str) -> List[str]:
    return [ln for ln in text.splitlines() if ln.startswith(prefix)]


def _kv(line: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for tok in line.split()[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def _gate_spec_obj() -> Any:
    """idea 183's gate as a GateSpec (the shared gate declaration integrity reads), built as idea 179 builds its own."""
    from gate_spec import Criterion, GateSpec  # _shared, pure

    spec = GateSpec(
        quantifier="at_least", at_least=int(OPT["at_least"]), unit=str(GATE["unit"]),
        criteria=(Criterion("med_whole", "<", 1.0), Criterion("hi_whole", "<", 1.0)),
        quantifier_phrase=QUANTIFIER_PHRASE, min_units=int(OPT["of"]), model_scored=False,
        baseline="the whole-mesh draw (one draw call, hardware back-face culling), same tool, same rounds, every cost inside",
        min_views_full=int(FULL["held_views"]), min_seeds_full=len(SEEDS), notes=GATE_NAME)
    return spec


def _gate_spec() -> Dict[str, Any]:
    return _gate_spec_obj().to_dict()


# -- the declared pipeline ------------------------------------------------------------------------------------------------
# PIPE is what the doc generators and --describe-gate read (a module-level Pipeline, as idea 179 declares one). The
# flow is NOT run through PIPE.main(): pipeline.Pipeline.run keeps each stage's outputs as JSON in state.json and resumes
# from them, while this flow's share and equal results are in-memory structures written to files; main() below is a
# custom runner with the same stages, refusal rule, timeouts, cooldown and provenance. The stage functions below only
# name the stages; calling them raises, so PIPE.main() cannot run this flow by accident.
def _stage_not_run(name: str) -> Any:
    def stage(ctx: Any) -> Dict[str, Any]:
        raise RuntimeError(f"stage {name}: this flow runs through its own runner (run_flow.py), not PIPE.main()")
    return stage


PARAMS = Params(
    full=dict(meshes=list(REQUIRED), seeds=list(SEEDS), train_views=int(TIMED["train_views"]),
              validation_views=int(TIMED["validation_views"]), held_views=int(FULL["held_views"]), D_sweep=[]),
    quick=dict(meshes=list(TIMED["quick"]["meshes"]), seeds=[int(s) for s in TIMED["quick"]["seeds"]],
               train_views=int(TIMED["quick"]["train_views"]), validation_views=int(TIMED["quick"]["validation_views"]),
               held_views=int(TIMED["quick"]["held_views"]), D_sweep=[]),
)
STAGES = [
    Stage("prepare", _stage_not_run("prepare"), "meshes present, CUDA device, renderer RTX 3080"),
    Stage("source", _stage_not_run("source"), "idea 179's source stage: pins, meshes, units"),
    Stage("tool", _stage_not_run("tool"), "idea 179's tool: self-check, units, view files, pictures of the whole arms"),
    Stage("labels", _stage_not_run("labels"), "exact labels on the GPU (training and held-out views)"),
    Stage("headroom", _stage_not_run("headroom"), "idea 179's headroom stage (its train stage reads it; no early stop)"),
    Stage("train", _stage_not_run("train"), "per mesh and seed on CUDA: the atlas, the stored mask, the threshold"),
    Stage("check", _stage_not_run("check"), "every model on the GPU against the CPU reference; pictures"),
    Stage("share", _stage_not_run("share"), "idea 179's skip-share check per mesh and seed"),
    Stage("equal", _stage_not_run("equal"), "the stored mask widened to the field's wrong pixels (step 1's rule)"),
    Stage("widen", _stage_not_run("widen"), "the widened stored mask files the tool's mask arm reads"),
    Stage("timing", _stage_not_run("timing"), "idea 179's tool, --mode time: whole, whole_b, field, stored masks"),
    Stage("profile", _stage_not_run("profile"), "idea 179's --mode profile: the cost breakdown (reported)"),
    Stage("screenshots", _stage_not_run("screenshots"), "--mode shots at 3 views (pictures)"),
    Stage("holes", _stage_not_run("holes"), "wrongly hidden pixels and skipped shares (reported only)"),
    Stage("gate", _stage_not_run("gate"), "the gate, the A/A check, the summary and the verdict"),
]
PIPE = Pipeline(IDEA, gate=GATE_NAME, params=PARAMS, stages=STAGES, gate_spec=_gate_spec_obj(),
                timed_stages=["timing"])


def _describe() -> Dict[str, Any]:
    """The --describe-gate line: declarations only, no stage runs (integrity reads the last JSON line)."""
    return PIPE.describe_gate()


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
    if FC_ is None:  # the imports failed: a plain verdict.json with the same core fields (no provenance)
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        (Path(run_dir) / "verdict.json").write_text(json.dumps(
            {"idea": IDEA.name, "verdict": verdict, "exit_code": GM.EXIT[verdict], "gate": GATE_NAME, "mode": mode,
             "detail": detail, "passed": kw.get("passed"), "total": kw.get("total")}, indent=2), encoding="utf-8")
        print(f"\nVERDICT: {verdict} (exit {GM.EXIT[verdict]}) -> {Path(run_dir) / 'verdict.json'}", flush=True)
        return GM.EXIT[verdict]
    return FC_.write_verdict(IDEA, verdict, gate=GATE_NAME, mode=mode, detail=detail, reports_dir=run_dir, **kw)


def _provenance(RF: Any, p: Dict[str, Any], seconds: Dict[str, float]) -> Dict[str, Any]:
    """The evidence check_integrity.bat verifies, shaped as pipeline.Pipeline._provenance (the same code hashes, git and
    hardware records, binaries used, stages run, gate and units)."""
    h = PL.code_hashes(IDEA)
    # as pipeline.Pipeline.run writes each stage entry: code_sha256 = sha256(flow_sha256 + shared_sha256)
    code_sha = hashlib.sha256((h["flow_sha256"] + h["shared_sha256"]).encode()).hexdigest()
    stages = [{"name": k, "status": "ran", "code_sha256": code_sha, "seconds": round(float(v), 3)}
              for k, v in seconds.items() if k != "total_work"]
    return {**h, **PL._git_state(), "hardware": PL._hardware(),
            "binaries": list(FC_.BINARY_LEDGER),
            "stages": stages,
            "gate_spec": _gate_spec(),
            "units": {"views": int(p["train_views"]), "seeds": len(p["seeds"])},
            "tool_sha256": FC_.sha256_file(RF.TOOL)}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 183 step 2: the timed flow (idea 179's field on large statues)")
    ap.add_argument("--quick", action="store_true", help="wiring and rates only: ends INCOMPLETE by design")
    ap.add_argument("--describe-gate", action="store_true",
                    help="print the gate (GateSpec and stages) as one JSON line and exit; no stage runs")
    a = ap.parse_args(argv)
    if a.describe_gate:  # handled before any import of the heavy modules and before any stage
        print(json.dumps(_describe(), default=str), flush=True)
        return 0
    mode = "quick" if a.quick else "full"
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        print("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)", flush=True)
        return 1
    run_dir = REPO / "playground" / "_output" / IDEA.name / mode  # FC_.output_root's folder, before the imports
    try:
        _import_stack()  # an import error is an ERROR verdict below, not a bare traceback
        return _run(mode, run_dir)
    except Refused as exc:
        existing = _existing_verdict(run_dir)
        if GM.refusal_action(existing) == "keep":  # a decided verdict stays: nothing is written
            print(f"REFUSED: {exc}. The decided verdict in {run_dir} is kept (not overwritten).", flush=True)
            return 3
        print(f"REFUSED: {exc}", flush=True)
        return _verdict(mode, run_dir, "INCOMPLETE", f"refused: {exc}")
    except SystemExit as exc:  # step 1's install_mesh: a converted mesh is missing (its message says how to make it)
        return _verdict(mode, run_dir, "ERROR", str(exc.code) if isinstance(exc.code, str) else "stopped by a missing input")
    except Exception as exc:  # idea 179's stages raise pipeline.Incomplete (renderer, tool) -> INCOMPLETE; else ERROR
        traceback.print_exc()
        if type(exc).__name__ == "Incomplete":
            return _verdict(mode, run_dir, "INCOMPLETE", str(exc))
        return _verdict(mode, run_dir, "ERROR", f"{type(exc).__name__}: {exc}")


def _run(mode: str, RUN: Path) -> int:
    global WATCH, COOL
    quick = mode == "quick"
    RUN.mkdir(parents=True, exist_ok=True)
    limit = float(TIMED["limit_minutes"])
    WATCH = SS._Watch(float(TIMED["stall_seconds"]))
    COOL = Cooldown(TIMED["cooldown"])
    RF = _load_179_flow()
    # Idea 179 seeds the view lattices by mesh position; an offset (configs/timed.json, fixed before any frame is timed)
    # moves both lattices when 179's own check finds a training view on a held-out view. Applied in memory only.
    RF.CFG["view_seed"] = int(RF.CFG["view_seed"]) + int(TIMED.get("view_seed_offset", 0))
    PIC = importlib.import_module("pictures")  # idea 179's picture register (its module, path set by its flow)
    FC_.run = timed_run  # idea 179's stages now run their commands with timeouts (this process only)
    if not quick:
        qp = FC_.output_root(IDEA, "quick") / "quick_projection.json"
        if not qp.is_file():
            raise Refused("no quick run on record: run `run_all.bat --quick` first (it writes quick_projection.json)")
        proj = json.loads(qp.read_text(encoding="utf-8"))
        if proj.get("tool_sha256") != FC_.sha256_file(RF.TOOL):
            raise Refused("the quick projection was made with another tool binary: run --quick again")
        if float(proj["minutes"]) > limit:
            raise Refused(f"projected {proj['minutes']:.0f} minutes is above the limit of {limit:.0f} minutes "
                          "(configs/timed.json)")
        print(f"quick projection: {proj['minutes']:.0f} minutes (band {proj['low']:.0f} to {proj['high']:.0f}); "
              f"limit {limit:.0f}", flush=True)
    t0 = time.time()
    seconds: Dict[str, float] = {}
    incomplete: List[str] = []

    # -- prepare --------------------------------------------------------------------------------------------------------
    stage_dir = RUN / "01_prepare"  # folder numbers follow STAGE_ORDER (integrity: stage dirs match the flow)
    stage_dir.mkdir(parents=True, exist_ok=True)
    WATCH.mark("prepare")
    TG.resolve_cuda()  # a CPU device raises here: the flow ends ERROR, never trains on the CPU
    p = make_params(RF, quick)
    if not set(p["seeds"]) <= set(RF.SEEDS):
        raise FC_.StepFailed(f"seeds {p['seeds']} are not idea 179's seeds {RF.SEEDS}")
    for m in p["meshes"]:
        SSH.install_mesh(RF, m)  # SystemExit if a converted mesh is missing: ERROR above
    name = gpu_name()
    if GATE["renderer_required"] not in name:
        incomplete.append(f"the renderer is {name or 'unknown'}, not the {GATE['renderer_required']}")
    (stage_dir / "prepare.json").write_text(json.dumps({"mode": mode, "meshes": p["meshes"], "seeds": p["seeds"],
                                                       "train_views": p["train_views"], "gpu": name}, indent=1),
                                            encoding="utf-8")

    # -- idea 179's stages, by call -----------------------------------------------------------------------------------
    flow = {s.name: s for s in RF.STAGES}
    ctx = SS._Context(RUN, p)
    ctx.out = {}
    for i, sname in enumerate(["source", "tool", "labels", "headroom", "train", "check"], 2):
        ctx.enter(i, sname)
        ctx.mode = "full" if sname == "train" else "skip_share"  # as step 1: no early stop is read in these stages
        WATCH.mark(f"stage {sname} (idea 179's)")
        if sname in ("train", "headroom"):
            COOL.before()
        mk = _clock()
        ctx.out.update(flow[sname].fn(ctx) or {})
        seconds[sname] = _work(mk)
        if sname == "train":  # in-process GPU work; commands (labels, check) are counted by timed_run
            COOL.add(seconds[sname])
        ctx.mode = "skip_share"

    # -- share and equal-quality, per mesh and seed ---------------------------------------------------------------------
    share_all: Dict[str, Dict[str, Any]] = {}
    equal_all: Dict[str, Dict[str, Any]] = {}
    seconds["share_equal"] = 0.0
    for m in p["meshes"]:
        triangles = int(ctx.out["meshes"][m]["triangles"])
        tool_views = triangles <= int(SPEC["tool_views_max_triangles"])
        for seed in p["seeds"]:
            key = f"{m}_seed{seed}"
            mctx = SS._Context(RUN, p)
            mctx.out = ctx.out
            mctx.enter(8, "share")
            COOL.before()
            mk = _clock()
            WATCH.mark(f"share {key}")
            share = SS._share_stage(mctx, RF, m, int(seed), WATCH, tool_views)
            _keep(mctx.stage_dir, mctx.stage_dir / key, ("skip_share.json",))  # the stage-level per-view record
            _keep(RUN, mctx.stage_dir / key, ("skip_share.json", "skip_share.md"))
            mctx.enter(9, "equal")
            eq = SSH.equal_stage(mctx, RF, m, int(seed), share)
            _keep(RUN, mctx.stage_dir / key, ("equal_quality.json",))
            share_all[key], equal_all[key] = share, eq
            w = _work(mk)
            seconds["share_equal"] += w
            COOL.add(w)

    # -- widen: the stored mask at the field's wrong-pixel level (reported) ---------------------------------------------
    widen: Dict[str, Dict[str, Any]] = {}
    for m in p["meshes"]:
        for seed in p["seeds"]:
            key = f"{m}_seed{seed}"
            k = equal_all[key]["k_equal"]
            if k is None:
                widen[key] = {"k": None, "path": None, "note": "no k reaches the field's wrong pixels"}
                continue
            path = widened_mask(ctx, RF, m, int(seed), int(k))
            widen[key] = {"k": int(k), "path": str(path.relative_to(RUN)).replace("\\", "/")}
    WATCH.mark("widened masks written")

    # -- timing (idea 179's tool, --mode time) --------------------------------------------------------------------------
    warmup, repeats = int(FULL["warmup"]), int(FULL["repeats"])
    if quick:
        warmup, repeats = int(TIMED["quick"]["warmup"]), int(TIMED["quick"]["repeats"])
    per_run: Dict[str, Dict[str, Dict[str, Dict[str, float]]]] = {}
    stats_by: Dict[str, Dict[str, Dict[str, Dict[str, float]]]] = {}
    timing_rows: List[Dict[str, Any]] = []
    mk = _clock()
    for m in p["meshes"]:
        info = ctx.out["meshes"][m]
        for seed in p["seeds"]:
            key = f"{m}_seed{seed}"
            rec = ctx.out["models"][m][str(seed)]
            atlas = ctx.root / rec["dir"] / "atlas.x179f.bin"
            mask = ctx.root / rec["dir"] / "mask.x179m.bin"
            arms = [("whole", "whole=whole"), ("whole_b", "whole_b=whole"),
                    ("field", f"field=field:{atlas}"), ("stored_mask", f"stored_mask=mask:{mask}")]
            if widen[key]["path"]:
                arms.append(("stored_mask_wide", f"stored_mask_wide=mask:{ctx.root / widen[key]['path']}"))
            prefix = RUN / "timing" / key
            prefix.parent.mkdir(parents=True, exist_ok=True)
            WATCH.mark(f"timing {key}: {len(arms)} arms")
            proc = FC_.run([RF.TOOL, "--mode", "time", *RF._tool_mesh_args(info), *RF._views_args(ctx, info, "held"),
                            *[x for _, s in arms for x in ("--arm", s)],
                            *RF._time_args(ctx, warmup, repeats, int(seed)), "--out", prefix],
                           cwd=REPO, log=RUN / "logs" / f"time_{key}.log")
            ms = _lines(proc.stdout, "TIME_MS")
            if len(ms) != 1:
                raise FC_.StepFailed(f"{key}: expected one TIME_MS line, found {len(ms)}")
            run = RF._read_samples(Path(f"{prefix}_samples.csv"))
            stats = RF._read_stats(Path(f"{prefix}_stats.csv"))
            if GATE["renderer_required"] not in run["meta"].get("renderer", ""):
                incomplete.append(f"{key}: rendered on {run['meta'].get('renderer', '?')}")
            counts = {n: sum(1 for r in run["rows"] if r["arm"] == n) for n, _ in arms}
            n_views = len(RF._held_eyes(ctx, info))
            if any(c != n_views * repeats for c in counts.values()):
                raise FC_.StepFailed(f"{key}: timed rows do not match the views and rounds")
            unusable = [n for n, _ in arms if run["arms"].get(n, {}).get("usable") != "1"]
            if unusable:
                incomplete.append(f"{key}: a model fell back to the whole mesh ({', '.join(unusable)})")
            fb = stats.get("field", {}).get("fallback_frames", 0.0)
            if fb:
                incomplete.append(f"{key}: the gated arm had {fb:.0f} fallback frames")
            per_run.setdefault(m, {})[str(seed)] = RF._per_view_frame(run["rows"])
            stats_by.setdefault(m, {})[str(seed)] = _arm_stats(stats, int(info["triangles"]))
            timing_rows.append({"key": key, "mesh": m, "seed": int(seed), "arms": [n for n, _ in arms],
                                "views": n_views, "repeats": repeats, "rounds_ms": float(_kv(ms[0])["rounds"]),
                                "triangles": int(info["triangles"]), "units": int(info["units"])})
    seconds["timing"] = _work(mk)

    # -- profile: the cost breakdown per mesh (reported, idea 179's --mode profile) -------------------------------------
    breakdown: Dict[str, List[Dict[str, Any]]] = {}
    mk = _clock()
    pf = TIMED["profile"]
    for m in p["meshes"]:
        info = ctx.out["meshes"][m]
        seed = p["seeds"][0]
        atlas = ctx.root / ctx.out["models"][m][str(seed)]["dir"] / "atlas.x179f.bin"
        out = FC_.run([RF.TOOL, "--mode", "profile", *RF._tool_mesh_args(info), *RF._views_args(ctx, info, "held"),
                       "--model", atlas, "--max-views", str(int(pf["views"])), "--frames", str(int(pf["frames"])),
                       "--path-amp", str(float(pf["path_amp_deg"]))],
                      cwd=REPO, log=RUN / "logs" / f"profile_{m}.log")
        breakdown[m] = GM.parse_profile(out.stdout.splitlines())
    seconds["profile"] = _work(mk)

    # -- screenshots: whole, field, stored masks (and the widened mask) at 3 views -----------------------------------
    pictures: Dict[str, List[str]] = {}
    mk = _clock()
    n_shots = int(TIMED["screenshot_views"])
    for m in p["meshes"]:
        info = ctx.out["meshes"][m]
        seed = p["seeds"][0]
        key = f"{m}_seed{seed}"
        held_n = len(RF._held_eyes(ctx, info))
        pick = np.linspace(0, held_n - 1, min(n_shots, held_n)).round().astype(int)
        rows_file = RUN / "pictures" / f"{key}_rows.txt"
        rows_file.parent.mkdir(parents=True, exist_ok=True)
        rows_file.write_text("".join(f"{int(i)}\n" for i in pick), encoding="utf-8")
        rec = ctx.out["models"][m][str(seed)]
        arms = ["whole=whole", f"field=field:{ctx.root / rec['dir'] / 'atlas.x179f.bin'}",
                f"stored_mask=mask:{ctx.root / rec['dir'] / 'mask.x179m.bin'}"]
        if widen[key]["path"]:
            arms.append(f"stored_mask_wide=mask:{ctx.root / widen[key]['path']}")
        shot = FC_.run([RF.TOOL, "--mode", "shots", *RF._tool_mesh_args(info),
                        "--poses", str(ctx.root / info["held_csv"]) if not Path(info["held_csv"]).is_absolute()
                        else info["held_csv"], "--rows", str(rows_file),
                        *[x for s in arms for x in ("--arm", s)], "--out", RUN / "pictures" / f"{key}_timed"],
                       cwd=REPO, log=RUN / "logs" / f"shots_{key}.log")
        files = [_kv(ln).get("file", "") for ln in _lines(shot.stdout, "SHOT")]
        pictures[m] = files
        PIC.add_pictures(RUN, [PIC.picture_entry(RUN, Path(f), PIC.HOW_OWN, "flow stage: whole, field, stored masks")
                               for f in files if f], rule="idea 183 flow: the tool's own pictures (--mode shots)")
    seconds["screenshots"] = _work(mk)

    # -- reported arms and the timed masks (never gated) -------------------------------------------------------------
    reported: Dict[str, Dict[str, Any]] = {}
    for m in p["meshes"]:
        ratios: Dict[str, Dict[str, float]] = {}
        for seed, per in per_run[m].items():
            pairs = {"stored_mask/whole": ("stored_mask", "whole"), "field/stored_mask": ("field", "stored_mask")}
            if "stored_mask_wide" in per:
                pairs["stored_mask_wide/whole"] = ("stored_mask_wide", "whole")
                pairs["field/stored_mask_wide"] = ("field", "stored_mask_wide")
            for label, (num, den) in pairs.items():
                ratios.setdefault(label, {})[seed] = float(np.median(GM.ratios(per[num], per[den])))
        reported[m] = {"median_ratio_per_seed": ratios, "timed": stats_by[m]}

    # -- holes (reported only, never a criterion): the timed arms' wrong pixels and triangles drawn -----------------
    holes = {m: {s: {arm: {k: v[arm][k] for k in ("skipped_share", "wrong_px_share")} for arm in v}
                 for s, v in stats_by[m].items()} for m in p["meshes"]}

    # -- gate ---------------------------------------------------------------------------------------------------------
    B = int(TIMED["statistics"]["bootstrap_resamples"])
    BS = int(TIMED["statistics"]["bootstrap_seed"])
    AA_E, AA_H = float(TIMED["statistics"]["aa_max_error"]), float(TIMED["statistics"]["aa_max_halfwidth"])
    cells: Dict[str, Dict[str, Any]] = {}
    mesh_pass: Dict[str, Optional[bool]] = {}
    pooled: Dict[str, List[float]] = {}
    for m in p["meshes"]:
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
            gate = GM.gate_pass(mesh_pass, int(OPT["at_least"]), int(OPT["of"]), REQUIRED)
    for m in p["meshes"]:
        if not aa[m]["ok"]:
            incomplete.append(f"A/A control outside its limits at {m} (error {aa[m]['aa_abs_error']:.5f}, "
                              f"half-width {aa[m]['aa_halfwidth']:.5f})")
    verdict, reason = GM.verdict(errors=errors, incomplete=incomplete, quick=quick, gate=gate)
    seconds["total_work"] = time.time() - t0 - COOL.idle_total
    run = {"mode": mode, "meshes": p["meshes"], "seeds": p["seeds"], "train_views": p["train_views"],
           "held_views": p["held_views"], "stage_seconds": seconds, "widen": widen, "timing": timing_rows,
           "cooldown_waits": COOL.waits, "gpu": name, "verdict": verdict, "reason": reason}
    (RUN / "run.json").write_text(json.dumps(run, indent=1, default=float), encoding="utf-8")

    if quick:
        write_quick_projection(RUN, timing_rows, seconds, p, RF)

    data = {"mode": mode, "verdict": verdict, "reason": reason, "gate": gate, "gate_name": GATE_NAME,
            "meshes": [{"mesh": m, "statue": SPEC["meshes"][m]["statue"],
                        "triangles": int(ctx.out["meshes"][m]["triangles"]), "units": int(ctx.out["meshes"][m]["units"]),
                        "simplified": bool(SPEC["meshes"][m]["simplified"]), "cell": cells[m], "pass": mesh_pass[m],
                        "aa": aa[m], "k_wide": widen[f"{m}_seed{p['seeds'][0]}"]["k"],
                        "reported": reported[m], "holes": holes[m], "cost": breakdown.get(m, []),
                        "pictures": pictures.get(m, [])} for m in p["meshes"]],
            "disclaimer": GM.disclaimer(GATE), "incomplete": incomplete, "seconds": seconds,
            "approximation": ("The widened stored mask is an approximation: a unit is drawn when any of the k nearest "
                              "anchors of its anchor saw it, where step 1's equal-quality rule unions the camera's own "
                              "k nearest stored views; the tool has no arm for the latter."),
            "timing_rows": timing_rows}
    REP.write_gate_summary(RUN, data)
    key_metrics = {f"{m}_worst_median": float(cells[m]["worst_median"]) for m in p["meshes"]}
    prov = _provenance(RF, p, seconds)
    return _verdict(mode, RUN, verdict, reason, passed=(gate or {}).get("passed"), total=(gate or {}).get("total"),
                    key_metrics=key_metrics, report=str(RUN / "gate_summary.md"), provenance=prov)


def write_quick_projection(RUN: Path, timing_rows: List[Dict[str, Any]], seconds: Dict[str, float], p: Dict[str, Any],
                           RF: Any) -> None:
    """The full run's minutes, projected from this quick run's measured rates (work time only: cooldown idle excluded).
    Linear in views, rounds, arms and seeds; timing scaled by triangles. Idea 179's own method is a line through two
    meshes: read it as plus or minus a third. Profile and pictures are not counted. The tool's hash is recorded so the
    full run refuses a projection made with another binary."""
    q_mean = float(np.mean([int(r["triangles"]) for r in timing_rows]))
    u_num = sum(r["rounds_ms"] for r in timing_rows)
    u_den = sum(len(r["arms"]) * r["views"] * r["repeats"] for r in timing_rows)
    per_unit_ms = u_num / max(u_den, 1)
    full_ms = 0.0
    for m in REQUIRED:
        tri, _ = tri_of(m)
        for _s in SEEDS:
            full_ms += FULL_ARMS * int(FULL["held_views"]) * int(FULL["repeats"]) * per_unit_ms * (tri / q_mean)
    parts = {"timing": full_ms / 60000.0}
    n_q = len(timing_rows)
    n_f = len(REQUIRED) * len(SEEDS)
    views_q, views_f = int(p["train_views"]), int(TIMED["train_views"])
    for name in ("labels", "headroom", "train", "check", "share_equal"):
        per_pair = seconds.get(name, 0.0) / max(n_q, 1)
        parts[name] = per_pair * n_f * (views_f / max(views_q, 1)) / 60.0
    minutes = float(sum(parts.values()))
    out = {"minutes": minutes, "low": minutes * 2 / 3, "high": minutes * 4 / 3, "parts_minutes": parts,
           "tool_sha256": FC_.sha256_file(RF.TOOL), "quick_timing_rows": timing_rows,
           "basis": "this quick run's measured work rates, linear in views, rounds, arms and seeds; timing scaled by "
                    "triangles; plus or minus a third; cooldown idle, profile and pictures not counted"}
    (RUN / "quick_projection.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    print(f"quick projection of the full run: {minutes:.0f} minutes (band {out['low']:.0f} to {out['high']:.0f})",
          flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
