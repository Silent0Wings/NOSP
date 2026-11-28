"""
Idea 223 (shadow rays with winner 183's learned surface, TIMED, on the five statues up to about 1.1 million triangles).
Built 2026-11-28, NOT RUN. Plan: .ignore/implementation/plan_223_shadow_rays_small_statues.md (decision 363).

A variant of idea 216. Idea 216 failed 3 of 5: the three statues up to 1.1 million triangles passed, the two at 2.5 million
did not (the scoring pass per frame grew with the statue). This idea states the size limit first (configs max_triangles:
1100000) and judges armadillo, dragon_res1, happy_buddha (surfaces reused from winner 183's full run, pinned) and lucy_1m,
thai_statue_1m (surfaces trained inside this run, GPU only, by idea 179's own stages). Idea 216's flow is loaded by path
and its stage bodies are called; the names this file patches in that loaded module are in ONE place, _patch_216(), and are
listed in the README. Nothing of idea 216, 197, 183 or 179 is edited.

Stages (the pipeline engine of playground/_shared):
    source      pins of the reused files and of idea 216's tool; the size limit (triangles from idea 179's tool info mode);
                the fresh seeds against the used seeds (idea 216's included); the power plan; the renderer
    train_new   idea 179's six stages (source, tool, labels, headroom, train, check) for lucy_1m and thai_statue_1m, three
                seeds, in winner 183's full-run layout inside this stage's folder; then the sha256 of every file later
                stages read for the two statues (every later stage checks them)
    tool        idea 216's tool at its pin, and its self-check
    views       fresh cameras and lights (new seeds), each camera 5 degrees from winner 183's held views and, for a reused
                statue, from the views idea 216 drew; idea 197's views and lights for check 2
    truth       untimed, CPU: exact any-hit answers; the frame must be filled
    verify      untimed, the three checks (check 2 is compared with idea 197's record for the reused statues only)
    timing      TIMED: every arm per frame of 3 lights, the on_range set only, no far load; power plan before and after
    profile     TIMED: time by part for one statue, the scoring on the CPU beside the GPU
    shots       screenshots with difference pictures
    quality     wrong answers of every arm against the exact walk
    summary     summary.md, summary.json and the gate through ctx.decide_gate

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import types
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np  # noqa: E402

import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import small_core as SC  # noqa: E402

CONFIG_NAME = "small_statues.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
GATE_TEXT: str = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
GATE_LINE: str = CFG["gate_line"]
GN: Dict[str, Any] = CFG["gate_numbers"]
MESHES: List[str] = list(CFG["meshes"])
REUSED: List[str] = list(CFG["reused_meshes"])
NEW: List[str] = list(CFG["new_meshes"])
SEEDS: List[int] = [int(s) for s in CFG["seeds"]]
SRC183: str = CFG["source_183"]
SETS: Dict[str, Dict[str, Any]] = CFG["light_sets"]
LOADS: Dict[str, Dict[str, Any]] = CFG["loads"]
CHECK197: Dict[str, Any] = CFG["check_197"]
TRAIN_CFG: Dict[str, Any] = CFG["train_new"]
GATED_SET = "on_range"
GATED_ARM = str(CFG["gated_arm"])
NOT_JUDGED = "not judged (quick)"
MAX_TRIANGLES = int(CFG["max_triangles"])
STAGE_NAMES = ["source", "train_new", "tool", "views", "truth", "verify", "timing", "profile", "shots", "quality", "summary"]
COMMON_PINS = [CFG["field_py"],
               "playground/179_curved_occlusion_large_meshes/cpp/src/x179_field.hpp",
               "playground/182_gpu_tracer_remeasure/cpp/src/x149_gl.hpp",
               "playground/182_gpu_tracer_remeasure/cpp/src/x149_gl.cpp",
               "playground/182_gpu_tracer_remeasure/cpp/src/x182_layout.hpp",
               "playground/182_gpu_tracer_remeasure/cpp/src/x182_rebuild.hpp",
               CHECK197["record"], CHECK197["core_py"],
               CFG["flow_216"], "playground/216_shadow_ray_surface_timed/scripts/shadow_core.py"]

# The gate: a per-statue count rule (at least 4 of 5 statues), read from configs/small_statues.json and checked against
# the gate file text. The statue passes when the largest median ratio and the largest upper end over its 3 model seeds are
# both below 1 (surface over any_hit, per frame of 3 lights, one scoring pass per frame).
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=int(GN["statues_needed"]), unit="statue",
    criteria=(Criterion("surface_median_ratio_worst_seed", "<", float(GN["median_ratio_max"])),
              Criterion("surface_upper_ratio_worst_seed", "<", float(GN["upper_ratio_max"]))),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=int(GN["statues_total"]),
    baseline="plain any-hit walk through the triangle tree (any_hit), stop at the first hit",
    min_views_full=int(CFG["views_limit"]["full"]["views"]),
    notes="owner's picks, decision 363: per statue up to 1.1 million triangles, the median over the frames (3 moving lights "
          "of the on_range set of one view, filled frame) of time(surface) / time(any_hit), one scoring pass per frame "
          "counted, and the upper end of the 95 % bootstrap range over whole views; the largest of each over the 3 model "
          "seeds, both below 1. Wrong shadows are reported only.")


def _gate_text_matches_config() -> None:
    """The gate file, the gate line and the config hold the same numbers and phrase (the gate is fixed before the run)."""
    checks = {"at_least": int(GN["statues_needed"]), "min_units": int(GN["statues_total"]),
              "max_triangles": MAX_TRIANGLES}
    for key, want in checks.items():
        m = re.search(rf"^{key}:\s*(\d+)\s*$", GATE_TEXT, re.MULTILINE)
        if not m or int(m.group(1)) != want:
            raise SystemExit(f"configs/gate.yaml {key} does not match configs/{CONFIG_NAME}")
    if CFG["gate_quantifier_phrase"] not in GATE_TEXT or CFG["gate_quantifier_phrase"] not in GATE_LINE:
        raise SystemExit("the gate phrase of the config is not in configs/gate.yaml and in its gate line")


_gate_text_matches_config()


def _load_module(name: str, rel: str) -> Any:
    """A module of another idea, loaded from its file under a unique name (read only; its functions are called)."""
    path = fc.REPO / rel
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise fc.StepFailed(f"cannot load {rel}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# -- idea 216's flow, loaded by path (importing it runs nothing but its own module-level set-up) -------------------------
R216 = _load_module("x216_run_flow", CFG["flow_216"])
S = R216.S                       # idea 216's shadow_core (the real module; R216.S is replaced by a proxy in _patch_216)
_ORIG_CHECK_197 = R216._check_197

_STATE: Dict[str, Any] = {"root": None, "mode": None}   # the run folder, bound by every stage (see _bound)
_EXTRA_DIRS: Dict[int, np.ndarray] = {}                 # camera seed -> directions of idea 216's views (see the proxy)

_PIN_FILE = IDEA / "configs" / "source_pins.json"
PINS: Dict[str, str] = {k: str(v) for k, v in json.loads(_PIN_FILE.read_text(encoding="utf-8")).items() if not k.startswith("_")}


def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


def _new_root_rel() -> str:
    """The train_new folder of this run, relative to the repository ('' before a run has bound its folder)."""
    root = _STATE["root"]
    if root is None:
        return ""
    return (Path(root) / SC.train_folder_name(STAGE_NAMES)).relative_to(fc.REPO).as_posix()


def _root_of(mesh: str) -> str:
    return SC.source_root(mesh, REUSED, SRC183, _new_root_rel())


# The five path helpers idea 216's stage bodies call, per statue (patched into the loaded module by _patch_216).
def held_views_csv(mesh: str) -> str:
    return SC.held_views_csv(_root_of(mesh), mesh)


def train_views_csv(mesh: str) -> str:
    return SC.train_views_csv(_root_of(mesh), mesh)


def units_file(mesh: str) -> str:
    return SC.units_file(_root_of(mesh), mesh)


def model_file(mesh: str, seed: int) -> str:
    return SC.model_file(_root_of(mesh), mesh, seed)


def stored_file(mesh: str, seed: int) -> str:
    return SC.stored_file(_root_of(mesh), mesh, seed)


def views_216_path(mesh: str) -> str:
    v = CFG["views_216"]
    return f"{v['dir']}/{v['file'].format(mesh=mesh)}"


def pin_names(meshes: List[str], seeds: List[int]) -> List[str]:
    """Every input the run reads that cannot be made by the run itself, for these statues. The files of a new statue are
    not here: they are hashed by train_new and checked by every later stage."""
    names = [CFG["mesh_paths"][m] for m in meshes]
    for m in meshes:
        if m in REUSED:
            names += [SC.held_views_csv(SRC183, m), SC.train_views_csv(SRC183, m), SC.units_file(SRC183, m)]
            names += [SC.model_file(SRC183, m, s) for s in seeds] + [SC.stored_file(SRC183, m, s) for s in seeds]
            names.append(views_216_path(m))
    return names + COMMON_PINS


def _check_197_223(ctx: Any, mesh: str, count_dir: Path, views_n: int) -> Dict[str, Any]:
    """Check 2. Idea 216's own function for a reused statue (compared with idea 197's record in a full run). For a new
    statue the same count is made and reported, never compared: idea 197's record has no entry for the 1m copies."""
    if mesh not in NEW:
        return _ORIG_CHECK_197(ctx, mesh, count_dir, views_n)
    shim = types.SimpleNamespace(p=ctx.p, mode="not_compared")     # 216's function reports without comparing off 'full'
    out = _ORIG_CHECK_197(shim, mesh, count_dir, views_n)
    out["compared"] = False
    out["note"] = "no entry for this statue in idea 197's record: the count is reported, not compared"
    return out


