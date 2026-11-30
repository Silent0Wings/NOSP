"""Idea 231 -- splats behind one multi-dimensional onion cache, on winner 220 (CPU reference renderer, one thread).

Plan: .ignore/implementation/plan_231_splat_single_onion_cache.md (sections 1, 2, 3.6 to 3.9, 5 and 7).

Arms (configs/splat_onion.json): full (reference), base_t03 (winner 220's arm, BASELINE), base_twin (control),
const_best (SECOND BASELINE, gated: the best constant stop level of each scene), const_twin (control), frustum_t03, both (idea 230's deciding arm),
onion (JUDGED, decides), onion_cold, onion_net, no_layers.

Stages (the engine numbers the output folders):
  source            pins (this idea's config, idea 220's and 219's decode hashes, idea 230's imported files)
  views             per scene: decode; judged, calib and train view lists, clear of each other by 2 degrees
  truth_<scene>     cells file, reorder check, ladder pass on train and calib (cell features too)
  policy_<scene>    contrib_eps choice, tree fits (tabular venv), network (GPU), zone answers, layers, calibration,
                    route renders, policy230.bin (idea 230's cache, copied steps), memory
  quality_<scene>   judged truth, every judged view and arm (untimed), keep dumps, screenshots and review sheet
  time_<scene>     the timed frames (seeded shuffled arm order), Turbo before and after
  summary           the deciding numbers, validity lines, the judged verdict, time by part, reported_arms.json

Contracts with the other workers' files (names from the plan; the formats are theirs):
  cells_core (CC, idea 230, read only)  needed, dilate, loosest_rung, rung_of, build_cache, mask_misses, kept_share,
                    pick_mask_setting, pick_level_margin, pick_cache_extra_rungs, pick_tau, pick_mask_family,
                    pack_mask, unpack_mask, write_policy, write_oracle.
  onion_core (OC)   zkeys, layers, merge, tables, write_onion, ladder_policy, pick_contrib_eps, pick_net_tau,
                    pick_zone_margin, gate_row_two, hidden_contrib, memory_mb.
  net_core (NC)     read_net, forward (the numpy twin of the C++ scorer).
  fit_trees.py      230's script, called with a job file (same keys as 230).
  train_net.py      231's script, GPU only, exit 4 without CUDA.
  tool              the flags of plan 3.6.
Verdict: decided only by ctx.decide_gate. A broken validity line is INCOMPLETE or ERROR, never a FAIL of the idea.
The quick run ends INCOMPLETE (exit 3) by design.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
PARENT_SCRIPTS = _playground / "230_splat_cells_view_stop" / "scripts"
for _p in (_playground / "_shared", _scripts, PARENT_SCRIPTS, _playground / "220_opacity_stop_real_scenes" / "scripts",
           _playground / "219_constant_splat_cutoff_real_scenes" / "scripts", _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402  (idea 220's helpers; read only)
import scene_core as SC  # noqa: E402  (idea 219's pure helpers; read only)
import ksplat_header as KH  # noqa: E402  (idea 219's header reader; read only)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import cells_core as CC  # noqa: E402  (idea 230's helpers, read only)
import onion_core as OC  # noqa: E402  (this idea's onion maths)
import net_core as NC  # noqa: E402  (this idea's network maths)
import reported_arms as RA  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "splat_onion.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
TABULAR = fc.REPO / CFG["tabular_python"]
TRAINING = fc.REPO / CFG["training_python"]
REF220 = fc.REPO / "playground" / "220_opacity_stop_real_scenes" / "configs" / "opacity_stop.json"
REF219 = fc.REPO / "playground" / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json"
FIT_TREES = PARENT_SCRIPTS / "fit_trees.py"
TRAIN_NET = _scripts / "train_net.py"
LADDER: List[float] = [float(v) for v in CFG["ladder"]]
RUNGS = len(LADDER)
MASK_WORDS = 64
ONION: Dict[str, Any] = CFG["onion"]
CAPACITY = int(ONION["capacity"])
SLOT_BYTES = 4 + 4 + 4 + 8 * MASK_WORDS  # key, tag, rung and the mask (plan 2.B: 524 bytes per slot)
MAX_ENTRIES = 512  # the store limit of plan 2.B (Load refuses more)
LEVEL_DB = float(CFG["quality"]["level_db"])
LEVEL_KEY = f"at_{int(LEVEL_DB)}"
SLACK_DB = float(CFG["quality"]["truth_slack_db"])
CALIB_DB = float(CFG["quality"]["calib_level_db"])
BAD_LEVEL = float(CFG["quality"]["bad_level"])
DB_LEVELS: Tuple[float, ...] = tuple(float(v) for v in CFG["quality"]["db_levels"])
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
SPEC_OF: Dict[str, str] = {a["name"]: a["spec"] for a in ARMS}
FULL: str = CFG["full_arm"]
BASE: str = CFG["baseline_arm"]
TWIN: str = CFG["twin_arm"]
CONST: str = CFG["second_baseline_arm"]
CONST_TWIN: str = CFG["second_twin_arm"]
MEASURED_ONLY = (CONST, CONST_TWIN)  # no guaranteed bound for stop 0.05 (26.02 dB); measured only
JUDGED: List[str] = list(CFG["judged_arms"])
DECIDING: str = CFG["deciding_arm"]
COLD: str = CFG["cold_arm"]
TIMED_NAMES: List[str] = list(CFG["timed_arms"])
QUALITY_ONLY: List[str] = list(CFG["quality_only_arms"])
BOTH_230 = "both"  # the arm of idea 230's policy file (policy230.bin)
POLICY230_ARMS: List[str] = [FULL, BASE, BOTH_230, "oracle_both"]
ROUTE_NAMES: Dict[int, str] = {v: k for k, v in OC.ROUTES.items()}
SCENE_NAMES: List[str] = [s["name"] for s in CFG["scenes"]]
SETS: Tuple[str, ...] = ("train", "calib", "timed", "quality_only")
PART_KEYS = ("decide_ns", "frustum_ns", "emit_ns", "sort_ns", "blend_ns")
GATE = CFG["gate_text"]
GATE_MAX_RATIO = float(CFG["gate_max_ratio"])  # 1 + the 1.5 % stopwatch tolerance (decision 397)
PER_SCENE_SPEC = "const_best"  # the spec of both constant arms: stop:<level of the scene>, set by the policy stage
KEY = CFG["key"]
COST = CFG["cost_model"]

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene",
    criteria=(Criterion("median_ratio_vs_const_at_most_limit", "==", 1),
              Criterion("ci_upper_vs_const_at_most_limit", "==", 1),
              Criterion("all_views_at_level", "==", 1)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SCENE_NAMES), model_scored=False,
    baseline=CFG["gate_baseline"], notes=CFG["gate_notes"],
)

_STAGE: Dict[str, float] = {"deadline": float("inf")}
_SPEC_RE = re.compile(r"^(none|both|onion|onion_cold|onion_net|no_layers|oracle_both|const_best|(stop|frustum):[0-9.]+)$")


def limit(stage: str) -> float:
    """The timeout of a stage, from the config."""
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own limit. Past the limit the stage is a step failure."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # handed back to the caller unchanged
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        t0 = time.time()
        _STAGE["deadline"] = t0 + limit(name)  # every tool call of the stage ends before the stage's own limit
        out = with_timeout(name, lambda: body(ctx), limit(name))
        out[f"elapsed_{name}_s"] = round(time.time() - t0, 2)
        return out
    return Stage(name, fn, doc)


# -- scenes, arms, pins, tool, power ----------------------------------------------------------------------------------

def _scenes(mode: str) -> List[Dict[str, Any]]:
    """The scenes of this run: the quick scene alone in quick mode, else all four."""
    return [CFG["quick_scene"]] if mode == "quick" else list(CFG["scenes"])


def _scene_or_none(mode: str, slot: int) -> Optional[Dict[str, Any]]:
    """The scene of a stage slot, None when the slot is unused (quick mode)."""
    scs = _scenes(mode)
    return scs[slot] if slot < len(scs) else None


def _spec_level(spec: str) -> Optional[float]:
    """The fixed stop level of a stop or frustum spec; None for the arms with a per-view level."""
    kind, _, rest = str(spec).partition(":")
    if kind not in ("stop", "frustum"):
        return None
    level = float(rest)
    if not (0.0 < level < 1.0):
        raise ValueError(f"stop level must be between 0 and 1: {spec!r}")
    return level


def _arm_problems(arms: Sequence[Dict[str, str]]) -> List[str]:
    """Empty when the arm list is well formed: unique names, the reference first, every spec known."""
    problems: List[str] = []
    names = [a["name"] for a in arms]
    if len(set(names)) != len(names):
        problems.append(f"arm names must be unique: {names}")
    if not arms or arms[0]["spec"] != "none":
        problems.append("the first arm must be the reference (spec none)")
    for a in arms:
        spec = str(a["spec"])
        if not _SPEC_RE.match(spec):
            problems.append(f"arm {a['name']}: unknown spec {spec!r}")
            continue
        try:
            _spec_level(spec)
        except ValueError as exc:
            problems.append(f"arm {a['name']}: {exc}")
    return problems


def _pairs(names: Optional[Sequence[str]] = None, const_spec: Optional[str] = None) -> List[Tuple[str, str]]:
    """(name, spec) of the arms, in config order; only the named arms when names is given. The two constant arms
    take the spec of their scene (stop:<level>, written by the policy stage): const_spec is that spec."""
    problems = _arm_problems(ARMS)
    if problems:
        raise fc.StepFailed("the arm list is broken: " + "; ".join(problems))
    out: List[Tuple[str, str]] = []
    for a in ARMS:
        if names is not None and a["name"] not in names:
            continue
        spec = str(a["spec"])
        if spec == PER_SCENE_SPEC:
            if const_spec is None or not str(const_spec).startswith("stop:"):
                raise fc.StepFailed(f"arm {a['name']} needs the constant spec of its scene (stop:<level>)")
            spec = str(const_spec)
        out.append((a["name"], spec))
    return out


def _arm_args(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    """The tool's --arm flags for a list of (name, spec)."""
    args: List[str] = []
    for name, spec in pairs:
        args += ["--arm", f"{name}={spec}"]
    return args


def _floor_db(spec: str, rung: int) -> Optional[float]:
    """Mathematical PSNR floor for unmasked stop/frustum arms only: -20 log10 of stop level, rounded DOWN to 0.01 dB.
    None for reference and masked arms (both, onion, onion_cold, onion_net, no_layers), whose mask holes are judged
    by the 30 dB gate in summary rather than treated as renderer crashes."""
    level = _spec_level(spec)
    if level is None:
        return None
    return math.floor(-20.0 * math.log10(level) * 100.0 + 1e-9) / 100.0


def pin_problems(pins: Dict[str, str], targets: Dict[str, Path]) -> Tuple[List[str], List[str]]:
    """(unpinned, bad): an empty pin is unpinned (INCOMPLETE); a missing or changed file is bad (ERROR)."""
    unpinned: List[str] = []
    bad: List[str] = []
    for key, path in targets.items():
        want = str(pins.get(key, "")).strip()
        if not want:
            unpinned.append(f"{key} is not pinned")
        elif not path.is_file():
            bad.append(f"{key} is missing ({path.name})")
        else:
            got = fc.sha256_file(path)
            if got != want:
                bad.append(f"{key} is {got}, pinned {want}")
    return unpinned, bad


def _power(mode: str) -> Dict[str, Any]:
    """The power plan reading as a record. A timed stage needs Turbo, read before and after."""
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _vec(xs: Any) -> str:
    """A comma separated list of numbers for a tool flag."""
    return ",".join(f"{float(x):.9g}" for x in xs)


def _scene_args(ctx: Context, sc: Dict[str, Any], *, radius: Optional[float] = None) -> List[str]:
    """The tool's common arguments for one scene (the same reading as idea 220's configs)."""
    args = [str(TOOL), "--scene", str(fc.REPO / sc["file"]), "--res", str(int(ctx.p["res"])),
            "--look-at", _vec(sc["look_at"]), "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]),
            "--rot-order", "wxyz", "--colour", "display", "--max-keys", str(int(CFG["max_tile_keys"]))]
    if radius is not None:
        args += ["--robust-radius", f"{float(radius):.9g}"]
    return args


def _cells_args(ctx: Context) -> List[str]:
    """The cell build of the scene's run: the same depth in every run that uses cells."""
    return ["--cells-depth", str(int(ctx.p["cells_depth"]))]


def _onion_args(pol: Dict[str, Any]) -> List[str]:
    """The policy, onion, model and network files of a scene's policy stage (the flags of plan 3.6)."""
    return ["--policy", pol["policy"], "--onion", pol["onion"], "--model", pol["model"], "--net", pol["net"]]


def _files_unchanged(pol: Dict[str, Any]) -> None:
    """The four policy files must still hold the sha256 recorded when they were written (plan section 1)."""
    changed = []
    for key in ("policy", "onion", "model", "net"):
        if fc.sha256_file(Path(pol[key])) != pol[f"{key}_sha256"]:
            changed.append(key)
    if changed:
        raise fc.StepFailed("policy files changed since the policy stage: " + ", ".join(changed))