class _SProxy:
    """Stands in for shadow_core inside idea 216's loaded flow. Every name is passed through, but the camera rule also
    keeps a camera 5 degrees from the views idea 216 drew for a reused statue (its extra directions are filled by
    _views_with_216 under the statue's camera seed)."""

    def __init__(self, inner: Any):
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def split_fresh_views(self, n: int, seed: int, held_dirs: np.ndarray, min_deg: float, max_rounds: int = 50) -> np.ndarray:
        extra = _EXTRA_DIRS.get(int(seed))
        if extra is not None and len(extra):
            held_dirs = np.concatenate([np.asarray(held_dirs, np.float64), extra], axis=0)
        return self._inner.split_fresh_views(n, seed, held_dirs, min_deg, max_rounds)


def _patch_216() -> List[str]:
    """THE ONE PLACE this idea changes anything in idea 216's loaded flow module (in memory; its files are untouched).
    Returns the names patched (the README lists the same names)."""
    patched = {
        "CFG": CFG, "MESHES": MESHES, "SEEDS": SEEDS, "SRC183": SRC183, "SETS": SETS, "LOADS": LOADS,
        "SET_ORDER": [GATED_SET], "CHECK197": CHECK197, "GN": GN,
        "held_views_csv": held_views_csv, "train_views_csv": train_views_csv, "units_file": units_file,
        "model_file": model_file, "stored_file": stored_file,
        "_check_197": _check_197_223, "S": _SProxy(S),
    }
    for name, value in patched.items():
        setattr(R216, name, value)
    return sorted(patched)


PATCHED_NAMES: List[str] = _patch_216()


# -- helpers --------------------------------------------------------------------------------------------------------------