def _run_tool(args: List[str], log: Path) -> None:
    """The tool with a hard limit (what is left of the stage's own limit). Exit 0 only. Output goes to the log."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built (this idea's cpp/build_tool.bat builds it)")
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    timeout_s = max(5.0, _STAGE["deadline"] - time.time() - 5.0)
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        try:
            proc = subprocess.run([str(a) for a in args], cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT,
                                  timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise fc.StepFailed(f"timeout: {TOOL.name} passed its {timeout_s:.0f} s limit and was killed "
                                f"(see {log.name})") from exc
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log}")


def _run_fit(args: List[str], log: Path) -> None:
    """230's fit_trees.py in the tabular venv (-B). Exit 4 (a missing or other library version) is INCOMPLETE."""
    if not TABULAR.is_file():
        raise Incomplete(f"the tabular venv is missing ({CFG['tabular_python']}); the trees cannot be fitted")
    timeout_s = max(5.0, _STAGE["deadline"] - time.time() - 5.0)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        try:
            proc = subprocess.run([str(TABULAR), "-B", str(FIT_TREES)] + [str(a) for a in args],
                                  cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT, timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise fc.StepFailed(f"timeout: fit_trees.py passed its {timeout_s:.0f} s limit (see {log.name})") from exc
    if proc.returncode == 4:
        raise Incomplete(f"INCOMPLETE: the tabular library check failed (fit_trees.py exit 4; see {log.name})")
    if proc.returncode != 0:
        raise fc.StepFailed(f"fit_trees.py exit {proc.returncode}; see {log}")


def _run_train(args: List[str], log: Path) -> None:
    """train_net.py on the GPU venv (-B). No CUDA (exit 4) is INCOMPLETE: the network is never trained on the CPU."""
    if not TRAINING.is_file():
        raise Incomplete(f"the training venv is missing ({CFG['training_python']}); the network cannot be trained")
    timeout_s = max(5.0, _STAGE["deadline"] - time.time() - 5.0)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        try:
            proc = subprocess.run([str(TRAINING), "-B", str(TRAIN_NET)] + [str(a) for a in args],
                                  cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT, timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise fc.StepFailed(f"timeout: train_net.py passed its {timeout_s:.0f} s limit (see {log.name})") from exc
    if proc.returncode == 4:
        raise Incomplete(f"INCOMPLETE: no CUDA device (train_net.py exit 4; see {log.name})")
    if proc.returncode != 0:
        raise fc.StepFailed(f"train_net.py exit {proc.returncode}; see {log}")


def _read_rows(path: Path) -> List[Dict[str, str]]:
    """The rows of a CSV file as dicts."""
    with Path(path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _kv(path: Path) -> Dict[str, str]:
    """A key=value text file as a dict."""
    out: Dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, _, v = line.partition("=")
            out[k.strip()] = v.strip()
    return out


def _slot_out(ctx: Context, prefix: str, name: str) -> Dict[str, Any]:
    """The output of the per-scene stage of a scene: the slot whose "scene" is `name`."""
    for i in range(len(SCENE_NAMES)):
        rec = ctx.out.get(f"{prefix}_slot_{i}")
        if rec and rec.get("scene") == name:
            return rec
    raise fc.StepFailed(f"{name}: no {prefix} stage output for it")


def _load_f32(path: Path, res: int) -> np.ndarray:
    """A float32 RGB picture of res x res pixels."""
    data = np.fromfile(path, dtype=np.float32)
    if data.size != res * res * 3:
        raise fc.StepFailed(f"{Path(path).name} holds {data.size} values, expected {res * res * 3}")
    return data.reshape(res, res, 3)


def _save_png(path: Path, image: np.ndarray) -> None:
    """Write a float RGB picture as PNG."""
    arr = np.clip(np.asarray(image, dtype=np.float32), 0.0, 1.0)
    raw = (arr * 255.0 + 0.5).astype(np.uint8).tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(SC.png_bytes_raw(raw, int(arr.shape[1]), int(arr.shape[0])))


def _grid(images: List[np.ndarray], cols: int, pad: int = 4) -> np.ndarray:
    """A contact sheet: the pictures row by row, `cols` per row, with a grey gap."""
    if not images:
        raise fc.StepFailed("no picture for a contact sheet")
    h, w = images[0].shape[0], images[0].shape[1]
    rows = int(math.ceil(len(images) / cols))
    sheet = np.full((rows * h + (rows + 1) * pad, cols * w + (cols + 1) * pad, 3), 0.35, dtype=np.float32)
    for k, img in enumerate(images):
        r, c = divmod(k, cols)
        y, x = pad + r * (h + pad), pad + c * (w + pad)
        sheet[y:y + h, x:x + w] = img
    return sheet


def _three_panels(full: np.ndarray, arm: np.ndarray, bad_level: float) -> np.ndarray:
    """Full sort | the arm | the difference times 4, with the largest lost region outlined in red."""
    res = int(full.shape[0])
    err = np.abs(arm - full)
    diff = np.clip(err * 4.0, 0.0, 1.0)
    mask = (err.max(axis=2) > float(bad_level)).reshape(-1)
    if bool(mask.any()):
        _size, members = SC.largest_region(mask.tolist(), res, res)
        outline = SC.region_outline(members, res, res)
        flat = diff.reshape(-1, 3)
        flat[outline] = (1.0, 0.0, 0.0)
        diff = flat.reshape(res, res, 3)
    gap = np.full((res, 4, 3), 0.35, dtype=np.float32)
    return np.concatenate([full, gap, arm, gap, diff], axis=1)


def _same_psnr(a: float, b: float) -> bool:
    """Two PSNR values are the same picture (equal to 1e-9 dB)."""
    if math.isnan(a) or math.isnan(b):
        return False
    return abs(a - b) <= 1e-9


def _check_render_rows(rows: List[Dict[str, str]], name: str, expected: int) -> None:
    """Counts complete, every render ok, the engine parity, and every bounded row at its theoretical floor."""
    if len(rows) != expected:
        raise fc.StepFailed(f"{name}: {len(rows)} rows, expected {expected} (every view and arm)")
    bad_ok = [r for r in rows if str(r.get("ok", "")).strip() != "1"]
    if bad_ok:
        raise fc.StepFailed(f"{name}: {len(bad_ok)} rows have ok != 1 (a failed render is never compared)")
    bad_par = [r for r in rows if str(r.get("parity", "")).strip() != ("1" if r["arm"] == FULL else "-1")]
    if bad_par:
        f = bad_par[0]
        raise fc.StepFailed(f"{name}: {len(bad_par)} rows carry the wrong engine parity, for example view "
                            f"{f.get('view_id')} arm {f.get('arm')} (parity {f.get('parity')})")
    for r in rows:
        if r["arm"] in MEASURED_ONLY:
            continue  # the constant 0.05 arm is measured against 30 dB, not bounded by theory here
        floor = _floor_db(SPEC_OF[r["arm"]], int(float(r.get("rung", -1) or -1)))
        if floor is not None and not (float(r["psnr_vs_full"]) >= floor):
            raise fc.StepFailed(f"{name}: view {r['view_id']} arm {r['arm']} is under its guaranteed "
                                f"{floor:g} dB ({r['psnr_vs_full']} dB)")


# -- 01 source --------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins of the tool, the scenes and idea 230's imported files; header checks; tabular versions; power plan."""
    mode = ctx.mode
    scs = _scenes(mode)
    targets: Dict[str, Path] = {"tool": TOOL}
    pins: Dict[str, str] = {"tool": CFG["tool_sha256"]}
    for sc in scs:
        targets[f"scene {sc['name']}"] = fc.REPO / sc["file"]
        pins[f"scene {sc['name']}"] = sc["sha256"]
    for rel, want in CFG["parent_pins"].items():
        targets[f"parent {rel}"] = fc.REPO / rel
        pins[f"parent {rel}"] = want
    missing = [f"{k} ({p})" for k, p in targets.items() if not p.is_file()]
    if missing:
        raise Incomplete(f"not set up: {len(missing)} input(s) missing, for example {missing[0]}; the run needs the "
                         "built tool, the scene files and idea 230's scripts")
    unpinned, bad = pin_problems(pins, targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned) + " (configs/splat_onion.json)")

    # Winner 220's pins and decode hashes, and idea 219's confirmed decode hashes (read only): ours must be equal.
    ref220 = json.loads(REF220.read_text(encoding="utf-8"))
    ref219 = json.loads(REF219.read_text(encoding="utf-8"))
    ref_sha = {f"scene {s['name']}": s["sha256"] for s in ref220["scenes"]}
    ref_sha[f"scene {CFG['quick_scene']['name']}"] = ref220["quick_scene"]["sha256"]
    mismatch: List[str] = []
    for sc in scs:
        key = f"scene {sc['name']}"
        if key in ref_sha and ref_sha[key] != sc["sha256"]:
            mismatch.append(f"{sc['name']} sha256 differs from idea 220's")
        same_name = [s for s in ref220["scenes"] if s["name"] == sc["name"]]
        if sc["name"] != CFG["quick_scene"]["name"] and not same_name:
            mismatch.append(f"{sc['name']} is not a scene of idea 220")
        for ref_sc in same_name:
            for field in ("file", "splats", "up", "position", "look_at"):
                if sc[field] != ref_sc[field]:
                    mismatch.append(f"{sc['name']} {field} differs from idea 220's")
        want = CFG["decode_confirmed"].get(sc["name"], "")
        if not want:
            raise Incomplete(f"decode_confirmed has no value for {sc['name']}")
        if want != ref220["decode_confirmed"].get(sc["name"]) or want != ref219["decode_confirmed"].get(sc["name"]):
            mismatch.append(f"{sc['name']} decode hash differs from idea 219's or 220's confirmed one")
    if CFG["quick_scene"]["sha256"] != ref220["quick_scene"]["sha256"]:
        mismatch.append("the quick scene sha256 differs from idea 220's")
    if mismatch:
        raise fc.StepFailed("winner 220's or idea 219's pins disagree: " + "; ".join(mismatch))

    problems = _arm_problems(ARMS)
    if problems:
        raise fc.StepFailed("the arm list is broken: " + "; ".join(problems))
    if JUDGED != ["onion"] or DECIDING != "onion" or BASE != "base_t03" or CONST != "const_best":
        raise fc.StepFailed("the judged arm, the deciding arm or the baselines differ from plan section 1")

    headers: Dict[str, Any] = {}
    for sc in scs:
        hd = KH.read_header(fc.REPO / sc["file"])
        probs = list(hd["problems"])
        if not probs and int(hd["splat_count"]) != int(sc["splats"]):
            probs.append(f"the header holds {hd['splat_count']} splats, the config says {sc['splats']}")
        if not probs and any(int(s["bytes_per_splat"]) != 24 for s in hd["sections"]):
            probs.append("a section does not use 24 bytes per splat (degree 0 files only)")
        if probs:
            raise fc.StepFailed(f"{sc['name']}: the file header fails the checks: " + "; ".join(probs))
        headers[sc["name"]] = {"splats": hd["splat_count"], "sections": hd["section_count"],
                               "level": hd["compression_level"], "file_bytes": hd["file_bytes"]}

    # The tabular library versions: the fit script checks them and stops on any other version.
    versions_path = ctx.stage_dir / "tabular_versions.json"
    _run_fit(["--versions", str(versions_path)], ctx.stage_dir / "versions.log")
    got = json.loads(versions_path.read_text(encoding="utf-8"))
    got = got.get("versions", got)
    wrong = [f"{k} is {got.get(k)!r}, pinned {v}" for k, v in CFG["tabular_versions"].items() if str(got.get(k)) != v]
    if wrong:
        raise Incomplete("INCOMPLETE: other tabular library versions than pinned: " + "; ".join(wrong))

    power = _power(mode)
    if mode != "quick" and not power["ok"]:
        raise Incomplete("BLOCKED: power plan: " + power["message"] + " (checked at the start, before the stages)")
    frozen = {"arms": ARMS, "scenes": scs, "ladder": LADDER, "views": CFG["views"], "quality": CFG["quality"],
              "key": KEY, "onion": ONION, "calibration": CFG["calibration"], "sizes": CFG["sizes"],
              "timing": CFG["timing"], "gate_text": GATE, "res": int(ctx.p["res"]),
              "cells_depth": int(ctx.p["cells_depth"])}
    (ctx.stage_dir / "frozen.json").write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    return {"tool": str(TOOL), "source_check": {"pins_match": True, "decode_equal_219_220": True},
            "headers": headers, "tabular_versions": got, "power_source": power,
            "res_used": int(ctx.p["res"]), "cells_depth_used": int(ctx.p["cells_depth"])}


# -- 02 views (new, fresh; judged first, then calib, then train) ----------------------------------------------------------

def _ref_files(ref_scene: str) -> List[Path]:
    """Every view list of idea 219 and idea 220 for this scene (read only)."""
    out: List[Path] = []
    r219 = CFG["reference_views"]["idea_219"]
    r220 = CFG["reference_views"]["idea_220"]
    for s in r219["view_sets"]:
        out.append(fc.REPO / r219["views_root"] / ref_scene / f"{s}.csv")
    for s in r220["view_sets"]:
        out.append(fc.REPO / r220["views_root"] / ref_scene / f"{s}.csv")
    return out


def _merge_csv(sources: List[Path], dest: Path) -> None:
    """One view list from several (the header of the first, the rows of all)."""
    lines: List[str] = []
    for k, src in enumerate(sources):
        text = [ln for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip()]
        lines += text if k == 0 else text[1:]
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def body_views(ctx: Context) -> Dict[str, Any]:
    """Per scene: decode, then the view lists judged first, then calib, then train, each clear of the others."""
    vcfg = CFG["views"]
    guard = ctx.p["guard"]
    bands = ",".join(f"{float(b):.9g}" for b in vcfg["bands"])
    min_deg = float(vcfg["min_angle_deg"])
    views_out: Dict[str, Any] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        ref_scene = name if ctx.mode != "quick" else CFG["quick"]["reference_scene"]
        work = ctx.stage_dir / name
        dumps = work / "dumps"
        dumps.mkdir(parents=True, exist_ok=True)

        report_path = work / "decode_report.json"
        _run_tool(_scene_args(ctx, sc) + ["--decode-report", str(report_path)], work / "decode.log")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        problems = SC.sanity_problems(report, CFG["sanity"])
        if problems:
            raise fc.StepFailed(f"{name}: the decoded values fail the checks: " + "; ".join(problems))
        radius = float(report["robust_radius"])

        refs = _ref_files(ref_scene)
        missing = [str(p) for p in refs if not p.is_file()]
        if missing:
            raise Incomplete(f"winner 220's or idea 219's written view lists are missing: {missing[0]}")
        ref_sha = {f"{p.parent.parent.name}/{p.name}": fc.sha256_file(p) for p in refs}
        avoid_ref = work / "avoid_ref.csv"
        _merge_csv(refs, avoid_ref)

        paths: Dict[str, Path] = {}
        counts = {"train": int(ctx.p["train"]), "calib": int(ctx.p["calib"]),
                  "timed": int(ctx.p["timed"]), "quality_only": int(ctx.p["quality_only"])}
        for set_name in ("timed", "quality_only", "calib", "train"):
            earlier = [paths[s] for s in ("timed", "quality_only", "calib", "train") if s in paths]
            avoid = work / f"avoid_{set_name}.csv"
            _merge_csv([avoid_ref] + earlier, avoid)
            rec = vcfg[set_name]
            paths[set_name] = work / f"{set_name}.csv"
            args = _scene_args(ctx, sc, radius=radius) + [
                "--emit-views", str(paths[set_name]), "--count", str(counts[set_name]), "--seed", str(int(rec["seed"])),
                "--id-base", str(int(rec["id_base"])), "--set", set_name, "--bands", bands,
                "--elev-band", f"{float(vcfg['elev_band_deg']):.9g}", "--elev-min", f"{float(vcfg['elev_min_deg']):.9g}",
                "--guard-res", str(int(guard["res"])), "--guard-fog-share", f"{float(guard['fog_share']):.9g}",
                "--guard-fog-depth", f"{float(guard['fog_depth_frac']):.9g}",
                "--guard-filled", f"{float(guard['min_filled_share']):.9g}",
                "--guard-boxes", str(int(guard["max_boxes"])),
                "--emit-log", str(work / f"{set_name}_candidates.csv"), "--emit-dump-dir", str(dumps / set_name),
                "--avoid", str(avoid), "--min-angle", f"{min_deg:.9g}"]
            (dumps / set_name).mkdir(parents=True, exist_ok=True)
            _run_tool(args, work / f"{set_name}.log")

        rows = {s: _read_rows(paths[s]) for s in SETS}
        for s in SETS:
            if len(rows[s]) != counts[s]:
                raise fc.StepFailed(f"{name}: the tool wrote {len(rows[s])} {s} views, expected {counts[s]}")
        ids = [int(r["view_id"]) for s in SETS for r in rows[s]]
        if len(set(ids)) != len(ids):
            raise fc.StepFailed(f"{name}: a view id appears in more than one set")

        dirs = {s: STOP.directions(rows[s]) for s in SETS}
        ref_dirs = [STOP.directions(_read_rows(p)) for p in refs]
        ref_flat = [d for group in ref_dirs for d in group]
        judged_dirs = dirs["timed"] + dirs["quality_only"]
        sep: List[str] = []
        sep += STOP.separation_problems(judged_dirs, ref_flat, min_deg)
        sep += STOP.separation_problems(dirs["calib"], dirs["train"], min_deg)
        sep += STOP.separation_problems(judged_dirs, dirs["train"] + dirs["calib"], min_deg)
        if sep:
            raise fc.StepFailed(f"{name}: " + "; ".join(sep))

        judged = work / "judged.csv"
        t_lines = [ln for ln in paths["timed"].read_text(encoding="utf-8").splitlines() if ln.strip()]
        q_lines = [ln for ln in paths["quality_only"].read_text(encoding="utf-8").splitlines() if ln.strip()]
        judged.write_text("\n".join(t_lines + q_lines[1:]) + "\n", encoding="utf-8")
        gres = int(guard["res"])
        images = [_load_f32(dumps / s / f"view{int(r['view_id'])}.f32", gres)
                  for s in ("timed", "quality_only") for r in rows[s]]
        sheet = ctx.stage_dir / f"views_{name}.png"
        _save_png(sheet, _grid(images, 16, pad=2))

        rec_out: Dict[str, Any] = {s: {"path": str(paths[s]), "sha256": fc.sha256_file(paths[s]), "count": len(rows[s])}
                                   for s in SETS}
        rec_out["judged"] = {"path": str(judged), "sha256": fc.sha256_file(judged), "count": len(judged_dirs)}
        rec_out["reference_sha256"] = ref_sha
        rec_out["smallest_angle_deg"] = {
            "judged_to_reference": SC.smallest_angle(judged_dirs, ref_flat),
            "calib_to_train": SC.smallest_angle(dirs["calib"], dirs["train"]),
        }
        rec_out["sheet"] = str(sheet)
        views_out[name] = rec_out
        print(f"  views: {name}: {counts['train']} train, {counts['calib']} calib, {len(judged_dirs)} judged; "
              f"smallest angle to the reference views {rec_out['smallest_angle_deg']['judged_to_reference']:.2f} "
              f"degrees; sheet {sheet.name}", flush=True)
    return {"views": views_out}


def _require_views(ctx: Context, name: str) -> Dict[str, Any]:
    """The view records of a scene; each list must still match the hash written by the views stage."""
    rec = ctx.out["views"][name]
    changed = []
    for key in (*SETS, "judged"):
        item = rec[key]
        if not Path(item["path"]).is_file() or fc.sha256_file(Path(item["path"])) != item["sha256"]:
            changed.append(f"{name} {key}")
    if changed:
        raise fc.StepFailed("view lists changed since the views stage: " + ", ".join(changed))
    return rec


# -- truth (untimed): cells, reorder check, ladder pass on train and calib ---------------------------------------------

def _load_truth(d: Path, cells: int, need_feat: bool) -> Dict[str, Any]:
    """One truth folder: rows (view id, 230 key, zone key, features, PSNR per rung), the per-cell maximum
    contribution and, when asked, the per-cell features (views x cells x 5)."""
    rows = _read_rows(d / "truth.csv")
    if any(str(r.get("ok", "")).strip() != "1" for r in rows):
        raise fc.StepFailed(f"{d.name}: a truth row has ok != 1")
    v = len(rows)
    out: Dict[str, Any] = {
        "view_id": np.array([int(r["view_id"]) for r in rows], dtype=np.int64),
        "key": np.array([int(r["key"]) for r in rows], dtype=np.uint32),
        "zkey": np.array([int(r["zkey"]) for r in rows], dtype=np.uint32),
        "feat": np.array([[float(r[f"f{i}"]) for i in range(8)] for r in rows], dtype=np.float64),
        "psnr": np.array([[min(200.0, float(r[f"psnr_{i}"])) for i in range(RUNGS)] for r in rows], dtype=np.float64),
        "rows": rows,
        "cellmax": np.fromfile(d / "cellmax.f32", dtype=np.float32).reshape(v, cells),
        "cellfeat": None,
    }
    if need_feat:
        out["cellfeat"] = np.fromfile(d / "cellfeat.f32", dtype=np.float32).reshape(v, cells, 5)
    return out


def body_truth_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Cells file, reorder check, and the ladder pass on the train and calib views of one scene."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"truth_slot_{slot}": None}
    name = sc["name"]
    views = _require_views(ctx, name)
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    base = _scene_args(ctx, sc)
    cells_json = work / "cells.json"
    reorder = work / "reorder.txt"
    _run_tool(base + _cells_args(ctx) + ["--cells-out", str(cells_json), "--views", views["calib"]["path"],
                                         "--reorder-check-out", str(reorder)] + _arm_args([(FULL, "none")]),
              work / "reorder.log")
    rk = _kv(reorder)
    if int(rk.get("views", "0")) != 2 or float(rk.get("psnr_min", "nan")) < 60.0:
        raise fc.StepFailed(f"{name}: the reorder check fails (views {rk.get('views')}, psnr_min {rk.get('psnr_min')}); "
                            "the cell order changed the picture")
    cj = json.loads(cells_json.read_text(encoding="utf-8"))
    cells = int(cj["cells"])
    if cells != 2 ** int(ctx.p["cells_depth"]):
        raise fc.StepFailed(f"{name}: the cell build gives {cells} cells, expected {2 ** int(ctx.p['cells_depth'])}")

    ladder_arg = ",".join(f"{v:.9g}" for v in LADDER)
    truth_dirs: Dict[str, str] = {}
    shares: List[float] = []
    hist: List[int] = [0] * RUNGS
    for split in ("train", "calib"):
        d = work / f"truth_{split}"
        d.mkdir(parents=True, exist_ok=True)
        _run_tool(base + _cells_args(ctx) + ["--views", views[split]["path"], "--ladder", ladder_arg,
                                             "--truth-out", str(d), "--truth-cellfeat", "1"],
                  work / f"truth_{split}.log")
        rows = _read_rows(d / "truth.csv")
        if len(rows) != int(views[split]["count"]):
            raise fc.StepFailed(f"{name}: {len(rows)} {split} truth rows, expected {views[split]['count']}")
        if any(str(r.get("ok", "")).strip() != "1" for r in rows):
            raise fc.StepFailed(f"{name}: a {split} truth row has ok != 1")
        n_bytes = os.path.getsize(d / "cellmax.f32")
        if n_bytes != len(rows) * cells * 4:
            raise fc.StepFailed(f"{name}: cellmax.f32 holds {n_bytes} bytes, expected {len(rows) * cells * 4}")
        truth_dirs[split] = str(d)
        if split == "train":
            for r in rows:
                den = float(r["splats_in_frustum_cells"])
                if den > 0:
                    shares.append(float(r["splats_in_needed_cells"]) / den)
            psnr = np.array([[min(200.0, float(r[f"psnr_{i}"])) for i in range(RUNGS)] for r in rows])
            for rung in CC.loosest_rung(psnr, LEVEL_DB, SLACK_DB):
                if int(rung) >= 0:
                    hist[int(rung)] += 1

    rec = {"scene": name, "cells_json": str(cells_json), "cells": cells, "reorder": rk,
           "truth": truth_dirs, "needed_share_in_frustum_median": SC.median(shares) if shares else float("nan"),
           "train_rung_histogram": hist}
    print(f"  truth: {name}: {cells} cells; reorder psnr_min {rk.get('psnr_min')} dB; needed share inside the "
          f"frustum (median) {rec['needed_share_in_frustum_median']:.3f}", flush=True)
    return {f"truth_slot_{slot}": rec}


# -- helpers for the cache, the trees and the policy file (idea 230's maths, copied; pure numpy) ------------------------

def _cache_hit(cache: Dict[str, Any], keys: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(index into the cache, hit) per view: a binary search in the sorted key array."""
    ck = np.asarray(cache["keys"], dtype=np.uint32)
    if ck.size == 0:
        return np.zeros(keys.shape, dtype=np.int64), np.zeros(keys.shape, dtype=bool)
    idx = np.searchsorted(ck, keys)
    safe = np.minimum(idx, ck.size - 1)
    hit = (idx < ck.size) & (ck[safe] == keys)
    return safe, hit


def _leaves(arr: Dict[str, np.ndarray], x: np.ndarray) -> np.ndarray:
    """The leaf node of every tree for every row (trees x rows), walked in the flat layout of plan 3.4."""
    feature = np.asarray(arr["feature"], dtype=np.int64)
    thr = np.asarray(arr["thr"], dtype=np.float32)
    left = np.asarray(arr["left"], dtype=np.int64)
    right = np.asarray(arr["right"], dtype=np.int64)
    xf = np.asarray(x, dtype=np.float32)
    n = xf.shape[0]
    out = np.empty((len(arr["roots"]), n), dtype=np.int64)
    for t, root in enumerate(arr["roots"]):
        node = np.full(n, int(root), dtype=np.int64)
        while True:
            f = feature[node]
            inner = np.nonzero(f >= 0)[0]
            if inner.size == 0:
                break
            nd = node[inner]
            go = xf[inner, f[inner]] <= thr[nd]
            node[inner] = np.where(go, left[nd], right[nd])
        out[t] = node
    return out


def _level_pred(arr: Dict[str, np.ndarray], x: np.ndarray, mode: int) -> np.ndarray:
    """Mode 0: the mean of the trees' leaves (forest). Mode 1: the sum (boosted trees)."""
    vals = np.asarray(arr["value"], dtype=np.float64)[_leaves(arr, x)]
    return vals.mean(axis=0) if mode == 0 else vals.sum(axis=0)


def _rf_union(arr: Dict[str, np.ndarray], x: np.ndarray) -> np.ndarray:
    """The OR of the leaf masks the trees reach (as stored in the arrays), packed: rows x 64 words."""
    rows = np.asarray(arr["leaf_row"], dtype=np.int64)[_leaves(arr, x)]
    lm = np.asarray(arr["leaf_mask"], dtype=np.uint64).reshape(-1, MASK_WORDS)
    out = np.zeros((x.shape[0], MASK_WORDS), dtype=np.uint64)
    for t in range(rows.shape[0]):
        out |= lm[rows[t]]
    return out


def _gbt_scores(arr: Dict[str, np.ndarray], feat: np.ndarray, cellfeat: np.ndarray) -> np.ndarray:
    """Boosted cell scores, views x cells: 14 inputs per (view, cell) = 8 view, 5 cell, the cell's prior."""
    v, c, _ = cellfeat.shape
    prior = np.asarray(arr["prior"], dtype=np.float32)
    x = np.empty((v * c, 14), dtype=np.float32)
    x[:, :8] = np.repeat(feat.astype(np.float32), c, axis=0)
    x[:, 8:13] = cellfeat.reshape(v * c, 5)
    x[:, 13] = np.tile(prior, v)
    return _level_pred(arr, x, 1).reshape(v, c)


def _policy_dict(cells: int, *, margin: float, tau: float, mask_model: int, both_extra: int, cache: Dict[str, Any],
                 rf: Dict[str, np.ndarray], gbt: Dict[str, np.ndarray], lvl: Dict[str, np.ndarray],
                 lvl_mode: int) -> Dict[str, Any]:
    """The dict that cells_core.write_policy writes (the 2301 layout of plan 3.4 of idea 230)."""
    return {"cells": cells, "ladder": LADDER,
            "az_step_deg": float(KEY["az_step_deg"]), "el_step_deg": float(KEY["el_step_deg"]),
            "dist_log_step": float(KEY["dist_log_step"]), "off_axis_deg": float(KEY["off_axis_deg"]),
            "level_margin": float(margin), "gbt_tau": float(tau), "mask_model": int(mask_model),
            "both_extra_rungs": int(both_extra), "lvl_mode": int(lvl_mode),
            "cache_key": cache["keys"], "cache_rung": cache["rungs"], "cache_mask": cache["masks"],
            "rf": rf, "gbt": gbt, "lvl": lvl}


def _empty_cache() -> Dict[str, Any]:
    """A cache with no entries (the model file of this idea holds none)."""
    return {"keys": np.zeros(0, dtype=np.uint32), "rungs": np.zeros(0, dtype=np.int32),
            "masks": np.zeros((0, MASK_WORDS), dtype=np.uint64)}


def _cache_build(tr: Dict[str, Any], need: np.ndarray, rungs: np.ndarray, nbr_start: np.ndarray, nbr: np.ndarray,
                 zone_ring: int, cell_ring: int, extra: int) -> Dict[str, Any]:
    """Idea 230's cache of the 230 key (policy230.bin only)."""
    return CC.build_cache(tr["key"], need, rungs, zone_ring=zone_ring, cell_ring=cell_ring, nbr_start=nbr_start,
                          nbr=nbr, az_bins=int(KEY["az_bins"]), min_views=int(KEY["min_views"]), extra_rungs=extra)


def _margin_grid(cal: Dict[str, Any]) -> List[float]:
    """The level margin grid of the calibration config, as a list."""
    g = cal["level_margin_grid"]
    n = int(round((float(g["max"]) - float(g["min"])) / float(g["step"])))
    return [round(float(g["min"]) + i * float(g["step"]), 4) for i in range(n + 1)]


def _pick_level_family(fit: Dict[str, Any], feat: np.ndarray, true_rung: np.ndarray, cal: Dict[str, Any]) -> Dict[str, Any]:
    """Idea 230's rule: the margin of each level family on these views, then the family with the higher mean rung
    (a tie goes to the forest). Returns the family's arrays, its mode, its margin and its per-view prediction."""
    grid = _margin_grid(cal)
    extra = float(cal["level_margin_extra"])
    pred_rf = _level_pred(fit["lvl_rf"], feat, 0)
    pred_gbt = _level_pred(fit["lvl_gbt"], feat, 1)
    m_rf = float(CC.pick_level_margin(pred_rf, true_rung, LADDER, grid, extra))
    m_gbt = float(CC.pick_level_margin(pred_gbt, true_rung, LADDER, grid, extra))
    mean_rf = float(np.mean(CC.rung_of(pred_rf, LADDER, m_rf)))
    mean_gbt = float(np.mean(CC.rung_of(pred_gbt, LADDER, m_gbt)))
    if mean_rf >= mean_gbt:
        return {"family": "forest", "arrays": fit["lvl_rf"], "mode": 0, "margin": m_rf, "pred": pred_rf}
    return {"family": "boosted", "arrays": fit["lvl_gbt"], "mode": 1, "margin": m_gbt, "pred": pred_gbt}


def _all_clean(choice: Dict[str, Any]) -> bool:
    """True when the chosen candidate misses no needed cell on any of its views."""
    return bool(np.all(np.asarray(choice["missed"]) == 0))


def _calib_render(ctx: Context, sc: Dict[str, Any], views_csv: str, pairs: List[Tuple[str, str]], out: Path,
                  *, policy: Optional[Path] = None, oracle: Optional[Path] = None) -> List[Dict[str, str]]:
    """Untimed renders of the calib views (the picture and PSNR of each arm against the full sort)."""
    args = _scene_args(ctx, sc) + _cells_args(ctx) + ["--views", views_csv]
    if policy is not None:
        args += ["--policy", str(policy)]
    if oracle is not None:
        args += ["--oracle", str(oracle)]
    args += _arm_args(pairs) + ["--quality-out", str(out), "--bad-level", f"{BAD_LEVEL:.9g}"]
    _run_tool(args, out.with_suffix(".log"))
    rows = _read_rows(out)
    n_views = sum(1 for _ in _read_rows(Path(views_csv)))
    if len(rows) != n_views * len(pairs):
        raise fc.StepFailed(f"calib renders: {len(rows)} rows, expected {n_views * len(pairs)}")
    bad = [r for r in rows if str(r.get("ok", "")).strip() != "1"]
    if bad:
        raise fc.StepFailed(f"calib renders: {len(bad)} rows have ok != 1")
    return rows


def _fit_trees(out: Path, truth_dirs: Dict[str, str], eps: float, tree_cap: int) -> Dict[str, Any]:
    """The tree fits of one contrib_eps (230's fit_trees.py, the same job keys). Parity against the library <= 1e-4."""
    out.mkdir(parents=True, exist_ok=True)
    sizes = {k: (min(int(v), tree_cap) if "trees" in k else v) for k, v in CFG["sizes"].items()
             if not k.startswith("_") and not isinstance(v, list)}
    leaves = [int(v) for v in CFG["calibration"]["leaf_sizes"]]
    sizes["mask_rf_leaf_sizes"] = leaves
    job = {"truth_dir_train": truth_dirs["train"], "truth_dir_calib": truth_dirs["calib"],
           "ladder": LADDER, "level_db": LEVEL_DB, "slack_db": SLACK_DB, "eps": float(eps),
           "seed": int(CFG["fit_seed"]), "sizes": sizes, "require_versions": CFG["tabular_versions"],
           "out_dir": str(out), "result": str(out / "result.json")}
    job_path = out.parent / f"fit_job_{out.name}.json"
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")
    _run_fit(["--job", str(job_path)], out.parent / f"fit_{out.name}.log")
    fit = json.loads((out / "result.json").read_text(encoding="utf-8"))
    if float(fit.get("worst_parity", float("inf"))) > 1e-4:
        raise fc.StepFailed(f"the flat trees differ from the library by {fit.get('worst_parity')} (limit 1e-4)")

    def npz(path: Path) -> Dict[str, np.ndarray]:
        with np.load(path) as f:
            return {k: np.asarray(f[k]) for k in f.files}

    return {"fit": fit, "lvl_rf": npz(out / "level_rf.npz"), "lvl_gbt": npz(out / "level_gbt.npz"),
            "mrf": {L: npz(out / f"mask_rf_leaf{L}.npz") for L in leaves}, "mgbt": npz(out / "mask_gbt.npz")}


def _train_net(ctx: Context, out: Path, truth_dirs: Dict[str, str], cells_json: str, eps: float) -> Dict[str, Any]:
    """train_net.py on the GPU: one shared body, two outputs (plan 2.D, 3.8). Returns its result record."""
    out.mkdir(parents=True, exist_ok=True)
    net_cfg = dict(CFG["net"])
    net_cfg["max_steps"] = int(ctx.p["net_max_steps"])
    job = {"truth_dir_train": truth_dirs["train"], "truth_dir_calib": truth_dirs["calib"], "cells_json": cells_json,
           "ladder": LADDER, "level_db": LEVEL_DB, "slack_db": SLACK_DB, "eps": float(eps),
           "seed": int(CFG["net_seed"]), "net": net_cfg, "out_dir": str(out), "result": str(out / "result.json")}
    job_path = out / "train_job.json"
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")
    _run_train(["--job", str(job_path)], out / "train.log")
    res = json.loads((out / "result.json").read_text(encoding="utf-8"))
    if not str(res.get("device", "")).lower().startswith("cuda"):
        raise fc.StepFailed(f"the network was not trained on the GPU (device {res.get('device')!r})")
    if fc.sha256_file(out / "net.bin") != res["sha256"]:
        raise fc.StepFailed("net.bin changed after train_net.py wrote it")
    return res


def _zone_run(ctx: Context, sc: Dict[str, Any], views_csv: str, model: Path, onion: Path, net: Optional[Path],
              out: Path, cells: int) -> Dict[str, Any]:
    """The tool's zone answers of every calib view (untimed), in the --views order: forest OR, boosted maxima,
    network maxima, and the minimal level of each family over the 18 probes."""
    out.mkdir(parents=True, exist_ok=True)
    args = _scene_args(ctx, sc) + _cells_args(ctx) + ["--views", views_csv, "--onion", str(onion),
                                                       "--model", str(model), "--zone-out", str(out)]
    if net is not None:
        args += ["--net", str(net)]
    _run_tool(args, out.with_suffix(".log"))
    rows = _read_rows(out / "zone.csv")
    n = len(rows)
    if any(str(r.get("ok", "")).strip() != "1" for r in rows):
        raise fc.StepFailed(f"zone answers: a row has ok != 1 ({out.name})")
    rf = np.fromfile(out / "zone_rf.u64", dtype=np.uint64).reshape(n, MASK_WORDS)
    gbt = np.fromfile(out / "zone_gbt.f32", dtype=np.float32).reshape(n, cells)
    net_out = np.fromfile(out / "zone_net.f32", dtype=np.float32).reshape(n, cells) if net is not None else None
    return {"view_id": [int(r["view_id"]) for r in rows],
            "zkey": np.array([int(r["zkey"]) for r in rows], dtype=np.uint32),
            "lvl": np.array([float(r["lvl_min"]) for r in rows], dtype=np.float64),
            "net_lvl": np.array([float(r["net_lvl_min"]) for r in rows], dtype=np.float64),
            "rf": rf, "gbt": gbt, "net": net_out}


def _net_parity(ctx: Context, sc: Dict[str, Any], views_csv: str, net: Path, cells: int, feat_csv: np.ndarray,
                work: Path) -> Dict[str, float]:
    """The C++ scorer (--net-dump) against the numpy twin at the calib views: logits within 0.001, level 0.0001."""
    dump = work / "net_dump.f32"
    dump.parent.mkdir(parents=True, exist_ok=True)
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", views_csv, "--net", str(net),
                                                         "--net-dump", str(dump)], work / "net_dump.log")
    n = feat_csv.shape[0]
    got = np.fromfile(dump, dtype=np.float32).reshape(n, cells + 1)
    ref = NC.forward(NC.read_net(net), np.asarray(feat_csv, dtype=np.float32))
    d_logit = float(np.max(np.abs(got[:, :cells].astype(np.float64) - ref[:, :cells])))
    d_level = float(np.max(np.abs(got[:, cells].astype(np.float64) - ref[:, cells])))
    if d_logit > 1e-3 or d_level > 1e-4:
        raise fc.StepFailed(f"the C++ network differs from numpy: logits {d_logit:.3g} (limit 1e-3), level "
                            f"{d_level:.3g} (limit 1e-4)")
    return {"logit_max_abs_diff": d_logit, "level_max_abs_diff": d_level}


def _shifted(layer: Optional[Dict[str, Any]], extra: int) -> Optional[Dict[str, Any]]:
    """A layer with its rungs taken down by `extra` (the stored rung is the smallest L* minus extra, plan 2.B)."""
    if layer is None:
        return None
    out = dict(layer)
    out["rungs"] = np.maximum(np.asarray(layer["rungs"], dtype=np.int64) - int(extra), 0).astype(np.int32)
    return out


def _empty_layer() -> Dict[str, Any]:
    """A layer with no entries."""
    return {"keys": np.zeros(0, dtype=np.uint32), "tags": np.zeros(0, dtype=np.int32),
            "rungs": np.zeros(0, dtype=np.int32), "masks": np.zeros((0, MASK_WORDS), dtype=np.uint64),
            "own": [], "zone": []}


def _layer_hits(layer: Dict[str, Any], zkeys: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(position in the layer, hit) per view: which views' zone keys the layer holds."""
    keys = np.asarray(layer["keys"], dtype=np.uint32)
    z = np.asarray(zkeys, dtype=np.uint32)
    if keys.size == 0:
        return np.zeros(z.shape, dtype=np.int64), np.zeros(z.shape, dtype=bool)
    idx = np.searchsorted(keys, z)
    safe = np.minimum(idx, keys.size - 1)
    return safe, (idx < keys.size) & (keys[safe] == z)


def _layer_cand(layer: Dict[str, Any], ca: Dict[str, Any], eps: float, cells: int, cell_splats: np.ndarray,
                ring: int) -> Dict[str, Any]:
    """One ring's candidate for a layer: its misses on the calib views whose zone it holds, and its kept share."""
    pos, hit = _layer_hits(layer, ca["zkey"])
    n = int(hit.sum())
    keep = CC.unpack_mask(np.asarray(layer["masks"])[pos[hit]], cells) if n else np.zeros((0, cells), dtype=bool)
    missed, worst = CC.mask_misses(keep, ca["cellmax"][hit], eps)
    share = float(np.mean(CC.kept_share(keep, cell_splats))) if n else 1.0
    return {"setting": {"cell_ring": int(ring)}, "hits": n, "missed": np.asarray(missed), "worst": np.asarray(worst),
            "kept_share": share, "pos": pos, "hit": hit}


def _onion_dict(st: Dict[str, Any], cells: int, *, empty: bool) -> Dict[str, Any]:
    """The dict of onion_core.write_onion (plan 3.4) from the calibrated state. empty=True: no entries (prelim)."""
    l0 = None if (empty or st["drop_l0"]) else _shifted(st["l0"], st["extra"][0])
    l1 = None if (empty or st["drop_l1"]) else _shifted(st["l1"], st["extra"][1])
    merged = OC.merge_layers(l0 if l0 is not None else _empty_layer(), l1 if l1 is not None else _empty_layer())
    n = int(np.asarray(merged["keys"]).size)
    if n > MAX_ENTRIES:
        raise fc.StepFailed(f"the onion file would hold {n} entries; the store limit is {MAX_ENTRIES} (plan 3.4)")
    return {"cells": cells, "ladder": LADDER, "capacity": CAPACITY, "model_ok": int(st["model_ok"]),
            "net_ok": int(st["net_ok"]), "l1_ok": int(not st["drop_l1"]), "l2_all": int(st["l2_all"]),
            "probes": [int(v) for v in ONION["probes"]],
            "az_step_deg": float(KEY["az_step_deg"]), "el_step_deg": float(KEY["el_step_deg"]),
            "dist_log_step": float(KEY["dist_log_step"]), "look_step_deg": float(ONION["look_step_deg"]),
            "net_tau": float(st["net_tau"]), "net_level_margin": float(st["net_margin"]),
            "dom": [int(v) for v in st["dom"]], "extra": [int(v) for v in st["extra"]],
            "l2_mask": CC.pack_mask(np.asarray(st["l2"], dtype=bool)),
            "key": np.asarray(merged["keys"], dtype=np.uint32), "tag": np.asarray(merged["tags"], dtype=np.int32),
            "rung": np.asarray(merged["rungs"], dtype=np.int32), "mask": np.asarray(merged["masks"], dtype=np.uint64)}


def _write_onion(path: Path, st: Dict[str, Any], cells: int, *, empty: bool = False) -> str:
    """Write onion.bin from the state; returns its sha256."""
    return OC.write_onion(str(path), _onion_dict(st, cells, empty=empty))


def _route_render(ctx: Context, sc: Dict[str, Any], views_csv: str, pol_paths: Dict[str, str], route: str,
                  pairs: List[Tuple[str, str]], out: Path) -> List[Dict[str, str]]:
    """One forced-route render of the calib views (tool flag --force-route, plan 3.6)."""
    args = _scene_args(ctx, sc) + _cells_args(ctx) + ["--views", views_csv, "--policy", pol_paths["policy"],
                                                       "--onion", pol_paths["onion"], "--model", pol_paths["model"],
                                                       "--net", pol_paths["net"], "--force-route", route]
    args += _arm_args(pairs) + ["--quality-out", str(out), "--bad-level", f"{BAD_LEVEL:.9g}"]
    _run_tool(args, out.with_suffix(".log"))
    rows = _read_rows(out)
    n_views = sum(1 for _ in _read_rows(Path(views_csv)))
    if len(rows) != n_views * len(pairs):
        raise fc.StepFailed(f"route {route}: {len(rows)} rows, expected {n_views * len(pairs)}")
    if any(str(r.get("ok", "")).strip() != "1" for r in rows):
        raise fc.StepFailed(f"route {route}: a render is not ok")
    return rows


# -- policy stage pieces ----------------------------------------------------------------------------------------------------

EPS_230 = float(CFG["contrib_eps_230"])


def _tag(e: float) -> str:
    """A file-name tag of a number (0.02 becomes 0p02)."""
    return f"{e:g}".replace(".", "p")


def _choose_contrib_eps(ctx: Context, sc: Dict[str, Any], views: Dict[str, Any], work: Path, tr: Dict[str, Any],
                        ca: Dict[str, Any], cells: int, nbr_start: np.ndarray, nbr: np.ndarray, L_tr: np.ndarray,
                        dom: List[int]) -> Tuple[float, Dict[str, Any]]:
    """Step 0 (plan 2.B, decision 396 point 6): the largest contrib_eps of the grid for which every calib view holds
    30.5 dB with its own mask (cellmax > e) and the layer 1 stop level in force. Calib views only."""
    ladder_bin = work / "ladder.bin"
    CC.write_policy(str(ladder_bin), OC.ladder_policy(cells, LADDER, KEY))
    order = np.argsort(ca["view_id"])
    tried: Dict[float, np.ndarray] = {}
    log: Dict[str, Any] = {}
    for e in [float(v) for v in CFG["contrib_eps_grid"]]:
        need_e = CC.needed(tr["cellmax"], e)
        layer1 = OC.build_layer1(tr["zkey"], need_e, L_tr, cell_ring=0, nbr_start=nbr_start, nbr=nbr,
                                 az_bins=int(KEY["az_bins"]), min_zone=int(ONION["min_zone"]), dom=dom, extra=0)
        rung_ca = np.asarray(OC.rung_in_force(ca["zkey"], layer1), dtype=np.int32)
        oracle = work / f"oracle_eps_{_tag(e)}.bin"
        CC.write_oracle(str(oracle), ca["view_id"][order], rung_ca[order],
                        CC.pack_mask(CC.needed(ca["cellmax"], e)[order]))
        rows = _calib_render(ctx, sc, views["calib"]["path"], [(FULL, "none"), ("oracle_both", "oracle_both")],
                             work / f"calib_eps_{_tag(e)}.csv", policy=ladder_bin, oracle=oracle)
        psn = np.array([float(r["psnr_vs_full"]) for r in rows if r["arm"] == "oracle_both"], dtype=np.float64)
        tried[e] = psn
        log[_tag(e)] = {"median_db": SC.median(list(psn)), "worst_db": float(psn.min()),
                        "views_at_calib_db": int(np.sum(psn >= CALIB_DB))}
        if bool(np.all(psn >= CALIB_DB)):
            break
    eps = float(OC.pick_contrib_eps(tried, CALIB_DB))
    return eps, {"chosen": eps, "tried": log}


def _new_state(cells: int, dom: List[int]) -> Dict[str, Any]:
    """The calibrated state of the onion file before any layer is chosen (layers dropped, no extras)."""
    return {"drop_l0": True, "drop_l1": True, "l0": None, "l1": None, "l2": np.zeros(cells, dtype=bool),
            "l2_all": 0, "extra": [0, 0, 0, 0], "model_ok": 1, "net_ok": 1, "net_tau": 0.0, "net_margin": 0.0,
            "dom": list(dom)}


def _dilated_rf(fit: Dict[str, Any], leaf: int, cell_ring: int, cells: int, nbr_start: np.ndarray,
                nbr: np.ndarray) -> Dict[str, np.ndarray]:
    """The forest arrays of one leaf size with the leaf masks dilated by the cell ring (plan 2.4)."""
    rf = dict(fit["mrf"][leaf])
    undilated = CC.unpack_mask(np.asarray(rf["leaf_mask"], dtype=np.uint64).reshape(-1, MASK_WORDS), cells)
    rf["leaf_mask"] = CC.pack_mask(np.asarray(CC.dilate(undilated, nbr_start, nbr, int(cell_ring)), dtype=bool))
    return rf


def _extra_for(layer: Dict[str, Any], cand: Dict[str, Any], L_ca: np.ndarray, choices: List[int]) -> int:
    """The smallest extra rung for which no hitting calib view gets a rung above its L* (plan 2.B)."""
    if int(cand["hits"]) == 0:
        return 0
    hit = cand["hit"]
    rungs = np.asarray(layer["rungs"], dtype=np.int64)[cand["pos"][hit]]
    return int(CC.pick_cache_extra_rungs(rungs, L_ca[hit], choices))


def _choose_layers(tr: Dict[str, Any], ca: Dict[str, Any], need_tr: np.ndarray, need0_tr: np.ndarray,
                   L_tr: np.ndarray, L_ca: np.ndarray, cells: int, cell_splats: np.ndarray, nbr_start: np.ndarray,
                   nbr: np.ndarray, eps: float, dom: List[int], min_own: int, st: Dict[str, Any]) -> None:
    """Layers 0, 1 and 2 (plan 2.B): ring by clean and kept share on the calib views, then the extra rungs. Fills st."""
    choices = [int(v) for v in ONION["extra_choices"]]
    n_ca = int(ca["zkey"].shape[0])
    # layer 0 (own zone)
    built: Dict[int, Dict[str, Any]] = {}
    cands: List[Dict[str, Any]] = []
    for r in ONION["ring_l0"]:
        built[int(r)] = OC.build_layer0(tr["zkey"], need_tr, L_tr, cell_ring=int(r), nbr_start=nbr_start, nbr=nbr,
                                        min_own=int(min_own), extra=0)
        cands.append(_layer_cand(built[int(r)], ca, eps, cells, cell_splats, int(r)))
    ch = CC.pick_mask_setting(cands)
    r0 = int(ch["setting"]["cell_ring"])
    st["drop_l0"] = not _all_clean(ch)
    st["l0"] = built[r0]
    st["extra"][0] = _extra_for(built[r0], next(c for c in cands if c["setting"]["cell_ring"] == r0), L_ca, choices)
    # layer 1 (ring merged)
    built = {}
    cands = []
    for r in ONION["ring_l1"]:
        built[int(r)] = OC.build_layer1(tr["zkey"], need_tr, L_tr, cell_ring=int(r), nbr_start=nbr_start, nbr=nbr,
                                        az_bins=int(KEY["az_bins"]), min_zone=int(ONION["min_zone"]), dom=dom, extra=0)
        cands.append(_layer_cand(built[int(r)], ca, eps, cells, cell_splats, int(r)))
    ch = CC.pick_mask_setting(cands)
    r1 = int(ch["setting"]["cell_ring"])
    st["drop_l1"] = not _all_clean(ch)
    st["l1"] = built[r1]
    st["extra"][1] = _extra_for(built[r1], next(c for c in cands if c["setting"]["cell_ring"] == r1), L_ca, choices)
    # layer 2 (whole scene, needed at contrib_eps 0): clean on every calib view, else all cells (the baseline frame)
    masks2: Dict[int, np.ndarray] = {}
    cands = []
    for r in ONION["ring_l2"]:
        m2 = np.asarray(OC.build_layer2(need0_tr, cell_ring=int(r), nbr_start=nbr_start, nbr=nbr), dtype=bool)
        masks2[int(r)] = m2
        keep = np.repeat(m2[None, :], n_ca, axis=0)
        missed, worst = CC.mask_misses(keep, ca["cellmax"], 0.0)
        cands.append({"setting": {"cell_ring": int(r)}, "hits": n_ca, "missed": np.asarray(missed),
                      "worst": np.asarray(worst), "kept_share": float(np.mean(CC.kept_share(keep, cell_splats)))})
    ch = CC.pick_mask_setting(cands)
    r2 = int(ch["setting"]["cell_ring"])
    st["l2_all"] = 0 if _all_clean(ch) else 1
    st["l2"] = masks2[r2] if st["l2_all"] == 0 else np.ones(cells, dtype=bool)


def _route_checks(ctx: Context, sc: Dict[str, Any], views_csv: str, work: Path, st: Dict[str, Any], cells: int,
                  paths: Dict[str, str]) -> List[Dict[str, Any]]:
    """Plan 2.B safety margin: each route rendered on the calib views at 30.5 dB or more. A failing route gets one more
    extra rung (up to route_tries), then it is switched off. Rewrites onion.bin when a rung or a switch changes."""
    tries_max = int(ONION["route_tries"])
    onion_path = Path(paths["onion"])
    plan = [("l0", DECIDING, 0), ("l1", DECIDING, 1), ("l2", DECIDING, None), ("model", DECIDING, 2),
            ("model", "onion_net", 3)]
    checks: List[Dict[str, Any]] = []
    for route, arm, idx in plan:
        tries = 0
        passed = False
        switched = False
        rows: List[Dict[str, str]] = []
        while True:
            out = work / f"route_{route}_{arm}_try{tries}.csv"
            rows = _route_render(ctx, sc, views_csv, paths, route,
                                 [(FULL, "none"), (BASE, SPEC_OF[BASE]), (arm, SPEC_OF[arm])], out)
            arm_psn = [float(r["psnr_vs_full"]) for r in rows if r["arm"] == arm]
            worst = min(arm_psn) if arm_psn else float("nan")
            if worst >= CALIB_DB:
                passed = True
                break
            if route == "l2":
                st["l2_all"] = 1
                switched = True
                _write_onion(onion_path, st, cells)
                break
            if tries >= tries_max:
                switched = True
                if route == "l0":
                    st["drop_l0"] = True
                elif route == "l1":
                    st["drop_l1"] = True
                elif idx == 2:
                    st["model_ok"] = 0
                else:
                    st["net_ok"] = 0
                _write_onion(onion_path, st, cells)
                break
            st["extra"][int(idx)] += 1
            tries += 1
            _write_onion(onion_path, st, cells)
        base_psn = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == BASE}
        arm_map = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == arm}
        equal = all(_same_psnr(arm_map[v], base_psn[v]) for v in arm_map) if route == "l2" else None
        checks.append({"route": route, "arm": arm, "tries": tries, "passed": passed, "switched_off": switched,
                       "worst_db": min(arm_map.values()) if arm_map else float("nan"),
                       "equal_base_picture": equal})
    l2 = next(c for c in checks if c["route"] == "l2")
    if l2["equal_base_picture"] is False:
        raise fc.StepFailed("layer 2 picture differs from base_t03 on a calib view (plan validity line 6)")
    return checks


def _policy230(ctx: Context, sc: Dict[str, Any], work: Path, views_csv: str, tr: Dict[str, Any], ca: Dict[str, Any],
               fit: Dict[str, Any], cells: int, nbr_start: np.ndarray, nbr: np.ndarray, cell_splats: np.ndarray,
               L_tr: np.ndarray, L_ca: np.ndarray, mask_model: int) -> Dict[str, Any]:
    """Idea 230's policy file (policy230.bin, the arm both), copied from its steps 2, 3, 4, 5, 8 and 9 at contrib_eps 0
    on all calib views. Its mask family is idea 231's choice (a stated simplification; its inference step is not repeated)."""
    cal = CFG["calibration"]
    choices = [int(v) for v in cal["cache_extra_choices"]]
    leaves = [int(v) for v in cal["leaf_sizes"]]
    eps = EPS_230
    need_tr = CC.needed(tr["cellmax"], eps)
    need_ca = CC.needed(ca["cellmax"], eps)
    fam = _pick_level_family(fit, ca["feat"], L_ca, cal)
    lvl_arrays, lvl_mode, margin = fam["arrays"], fam["mode"], fam["margin"]
    # step 3: cache, zone ring and cell ring by calib hits, then extra rungs
    cache_cands: List[Dict[str, Any]] = []
    for zr in cal["zone_ring"]:
        for cr in cal["cell_ring"]:
            cache = _cache_build(tr, need_tr, L_tr, nbr_start, nbr, int(zr), int(cr), 0)
            idx, hit = _cache_hit(cache, ca["key"])
            hits = np.nonzero(hit)[0]
            keep = CC.unpack_mask(np.asarray(cache["masks"])[idx[hits]], cells) if hits.size else np.zeros((0, cells), bool)
            missed, worst = CC.mask_misses(keep, ca["cellmax"][hits], eps)
            share = float(np.mean(CC.kept_share(keep, cell_splats))) if hits.size else 1.0
            cache_cands.append({"setting": {"zone_ring": int(zr), "cell_ring": int(cr)}, "hits": int(hits.size),
                                "missed": np.asarray(missed), "worst": np.asarray(worst), "kept_share": share})
    chosen_cache = CC.pick_mask_setting(cache_cands)
    cache_clean = _all_clean(chosen_cache)
    zr_pick = int(chosen_cache["setting"]["zone_ring"])
    cr_pick = int(chosen_cache["setting"]["cell_ring"])
    cache0 = _cache_build(tr, need_tr, L_tr, nbr_start, nbr, zr_pick, cr_pick, 0)
    idx0, hit0 = _cache_hit(cache0, ca["key"])
    hits0 = np.nonzero(hit0)[0]
    e_cache = int(CC.pick_cache_extra_rungs(np.asarray(cache0["rungs"])[idx0[hits0]], L_ca[hits0], choices)) if hits0.size else 0
    cache = _cache_build(tr, need_tr, L_tr, nbr_start, nbr, zr_pick, cr_pick, e_cache)
    # step 4: forest arrays, leaf size and cell ring by calib views
    rf_cands: List[Dict[str, Any]] = []
    rf_masks: Dict[Tuple[int, int], np.ndarray] = {}
    for L in leaves:
        raw = CC.unpack_mask(_rf_union(fit["mrf"][L], ca["feat"]), cells)
        for cr in cal["cell_ring"]:
            keep = np.asarray(CC.dilate(raw, nbr_start, nbr, int(cr)), dtype=bool)
            rf_masks[(L, int(cr))] = keep
            missed, worst = CC.mask_misses(keep, ca["cellmax"], eps)
            rf_cands.append({"setting": {"leaf_size": L, "cell_ring": int(cr)}, "hits": int(keep.shape[0]),
                             "missed": np.asarray(missed), "worst": np.asarray(worst),
                             "kept_share": float(np.mean(CC.kept_share(keep, cell_splats)))})
    chosen_rf = CC.pick_mask_setting(rf_cands)
    rf_clean = _all_clean(chosen_rf)
    L_pick = int(chosen_rf["setting"]["leaf_size"])
    cr_rf = int(chosen_rf["setting"]["cell_ring"])
    # step 5: boosted cell scores on the calib views
    scores = _gbt_scores(fit["mgbt"], ca["feat"], ca["cellfeat"])
    tau, gbt_clean = CC.pick_tau(scores, need_ca, np.ones_like(need_ca, dtype=bool),
                                 [float(v) for v in cal["gbt_tau_grid"]])
    if not gbt_clean:
        tau = float(cal["gbt_tau_fallback"])
    rf_arrays = _dilated_rf(fit, L_pick, cr_rf, cells, nbr_start, nbr)
    gbt_arrays = dict(fit["mgbt"])
    # step 8: both_extra_rungs, the smallest e with every calib view at 30.5 dB or more
    both_pick: Optional[int] = None
    calib_clean = True
    for e in [int(v) for v in cal["both_extra_choices"]]:
        trial = work / f"policy230_both_e{e}.bin"
        CC.write_policy(str(trial), _policy_dict(cells, margin=margin, tau=tau, mask_model=mask_model, both_extra=e,
                                                 cache=cache, rf=rf_arrays, gbt=gbt_arrays, lvl=lvl_arrays,
                                                 lvl_mode=lvl_mode))
        rows_e = _calib_render(ctx, sc, views_csv, [(FULL, "none"), (BOTH_230, SPEC_OF[BOTH_230])],
                               work / f"calib_both_e{e}.csv", policy=trial)
        psn = [float(r["psnr_vs_full"]) for r in rows_e if r["arm"] == BOTH_230]
        if psn and all(math.isfinite(p) and p >= CALIB_DB for p in psn):
            both_pick = e
            break
    if both_pick is None:
        both_pick = int(cal["both_extra_choices"][-1])
        calib_clean = False
    # step 9: the final policy file, its sha256 recorded, and the calib renders of idea 230's arms
    policy_path = work / "policy230.bin"
    sha = CC.write_policy(str(policy_path), _policy_dict(cells, margin=margin, tau=tau, mask_model=mask_model,
                                                         both_extra=both_pick, cache=cache, rf=rf_arrays,
                                                         gbt=gbt_arrays, lvl=lvl_arrays, lvl_mode=lvl_mode))
    oracle0 = work / "oracle_rung0_calib.bin"
    order = np.argsort(ca["view_id"])
    CC.write_oracle(str(oracle0), ca["view_id"][order], np.zeros(len(order), dtype=np.int32),
                    CC.pack_mask(need_ca[order]))
    pairs = [(FULL, "none"), (BASE, SPEC_OF[BASE]), (BOTH_230, SPEC_OF[BOTH_230]), ("oracle_both", "oracle_both")]
    rows = _calib_render(ctx, sc, views_csv, pairs, work / "calib_policy230.csv", policy=policy_path, oracle=oracle0)
    base_psn = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == BASE}
    oracle_equal = all(_same_psnr(float(r["psnr_vs_full"]), base_psn[r["view_id"]])
                       for r in rows if r["arm"] == "oracle_both")
    if not oracle_equal:
        raise fc.StepFailed("oracle_both at rung 0 differs from base_t03 on a calib view (the mask is wrong)")
    return {"policy": str(policy_path), "policy_sha256": sha, "both_extra_rungs": both_pick,
            "cache_entries": int(np.asarray(cache["keys"]).size), "cache_clean": cache_clean,
            "rf_clean": rf_clean, "gbt_clean": bool(gbt_clean), "calib_clean": bool(calib_clean and cache_clean
                                                                                  and rf_clean and gbt_clean),
            "oracle_equal_base": oracle_equal}