def _gpu_name() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                             timeout=30).stdout
        return out.strip().splitlines()[0]
    except Exception:  # noqa: BLE001 -- no reading: the caller decides what that means
        return ""


def _bound(name: str, fn: Callable[[Any], Dict[str, Any]]) -> Callable[[Any], Dict[str, Any]]:
    """Binds the run folder for the per-statue path helpers, and (every stage after train_new) checks the sha256 of the
    two new statues' files before the stage reads them."""
    def run(ctx: Any) -> Dict[str, Any]:
        _STATE["root"], _STATE["mode"] = ctx.root, ctx.mode
        checked = 0
        if name not in ("source", "train_new"):
            checked = _check_new_hashes(ctx)
        out = fn(ctx)
        out[f"new_hashes_checked_{name}"] = checked
        return out
    return run


def _check_new_hashes(ctx: Any) -> int:
    new = [m for m in ctx.p["meshes"] if m in NEW]
    if not new:
        return 0
    rec = ctx.out.get("train_new")
    if not rec or not rec.get("hashes"):
        raise fc.StepFailed("train_new recorded no file hashes for the new statues")
    expected = {k: v for k, v in rec["hashes"].items()}
    actual = {k: fc.sha256_file(fc.REPO / k) for k in expected if (fc.REPO / k).is_file()}
    problems = SC.hash_problems(expected, actual)
    if problems:
        raise fc.StepFailed("the files of a trained statue are not the ones train_new hashed: " + "; ".join(problems[:5]))
    return len(expected)


def _stall(ctx: Any) -> float:
    return float(CFG["stall_seconds"][ctx.mode])


# -- stage: source --------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        meshes = list(ctx.p["meshes"])
        seeds = [int(s) for s in ctx.p["seeds"]]
        for m in meshes:
            if m not in MESHES:
                raise fc.StepFailed(f"{m} is not one of this idea's statues {MESHES}")
        names = pin_names(meshes, seeds)
        empty = [n for n in names if not PINS.get(n)]
        for key in ("tool_sha256", "tool_source_sha256"):
            if not CFG[key]:
                empty.append(key)
        if empty:
            raise Incomplete(f"INCOMPLETE: the run is not set up: {len(empty)} pin(s) empty, for example " + "; ".join(empty[:5]))
        for rel in names:
            if not (fc.REPO / rel).is_file():
                raise fc.StepFailed(f"pinned input is missing: {rel}")
            if fc.sha256_file(fc.REPO / rel) != PINS[rel]:
                raise fc.StepFailed(f"pinned input changed: {rel}")
        # Idea 216's tool and its source, pinned here (the tool stage checks them again and runs its self-check).
        tool, tool_src = fc.REPO / CFG["tool"], fc.REPO / CFG["tool_source"]
        if not tool.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/216_shadow_ray_surface_timed/cpp/build_tool.bat")
        if fc.sha256_file(tool) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(tool)}, pinned {CFG['tool_sha256']}")
        if fc.sha256_file(tool_src) != CFG["tool_source_sha256"]:
            raise fc.StepFailed(f"{CFG['tool_source']} changed from its pin")
        # The claim's limit: the triangle count of every statue of the run, from idea 179's tool (its info mode, as idea
        # 179's tool stage reads it). More than max_triangles is an ERROR, never a quiet pass.
        RF = _load_179()
        if fc.sha256_file(RF.TOOL) != RF.PINS["tool_sha256"]:
            raise fc.StepFailed(f"idea 179's tool is not at its pin ({RF.CFG['tool']})")
        counts: Dict[str, int] = {}
        for m in meshes:
            proc = fc.run([RF.TOOL, "--mode", "info", "--mesh", str(fc.REPO / CFG["mesh_paths"][m]), "--cluster",
                           str(int(RF.CFG["cluster"]))], cwd=fc.REPO, log=ctx.stage_dir / "info" / f"{m}.log")
            counts[m] = int(RF._tool_json(proc)["triangles"])
        problems = SC.triangle_limit_problems(counts, MAX_TRIANGLES)
        if problems:
            raise fc.StepFailed("the size limit of the claim: " + "; ".join(problems))
        seed_check = R216._seed_check()
        power = R216._power(ctx.mode)
        if not power["ok"]:
            raise Incomplete("BLOCKED: power plan: " + power["message"] + " (the timed stages need Turbo)")
        gpu = _gpu_name()
        if ctx.mode == "full" and CFG["renderer_must_contain"] not in gpu:
            raise Incomplete(f"INCOMPLETE: the renderer is '{gpu or 'unknown'}', the gate needs one with '{CFG['renderer_must_contain']}'")
        return {"source": {"meshes": meshes, "seeds": seeds, "pins_checked": len(names), "triangles": counts,
                           "max_triangles": MAX_TRIANGLES, "seed_check": seed_check, "power": power, "gpu": gpu,
                           "patched_names": PATCHED_NAMES}}
    return Stage("source", R216.guarded(_bound("source", fn), "source"),
                 "pins (reused files, idea 216's tool), the size limit, the fresh seeds against the used ones (216's too), "
                 "the power plan, the renderer")


# -- stage: train_new (idea 179's stages by call, as winner 183's flow runs them) -----------------------------------------

_MODS: Dict[str, Any] = {}


def _load_179() -> Any:
    """Idea 179's run_flow.py, loaded under its own name (as winner 183's flow does, scripts/run_flow.py:63-69)."""
    if "rf179" not in _MODS:
        s179 = str((fc.REPO / TRAIN_CFG["flow_179"]).parent)
        if s179 not in sys.path:
            sys.path.insert(0, s179)
        _MODS["rf179"] = _load_module("x179_run_flow", TRAIN_CFG["flow_179"])
    return _MODS["rf179"]