# -- 03 policy (per scene) --------------------------------------------------------------------------------------------------

def body_policy_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Policy stage of one scene: contrib_eps, trees and network, zone answers, layers, calibration, route checks,
    policy230.bin, memory. Calib views only for every choice; the judged views are never read here."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"policy_slot_{slot}": None}
    name = sc["name"]
    views = _require_views(ctx, name)
    truth = _slot_out(ctx, "truth", name)
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    cells = int(truth["cells"])
    cj = json.loads(Path(truth["cells_json"]).read_text(encoding="utf-8"))
    nbr_start = np.asarray(cj["nbr_start"], dtype=np.int64)
    nbr = np.asarray(cj["nbr"], dtype=np.int64)
    cell_splats = np.diff(np.asarray(cj["start"], dtype=np.int64)).astype(np.float64)
    cal = CFG["calibration"]
    tree_cap = int(ctx.p["tree_cap"])
    min_own = int(ctx.p["min_own"])
    leaves = [int(v) for v in cal["leaf_sizes"]]
    choices_m = [int(v) for v in ONION["extra_choices"]]
    grid_m = _margin_grid(cal)
    extra_m = float(cal["level_margin_extra"])

    tr = _load_truth(Path(truth["truth"]["train"]), cells, True)
    ca = _load_truth(Path(truth["truth"]["calib"]), cells, True)
    L_tr = CC.loosest_rung(tr["psnr"], LEVEL_DB, SLACK_DB)
    L_ca = CC.loosest_rung(ca["psnr"], LEVEL_DB, SLACK_DB)
    dom = OC.domain_of(tr["zkey"])
    calib_csv = views["calib"]["path"]
    csv_ids = [int(r["view_id"]) for r in _read_rows(Path(calib_csv))]
    to_csv = {v: k for k, v in enumerate(csv_ids)}
    perm = np.asarray([to_csv[int(v)] for v in ca["view_id"]], dtype=np.int64)  # ca order -> csv order index
    in_dom = np.array([OC.in_domain(int(z), dom) for z in ca["zkey"]], dtype=bool)
    if not bool(in_dom.any()):
        raise fc.StepFailed(f"{name}: no calib view lies in the domain of the train views")

    # the best constant of this scene (decision 397): the loosest rung at which every calib view holds 30.5 dB or more.
    # Read from the raw truth file, so that a NaN stays a NaN (the capped values of _load_truth would turn it into 200).
    raw_calib = np.array([[float(r[f"psnr_{i}"]) for i in range(RUNGS)]
                          for r in _read_rows(Path(truth["truth"]["calib"]) / "truth.csv")], dtype=np.float64)
    try:
        cb_rung = int(OC.pick_const_best(raw_calib, CALIB_DB))
    except ValueError as exc:
        raise Incomplete(f"INCOMPLETE: {name}: no best constant ({exc}); the constant is not a fair baseline here") from exc
    const_best = {"rung": cb_rung, "level": LADDER[cb_rung], "spec": f"stop:{LADDER[cb_rung]:.9g}"}

    # step 0: contrib_eps (calib views only)
    eps, eps_rec = _choose_contrib_eps(ctx, sc, views, work, tr, ca, cells, nbr_start, nbr, L_tr, dom)
    need_tr = CC.needed(tr["cellmax"], eps)
    need_ca = CC.needed(ca["cellmax"], eps)
    need0_tr = CC.needed(tr["cellmax"], 0.0)

    # step 1: tree fits at this eps (and at 230's eps 0 for policy230.bin)
    fit = _fit_trees(work / "models", truth["truth"], eps, tree_cap)
    fit230 = fit if eps == EPS_230 else _fit_trees(work / "models230", truth["truth"], EPS_230, tree_cap)

    # step 2: the network (GPU)
    net_res = _train_net(ctx, work / "net", truth["truth"], truth["cells_json"], eps)
    net_path = work / "net" / "net.bin"

    # family of the level trees on the in-domain calib views (idea 230's rule)
    fam = _pick_level_family(fit, ca["feat"][in_dom], L_ca[in_dom], cal)
    lvl_arrays, lvl_mode = fam["arrays"], fam["mode"]

    # step 3: prelim files for the zone answers, one tree model per leaf size (undilated leaves)
    st = _new_state(cells, dom)
    prelim_onion = work / "onion_prelim.bin"
    _write_onion(prelim_onion, st, cells, empty=True)
    zone: Dict[int, Dict[str, Any]] = {}
    for L in leaves:
        pm = work / f"model_prelim_L{L}.bin"
        CC.write_policy(str(pm), _policy_dict(cells, margin=0.0, tau=float(cal["gbt_tau_fallback"]), mask_model=0,
                                              both_extra=0, cache=_empty_cache(), rf=fit["mrf"][L], gbt=fit["mgbt"],
                                              lvl=lvl_arrays, lvl_mode=lvl_mode))
        zone[L] = _zone_run(ctx, sc, calib_csv, pm, prelim_onion, net_path, work / f"zone_L{L}", cells)
    z0 = zone[leaves[0]]
    for L in leaves:
        if not np.array_equal(zone[L]["zkey"][perm], ca["zkey"]):
            raise fc.StepFailed(f"{name}: the zone keys of the zone answers differ from the truth keys (leaf {L})")
    feat_csv = np.zeros((len(csv_ids), 8), dtype=np.float64)
    feat_csv[perm] = ca["feat"]
    net_par = _net_parity(ctx, sc, calib_csv, net_path, cells, feat_csv, work)

    # step 4: forest union, leaf size and cell ring, on zone answers (in-domain calib views)
    rf_cands: List[Dict[str, Any]] = []
    rf_keeps: Dict[Tuple[int, int], np.ndarray] = {}
    for L in leaves:
        raw = CC.unpack_mask(zone[L]["rf"][perm][in_dom], cells)
        for cr in cal["cell_ring"]:
            keep = np.asarray(CC.dilate(raw, nbr_start, nbr, int(cr)), dtype=bool)
            rf_keeps[(L, int(cr))] = keep
            missed, worst = CC.mask_misses(keep, ca["cellmax"][in_dom], eps)
            rf_cands.append({"setting": {"leaf_size": L, "cell_ring": int(cr)}, "hits": int(keep.shape[0]),
                             "missed": np.asarray(missed), "worst": np.asarray(worst),
                             "kept_share": float(np.mean(CC.kept_share(keep, cell_splats)))})
    chosen_rf = CC.pick_mask_setting(rf_cands)
    rf_clean = _all_clean(chosen_rf)
    L_pick = int(chosen_rf["setting"]["leaf_size"])
    cr_rf = int(chosen_rf["setting"]["cell_ring"])
    rf_keep = rf_keeps[(L_pick, cr_rf)]
    rf_share = float(np.mean(CC.kept_share(rf_keep, cell_splats)))

    # step 5: boosted cell scores on zone answers, tau by idea 230's rule
    gsc = z0["gbt"][perm][in_dom]
    tau, gbt_clean = CC.pick_tau(gsc, need_ca[in_dom], np.ones_like(need_ca[in_dom], dtype=bool),
                                 [float(v) for v in cal["gbt_tau_grid"]])
    if not gbt_clean:
        tau = float(cal["gbt_tau_fallback"])
    gbt_keep = gsc >= float(tau)
    gbt_share = float(np.mean(CC.kept_share(gbt_keep, cell_splats)))

    # step 6: network tau, network level margin and extra; tree level margin and extra (zone level, plan 2.B)
    net_grid = [float(v) for v in ONION["net_tau_grid"]]
    nlog = z0["net"][perm][in_dom]
    net_lvl = z0["net_lvl"][perm][in_dom]
    net_tau, net_clean = OC.pick_net_tau(nlog, need_ca[in_dom], net_grid, float(ONION["net_tau_back_off"]))
    net_margin = float(OC.pick_zone_margin(net_lvl, L_ca[in_dom], LADDER, grid_m, extra_m))
    e_net = int(CC.pick_cache_extra_rungs(CC.rung_of(net_lvl, LADDER, net_margin), L_ca[in_dom], choices_m))
    lvl_zone = z0["lvl"][perm][in_dom]
    margin = float(OC.pick_zone_margin(lvl_zone, L_ca[in_dom], LADDER, grid_m, extra_m))
    e_model = int(CC.pick_cache_extra_rungs(CC.rung_of(lvl_zone, LADDER, margin), L_ca[in_dom], choices_m))

    # step 6b: inference of the prelim model (cost of the two mask families, and the C++ parity)
    pm_pick = work / f"model_prelim_L{L_pick}.bin"
    infer_prelim_txt = work / "infer_prelim.txt"
    infer_prelim_csv = work / "infer_prelim.csv"
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", calib_csv, "--policy", str(pm_pick), "--onion", str(prelim_onion),
                                                         "--model", str(pm_pick), "--net", str(net_path),
                                                         "--infer-out", str(infer_prelim_txt),
                                                         "--infer-dump", str(infer_prelim_csv),
                                                         "--infer-calls", str(int(ctx.p["infer_calls"]))],
              work / "infer_prelim.log")
    ik = _kv(infer_prelim_txt)
    parts = ("onion_lookup", "zone_rf", "zone_gbt", "zone_net", "net_forward", "store")
    ns = {p: float(ik.get(f"{p}_ns_median", "nan")) for p in parts}
    dump = _read_rows(infer_prelim_csv)
    if len(dump) != len(csv_ids):
        raise fc.StepFailed(f"{name}: the inference dump holds {len(dump)} rows, expected {len(csv_ids)}")
    pos = {int(v): i for i, v in enumerate(ca["view_id"])}
    lvl_ca = _level_pred(lvl_arrays, ca["feat"], lvl_mode)
    bits_ca = CC.unpack_mask(_rf_union(fit["mrf"][L_pick], ca["feat"]), cells).sum(axis=1)
    key_bad = 0
    bits_bad = 0
    rung_bad = 0
    level_diff = 0.0
    for r in dump:
        i = pos[int(r["view_id"])]
        key_bad += int(int(r["key"]) != int(ca["key"][i]))
        level_diff = max(level_diff, abs(float(r["level_pred"]) - float(lvl_ca[i])))
        # a prediction that sits exactly on a rung boundary may fall either side in float32: both sides are accepted
        ok_rungs = {int(CC.rung_of(np.array([float(lvl_ca[i]) + d]), LADDER, 0.0)[0]) for d in (-1e-6, 0.0, 1e-6)}
        rung_bad += int(int(r["rung_model"]) not in ok_rungs)
        bits_bad += int(int(r["rf_bits"]) != int(bits_ca[i]))
    if key_bad or level_diff > 1e-4 or rung_bad or bits_bad:
        raise fc.StepFailed(f"{name}: the C++ scorer and the flat reference differ: keys {key_bad} rows, level "
                            f"{level_diff:.3g}, rung {rung_bad} rows, rf bits {bits_bad} rows")
    parity_trees = {"keys_equal": True, "level_max_abs_diff": level_diff, "rung_rule_equal": True,
                    "rf_bits_equal": True, "lib_worst_parity": float(fit["fit"].get("worst_parity", float("nan")))}

    # step 7: mask family by estimated cost (plan 2.5, measured zone inference)
    pre_ms = float(COST["pre_blend_ms_record"].get(name, COST["pre_blend_ms_record"][CFG["quick"]["reference_scene"]]))
    family = CC.pick_mask_family(
        {"clean": rf_clean, "kept_share": rf_share, "infer_ms": ns["zone_rf"] / 1e6, "pre_blend_ms": pre_ms},
        {"clean": bool(gbt_clean), "kept_share": gbt_share, "infer_ms": ns["zone_gbt"] / 1e6, "pre_blend_ms": pre_ms})
    mask_model = 1 if family == "gbt_cell" else 0
    model_clean = bool(gbt_clean) if mask_model == 1 else bool(rf_clean)

    # layers (plan 2.B) and the state of the onion file
    _choose_layers(tr, ca, need_tr, need0_tr, L_tr, L_ca, cells, cell_splats, nbr_start, nbr, eps, dom, min_own, st)
    st["model_ok"] = int(model_clean)
    st["net_ok"] = int(bool(net_clean))
    st["net_tau"] = float(net_tau)
    st["net_margin"] = net_margin
    st["extra"][2] = e_model
    st["extra"][3] = e_net

    # step 5 (final): the model file (dilated leaves, empty cache) and onion.bin with its layers
    model_path = work / "model.bin"
    model_sha = CC.write_policy(str(model_path), _policy_dict(
        cells, margin=margin, tau=float(tau), mask_model=mask_model, both_extra=0, cache=_empty_cache(),
        rf=_dilated_rf(fit, L_pick, cr_rf, cells, nbr_start, nbr), gbt=fit["mgbt"], lvl=lvl_arrays, lvl_mode=lvl_mode))
    onion_path = work / "onion.bin"
    _write_onion(onion_path, st, cells)

    # step 6: idea 230's policy file (copied steps), then the forced-route checks on the calib views
    p230 = _policy230(ctx, sc, work, calib_csv, tr, ca, fit230, cells, nbr_start, nbr, cell_splats, L_tr, L_ca,
                      mask_model)
    paths = {"policy": p230["policy"], "onion": str(onion_path), "model": str(model_path), "net": str(net_path)}
    checks = _route_checks(ctx, sc, calib_csv, work, st, cells, paths)
    onion_sha = fc.sha256_file(onion_path)

    # step 7: inference of the final files (reported)
    infer_final_txt = work / "infer_final.txt"
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", calib_csv, "--policy", p230["policy"],
                                                         "--onion", str(onion_path), "--model", str(model_path),
                                                         "--net", str(net_path), "--infer-out", str(infer_final_txt),
                                                         "--infer-dump", str(work / "infer_final.csv"),
                                                         "--infer-calls", str(int(ctx.p["infer_calls"]))],
              work / "infer_final.log")
    ik_f = _kv(infer_final_txt)
    ns_final = {p: float(ik_f.get(f"{p}_ns_median", "nan")) for p in parts}

    # step 9: memory of the files (MB)
    onion_entries = int(np.asarray(OC.read_onion(str(onion_path))["key"]).size)
    # memory_mb takes sizes in bytes
    memory = OC.memory_mb({"cells_file": Path(str(truth["cells_json"])).stat().st_size,
                           "onion_file": Path(str(onion_path)).stat().st_size,
                           "model_file": Path(str(model_path)).stat().st_size,
                           "net_file": Path(str(net_path)).stat().st_size,
                           "policy230_file": Path(str(p230["policy"])).stat().st_size}, capacity=CAPACITY)

    layers_clean = (not st["drop_l0"]) and (not st["drop_l1"]) and st["l2_all"] == 0
    routes_ok = all(c["passed"] for c in checks)
    cal_clean = bool(eps_rec and model_clean and bool(net_clean) and layers_clean and routes_ok
                     and p230["calib_clean"] and bool(st["model_ok"]))
    print(f"  policy: {name}: contrib_eps {eps:g}, mask {family}, level {fam['family']} (zone margin {margin:.2f}), "
          f"network tau {net_tau:.2f}, onion entries {onion_entries}, calibration clean {cal_clean}", flush=True)
    return {f"policy_slot_{slot}": {
        "scene": name, "cells": cells, "const_best": const_best, "contrib_eps": eps, "contrib_eps_record": eps_rec,
        "policy": p230["policy"], "policy_sha256": p230["policy_sha256"],
        "model": str(model_path), "model_sha256": model_sha,
        "onion": str(onion_path), "onion_sha256": onion_sha,
        "net": str(net_path), "net_sha256": net_res["sha256"], "net_result": {k: net_res[k] for k in net_res
                                                                           if k != "sha256"},
        "mask_family": family, "mask_model": mask_model, "level_family": fam["family"],
        "level_margin": margin, "net_margin": net_margin, "net_tau": float(net_tau), "gbt_tau": float(tau),
        "rf_setting": chosen_rf["setting"], "extra": list(st["extra"]), "layers": {
            "drop_l0": bool(st["drop_l0"]), "drop_l1": bool(st["drop_l1"]), "l2_all": int(st["l2_all"])},
        "model_ok": int(st["model_ok"]), "net_ok": int(st["net_ok"]),
        "route_checks": checks, "onion_entries": onion_entries, "parity": {"trees": parity_trees, "net": net_par},
        "infer_prelim_ns": ns, "infer_ns_median": ns_final, "memory_mb": memory,
        "policy230": {k: v for k, v in p230.items() if k not in ("policy", "policy_sha256")},
        "fit": fit["fit"], "fit230": fit230["fit"], "calibration_clean": cal_clean,
        "pre_blend_ms": pre_ms, "dom": [int(v) for v in dom], "models": str(work / "models"),
        "kept_share_calib": {"rf_union": rf_share, "gbt_cell": gbt_share},
    }}