class _TrainCtx:
    """The parts of a pipeline context idea 179's stages use (the same small class winner 183's flow takes from idea 179's
    skip_share.py); the folders are numbered 02.. as winner 183's full run has them."""

    def __init__(self, root: Path, p: Dict[str, Any]):
        self.root, self.mode, self.p = root, "skip_share", p
        self.stage_dir = root
        self.out: Dict[str, Any] = {}
        self.metrics: Dict[str, float] = {}

    def enter(self, index: int, name: str) -> Path:
        self.stage_dir = self.root / f"{index:02d}_{name}"
        self.stage_dir.mkdir(parents=True, exist_ok=True)
        return self.stage_dir


def _mode_of(cmd: List[str]) -> str:
    for i, c in enumerate(cmd[:-1]):
        if c == "--mode":
            return str(cmd[i + 1])
    return ""


def _kill_pid(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _watched(cmd: List[str], cwd: Optional[Path], log: Path, timeout_s: float, stall_s: float) -> Tuple[int, str]:
    """One command with its output in `log`, a timeout and a stall check (idea 183's _popen_watch, scripts/run_flow.py:175)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None, stdout=fh, stderr=subprocess.STDOUT)
        t0 = time.time()
        last, moved = -1, t0
        while proc.poll() is None:
            time.sleep(2.0)
            now = time.time()
            size = log.stat().st_size
            if size != last:
                last, moved = size, now
            if now - t0 > timeout_s:
                _kill_pid(proc)
                raise fc.StepFailed(f"timeout after {timeout_s / 60:.0f} minutes: {Path(cmd[0]).name}")
            if now - moved > stall_s:
                _kill_pid(proc)
                raise fc.StepFailed(f"stall: no new output for {stall_s:.0f} s: {Path(cmd[0]).name}")
    text = log.read_bytes().decode("utf-8", errors="replace")
    tail = "\n".join(text.strip().splitlines()[-12:])
    if tail:
        print(tail, flush=True)
    return int(proc.returncode), text


def _timed_run(cmd: Any, *, cwd: Optional[Path] = None, log: Optional[Path] = None, ok_codes: Any = (0,)) -> Any:
    """Idea 179's flow_common.run with a timeout and a stall check (as idea 183's timed_run, scripts/run_flow.py:203). It is
    installed over flow_common.run only while idea 179's stages run (train_new), then put back."""
    cmd = [str(c) for c in cmd]
    tm = TRAIN_CFG["timeouts_minutes"]
    minutes = float(tm.get(_mode_of(cmd), tm["tool_start"]))
    fc._record_binary(cmd[0])
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    t0 = time.time()
    default_log = Path(_STATE["root"]) / "logs" / "cmd.log"
    rc, text = _watched(cmd, cwd or fc.REPO, Path(log) if log else default_log, minutes * 60.0, float(TRAIN_CFG["stall_seconds"]))
    print(f"  -> exit {rc} ({time.time() - t0:.1f}s)", flush=True)
    if rc not in ok_codes:
        raise fc.StepFailed(f"command failed with exit {rc}: {' '.join(cmd)}")
    return subprocess.CompletedProcess(cmd, rc, stdout=text, stderr="")


def train_new_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
            raise fc.StepFailed("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)")
        meshes = [m for m in NEW if m in ctx.p["meshes"]]
        seeds = [int(s) for s in ctx.p["seeds"]]
        if not meshes:
            return {"train_new": {"meshes": [], "hashes": {}, "note": "no new statue in this run"}}
        quick = ctx.mode != "full"
        t = TRAIN_CFG
        RF = _load_179()
        SSH = _load_module("x183_statue_skip_share", t["helper_183"])
        TG = importlib.import_module("field_train_gpu")     # idea 179's CUDA trainers (its scripts folder is on sys.path)
        TG.resolve_cuda()                                   # a CPU device raises here: never trains on the CPU
        for m in meshes:
            try:
                SSH.install_mesh(RF, m)                     # idea 183's helper: adds the statue to 179's in-memory settings
            except SystemExit as exc:
                raise fc.StepFailed(str(exc.code)) from exc
        tv = t["quick"] if quick else t
        p = dict(RF.PARAMS.resolve(quick))
        p.update(train_views=int(tv["train_views"]), validation_views=int(tv["validation_views"]),
                 held_views=int(tv["held_views"]), meshes=meshes, seeds=seeds, D_sweep=[])
        if not set(seeds) <= set(RF.SEEDS):
            raise fc.StepFailed(f"seeds {seeds} are not idea 179's seeds {RF.SEEDS}")
        RF.CFG["view_seed"] = int(RF.CFG["view_seed"]) + int(t["view_seed_offset"])   # winner 183's offset, in memory only
        tctx = _TrainCtx(ctx.stage_dir, p)
        flow = {s.name: s for s in RF.STAGES}
        seconds: Dict[str, float] = {}
        t_start = time.time()
        original_run = fc.run
        fc.run = _timed_run
        try:
            for i, sname in enumerate(t["stages_179"], int(t["first_folder_number"])):
                tctx.enter(i, sname)
                tctx.mode = "full" if sname == "train" else "skip_share"      # as winner 183: no early stop is read here
                print(f"  idea 179's stage {sname} for {', '.join(meshes)}", flush=True)
                t0 = time.time()
                tctx.out.update(flow[sname].fn(tctx) or {})
                seconds[sname] = round(time.time() - t0, 1)
                tctx.mode = "skip_share"
                if time.time() - t_start > limit("train_new"):
                    raise fc.StepFailed(f"timeout: train_new passed its {limit('train_new'):.0f} s limit after stage {sname}")
        finally:
            fc.run = original_run
        root_rel = Path(ctx.stage_dir).relative_to(fc.REPO).as_posix()
        hashes: Dict[str, str] = {}
        for m in meshes:
            for rel in SC.new_statue_files(root_rel, m, seeds):
                if not (fc.REPO / rel).is_file():
                    raise fc.StepFailed(f"train_new did not make {rel}")
                hashes[rel] = fc.sha256_file(fc.REPO / rel)
        o = tctx.out
        rec = {"meshes": meshes, "seeds": seeds, "root": root_rel, "hashes": hashes,
               "triangles": {m: int(o["meshes"][m]["triangles"]) for m in meshes},
               "units": {m: int(o["meshes"][m]["units"]) for m in meshes},
               "labels_seconds": {m: {w: float(o["labels"][m][w]["seconds"]) for w in ("train", "held")} for m in meshes},
               "fit_seconds": {m: {str(s): float(o["models"][m][str(s)]["seconds"]["atlas"]) for s in seeds} for m in meshes},
               "device": o.get("train_device"), "device_name": o.get("train_device_name"),
               "stage_seconds": seconds, "mesh_position": {m: i for i, m in enumerate(meshes)},
               "view_seed": int(RF.CFG["view_seed"]), "view_seed_offset": int(t["view_seed_offset"]),
               "train_views": int(p["train_views"]), "held_views": int(p["held_views"]),
               "density_sparse": o.get("density_sparse", [])}
        (ctx.stage_dir / "train_new.json").write_text(json.dumps(rec, indent=1, default=str), encoding="utf-8")
        print(f"  {len(meshes)} statue(s) trained on {rec['device']}; {len(hashes)} file hashes written", flush=True)
        return {"train_new": rec}
    return Stage("train_new", R216.guarded(_bound("train_new", fn), "train_new"),
                 "idea 179's six stages for lucy_1m and thai_statue_1m (GPU only, 3 seeds), then the sha256 of every file read later")