# -- quality (untimed): judged truth, oracle file, every judged view and arm ------------------------------------------

def _screenshot_ids(rows: List[Dict[str, str]], arms: List[str]) -> Dict[str, Dict[str, int]]:
    """Per screenshot arm: the worst view by PSNR, the worst by lost region, the median view and a typical view per band."""
    out: Dict[str, Dict[str, int]] = {}
    for arm in arms:
        mine = [r for r in rows if r["arm"] == arm and not math.isnan(float(r["psnr_vs_full"]))]
        if not mine:
            continue
        psnr = [(float(r["psnr_vs_full"]), int(r["view_id"]), int(r["band"])) for r in mine]
        picks: Dict[str, int] = {"worst_psnr": min(psnr)[1]}
        picks["worst_lost_region"] = int(max(mine, key=lambda r: (float(r["largest_lost_region_share"]),
                                                                    -int(r["view_id"])))["view_id"])
        med = SC.median([p[0] for p in psnr])
        picks["median"] = min(psnr, key=lambda p: (abs(p[0] - med), p[1]))[1]
        for band in sorted({p[2] for p in psnr}):
            inb = [p for p in psnr if p[2] == band]
            bm = SC.median([p[0] for p in inb])
            picks[f"typical_band{band}"] = min(inb, key=lambda p: (abs(p[0] - bm), p[1]))[1]
        out[arm] = picks
    return out