# -- stages reused from idea 216 --------------------------------------------------------------------------------------------

def _read_216_dirs(mesh: str) -> Tuple[np.ndarray, np.ndarray]:
    """(unit directions from the statue's centre to the cameras idea 216 drew, the centre)."""
    FC = R216.field_core()
    centre = np.asarray(FC.read_field(fc.REPO / model_file(mesh, SEEDS[0])).centre, np.float64)
    eyes, _t, _u, _f = R216.read_views_csv(fc.REPO / views_216_path(mesh))
    return S.unit(eyes - centre[None, :]), centre


def _views_with_216(inner: Callable[[Any], Dict[str, Any]]) -> Callable[[Any], Dict[str, Any]]:
    """Idea 216's views stage, with its camera rule widened (through the proxy) to idea 216's own views for the reused
    statues, and a check afterwards that no camera stands closer than 5 degrees to one of them."""
    def run(ctx: Any) -> Dict[str, Any]:
        fv = CFG["fresh_views"]
        off = R216._seed_offset(ctx)
        _EXTRA_DIRS.clear()
        old: Dict[str, np.ndarray] = {}
        for mesh in ctx.p["meshes"]:
            if mesh in REUSED:
                old[mesh] = _read_216_dirs(mesh)[0]
                _EXTRA_DIRS[int(fv["seed"]) + off + MESHES.index(mesh)] = old[mesh]
        out = inner(ctx)
        closest: Dict[str, Optional[float]] = {}
        min_deg = float(CFG["views_216"]["min_angle_deg"])
        for mesh in ctx.p["meshes"]:
            if mesh not in old:
                closest[mesh] = None
                continue
            _d, centre = _read_216_dirs(mesh)
            eyes, _t, _u, _f = R216.read_views_csv(R216._abs(ctx, out["views"]["items"][mesh]["views_csv"]))
            ang = float(np.min(S.min_angle_deg(S.unit(eyes - centre[None, :]), old[mesh])))
            closest[mesh] = ang
            if ang < min_deg - 1e-6:
                raise fc.StepFailed(f"{mesh}: a new camera stands {ang:.2f} degrees from a view of idea 216 (limit {min_deg})")
            out["views"]["items"][mesh]["closest_216_angle_deg"] = ang
        out["views"]["closest_216_angle_deg"] = closest
        return out
    return run


def timing_stage() -> Stage:
    """TIMED. Idea 216's timing stage always runs the far load and three light sets; this one times the gated load only,
    through idea 216's own argument builder (its --sets list is the one set of SET_ORDER)."""
    def fn(ctx: Context) -> Dict[str, Any]:
        before = R216._timed_power(ctx, "before")
        out: Dict[str, Any] = {}
        seconds = 0.0
        renderer, score_pass = "", ""
        seeds = [int(s) for s in ctx.p["seeds"]]
        for mesh in ctx.p["meshes"]:
            v = ctx.out["views"]["items"][mesh]
            ld = ctx.stage_dir / mesh / "fill"
            ld.mkdir(parents=True, exist_ok=True)
            t0 = time.perf_counter()
            text = R216.run_tool(R216._time_args(ctx, mesh, v["views_csv"], seeds, ld), ld / "time.log", limit("timing"), _stall(ctx))
            seconds += time.perf_counter() - t0
            renderer = R216._check_renderer(text, f"the timing of {mesh}")
            score_pass = R216._score_pass_of(text)
            for seed in seeds:
                tc = ld / f"seed{seed}" / "time.csv"
                if not tc.is_file():
                    raise fc.StepFailed(f"{mesh} seed {seed}: the tool wrote no time.csv")
                out[f"{mesh}|{seed}"] = {"time_csv": R216._rel(ctx, tc)}
        after = R216._timed_power(ctx, "after")
        return {"timing": {"items": out, "seconds": round(seconds, 1), "renderer": renderer, "score_pass": score_pass,
                           "power_before": before, "power_after": after}}
    return Stage("timing", R216.guarded(_bound("timing", fn), "timing"),
                 "TIMED: every arm per frame of 3 lights (on_range only, no far load), a fresh arm order every round; "
                 "power plan before and after")


# -- summary ---------------------------------------------------------------------------------------------------------------