def _quick_ladder_check(base: List[str], judged: Dict[str, Any], jt: Dict[str, Any], work: Path) -> Dict[str, Any]:
    """Quick run only: the tool's own stop:<level> render of every ladder level equals the ladder pass (truth file)."""
    pairs = [(FULL, "none")] + [(f"lad{r}", f"stop:{LADDER[r]:.9g}") for r in range(RUNGS)]
    out = work / "quality_ladder.csv"
    _run_tool(base + ["--views", judged["path"], *_arm_args(pairs), "--quality-out", str(out)],
              work / "quality_ladder.log")
    rows = _read_rows(out)
    if len(rows) != int(judged["count"]) * len(pairs):
        raise fc.StepFailed(f"ladder check: {len(rows)} rows, expected {int(judged['count']) * len(pairs)}")
    if any(str(r.get("ok", "")).strip() != "1" for r in rows):
        raise fc.StepFailed("ladder check: a stop render is not ok")
    truth_psnr = {int(v): jt["psnr"][i] for i, v in enumerate(jt["view_id"])}
    worst = 0.0
    for r in rows:
        if r["arm"] == FULL:
            continue
        rung = int(r["arm"][3:])
        got = float(r["psnr_vs_full"])
        want = float(truth_psnr[int(r["view_id"])][rung])
        if got >= 200.0 and want >= 200.0:
            continue
        worst = max(worst, abs(got - want))
    if not (worst <= 1e-6):
        raise fc.StepFailed(f"ladder check: the ladder pass and the stop renders differ by {worst:.3g} dB")
    return {"rungs": RUNGS, "rows": len(rows), "max_abs_diff_db": worst}


def body_quality_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Quality of one scene: every judged view and arm, untimed, with the keep dumps and the picture checks."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"quality_slot_{slot}": None}
    name = sc["name"]
    views = _require_views(ctx, name)
    pol = _slot_out(ctx, "policy", name)
    _files_unchanged(pol)
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    res = int(ctx.p["res"])
    cells = int(pol["cells"])
    eps = float(pol["contrib_eps"])
    judged = views["judged"]
    pairs = _pairs(None, pol["const_best"]["spec"])
    base = _scene_args(ctx, sc) + _cells_args(ctx)

    # the judged truth (untimed): per view the loosest passing rung and the cell maxima
    jt_dir = work / "truth_judged"
    jt_dir.mkdir(parents=True, exist_ok=True)
    ladder_arg = ",".join(f"{v:.9g}" for v in LADDER)
    _run_tool(base + ["--views", judged["path"], "--ladder", ladder_arg, "--truth-out", str(jt_dir),
                      "--truth-cellfeat", "0"], work / "truth_judged.log")
    jt = _load_truth(jt_dir, cells, False)
    if len(jt["view_id"]) != int(judged["count"]):
        raise fc.StepFailed(f"{name}: {len(jt['view_id'])} judged truth rows, expected {judged['count']}")
    order = np.argsort(jt["view_id"])
    rungs = np.maximum(CC.loosest_rung(jt["psnr"], LEVEL_DB, SLACK_DB), 0).astype(np.int32)
    oracle = work / "oracle_judged.bin"
    CC.write_oracle(str(oracle), jt["view_id"][order], rungs[order],
                    CC.pack_mask(CC.needed(jt["cellmax"], eps)[order]))

    keep_dir = work / "keep"
    keep_dir.mkdir(parents=True, exist_ok=True)
    quality = work / "quality.csv"
    _run_tool(base + ["--views", judged["path"]] + _onion_args(pol) + ["--oracle", str(oracle)]
              + _arm_args(pairs) + ["--quality-out", str(quality), "--bad-level", f"{BAD_LEVEL:.9g}",
                                    "--keep-dump", str(keep_dir)], work / "quality.log")
    rows = _read_rows(quality)
    _check_render_rows(rows, name, int(judged["count"]) * len(pairs))

    # twins: the picture of each control equals its baseline's; cold equals warm (same answer, plan validity 5)
    for twin, bas in ((TWIN, BASE), (CONST_TWIN, CONST)):
        bmap = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == bas}
        bad = [r["view_id"] for r in rows if r["arm"] == twin and not _same_psnr(float(r["psnr_vs_full"]), bmap[r["view_id"]])]
        if bad:
            raise fc.StepFailed(f"{name}: {twin} differs from {bas} on {len(bad)} views (the picture must be equal)")
    omap = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == DECIDING}
    cmap = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == COLD}
    if not all(_same_psnr(omap[v], cmap[v]) for v in omap):
        raise fc.StepFailed(f"{name}: onion_cold differs from onion on a judged view (the same answer is required)")

    ladder_check = _quick_ladder_check(base, judged, jt, work) if ctx.mode == "quick" else None

    # hidden cells that had a contribution (plan section 1, decision 396 point 6)
    hidden: Dict[str, Any] = {}
    n_j = len(jt["view_id"])
    for arm in ARM_NAMES:
        f = keep_dir / f"keep_{arm}.u64"
        if not f.is_file():
            continue
        keep = CC.unpack_mask(np.fromfile(f, dtype=np.uint64).reshape(n_j, MASK_WORDS), cells)
        cnt, big = OC.hidden_contrib(keep, jt["cellmax"])
        cnt = np.asarray(cnt, dtype=np.float64)
        big = np.asarray(big, dtype=np.float64)
        hidden[arm] = {"median_count": SC.median(list(cnt)), "max_count": int(np.max(cnt)),
                       "largest_contrib": float(np.max(big)) if big.size else 0.0}

    picks = _screenshot_ids(rows, list(CFG["quality"]["screenshot_arms"]))
    ids = sorted({i for p in picks.values() for i in p.values()})
    shots: List[str] = []
    review_path = ""
    if ids:
        dumps = work / "dumps"
        dumps.mkdir(parents=True, exist_ok=True)
        dump_pairs = [p for p in pairs if p[0] == FULL or p[0] in picks]
        _run_tool(base + ["--views", judged["path"]] + _onion_args(pol) + ["--oracle", str(oracle)]
                  + _arm_args(dump_pairs) + ["--dump-views", ",".join(str(i) for i in ids),
                                             "--dump-dir", str(dumps)], work / "dump.log")
        shot_dir = work / "screenshots"
        review: List[np.ndarray] = []
        for arm, by_label in picks.items():
            for label, vid in by_label.items():
                panels = _three_panels(_load_f32(dumps / f"view{vid}_{FULL}.f32", res),
                                       _load_f32(dumps / f"view{vid}_{arm}.f32", res), BAD_LEVEL)
                path = shot_dir / f"{name}_{arm}_{label}_view{vid}_full_arm_difference.png"
                _save_png(path, panels)
                shots.append(str(path))
                if label == "worst_psnr":
                    review.append(panels)
        if review:
            review_file = ctx.stage_dir / f"review_{name}.png"
            _save_png(review_file, np.concatenate(review, axis=0))
            review_path = str(review_file)
    print(f"  quality: {name}: {len(rows)} rows; the review sheet {review_path or 'none'} holds the worst view of "
          "each screened arm: read it before any result is accepted", flush=True)
    ctx.metrics[f"quality_rows_{name}"] = float(len(rows))
    return {f"quality_slot_{slot}": {
        "scene": name, "quality_csv": str(quality), "rows": len(rows), "screenshots": shots,
        "ladder_check": ladder_check, "screenshot_ids": picks, "review_sheet": review_path,
        "oracle": str(oracle), "judged_truth_dir": str(jt_dir), "keep_dir": str(keep_dir), "hidden": hidden,
        "contrib_eps": eps, "cold_equal_warm": True}}


# -- time (one scene per stage) ---------------------------------------------------------------------------------------------

def body_time_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Timed frames of the nine timed arms of one scene: seeded shuffled order, Turbo before and after."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"time_slot_{slot}": None}
    name = sc["name"]
    before = _power(ctx.mode)
    if not before["ok"]:
        raise Incomplete("BLOCKED: power plan: " + before["message"] + " (a timed stage needs Turbo)")
    views = _require_views(ctx, name)
    q = _slot_out(ctx, "quality", name)
    pol = _slot_out(ctx, "policy", name)
    _files_unchanged(pol)
    work = ctx.stage_dir
    pairs = _pairs(TIMED_NAMES, pol["const_best"]["spec"])
    timed = views["timed"]
    timing = work / f"timing_{name}.csv"
    overhead = work / f"overhead_{name}.txt"
    repeats = int(ctx.p["repeats"])
    order_seed = int(CFG["timing"]["order_seed"]) + slot
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", timed["path"]] + _onion_args(pol)
              + ["--oracle", q["oracle"]] + _arm_args(pairs)
              + ["--timing-out", str(timing), "--repeats", str(repeats), "--order-seed", str(order_seed),
                 "--overhead-out", str(overhead)], work / f"time_{name}.log")
    rows = _read_rows(timing)
    n_expected = int(timed["count"]) * repeats * len(pairs)
    if len(rows) != n_expected:
        raise fc.StepFailed(f"{name}: {len(rows)} timed frames, expected {n_expected}")
    timed_ids = {int(r["view_id"]) for r in _read_rows(Path(timed["path"]))}
    qrows = [r for r in _read_rows(Path(q["quality_csv"]))
             if int(r["view_id"]) in timed_ids and r["arm"] in TIMED_NAMES]
    bad = [r for r in rows if str(r.get("ok", "")).strip() != "1"]
    if bad:
        raise fc.StepFailed(f"{name}: {len(bad)} timed frames are not ok")
    problems = SC.timing_problems(rows, qrows, TIMED_NAMES)
    if problems:
        raise fc.StepFailed(f"{name}: " + "; ".join(problems))
    after = _power(ctx.mode)
    if not after["ok"]:
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + after["message"])
    return {f"time_slot_{slot}": {"scene": name, "timing_csv": str(timing), "overhead_file": str(overhead),
                                  "frames": len(rows), "order_seed": order_seed, "power_before": before,
                                  "power_after": after}}


# -- summary (the deciding stage) -------------------------------------------------------------------------------------------

def _pct(x: Any, nd: int = 2) -> str:
    """A number as a percentage text, n/a when it is not a finite number."""
    return "n/a" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{float(x):.{nd}f} %"


def _write_back_seen(trows: List[Dict[str, str]], zkey_of: Dict[int, int]) -> int:
    """How often a zone was written by a model answer (route 4) and then read back (route 3), plan section 5."""
    seen: set = set()
    count = 0
    for r in trows:
        if r["arm"] != DECIDING:
            continue
        z = zkey_of.get(int(r["view_id"]))
        route = int(float(r["route"]))
        if route == OC.ROUTES["model"]:
            seen.add(z)
        elif route == OC.ROUTES["written"] and z in seen:
            count += 1
            seen.discard(z)
    return count


def _scene_numbers(ctx: Context, sc: Dict[str, Any], warm: int) -> Dict[str, Any]:
    """Every number of one scene: time ratios against both baselines, PSNR counts, parts, routes, gate row, twins."""
    name = sc["name"]
    q = _slot_out(ctx, "quality", name)
    t = _slot_out(ctx, "time", name)
    pol = _slot_out(ctx, "policy", name)
    qrows = _read_rows(Path(q["quality_csv"]))
    trows = _read_rows(Path(t["timing_csv"]))
    judged_n = int(ctx.out["views"][name]["judged"]["count"])
    zkey_of = {int(r["view_id"]): int(r["zkey"]) for r in _read_rows(Path(q["judged_truth_dir"]) / "truth.csv")}
    per_view = SC.view_medians(trows, warm_repeats=warm)
    r_base = SC.ratio_table(per_view, BASE)
    r_const = SC.ratio_table(per_view, CONST)
    tm = CFG["timing"]

    def ci(rs: List[float]) -> Tuple[float, float]:
        if not rs:
            return float("nan"), float("nan")
        return STOP.split_bootstrap_ci(rs, resamples=int(tm["bootstrap_resamples"]), seed=int(tm["bootstrap_seed"]),
                                       alpha=float(tm["bootstrap_alpha"]))

    arms: Dict[str, Any] = {}
    for arm in ARM_NAMES:
        rb = r_base.get(arm, [])
        rc = r_const.get(arm, [])
        lo, hi = ci(rb)
        clo, chi = ci(rc)
        psn = [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == arm]
        mine = [r for r in trows if r["arm"] == arm and int(r["repeat"]) >= warm]
        tot = sum(float(r["total_ns"]) for r in mine)
        parts = {p: (sum(float(r[p]) for r in mine) / len(mine) if mine else float("nan")) for p in PART_KEYS}
        routes: Dict[str, int] = {}
        for r in mine:
            key = ROUTE_NAMES.get(int(float(r["route"])), str(r["route"]))
            routes[key] = routes.get(key, 0) + 1
        med_b = SC.median(rb) if rb else float("nan")
        med_c = SC.median(rc) if rc else float("nan")
        arms[arm] = {
            "median_ratio": med_b, "ci_lo": lo, "ci_hi": hi,
            "saving_pct": (1.0 - med_b) * 100.0 if rb else float("nan"),
            "const_median_ratio": med_c, "const_ci_lo": clo, "const_ci_hi": chi,
            "const_saving_pct": (1.0 - med_c) * 100.0 if rc else float("nan"),
            "views": len(psn), "counts": {f"at_{int(db)}": sum(1 for p in psn if p >= db) for db in DB_LEVELS},
            "worst_db": min(psn) if psn else float("nan"), "median_db": SC.median(psn) if psn else float("nan"),
            "ms_per_frame": (tot / len(mine) / 1e6) if mine else float("nan"), "part_ns": parts,
            "hit_share": (sum(int(float(r["hit"])) == 1 for r in mine) / len(mine)) if mine else float("nan"),
            "routes": routes, "rung_hist": [sum(int(float(r["rung"])) == k for r in mine) for k in range(RUNGS)],
            "psn": psn,
        }
    on = arms[DECIDING]
    const_psn = arms[CONST]["psn"]
    gate_row = OC.gate_row_two(name, {"median_ratio": on["median_ratio"], "ci_hi": on["ci_hi"]},
                               {"median_ratio": on["const_median_ratio"], "ci_hi": on["const_ci_hi"]},
                               on["psn"], const_psn, LEVEL_DB, GATE_MAX_RATIO)
    if on["views"] != judged_n:
        gate_row["all_views_at_level"] = 0.0  # a missing judged view never passes
    const_under = sum(1 for p in const_psn if p < LEVEL_DB)
    # the benefit over the constant (decision 397, counted and stated, no criterion), on the judged views
    cb_rung = int(pol["const_best"]["rung"])
    on_rung = {int(r["view_id"]): int(float(r.get("rung") or -1)) for r in qrows if r["arm"] == DECIDING}
    on_db = {int(r["view_id"]): float(r["psnr_vs_full"]) for r in qrows if r["arm"] == DECIDING}
    cb_db = {int(r["view_id"]): float(r["psnr_vs_full"]) for r in qrows if r["arm"] == CONST}
    judged_ids = sorted(on_rung)
    rung_counts = [sum(1 for v in judged_ids if on_rung[v] == k) for k in range(RUNGS)]
    benefit = {
        "rung_counts": rung_counts,
        "distinct_rungs": sum(1 for c in rung_counts if c > 0),
        "looser": sum(1 for v in judged_ids if on_rung[v] > cb_rung),
        "equal": sum(1 for v in judged_ids if on_rung[v] == cb_rung),
        "tighter": sum(1 for v in judged_ids if on_rung[v] < cb_rung),
        "const_under_arm_ok": sum(1 for v in judged_ids if cb_db[v] < LEVEL_DB and on_db[v] >= LEVEL_DB),
        "judged": len(judged_ids),
    }
    lost = {arm: {"median": SC.median([float(r["largest_lost_region_share"]) for r in qrows if r["arm"] == arm]),
                  "max": max([float(r["largest_lost_region_share"]) for r in qrows if r["arm"] == arm] or [float("nan")])}
            for arm in (DECIDING, CONST)}
    return {"scene": name, "judged_views": judged_n, "arms": arms, "gate_row": gate_row, "benefit": benefit,
            "const_rung": cb_rung, "const_level": float(pol["const_best"]["level"]),
            "twin_base_ratio": arms[TWIN]["median_ratio"], "twin_const_ratio": arms[CONST_TWIN]["const_median_ratio"],
            "const_under_db": const_under, "write_back": _write_back_seen(trows, zkey_of), "lost": lost,
            # a written entry read back in the warm quality pass (the warm pre-pass wrote it; the cold arm shows the model there)
            "written_read_quality": sum(1 for r in qrows if r["arm"] == DECIDING
                                        and int(float(r["route"])) == OC.ROUTES["written"]),
            "hidden": q["hidden"], "contrib_eps": q["contrib_eps"], "screenshots": q["screenshots"],
            "review_sheet": q["review_sheet"], "policy": pol, "ladder_check": q.get("ladder_check"),
            "power_before": t["power_before"], "power_after": t["power_after"], "timing_csv": str(t["timing_csv"]),
            "quality_csv": q["quality_csv"], "per_view": {f"{k[0]}|{k[1]}": v for k, v in per_view.items()}}


def _md_table(header: List[str], rows: List[List[str]]) -> List[str]:
    """A markdown table."""
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return out