def _summary_md(ctx: Context, worst: Dict[str, Any], table: Dict[str, Any], aa: Dict[str, Any], quality: Dict[str, Any],
                parts: Dict[str, Any], gate_reading: str, prof: Dict[str, Any], counted: str) -> str:
    fmt, pct = R216._fmt, R216._pct

    def q(mesh: str, seed: str, arm: str) -> Dict[str, Any]:
        return quality.get(f"{mesh}|{seed}|{GATED_SET}|{arm}", {})

    out = ctx.out
    seed0 = str(ctx.p["seeds"][0])
    lines = [f"# Idea 223, shadow rays with the learned surface on small statues ({ctx.mode} run)", "",
             f"Gate reading: {gate_reading}", "",
             f"Size limit of the claim, stated before the run: statues up to {MAX_TRIANGLES} triangles. Nothing above "
             "1.1 million triangles is claimed.", "",
             f"Scoring pass of the surface arm: {out['timing'].get('score_pass', 'unknown')}. Renderer: "
             f"{out['timing'].get('renderer', '')}.", "",
             "## Gate: per statue, the gated set (on_range, filled frame of 3 moving lights), worst of the model seeds", "",
             f"{counted}", "",
             "| statue | triangles | cells | largest median (surface / any_hit per frame) | largest upper end (95 %) | pass |",
             "|---|---:|---:|---:|---:|---|"]
    for m, w in worst.items():
        ok = S.statue_passes(w["median"], w["upper"], float(GN["median_ratio_max"]), float(GN["upper_ratio_max"]))
        lines.append(f"| {m} | {out['source']['triangles'].get(m, 'n/a')} | {out['truth']['items'][m]['cells']} | "
                     f"{fmt(w['median'])} (seed {w['median_seed']}) | {fmt(w['upper'])} (seed {w['upper_seed']}) | "
                     f"{'pass' if ok else 'fail'} |")
    lines += ["", "## Controls", "", "A/A control (any_hit_b / any_hit, on_range frames; per statue and seed):", ""]
    for k, v in aa.items():
        lines.append(f"- {k}: ratio {v['ratio']:.5f}, half-width {v['half_width']:.5f}, {'clean' if v['ok'] else 'NOT clean'}")
    pb, pa = out["timing"]["power_before"], out["timing"]["power_after"]
    tn = out.get("train_new", {})
    lines += ["", f"Pins checked: {out['source']['pins_checked']}; hashes of the two new statues' files checked by every later "
              f"stage: {len(tn.get('hashes', {}))} files.",
              f"Turbo before the timing: {'yes' if pb['ok'] else 'NO'}; after: {'yes' if pa['ok'] else 'NO'} ({pb.get('plan', '')}).",
              "", "Checks before timing, per statue:", ""]
    for m in ctx.p["meshes"]:
        r = out["verify"][m]
        c = r["check_197"]
        cmp_line = (f"idea 197's record {c['record_pct']:.2f} %, difference {c['difference_points']:+.2f} points"
                    if c.get("compared") else "counted, not compared")
        t = out["truth"]["items"][m]
        v = out["views"]["items"][m]
        a216 = v.get("closest_216_angle_deg")
        lines.append(f"- {m}: GPU answers equal the CPU walk ({r['any_hit_rays_checked']} rays); ray floor: median "
                     f"{fmt(t['median_rays_per_gated_light'], 0)} rays per light ({'filled' if t['frame_filled'] else 'NOT filled'}); "
                     f"nearest camera to winner 183's held views {fmt(v['closest_held_angle_deg'], 2)} deg, to idea 216's views "
                     f"{'n/a' if a216 is None else format(a216, '.2f') + ' deg'}; check 2: "
                     f"{c['saving_pct_lowest_seed']:.2f} % of weighted tests skipped, {cmp_line}")
    lines += ["", f"## Time by part, seed {seed0}, on_range (median per frame, microseconds; share of the arm's frame)", "",
              "| statue | arm | host | scoring pass | shadow dispatch | total | scoring pass as share of the frame |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for m in ctx.p["meshes"]:
        p = parts.get(f"{m}|{seed0}")
        if not p:
            continue
        for arm in ("any_hit", GATED_ARM):
            r = p["arms"][arm]
            tot = r["total_us"] if r["total_us"] > 0 else float("nan")
            lines.append(f"| {m} | {arm} | {fmt(r['cpu_us'], 1)} ({pct(100 * r['cpu_us'] / tot, 1)}) | "
                         f"{fmt(r['gpu_score_us'], 1)} ({pct(100 * r['gpu_score_us'] / tot, 1)}) | "
                         f"{fmt(r['gpu_shadow_us'], 1)} ({pct(100 * r['gpu_shadow_us'] / tot, 1)}) | {fmt(r['total_us'], 1)} | "
                         f"{pct(100 * r['gpu_score_us'] / tot, 1) if arm == GATED_ARM else '-'} |")
    lines += ["", "Break-even of the surface arm (its host step and scoring pass, over the shadow-dispatch time it saves; "
              "below 1 the scoring pays for itself):", ""]
    for key, p in parts.items():
        lines.append(f"- {key}: {fmt(p['break_even'], 3)}")
    lines += ["", "## Inference", "",
              "The scoring pass runs on the GPU inside the timed frame (the answer is used on the GPU). Beside it, the same "
              "scoring on the CPU (AVX2) from the profile stage:", ""]
    for m in ctx.p["meshes"]:
        p = parts.get(f"{m}|{seed0}")
        if p:
            lines.append(f"- {m}: GPU scoring pass {fmt(p['arms'][GATED_ARM]['gpu_score_us'], 1)} microseconds per frame of 3 lights")
    lines.append(f"- profile statue {out['profile']['mesh']}: scoring pass for a frame on the GPU, vertex build "
                 f"{fmt(prof.get('scoring_pass_frame_vertex_us'), 1)} and compute build {fmt(prof.get('scoring_pass_frame_compute_us'), 1)} "
                 f"microseconds; the CPU scoring of one light {fmt(prof.get('scoring_one_light_on_cpu_us'), 1)} microseconds "
                 f"({fmt(None if prof.get('scoring_one_light_on_cpu_us') is None else 3 * float(prof['scoring_one_light_on_cpu_us']), 1)} "
                 "for the 3 lights of a frame)")
    lines += ["", "## Every arm against any_hit, on_range, per frame (reported; time ratio first, wrong answers beside it)", "",
              "| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly "
              "shadowed (of lit) | shadowed wrongly lit (of shadowed) |", "|---|---:|---|---:|---|---:|---:|---:|"]
    for key, by_set in table.items():
        mesh, seed = key.split("|")
        for arm, r in by_set[GATED_SET].items():
            qq = q(mesh, seed, arm)
            lines.append(f"| {mesh} | {seed} | {arm} | {fmt(r['median'])} | {fmt(r['lower'])} to {fmt(r['upper'])} | "
                         f"{fmt(r['wall_median'])} | {pct(qq.get('wrong_shadow_of_lit_pct'))} | {pct(qq.get('wrong_lit_of_shadowed_pct'))} |")
    lines += ["", "## Wrong shadows of the surface arm (reported only)", "",
              "| statue | seed | lit points wrongly shadowed | of the declared points | facing points that skipped the walk |",
              "|---|---:|---:|---:|---:|"]
    for m in ctx.p["meshes"]:
        for seed in ctx.p["seeds"]:
            qq = q(m, str(seed), GATED_ARM)
            lines.append(f"| {m} | {seed} | {pct(qq.get('wrong_shadow_of_lit_pct'))} | {pct(qq.get('wrong_shadow_of_declared_pct'))} | "
                         f"{pct(qq.get('saved_walk_pct'))} |")
    lines += ["", "## Training of the two new statues (idea 179's stages, GPU)", ""]
    if tn.get("meshes"):
        lines.append(f"Device: {tn.get('device')} ({tn.get('device_name')}); training views {tn.get('train_views')}, view seed "
                     f"{tn.get('view_seed')} (offset {tn.get('view_seed_offset')}); positions in the run's mesh list {tn.get('mesh_position')}.")
        lines += ["", "| statue | triangles | cells | labels seconds (training views, held views) | fit seconds per seed |", "|---|---:|---:|---|---|"]
        for m in tn["meshes"]:
            ls = tn["labels_seconds"][m]
            fs = ", ".join(f"{s}: {v:.1f}" for s, v in tn["fit_seconds"][m].items())
            lines.append(f"| {m} | {tn['triangles'][m]} | {tn['units'][m]} | {ls['train']:.1f}, {ls['held']:.1f} | {fs} |")
    else:
        lines.append("No new statue in this run.")
    lines += ["", "## Run time by stage (seconds)", ""]
    for name in STAGE_NAMES:
        s = out.get(f"seconds_{name}")
        lines.append(f"- {name}: {'n/a' if s is None else format(float(s), '.1f')}")
    lines += ["", "## Cautions", "",
              "- One statue per run, self-shadowing only; point lights inside 3 to 12 bounding radii only; a light closer than "
              "3 radii gets no saving.",
              "- lucy_1m and thai_statue_1m are decimated copies (uniform vertex clustering) of shapes that lost at 2.5 million "
              "triangles in idea 216; they tell size apart from shape, they are not the original scans.",
              "- Nothing above 1.1 million triangles is claimed. Idea 216's record (3 of 5, the two large statues failed) stays.",
              "- The far-camera load and the between and outside light sets of idea 216 are not timed here.",
              "- Screenshots: the shots stage; read them before accepting a result.", ""]
    return "\n".join(lines) + "\n"


def summary_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        items = ctx.out["timing"]["items"]
        per_statue: Dict[str, Dict[str, Dict[str, Any]]] = {m: {} for m in ctx.p["meshes"]}
        aa: Dict[str, Any] = {}
        table: Dict[str, Any] = {}
        parts: Dict[str, Any] = {}
        resamples, boot_seed = int(CFG["timed"]["bootstrap_resamples"]), int(CFG["timed"]["bootstrap_seed"])
        for key, it in items.items():
            mesh, seed = key.split("|")
            rows = R216._rows(R216._abs(ctx, it["time_csv"]))
            med = S.frame_medians(rows)
            by_set = R216._arm_table(med, resamples, boot_seed)
            table[key] = by_set
            g = by_set[GATED_SET][GATED_ARM]
            per_statue[mesh][seed] = {"median": g["median"], "upper": g["upper"], "frames": g["frames"], "missing": g["missing"]}
            twin = by_set[GATED_SET]["any_hit_b"]
            aa[key] = S.aa_check(twin["median"], (twin["upper"] - twin["lower"]) / 2.0, GN["aa_ratio_max"], GN["aa_half_width_max"])
            pm = S.part_medians(rows, GATED_SET)
            base, surf = pm["any_hit"], pm[GATED_ARM]
            saved = base["gpu_shadow_us"] - surf["gpu_shadow_us"]
            cost = surf["gpu_score_us"] + (surf["cpu_us"] - base["cpu_us"])
            parts[key] = {"arms": pm, "losing": {a: S.losing_part(pm[a], base) for a in pm if a != "any_hit"},
                          "break_even": S.break_even(cost, saved)}
        problems: Dict[str, List[str]] = {}
        for mesh in ctx.p["meshes"]:
            bad = S.completeness_problems(per_statue[mesh], [str(s) for s in ctx.p["seeds"]], int(ctx.p["views"]))
            if bad:
                problems[mesh] = bad
        worst: Dict[str, Any] = {}
        for m, s in per_statue.items():
            if not s:
                continue
            if m not in problems:
                worst[m] = S.worst_seed(s, require_all=True)
            elif any(np.isfinite(r["median"]) and np.isfinite(r["upper"]) for r in s.values()):
                worst[m] = S.worst_seed(s, require_all=False)   # for the table of a run that is already INCOMPLETE
        quality = json.loads(R216._abs(ctx, ctx.out["quality"]["file"]).read_text(encoding="utf-8"))
        prof = json.loads(R216._abs(ctx, ctx.out["profile"]["shares"]).read_text(encoding="utf-8"))
        res = None
        if problems:
            gate_reading = "INCOMPLETE, not judged: " + "; ".join(f"{m}: {', '.join(b)}" for m, b in problems.items())
        elif ctx.mode != "full":
            gate_reading = NOT_JUDGED
        else:
            res = GATE_SPEC.evaluate(S.gate_rows(worst), expected=len(MESHES))
            gate_reading = res.detail
        n_pass = sum(1 for w in worst.values() if S.statue_passes(w["median"], w["upper"], float(GN["median_ratio_max"]),
                                                                  float(GN["upper_ratio_max"])))
        counted = (f"{n_pass} of {len(ctx.p['meshes'])} statues pass; the gate needs at least {GN['statues_needed']} of "
                   f"{GN['statues_total']} statues." + (" (quick run: not judged)" if ctx.mode != "full" else ""))
        md = _summary_md(ctx, worst, table, aa, quality, parts, gate_reading, prof, counted)
        (ctx.stage_dir / "summary.md").write_text(md, encoding="utf-8")
        (ctx.stage_dir / "summary.json").write_text(json.dumps({
            "worst_seed": worst, "per_seed": per_statue, "arms": table, "aa": aa, "quality": quality, "parts": parts,
            "incomplete": problems, "triangles": ctx.out["source"]["triangles"], "max_triangles": MAX_TRIANGLES,
            "cells": {m: ctx.out["truth"]["items"][m]["cells"] for m in ctx.p["meshes"]},
            "median_rays_per_gated_light": {m: ctx.out["truth"]["items"][m]["median_rays_per_gated_light"] for m in ctx.p["meshes"]},
            "checks": ctx.out["verify"], "train_new": ctx.out.get("train_new"),
            "power": {"before": ctx.out["timing"]["power_before"], "after": ctx.out["timing"]["power_after"]},
            "renderer": ctx.out["timing"]["renderer"], "score_pass": ctx.out["timing"]["score_pass"],
            "patched_names": PATCHED_NAMES, "gate_reading": gate_reading}, indent=1, default=str), encoding="utf-8")
        for m, w in worst.items():
            ctx.metrics[f"surface_ratio_worst_seed_{m}"] = float(w["median"])
        if ctx.mode == "quick":
            raise Incomplete(f"quick run: wiring only, never a verdict; the gate is {NOT_JUDGED}")
        if problems or res is None:
            raise Incomplete("INCOMPLETE: a statue cannot be judged: " + "; ".join(f"{m}: {', '.join(b)}" for m, b in problems.items()))
        aa_bad = [k for k, v in aa.items() if not v["ok"]]
        if aa_bad:
            raise Incomplete(f"INCOMPLETE: the A/A control does not hold at {aa_bad[:4]}: not a usable timing")
        return ctx.decide_gate(res, report=R216._rel(ctx, ctx.stage_dir / "summary.md"),
                               note="owner's picks, decision 363: per statue up to 1.1 million triangles, the largest median "
                                    "and the largest upper end over 3 model seeds; wrong shadows reported only")
    return Stage("summary", R216.guarded(_bound("summary", fn), "summary"),
                 "summary.md and summary.json; the gate through ctx.decide_gate")


# -- the pipeline ---------------------------------------------------------------------------------------------------------

PARAMS = Params(
    common=dict(config=SC.resume_config(CFG)),
    full=dict(meshes=list(CFG["views_limit"]["full"]["meshes"]), seeds=list(SEEDS), views=int(CFG["views_limit"]["full"]["views"]),
              warmup=int(CFG["timed"]["warmup"]), repeats=int(CFG["timed"]["repeats"]),
              shot_views=int(CFG["shots"]["views_full"]), views_197=None,
              offsets_197=[int(o) for o in CHECK197["point_light_view_offsets"]]),
    quick=dict(meshes=list(CFG["views_limit"]["quick"]["meshes"]), seeds=[int(s) for s in CFG["views_limit"]["quick"]["seeds"]],
               views=int(CFG["views_limit"]["quick"]["views"]), warmup=int(CFG["timed"]["warmup"]),
               repeats=int(CFG["timed"]["quick_repeats"]), shot_views=int(CFG["shots"]["views_quick"]),
               views_197=int(CHECK197["quick"]["views"]),
               offsets_197=[int(o) for o in CHECK197["quick"]["point_light_view_offsets"]]),
)


def _reused(name: str) -> Stage:
    """Idea 216's stage of that name, with this idea's folder binding and hash check around it."""
    inner = {s.name: s for s in R216.STAGES}[name]
    fn = _views_with_216(inner.fn) if name == "views" else inner.fn
    return Stage(name, _bound(name, fn), inner.doc)


STAGES = [source_stage(), train_new_stage(), _reused("tool"), _reused("views"), _reused("truth"), _reused("verify"),
          timing_stage(), _reused("profile"), _reused("shots"), _reused("quality"), summary_stage()]
TIMED_STAGES = ["timing", "profile"]

PIPE = Pipeline(IDEA, gate=GATE_LINE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    # The owner's rule: no CPU training, ever. Idea 179's trainers raise on any device but CUDA.
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        raise SystemExit("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)")
    PIPE.main()