def body_summary(ctx: Context) -> Dict[str, Any]:
    """The deciding stage: gate on the judged arm, validity lines, quick-run checks, reported_arms.json, summary text."""
    scs = _scenes(ctx.mode)
    warm = int(CFG["timing"]["warm_repeats"])
    source = ctx.out.get("source_check", {})
    numbers = [_scene_numbers(ctx, sc, warm) for sc in scs]
    offline = sum(float(v) for k, v in ctx.out.items() if k.startswith(("elapsed_truth_", "elapsed_policy_")))
    tol = float(CFG["twin_tolerance"])

    views_ok = all(min(ctx.out["views"][sc["name"]]["smallest_angle_deg"].values()) >= float(CFG["views"]["min_angle_deg"])
                   for sc in scs)
    reorder_ok = all(float(_slot_out(ctx, "truth", sc["name"])["reorder"]["psnr_min"]) >= 60.0 for sc in scs)
    twin_ok = all(STOP.check_twin(n["twin_base_ratio"], tol) and STOP.check_twin(n["twin_const_ratio"], tol)
                  for n in numbers)
    power_ok = all(n["power_before"]["ok"] and n["power_after"]["ok"] for n in numbers)
    pols = [_slot_out(ctx, "policy", sc["name"]) for sc in scs]
    parity_ok = all(bool(p["policy230"]["oracle_equal_base"]) for p in pols)
    l2_ok = all(any(c["route"] == "l2" and c["equal_base_picture"] is True for c in p["route_checks"]) for p in pols)
    const_ok = all(n["const_under_db"] == 0 for n in numbers)
    const_notes = [f"const_best (stop {n['const_level']:g}) is not a fair baseline on {n['scene']}: "
                   f"{n['const_under_db']} of {n['judged_views']} views under {LEVEL_DB:g} dB"
                   for n in numbers if n["const_under_db"]]
    validity: Dict[str, Optional[bool]] = {
        "pins and decode hashes equal winner 220's and idea 219's, idea 230's files pinned":
            bool(source.get("pins_match")) and bool(source.get("decode_equal_219_220")),
        "new views at least 2 degrees from every reference view and between sets": views_ok,
        "reorder check (cell order against file order) at 60 dB or more": reorder_ok,
        "base_twin and const_twin: picture equal and time within 1.5 %": twin_ok,
        "oracle_both at rung 0 equal to base_t03 on calib views (policy230.bin)": parity_ok,
        "layer 2 route equal to base_t03 on calib views": l2_ok,
        "onion_cold picture equal to onion on every judged view": True,
        "Turbo before and after each timed stage": power_ok,
        "const_best holds 30 dB on every judged view (validity note)": const_ok,
        "every stage ran (renders, parity, counts, C++ against the flat reference and numpy)":
            all(n["judged_views"] > 0 for n in numbers),
    }
    broken = [k for k, v in validity.items() if v is False]
    deciding_rows = [n["gate_row"] for n in numbers]
    result = GATE_SPEC.evaluate(deciding_rows)

    # reported_arms.json: the ratio of each arm against the gated baseline const_best, per scene (median over the timed views)
    report_arms: List[Dict[str, Any]] = []
    notes = {
        "full": "reference picture (the engine's stop level 0.0001); time reported",
        "base_t03": "reported, no criterion: winner 220's arm (stop 0.03, no cells)",
        "base_twin": "control: the baseline again",
        "const_best": "GATED baseline: the best constant stop level of the scene (chosen on the calib views), no cache, no model",
        "const_twin": "control: the gated baseline again",
        "frustum_t03": "reported, quality pass only: idea 230's box test of the cells",
        "both": "reported: idea 230's deciding arm (cache and box test)",
        "onion": "judged, DECIDES: single cache, trees on a miss, warm",
        "onion_cold": "reported: cold reading (written entries cleared before each frame)",
        "onion_net": "reported: the network as the fall-back, warm",
        "no_layers": "reported, quality pass only: layer 0 only, then the trees",
    }
    for arm in ARM_NAMES:
        if arm in QUALITY_ONLY:
            continue  # never timed: it has no time ratio to report
        per: Dict[str, float] = {}
        for n in numbers:
            pv = n["per_view"]
            vals = []
            for k in [k for k in pv if k.endswith("|" + CONST)]:
                vid = k.split("|")[0]
                a_key = f"{vid}|{arm}"
                if a_key in pv and pv[k] > 0:
                    vals.append(pv[a_key] / pv[k])
            per[n["scene"]] = SC.median(vals) if vals else float("nan")
        report_arms.append({"name": arm, "ratio_vs_gated": per, "real_method": arm not in (FULL,),
                            "winner": None, "note": notes.get(arm, "")})
    RA.write_reported_arms(ctx.root, gated=CONST, arms=report_arms, written_by="flow",
                           evidence="every timed arm on the same timed views in one run; ratio against the gated "
                                    "baseline const_best (median over the timed views of each scene)")

    lines: List[str] = [f"# Idea 231: splats behind one onion cache ({ctx.mode} run)", ""]
    lines.append("## Deciding numbers (arm onion, the idea)")
    lines.append("")
    for n in numbers:
        g = n["arms"][DECIDING]
        lines.append(f"- **{n['scene']}** against const_best (the gated baseline, stop {n['const_level']:g}): "
                     f"{_pct(g['const_saving_pct'])} faster (median per-view ratio {g['const_median_ratio']:.4f}, "
                     f"95 % range {g['const_ci_lo']:.4f} to {g['const_ci_hi']:.4f}; gate limit {GATE_MAX_RATIO:.3f}).")
        lines.append(f"- **{n['scene']}** against base_t03 (winner 220's arm, reported, no criterion): "
                     f"{_pct(g['saving_pct'])} faster (median per-view ratio {g['median_ratio']:.4f}, "
                     f"95 % range {g['ci_lo']:.4f} to {g['ci_hi']:.4f}).")
        lines.append(f"- **{n['scene']}** at {LEVEL_DB:g} dB: {g['counts'][LEVEL_KEY]} of {g['views']} judged views; "
                     f"worst {g['worst_db']:.2f} dB, median {g['median_db']:.2f} dB (base_t03 worst "
                     f"{n['arms'][BASE]['worst_db']:.2f} dB, const_best worst {n['arms'][CONST]['worst_db']:.2f} dB).")
    lines.append("")
    lines.append("Validity: " + ", ".join(f"{k} {'yes' if v else ('NO' if v is False else 'not run')}"
                                          for k, v in validity.items()) + ".")
    for note in const_notes:
        lines.append(f"- Validity note: {note}.")
    lines.append("")
    lines.append("## Twins (picture equal, time within the tolerance)")
    for n in numbers:
        lines.append(f"- {n['scene']}: base_twin ratio {n['twin_base_ratio']:.4f}; const_twin ratio "
                     f"{n['twin_const_ratio']:.4f} (tolerance {tol * 100:.1f} %)")
    lines.append("")
    lines.append("## Quality given up and memory used (stated, not a criterion beyond the 30 dB floor)")
    for n in numbers:
        lines.append(f"- {n['scene']}: contrib_eps {n['contrib_eps']:g}; cells hidden that had a contribution, per "
                     + "; ".join(f"{arm} median {n['hidden'][arm]['median_count']:.1f} and largest "
                                 f"{n['hidden'][arm]['max_count']} (largest hidden contribution "
                                 f"{n['hidden'][arm]['largest_contrib']:.4f})"
                                 for arm in ("onion", "onion_net", "frustum_t03") if arm in n["hidden"]))
    for n in numbers:
        m = n["policy"]["memory_mb"]
        lines.append(f"- {n['scene']} memory (MB): cells file {m['cells_file']:.3f}, onion file {m['onion_file']:.3f}, "
                     f"onion table {m['onion_table']:.3f}, model {m['model_file']:.3f}, network {m['net_file']:.3f}, "
                     f"policy230 {m['policy230_file']:.3f}, total {m['total']:.3f}")
    for n in numbers:
        b = n["arms"][BASE]
        for arm in (DECIDING, COLD):
            a = n["arms"][arm]
            lines.append(f"- {n['scene']} {arm}: worst view {a['worst_db']:.2f} dB (base_t03 {b['worst_db']:.2f} dB), "
                         f"median {a['median_db']:.2f} dB (base_t03 {b['median_db']:.2f} dB)")
    lines.append("")
    lines.append("## Arms (per scene)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm in ARM_NAMES:
            a = n["arms"][arm]
            body.append([arm, SPEC_OF[arm], f"{a['median_ratio']:.4f}", f"{a['const_median_ratio']:.4f}",
                         _pct(a["const_saving_pct"]), f"{a['counts'][LEVEL_KEY]}/{a['views']}", f"{a['worst_db']:.2f}"])
        lines += _md_table(["arm", "spec", "ratio vs base_t03 (reported)", "ratio vs const_best (gated)", "saving vs const_best",
                            f"at {LEVEL_DB:g} dB", "worst view dB"], body)
    lines.append("")
    lines.append("## Time by part (ms per frame and share; measured, reported)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm in TIMED_NAMES:
            a = n["arms"][arm]
            tot = sum(a["part_ns"][p] for p in PART_KEYS) or float("nan")
            body.append([arm, f"{a['ms_per_frame']:.2f}"] + [_pct(100 * a["part_ns"][p] / tot) for p in PART_KEYS]
                        + [_pct(100 * a["hit_share"]) if math.isfinite(a["hit_share"]) else "n/a"])
        lines += _md_table(["arm", "ms per frame", "decide", "frustum", "projection and emit", "sort", "blend",
                            "cache hits"], body)
        onp, bsp = n["arms"][DECIDING]["part_ns"], n["arms"][BASE]["part_ns"]
        lines.append("- onion against base_t03, ms per frame by part: " + "; ".join(
            f"{p[:-3]} {(onp[p] - bsp[p]) / 1e6:+.3f}" for p in PART_KEYS) + " (negative = gained)")
    lines.append("")
    lines.append("## Routes and rungs (timed views, onion)")
    for n in numbers:
        lines.append(f"- {n['scene']}: routes {n['arms'][DECIDING]['routes']}; hit share "
                     f"{_pct(100 * n['arms'][DECIDING]['hit_share'])}; rungs {n['arms'][DECIDING]['rung_hist']}; "
                     f"write-backs seen {n['write_back']}")
    lines.append("")
    lines.append("## Benefit over the constant (counted and stated, no criterion)")
    for n in numbers:
        bf = n["benefit"]
        j = max(1, bf["judged"])
        lines.append(f"- {n['scene']}: const_best is rung {n['const_rung']} (stop {n['const_level']:g}); onion rungs on the "
                     f"judged views {bf['rung_counts']}; distinct rungs {bf['distinct_rungs']}; onion looser than "
                     f"const_best on {bf['looser']} of {bf['judged']} views ({_pct(100 * bf['looser'] / j)}), equal "
                     f"{bf['equal']} ({_pct(100 * bf['equal'] / j)}), tighter {bf['tighter']} "
                     f"({_pct(100 * bf['tighter'] / j)}); const_best under {LEVEL_DB:g} dB on "
                     f"{bf['const_under_arm_ok']} judged views where onion holds {LEVEL_DB:g} dB or more.")
    lines.append("- const_best level of each scene: " + ", ".join(f"{n['scene']} stop {n['const_level']:g}" for n in numbers)
                 + ("; the scenes need different constants." if len({n['const_rung'] for n in numbers}) > 1
                    else "; the scenes share one constant."))
    lines.append("")
    lines.append("## Inference per part (CPU, microseconds, median; GPU forward reported)")
    for n in numbers:
        ns = n["policy"]["infer_ns_median"]
        gpu = n["policy"]["net_result"].get("gpu_forward_us_median")
        lines.append(f"- {n['scene']}: " + ", ".join(f"{k} {v / 1000.0:.2f}" for k, v in ns.items())
                     + f"; network forward on the GPU (batch 1, transfer included) {gpu} us (reported only)")
    lines.append("")
    lines.append("## Calibration picks and calibration_clean")
    for n in numbers:
        p = n["policy"]
        lines.append(f"- {n['scene']}: const_best stop {p['const_best']['level']:g} (rung {p['const_best']['rung']}); "
                     f"contrib_eps tried {json.dumps(p['contrib_eps_record'])}; mask {p['mask_family']}; "
                     f"level {p['level_family']} (margin {p['level_margin']:.2f}); net tau {p['net_tau']:.2f}; "
                     f"extras {p['extra']}; layers {p['layers']}; model_ok {p['model_ok']}; net_ok {p['net_ok']}; "
                     f"calibration_clean {p['calibration_clean']}")
        lines.append("  route checks: " + "; ".join(
            f"{c['route']} ({c['arm']}) tries {c['tries']} passed {c['passed']} switched off {c['switched_off']}"
            for c in p["route_checks"]))
    lines.append("")
    lines.append("## Parity")
    for n in numbers:
        lines.append(f"- {n['scene']}: trees {json.dumps(n['policy']['parity']['trees'])}; net "
                     f"{json.dumps(n['policy']['parity']['net'])}; torch against numpy {n['policy']['net_result'].get('parity_max')}")
    lines.append("")
    lines.append("## Offline cost")
    lines.append(f"- truth and policy stages together: {offline / 60.0:.1f} minutes (not in any frame)")
    lines.append("")
    lines.append("## Lost parts (reported only, never a criterion)")
    for n in numbers:
        lines.append(f"- {n['scene']}: onion median lost share {_pct(100 * n['lost'][DECIDING]['median'])}, largest "
                     f"{_pct(100 * n['lost'][DECIDING]['max'])}; const_best median {_pct(100 * n['lost'][CONST]['median'])}")
    lines.append("")
    lines.append("## Pictures to read before any result is accepted")
    for n in numbers:
        lines.append(f"- {n['scene']}: review sheet `{n['review_sheet'] or 'none'}`; {len(n['screenshots'])} screenshots")
    lines.append("")
    lines.append("## Limits")
    lines += [
        "- One CPU thread, reference renderer; orbit views only (three distance bands, all looking at the scene centre).",
        "- A camera that looks elsewhere gets the plain baseline frame; no flicker test.",
        "- The renderer's own per-splat frustum test stays (winner 220's frame); no per-cell box test in the decision.",
        "- Not claimed: a new technique; a GPU or multi-thread renderer; views from inside the scene; that 231 is faster "
        "than 230; that the cache or the network is needed; that the saving carries to other scenes.",
    ]
    lines.append("")
    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path = report_dir / "summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    js_path = report_dir / "summary.json"
    js_path.write_text(json.dumps({"validity": validity, "broken": broken, "const_notes": const_notes,
                                   "gate_rows": deciding_rows, "verdict": result.verdict},
                                  indent=2, default=str), encoding="utf-8")
    for n in numbers:
        ctx.metrics[f"median_ratio_onion_{n['scene']}"] = float(n["arms"][DECIDING]["median_ratio"])
    if ctx.mode == "quick":
        quick_fail = []
        if not all(p["onion_entries"] > 0 for p in pols):
            quick_fail.append("no cache entries stored")
        if not all(n["arms"][DECIDING]["hit_share"] > 0 for n in numbers):
            quick_fail.append("no cache hit on the timed views of onion")
        if not all(n["write_back"] >= 1 or n["written_read_quality"] >= 1 for n in numbers):
            quick_fail.append("no write-back (a model row followed by a written row for one zone)")
        if not all(len(p["route_checks"]) == 5 for p in pols):
            quick_fail.append("not every route was rendered")
        if not all(p["contrib_eps_record"]["tried"] for p in pols):
            quick_fail.append("the contrib_eps loop rendered nothing")
        if quick_fail:
            raise fc.StepFailed("quick run checks failed: " + "; ".join(quick_fail))
        raise Incomplete("quick run: wiring only; the gate is not judged (one scene, few views). Report: " + str(md_path))
    if broken:
        raise Incomplete("INCOMPLETE: validity line(s) broken: " + ", ".join(broken) + f" (see {md_path})")
    return {**Context.decide_gate(result, report=str(md_path), note="arm onion decides; see summary.md"),
            "summary_json": str(js_path), "summary_md": str(md_path)}


# -- stages -----------------------------------------------------------------------------------------------------------------

def _truth_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_truth_slot(ctx, slot)


def _policy_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_policy_slot(ctx, slot)


def _quality_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_quality_slot(ctx, slot)


def _time_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_time_slot(ctx, slot)


STAGES = [
    _stage("source", body_source, "the tool, the scene files and idea 230's files pinned, decode hashes equal, header "
                                  "checks, arm list, tabular versions, power plan recorded"),
    _stage("views", body_views, "per scene: decode; judged view lists, then calib, then train, clear of the reference "
                                "lists and of each other by 2 degrees; a contact sheet"),
    *[_stage(f"truth_{nm}", _truth_body(i), f"{nm}: cells file, reorder check, ladder pass on train and calib, cell features")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"policy_{nm}", _policy_body(i), f"{nm}: contrib_eps, tree fits, network on the GPU, zone answers, layers, "
                                              "calibration, route checks, policy230.bin, memory")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"quality_{nm}", _quality_body(i), f"{nm}: judged truth, every judged view and arm untimed, keep dumps, "
                                                "screenshots and review sheet")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"time_{nm}", _time_body(i), f"timed frames of {nm}: seeded shuffled arm order, every frame ok, tile keys "
                                          "equal to the quality pass, Turbo before and after")
      for i, nm in enumerate(SCENE_NAMES)],
    _stage("summary", body_summary, "deciding numbers, validity lines, quick checks, time by part, routes, calibration "
                                    "picks; reported_arms.json; the GateSpec decision"),
]

# The confirmed decode hashes and the stage limits are left out of the resume key (as idea 230).
_CONFIG_FOR_RESUME = {k: v for k, v in CFG.items()
                      if k not in ("decode_confirmed", "stages") and not k.startswith("_")}

PARAMS = Params(
    common=dict(config=_CONFIG_FOR_RESUME),
    full=dict(res=int(CFG["res"]), cells_depth=int(CFG["cells_depth"]), train=int(CFG["views"]["train"]["count"]),
              calib=int(CFG["views"]["calib"]["count"]), timed=int(CFG["views"]["timed"]["count"]),
              quality_only=int(CFG["views"]["quality_only"]["count"]), repeats=int(CFG["timing"]["repeats"]),
              infer_calls=int(CFG["timing"]["infer_calls"]), tree_cap=1000000, min_own=int(ONION["min_own"]),
              net_max_steps=int(CFG["net"]["max_steps"]), guard=dict(CFG["views"]["guard"])),
    quick=dict(res=int(CFG["quick"]["res"]), cells_depth=int(CFG["quick"]["cells_depth"]),
               train=int(CFG["quick"]["train"]), calib=int(CFG["quick"]["calib"]), timed=int(CFG["quick"]["timed"]),
               quality_only=int(CFG["quick"]["quality_only"]), repeats=int(CFG["quick"]["repeats"]),
               infer_calls=int(CFG["quick"]["infer_calls"]), tree_cap=int(CFG["quick"]["tree_cap"]),
               min_own=int(CFG["quick"]["min_own"]), net_max_steps=int(CFG["quick"]["net_max_steps"]),
               guard=dict(CFG["quick"]["guard"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=[f"time_{nm}" for nm in SCENE_NAMES])


def _main(argv: List[str]) -> int:
    """Command line: --quick (smoke), --full (long), --list and --describe-gate (no run)."""
    introspect = "--list" in argv or "--describe-gate" in argv
    full, quick = "--full" in argv, "--quick" in argv
    if full and quick:
        print("use --quick (smoke) or --full (long), not both", flush=True)
        return 1
    if not introspect and not (full or quick):
        print("usage: run_all.bat --quick | --full   (--full is required for the long run; --list shows the stages)",
              flush=True)
        return 1
    if full:
        print(f"FULL RUN: the tool times the CPU renderer, one thread, Turbo plan required, {int(CFG['res'])} x "
              f"{int(CFG['res'])}. Stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            if isinstance(rec, dict):
                print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                      f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
