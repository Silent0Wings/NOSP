"""Idea 236 -- winner 231's onion models timed inside a frame, and a write-back read on a second visit (CPU renderer).

Plan: .ignore/implementation/plan_236_onion_models_in_frame.md (sections 2.1 to 2.4, 3.4, 5 and 6, and the paragraph
"In force" at its end). A CHECK of winner 231 (decision 404). It does not graduate and changes nothing in winner 231.
Nothing is trained, fitted or re-chosen: the parent's stored files are read, pinned and reused.

Stages (the engine numbers the output folders):
  source          pins (this idea's tool, winner 231's sources and scripts, scene files), winner 231's MANIFEST, the
                  parent's state.json and every reused file (sha256 as recorded there)
  miss_files      per scene: the onion file without its entries (onion_miss.bin); validity lines 8 and 9
  quality_S       per scene: the cells file, the quality pass of all ten arms (untimed), the replay of winner 231's
                  rows, the twins, the pictures of the screened arms
  time_S          per scene: the timed frames (seeded shuffled order), Turbo before and after, route and tile checks
  summary         the numbers, the validity lines, the reported lines (no speed criterion), reported_arms.json, verdict

Verdict: decided only by ctx.decide_gate. A broken validity line ends INCOMPLETE, never FAIL. The quick run ends
INCOMPLETE (exit 3) by design, after its wiring checks.
"""
from __future__ import annotations

import csv
import json
import math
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
for _p in (_playground / "_shared", _scripts, _playground / "231_splat_single_onion_cache" / "scripts",
           _playground / "230_splat_cells_view_stop" / "scripts", _playground / "220_opacity_stop_real_scenes" / "scripts",
           _playground / "219_constant_splat_cutoff_real_scenes" / "scripts", _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402  (idea 220's helpers; read only)
import scene_core as SC  # noqa: E402  (idea 219's helpers; read only)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import onion_core as OC  # noqa: E402  (winner 231's onion maths, read only)
import frame_core as FR  # noqa: E402  (this idea's pure helpers)
import reported_arms as RA  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "onion_in_frame.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
SPEC_OF: Dict[str, str] = {a["name"]: str(a["spec"]) for a in ARMS}
TIMED_NAMES: List[str] = [a["name"] for a in ARMS if a.get("timed", True)]  # every arm of this run is timed
PAIRS: List[Dict[str, str]] = list(CFG["pairs"])
FULL: str = CFG["full_arm"]
BASE: str = CFG["baseline_arm"]
TWIN: str = CFG["twin_arm"]
CONST: str = CFG["const_arm"]
CONST_TWIN: str = CFG["const_twin_arm"]
WARM: str = CFG["warm_arm"]
DECIDING: str = CFG["deciding_arm"]
SHOT_ARMS: List[str] = list(CFG["screenshot_arms"])
SCENE_NAMES: List[str] = [s["name"] for s in CFG["scenes"]]
LEVEL_DB = float(CFG["quality"]["level_db"])
BAD_LEVEL = float(CFG["quality"]["bad_level"])
REPLAY_TOL = float(CFG["quality"]["replay_tolerance_db"])
TWIN_TOL = float(CFG["twin_tolerance"])
GATE_MAX = float(CFG["gate_max_ratio"])
GATE_OPTION = str(CFG["gate_option"])
MISS_BYTES = 672  # the size of a miss file with 0 entries (plan section 1.6, validity line 8)
PARENT_PREFIX = "playground/231_splat_single_onion_cache/"
PART_KEYS = ("decide_ns", "frustum_ns", "emit_ns", "sort_ns", "blend_ns")
_SPEC_RE = re.compile(r"^(none|onion|miss_trees|read_trees|miss_net|read_net|const_best|(stop|frustum):[0-9.]+)$")

# In force (owner's goal of 2026-11-30, decision 404): the speed ratios are reported only; no arm passes or fails a
# speed criterion. The verdict is PASS when every validity line holds on all four scenes.
IN_FORCE = ("Idea 236 (a check of winner 231, decision 404). In force from the owner's goal of 2026-11-30: the run is a "
            "measurement and is valid when the validity lines hold. PASS when every validity line holds on all four "
            "scenes. The speed ratios are reported only; no arm passes or fails a speed criterion.")
GATE = IN_FORCE
GATE_SPEC = GateSpec(
    quantifier="every", unit="scene",
    criteria=(Criterion("validity_ok", "==", 1),),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SCENE_NAMES), model_scored=False,
    baseline=CFG["gate_baseline"], notes=IN_FORCE,
)

_STAGE: Dict[str, float] = {"deadline": float("inf")}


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
    """A pipeline stage with its own limit; the tool calls inside it end before that limit."""
    def fn(ctx: Context) -> Dict[str, Any]:
        t0 = time.time()
        _STAGE["deadline"] = t0 + limit(name)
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


def _config_problems() -> List[str]:
    """Empty when the arm list and the pairs are well formed: unique names, the reference first, known specs, each
    read arm after its miss arm, and the baselines and the deciding arm present."""
    probs: List[str] = []
    names = ARM_NAMES
    if len(set(names)) != len(names):
        probs.append(f"arm names must be unique: {names}")
    if not ARMS or ARMS[0]["spec"] != "none":
        probs.append("the first arm must be the reference (spec none)")
    for a in ARMS:
        spec = str(a["spec"])
        if not _SPEC_RE.match(spec):
            probs.append(f"arm {a['name']}: unknown spec {spec!r}")
            continue
        m = re.match(r"^(stop|frustum):([0-9.]+)$", spec)
        if m and not (0.0 < float(m.group(2)) < 1.0):
            probs.append(f"arm {a['name']}: stop level {m.group(2)} is not in (0, 1)")
    for pair in PAIRS:
        if pair["miss"] not in names or pair["read"] not in names:
            probs.append(f"pair {pair['name']} names an arm that is not in the arm list")
        elif names.index(pair["read"]) < names.index(pair["miss"]):
            probs.append(f"pair {pair['name']}: the read arm comes before the miss arm")
    for key in (FULL, BASE, TWIN, CONST, CONST_TWIN, WARM, DECIDING):
        if key not in names:
            probs.append(f"{key} is not an arm of the list")
    return probs


def _pairs(const_spec: str, names: Optional[Sequence[str]] = None) -> List[Tuple[str, str]]:
    """(name, spec) of the arms in config order, only the named arms when names is given. The constant arms take the
    spec of their scene (stop:<level>, recorded by winner 231)."""
    if not str(const_spec).startswith("stop:"):
        raise fc.StepFailed(f"the constant arm needs a stop:<level> spec, got {const_spec!r}")
    out: List[Tuple[str, str]] = []
    for a in ARMS:
        if names is not None and a["name"] not in names:
            continue
        spec = str(a["spec"])
        if spec == "const_best":
            spec = str(const_spec)
        out.append((a["name"], spec))
    return out


def _arm_args(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    """The tool's --arm flags for a list of (name, spec)."""
    args: List[str] = []
    for name, spec in pairs:
        args += ["--arm", f"{name}={spec}"]
    return args


def _floor_db(spec: str) -> Optional[float]:
    """Mathematical PSNR floor of a fixed stop arm: -20 log10 of the level, rounded DOWN to 0.01 dB. None for every
    other spec, so the constant arm (spec const_best) carries no theoretical floor here, as in winner 231."""
    m = re.match(r"^stop:([0-9.]+)$", str(spec))
    if not m:
        return None
    return math.floor(-20.0 * math.log10(float(m.group(1))) * 100.0 + 1e-9) / 100.0


def _manifest(path: Path) -> Dict[str, str]:
    """Winner 231's MANIFEST.sha256 as {path relative to winning_ideas: sha256}."""
    out: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and len(parts[0]) == 64:
            out[parts[1].strip().lstrip("*").replace("\\", "/")] = parts[0].lower()
    return out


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


def _scene_args(ctx: Context, sc: Dict[str, Any]) -> List[str]:
    """The tool's common arguments for one scene (the same reading as winner 231's configs)."""
    return [str(TOOL), "--scene", str(fc.REPO / sc["file"]), "--res", str(int(ctx.p["res"])),
            "--look-at", _vec(sc["look_at"]), "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]),
            "--rot-order", "wxyz", "--colour", "display", "--max-keys", str(int(CFG["max_tile_keys"]))]


def _cells_args(ctx: Context) -> List[str]:
    """The cell build of the run: the same depth in every call that uses cells."""
    return ["--cells-depth", str(int(ctx.p["cells_depth"]))]


def _model_args(par: Dict[str, Any], miss: Dict[str, Any]) -> List[str]:
    """The onion, miss onion, tree model and network files of one scene (plan section 2.3)."""
    return ["--onion", par["onion"], "--onion-miss", miss["path"], "--model", par["model"], "--net", par["net"]]


def _files_unchanged(par: Dict[str, Any], miss: Dict[str, Any]) -> None:
    """The reused files and the miss file must still hold the sha256 recorded for them."""
    changed = []
    for key in ("onion", "model", "net"):
        if fc.sha256_file(Path(par[key])) != par["sha"][key]:
            changed.append(key)
    if fc.sha256_file(Path(miss["path"])) != miss["sha256"]:
        changed.append("miss")
    if changed:
        raise fc.StepFailed("files changed since the miss_files stage: " + ", ".join(changed))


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


def _read_rows(path: Path) -> List[Dict[str, str]]:
    """The rows of a CSV file as dicts."""
    with Path(path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _view_ids(path: str) -> set:
    """The view ids of a view list."""
    return {int(r["view_id"]) for r in _read_rows(Path(path))}


def _slot_out(ctx: Context, prefix: str, name: str) -> Dict[str, Any]:
    """The output of the per-scene stage of a scene: the slot whose "scene" is `name`."""
    for i in range(len(SCENE_NAMES)):
        rec = ctx.out.get(f"{prefix}_slot_{i}")
        if rec and rec.get("scene") == name:
            return rec
    raise fc.StepFailed(f"{name}: no {prefix} stage output for it")


def _state_slot(state: Dict[str, Any], stage: str, prefix: str, name: str) -> Dict[str, Any]:
    """The output record of winner 231's stage `stage` for the scene `name` (its slot with that scene name)."""
    try:
        outs = state["stages"][stage]["outputs"]
    except KeyError as exc:
        raise Incomplete(f"winner 231's state has no stage {stage}") from exc
    for key, val in outs.items():
        if key.startswith(f"{prefix}_slot_") and isinstance(val, dict) and val.get("scene") == name:
            return val
    raise Incomplete(f"winner 231's state has no {prefix} output for {name}")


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
    """Counts complete, every render ok, the engine parity, and every fixed stop arm at its theoretical floor."""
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
        floor = _floor_db(SPEC_OF[r["arm"]])
        if floor is not None and not (float(r["psnr_vs_full"]) >= floor):
            raise fc.StepFailed(f"{name}: view {r['view_id']} arm {r['arm']} is under its guaranteed "
                                f"{floor:g} dB ({r['psnr_vs_full']} dB)")


def _twin_problems(rows: List[Dict[str, str]], pairs_: List[Tuple[str, str]]) -> List[str]:
    """Control arms whose picture differs from their baseline on some view (empty when all are equal)."""
    out: List[str] = []
    for control, reference in pairs_:
        ref = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == reference}
        for r in rows:
            if r["arm"] == control and not _same_psnr(float(r["psnr_vs_full"]), ref[r["view_id"]]):
                out.append(f"{control} differs from {reference} on view {r['view_id']}")
    return out


def _pair_picture_problems(rows: List[Dict[str, str]], miss_arm: str, read_arm: str) -> List[str]:
    """A miss arm and its read arm must draw the same picture on every view (validity line 7)."""
    rd = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == read_arm}
    out: List[str] = []
    for r in rows:
        if r["arm"] == miss_arm and not _same_psnr(float(r["psnr_vs_full"]), rd.get(r["view_id"], float("nan"))):
            out.append(f"{miss_arm} differs from {read_arm} on view {r['view_id']}")
    return out


def _screenshot_ids(rows: List[Dict[str, str]], arms: List[str]) -> Dict[str, Dict[str, int]]:
    """Views to draw for each screened arm: the worst PSNR, the largest lost region, the median, a median per band."""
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


def _ci(values: Sequence[float]) -> Tuple[float, float]:
    """The 95 % range of the median of per-view ratios (seeded bootstrap over the views, from the config)."""
    if not values:
        return float("nan"), float("nan")
    tm = CFG["timing"]
    return STOP.split_bootstrap_ci(list(values), resamples=int(tm["bootstrap_resamples"]),
                                   seed=int(tm["bootstrap_seed"]), alpha=float(tm["bootstrap_alpha"]))


def _reported(x: float) -> str:
    """Reported text of a ratio against the limit: yes or no, n/a when not a number. A report, not a criterion."""
    if not math.isfinite(float(x)):
        return "n/a"
    return "yes" if float(x) <= GATE_MAX else "no"


def _pct(x: Any, nd: int = 2) -> str:
    """A number as a percentage text, n/a when it is not a finite number."""
    return "n/a" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{float(x):.{nd}f} %"


def _md_table(header: List[str], rows: List[List[str]]) -> List[str]:
    """A Markdown table as lines."""
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return lines


# -- 01 source --------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins of the tool, winner 231's sources and scripts and the scene files; the MANIFEST; the parent's state and
    every reused file; the power plan recorded."""
    mode = ctx.mode
    scs = _scenes(mode)
    probs = _config_problems()
    if probs:
        raise fc.StepFailed("the arm list is broken: " + "; ".join(probs))
    if GATE_MAX != 1.015:
        raise fc.StepFailed("the gate ratio must be 1.015 (plan section 1.5)")
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built (this idea's cpp/build_tool.bat builds it)")

    targets: Dict[str, Path] = {"tool": TOOL}
    pins: Dict[str, str] = {"tool": CFG["tool_sha256"]}
    for rel, want in CFG["parent_pins"].items():
        targets[f"parent {rel}"] = fc.REPO / rel
        pins[f"parent {rel}"] = want
    for sc in scs:
        targets[f"scene {sc['name']}"] = fc.REPO / sc["file"]
        pins[f"scene {sc['name']}"] = sc["sha256"]
    unpinned, bad = pin_problems(pins, targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned) + " (configs/onion_in_frame.json)")

    man = _manifest(fc.REPO / CFG["parent_manifest"])
    mism: List[str] = []
    for rel, want in CFG["parent_pins"].items():
        if rel.startswith(PARENT_PREFIX):
            key = "231_splat_single_onion_cache/" + rel[len(PARENT_PREFIX):]
            if key not in man:
                mism.append(f"{key} is not in winner 231's manifest")
            elif man[key] != want:
                mism.append(f"{key} is pinned {want}, the manifest says {man[key]}")
    if mism:
        raise fc.StepFailed("winner 231's sources differ from its manifest: " + "; ".join(mism))

    state_path = fc.REPO / CFG["parent_output"][mode] / "state.json"
    if not state_path.is_file():
        raise Incomplete(f"winner 231's {mode} state is missing ({state_path}); its flow must run first")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    parent: Dict[str, Any] = {}
    mism = []
    for slot, sc in enumerate(scs):
        short = SCENE_NAMES[slot]
        name = sc["name"]
        try:
            timed = state["stages"]["views"]["outputs"]["views"][name]["timed"]
        except KeyError as exc:
            raise Incomplete(f"winner 231's {mode} state has no timed view list for {name}") from exc
        pol = _state_slot(state, f"policy_{short}", "policy", name)
        trc = _state_slot(state, f"truth_{short}", "truth", name)
        qrc = _state_slot(state, f"quality_{short}", "quality", name)
        const = pol["const_best"]
        if not str(const["spec"]).startswith("stop:"):
            raise fc.StepFailed(f"{name}: winner 231's constant spec is {const['spec']!r}")
        files = {
            "timed_views": (Path(timed["path"]), timed["sha256"]),
            "onion": (Path(pol["onion"]), pol["onion_sha256"]),
            "model": (Path(pol["model"]), pol["model_sha256"]),
            "net": (Path(pol["net"]), pol["net_sha256"]),
            "quality_csv": (Path(qrc["quality_csv"]), None),
            "truth_csv": (Path(qrc["judged_truth_dir"]) / "truth.csv", None),
            "cells_json": (Path(trc["cells_json"]), None),
        }
        pins_here = CFG["parent_output_pins"].get(name, {})
        got_sha: Dict[str, str] = {}
        for key, (path, recorded) in files.items():
            if not path.is_file():
                raise fc.StepFailed(f"{name}: winner 231's {key} is missing ({path})")
            got = fc.sha256_file(path)
            got_sha[key] = got
            if recorded is not None and got != recorded:
                mism.append(f"{name} {key} is {got}, its state recorded {recorded}")
            if mode != "quick":
                want = str(pins_here.get(key, "")).strip()
                if not want:
                    raise Incomplete(f"parent_output_pins has no {key} value for {name} (the full run needs it)")
                if got != want:
                    mism.append(f"{name} {key} is {got}, pinned {want}")
        cells_n = int(json.loads(Path(trc["cells_json"]).read_text(encoding="utf-8"))["cells"])
        parent[name] = {
            "short": short, "timed_views": str(files["timed_views"][0]), "timed_count": int(timed["count"]),
            "onion": str(pol["onion"]), "model": str(pol["model"]), "net": str(pol["net"]),
            "quality_csv": str(qrc["quality_csv"]), "truth_csv": str(files["truth_csv"][0]),
            "cells_json": str(trc["cells_json"]), "cells": cells_n,
            "const_level": float(const["level"]), "const_rung": int(const["rung"]), "const_spec": str(const["spec"]),
            "sha": {"onion": got_sha["onion"], "model": got_sha["model"], "net": got_sha["net"]},
        }
    if mism:
        raise fc.StepFailed("reused files differ from the record of winner 231: " + "; ".join(mism))

    power = _power(mode)
    if mode != "quick" and not power["ok"]:
        raise Incomplete("BLOCKED: power plan: " + power["message"] + " (checked at the start, before the stages)")
    return {"tool": str(TOOL), "source_check": {"pins_match": True, "manifest_match": True, "reused_files_ok": True},
            "parent": parent, "power_source": power,
            "res_used": int(ctx.p["res"]), "cells_depth_used": int(ctx.p["cells_depth"])}


# -- 02 miss files (untimed, seconds): the onion file without its entries -------------------------------------------

def body_miss_files(ctx: Context) -> Dict[str, Any]:
    """Per scene: winner 231's onion file minus its entries (domain and every other key kept), read back and checked."""
    out: Dict[str, Any] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        par = ctx.out["parent"][name]
        work = ctx.stage_dir / name
        work.mkdir(parents=True, exist_ok=True)
        onion_path = Path(par["onion"])
        o = OC.read_onion(onion_path)
        miss_path = work / "onion_miss.bin"
        OC.write_onion(miss_path, FR.strip_entries(o))
        back = OC.read_onion(miss_path)
        probs = FR.strip_problems(o, back)
        size = miss_path.stat().st_size
        entries_removed = len(o["key"])
        entries_in_miss = len(back["key"])
        equal = fc.sha256_file(onion_path) == fc.sha256_file(miss_path)
        model_ok = int(np.asarray(o["model_ok"]).reshape(-1)[0]) == 1
        net_ok = int(np.asarray(o["net_ok"]).reshape(-1)[0]) == 1
        if ctx.mode == "quick" and not (model_ok and net_ok):
            raise Incomplete(f"quick run: {name} onion file has model_ok {int(model_ok)} and net_ok {int(net_ok)}; "
                             "the full files have both at 1 (the quick run stops here)")
        miss_ok = (not probs) and entries_in_miss == 0 and size == MISS_BYTES and (equal or entries_removed > 0)
        out[name] = {"path": str(miss_path), "sha256": fc.sha256_file(miss_path), "bytes": size,
                     "entries_removed": entries_removed, "entries_in_miss": entries_in_miss,
                     "equal_to_onion": bool(equal), "miss_ok": bool(miss_ok), "models_ok": bool(model_ok and net_ok),
                     "problems": probs, "model_ok": int(model_ok), "net_ok": int(net_ok)}
        print(f"  miss file: {name}: {entries_removed} entries removed, {size} bytes, equal to onion.bin "
              f"{equal}, model_ok {int(model_ok)}, net_ok {int(net_ok)}", flush=True)
    return {"miss": out}


# -- 03 quality (untimed): the cells, the quality pass of all arms, replay, twins, pictures ----------------------------

def body_quality_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Quality of one scene: every timed view and arm, untimed; the cells file; pictures of the screened arms."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"quality_slot_{slot}": None}
    name = sc["name"]
    par = ctx.out["parent"][name]
    miss = ctx.out["miss"][name]
    _files_unchanged(par, miss)
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    res = int(ctx.p["res"])
    pairs = _pairs(par["const_spec"])
    base = _scene_args(ctx, sc) + _cells_args(ctx)
    files = _model_args(par, miss)
    timed_ids = _view_ids(par["timed_views"])

    cells_out = work / "cells.json"
    quality = work / "quality.csv"
    _run_tool(base + ["--cells-out", str(cells_out), "--views", par["timed_views"]] + files + _arm_args(pairs)
              + ["--quality-out", str(quality), "--bad-level", f"{BAD_LEVEL:.9g}"], work / "quality.log")
    rows = _read_rows(quality)
    _check_render_rows(rows, name, int(par["timed_count"]) * len(pairs))
    cells_equal = fc.sha256_file(cells_out) == fc.sha256_file(Path(par["cells_json"]))

    old = [r for r in _read_rows(Path(par["quality_csv"])) if int(r["view_id"]) in timed_ids]
    replay = FR.replay_problems(rows, old, [BASE, CONST, WARM], REPLAY_TOL)
    twin = _twin_problems(rows, [(TWIN, BASE), (CONST_TWIN, CONST)])
    pair_pic: List[str] = []
    for pair in PAIRS:
        pair_pic += _pair_picture_problems(rows, pair["miss"], pair["read"])

    picks = _screenshot_ids(rows, SHOT_ARMS)
    ids = sorted({i for p in picks.values() for i in p.values()})
    shot_pairs = [(FULL, "none")] + [(n, s) for n, s in pairs if n in SHOT_ARMS]
    dumps = work / "dumps"
    dumps.mkdir(parents=True, exist_ok=True)
    _run_tool(base + ["--views", par["timed_views"]] + files + _arm_args(shot_pairs)
              + ["--dump-views", ",".join(str(i) for i in ids), "--dump-dir", str(dumps)], work / "dump.log")
    shot_dir = work / "screenshots"
    shots: List[str] = []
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
    review_path = ""
    if review:
        review_file = ctx.stage_dir / f"review_{name}.png"
        _save_png(review_file, np.concatenate(review, axis=0))
        review_path = str(review_file)
    print(f"  quality: {name}: {len(rows)} rows; read the review sheet {review_path or 'none'} before any result "
          "is accepted", flush=True)
    ctx.metrics[f"quality_rows_{name}"] = float(len(rows))
    return {f"quality_slot_{slot}": {
        "scene": name, "quality_csv": str(quality), "rows": len(rows), "cells_json": str(cells_out),
        "cells_equal": bool(cells_equal), "replay_problems": replay, "replay_equal": not replay,
        "twin_problems": twin, "pair_picture_problems": pair_pic, "pairs_pictures_equal": not pair_pic,
        "screenshots": shots, "screenshot_ids": picks, "review_sheet": review_path}}


# -- 04 time (one scene per stage): the timed frames of all arms ------------------------------------------------------

def body_time_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Timed frames of one scene: seeded shuffled order, Turbo before and after, route and tile checks."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"time_slot_{slot}": None}
    name = sc["name"]
    before = _power(ctx.mode)
    if not before["ok"]:
        raise Incomplete("BLOCKED: power plan: " + before["message"] + " (a timed stage needs Turbo)")
    par = ctx.out["parent"][name]
    miss = ctx.out["miss"][name]
    _files_unchanged(par, miss)
    q = _slot_out(ctx, "quality", name)
    work = ctx.stage_dir
    pairs = _pairs(par["const_spec"], TIMED_NAMES)
    timing = work / f"timing_{name}.csv"
    overhead = work / f"overhead_{name}.txt"
    repeats = int(ctx.p["repeats"])
    order_seed = int(CFG["timing"]["order_seed"]) + slot
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", par["timed_views"]]
              + _model_args(par, miss) + _arm_args(pairs)
              + ["--timing-out", str(timing), "--repeats", str(repeats), "--order-seed", str(order_seed),
                 "--overhead-out", str(overhead)], work / f"time_{name}.log")
    rows = _read_rows(timing)
    n_expected = int(par["timed_count"]) * repeats * len(pairs)
    if len(rows) != n_expected:
        raise fc.StepFailed(f"{name}: {len(rows)} timed frames, expected {n_expected}")
    bad = [r for r in rows if str(r.get("ok", "")).strip() != "1"]
    if bad:
        raise fc.StepFailed(f"{name}: {len(bad)} timed frames are not ok")
    timed_ids = _view_ids(par["timed_views"])
    qrows = [r for r in _read_rows(Path(q["quality_csv"])) if int(r["view_id"]) in timed_ids]
    timing_probs = SC.timing_problems(rows, qrows, TIMED_NAMES)
    route_probs = FR.pair_problems(rows, PAIRS, int(miss["entries_in_miss"]))
    csv_ok = bool(rows) and all(k in rows[0] for k in ("used_after", "store_full"))
    after = _power(ctx.mode)
    if not after["ok"]:
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + after["message"])
    print(f"  time: {name}: {len(rows)} frames; timing problems {len(timing_probs)}; route problems "
          f"{len(route_probs)}", flush=True)
    return {f"time_slot_{slot}": {
        "scene": name, "timing_csv": str(timing), "overhead_file": str(overhead), "frames": len(rows),
        "frames_expected": n_expected, "order_seed": order_seed, "power_before": before, "power_after": after,
        "timing_problems": timing_probs, "route_problems": route_probs, "csv_columns_ok": csv_ok}}


# -- summary (the reporting stage) ------------------------------------------------------------------------------------

def _scene_numbers(ctx: Context, sc: Dict[str, Any], short: str) -> Dict[str, Any]:
    """Every number of one scene: ratios against the constant and the baseline, PSNR, parts, pairs, zones, twins."""
    name = sc["name"]
    q = _slot_out(ctx, "quality", name)
    t = _slot_out(ctx, "time", name)
    par = ctx.out["parent"][name]
    qrows_all = _read_rows(Path(q["quality_csv"]))
    timed_ids = _view_ids(par["timed_views"])
    qrows = [r for r in qrows_all if int(r["view_id"]) in timed_ids]
    trows = _read_rows(Path(t["timing_csv"]))
    zkey_of = {int(r["view_id"]): int(r["zkey"]) for r in _read_rows(Path(par["truth_csv"]))}
    warm = int(CFG["timing"]["warm_repeats"])
    per_view = SC.view_medians(trows, warm_repeats=warm)
    r_const = SC.ratio_table(per_view, CONST)
    r_base = SC.ratio_table(per_view, BASE)

    arms: Dict[str, Any] = {}
    for arm in TIMED_NAMES:
        rc = r_const.get(arm, [])
        rb = r_base.get(arm, [])
        lo, hi = _ci(rc)
        blo, bhi = _ci(rb)
        psn = [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == arm]
        mine = [r for r in trows if r["arm"] == arm and int(r["repeat"]) >= warm]
        tot = sum(float(r["total_ns"]) for r in mine)
        parts = {p: (sum(float(r[p]) for r in mine) / len(mine) if mine else float("nan")) for p in PART_KEYS}
        routes: Dict[str, int] = {}
        for r in mine:
            routes[str(r["route"])] = routes.get(str(r["route"]), 0) + 1
        arms[arm] = {
            "const_median": SC.median(rc) if rc else float("nan"), "const_lo": lo, "const_hi": hi,
            "base_median": SC.median(rb) if rb else float("nan"), "base_lo": blo, "base_hi": bhi,
            "views": len(psn), "worst_db": min(psn) if psn else float("nan"),
            "median_db": SC.median(psn) if psn else float("nan"), "at_level": sum(p >= LEVEL_DB for p in psn),
            "ms_per_frame": (tot / len(mine) / 1e6) if mine else float("nan"), "part_ns": parts,
            "routes": routes, "psn": psn,
        }

    pairs_out: Dict[str, Any] = {}
    for pair in PAIRS:
        pc = FR.pair_cost(trows, pair["miss"], pair["read"], warm)
        lo, hi = _ci(pc["ratios"])
        pairs_out[pair["name"]] = {
            "ratio_median": SC.median(pc["ratios"]) if pc["ratios"] else float("nan"), "ratio_lo": lo,
            "ratio_hi": hi, "diff_ms_median": SC.median(pc["diff_ms"]) if pc["diff_ms"] else float("nan"),
            "model_ms_median": pc["model_ms_median"],
            "cost": FR.cost_row(pair, pc["ratios"], hi, GATE_MAX),
            "zones": FR.zone_table(trows, zkey_of, pair, warm),
        }
    trees = arms[DECIDING]
    tree_gate = FR.gate_row(name, GATE_OPTION, trees["const_median"], trees["const_hi"], trees["psn"], GATE_MAX,
                            LEVEL_DB)
    model_then_written = sum(int(z["model_then_written"]) for z in pairs_out["trees"]["zones"])
    pr = CFG["parent_record"].get(short, {})
    return {
        "scene": name, "short": short, "const_level": par["const_level"], "const_rung": par["const_rung"],
        "arms": arms, "pairs": pairs_out, "tree_gate_row": tree_gate, "model_then_written": model_then_written,
        "twin_base_ratio": arms[TWIN]["base_median"], "twin_const_ratio": arms[CONST_TWIN]["const_median"],
        "twin_time_ok": bool(STOP.check_twin(arms[TWIN]["base_median"], TWIN_TOL)
                             and STOP.check_twin(arms[CONST_TWIN]["const_median"], TWIN_TOL)),
        "parent_onion_ratio": pr.get("onion_ratio_vs_const"), "parent_onion_cold_ratio": pr.get("onion_cold_ratio_vs_const"),
        "warm_onion_ratio": arms[WARM]["const_median"],
        "power_ok": bool(t["power_before"]["ok"] and t["power_after"]["ok"]),
        "route_problems": t["route_problems"], "timing_problems": t["timing_problems"],
        "csv_columns_ok": bool(t["csv_columns_ok"]),
        "cells_equal": bool(q["cells_equal"]), "replay_equal": bool(q["replay_equal"]),
        "twin_picture_ok": not q["twin_problems"], "pair_pictures_ok": bool(q["pairs_pictures_equal"]),
        "replay_problems": q["replay_problems"], "twin_problems": q["twin_problems"],
        "pair_picture_problems": q["pair_picture_problems"], "review_sheet": q["review_sheet"],
        "screenshots": q["screenshots"], "miss": ctx.out["miss"][name],
    }


def _validity_lines(n: Dict[str, Any]) -> Dict[str, bool]:
    """The ten validity lines of plan section 1.6 for one scene (True when the line holds)."""
    return {
        "1 tool and winner 231's sources pinned and equal to the MANIFEST": True,
        "2 every reused output equals its pin and the sha256 its state recorded": True,
        "3 rebuilt cells file has the sha256 of winner 231's stored one": n["cells_equal"],
        "4 replay: base_t03, const_best and onion equal winner 231's rows (1e-6 dB; onion route and rung equal)":
            n["replay_equal"],
        "5 twins: picture equal and time within 1.5 %": n["twin_picture_ok"] and n["twin_time_ok"],
        "6 routes: every miss frame model, every read frame written, counts and order right":
            not n["route_problems"],
        "7 miss and read pictures equal on every view": n["pair_pictures_ok"],
        "8 miss file: 672 bytes, 0 entries, header equal to onion.bin": bool(n["miss"]["miss_ok"]),
        "9 model_ok 1 and net_ok 1 in the onion file": bool(n["miss"]["models_ok"]),
        "10 Turbo before and after; every frame ok; tile keys equal the quality pass":
            n["power_ok"] and not n["timing_problems"] and n["csv_columns_ok"],
    }


def body_summary(ctx: Context) -> Dict[str, Any]:
    """The reporting stage: numbers per scene, the validity lines, reported lines, reported_arms.json and the verdict."""
    scs = _scenes(ctx.mode)
    numbers = [_scene_numbers(ctx, sc, SCENE_NAMES[i]) for i, sc in enumerate(scs)]
    per_scene = {n["scene"]: _validity_lines(n) for n in numbers}
    broken = [f"{scene}: {line}" for scene, lines in per_scene.items() for line, ok in lines.items() if not ok]

    report_arms: List[Dict[str, Any]] = []
    notes = {
        "full": "reference picture (full sort); time reported",
        "base_t03": "reported: winner 220's arm (stop 0.03)",
        "base_twin": "control: the baseline again",
        "const_best": "reference of the ratios: winner 231's best constant stop level of the scene",
        "const_twin": "control: the constant again",
        "onion": "winner 231's judged arm as it ran (warm, its own onion file)",
        "miss_trees": "the two tree models answer and store inside every timed frame (a miss on every frame)",
        "read_trees": "the next frame of the pair reads the entry miss_trees stored",
        "miss_net": "the network answers and stores inside every timed frame (a miss on every frame)",
        "read_net": "the next frame of the pair reads the network's entry",
    }
    for arm in TIMED_NAMES:
        per: Dict[str, float] = {}
        for n in numbers:
            per[n["scene"]] = 1.0 if arm == CONST else n["arms"][arm]["const_median"]  # the reference against itself is 1
        report_arms.append({"name": arm, "ratio_vs_gated": per, "real_method": arm != FULL, "winner": None,
                            "note": notes.get(arm, "")})
    RA.write_reported_arms(ctx.root, gated=CONST, arms=report_arms, written_by="flow",
                           evidence="every timed arm on the same timed views in one run; ratio against the reference "
                                    "const_best (median over the timed views of each scene)")

    lines: List[str] = [f"# Idea 236: winner 231's onion models timed inside a frame ({ctx.mode} run)", ""]
    lines.append("In force (owner, 2026-11-30): the speed ratios are reported only. The verdict is PASS when every "
                 "validity line holds on all four scenes. No arm passes or fails a speed criterion here.")
    lines.append("")
    lines.append("## Lead: miss_trees against const_best (reported, no criterion)")
    for n in numbers:
        a = n["arms"][DECIDING]
        lines.append(f"- **{n['scene']}**: median per-view ratio {a['const_median']:.4f} (95 % range "
                     f"{a['const_lo']:.4f} to {a['const_hi']:.4f}); at or below {GATE_MAX:.3f}: "
                     f"{_reported(a['const_median'])} (reported, no criterion). Worst view {a['worst_db']:.2f} dB, "
                     f"at {LEVEL_DB:g} dB or more on {a['at_level']} of {a['views']} views.")
    lines.append("")
    lines.append("## Cost of the miss and of the network (miss against read, same picture)")
    for n in numbers:
        for pname in ("trees", "net"):
            p = n["pairs"][pname]
            lines.append(f"- **{n['scene']}** {pname}: miss against read ratio {p['ratio_median']:.4f} (95 % range "
                         f"{p['ratio_lo']:.4f} to {p['ratio_hi']:.4f}); difference {p['diff_ms_median']:.4f} ms per "
                         f"frame; model inference median {p['model_ms_median']:.4f} ms per frame; at or below "
                         f"{GATE_MAX:.3f}: {_reported(p['ratio_hi'])} (reported, no criterion).")
    lines.append("")
    lines.append("## Reference points from winner 231's record (onion against const_best)")
    for n in numbers:
        lines.append(f"- {n['scene']}: winner 231 recorded {_fmt_ratio(n['parent_onion_ratio'])} (warm onion); "
                     f"this run's warm onion {n['warm_onion_ratio']:.4f}; recorded onion_cold "
                     f"{_fmt_ratio(n['parent_onion_cold_ratio'])}.")
    lines.append("")
    lines.append("## Validity lines (plan section 1.6)")
    for n in numbers:
        lines.append(f"- {n['scene']}: " + "; ".join(f"{k} {'yes' if v else 'NO'}" for k, v in per_scene[n["scene"]].items()))
    lines.append("")
    lines.append("## Twins (picture equal, time within the tolerance)")
    for n in numbers:
        lines.append(f"- {n['scene']}: base_twin ratio {_fmt_ratio(n['twin_base_ratio'])}; const_twin ratio "
                     f"{_fmt_ratio(n['twin_const_ratio'])} (tolerance {TWIN_TOL * 100:.1f} %)")
    lines.append("")
    lines.append("## Arms (per scene)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm in ARM_NAMES:
            a = n["arms"][arm]
            body.append([arm, SPEC_OF[arm], _fmt_ratio(a["const_median"]), _fmt_ratio(a["base_median"]),
                         f"{a['ms_per_frame']:.2f}", f"{a['worst_db']:.2f}", f"{a['median_db']:.2f}"])
        lines += _md_table(["arm", "spec", "ratio vs const_best", "ratio vs base_t03", "ms per frame",
                            "worst view dB", "median dB"], body)
    lines.append("")
    lines.append("## Time by part (ms per frame, measured, reported)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm in TIMED_NAMES:
            a = n["arms"][arm]
            tot = sum(a["part_ns"][p] for p in PART_KEYS) or float("nan")
            body.append([arm, f"{a['ms_per_frame']:.2f}"] + [_pct(100 * a["part_ns"][p] / tot) for p in PART_KEYS])
        lines += _md_table(["arm", "ms per frame", "decide", "frustum", "projection and emit", "sort", "blend"], body)
    lines.append("")
    lines.append("## Zones: model then written (timed frames)")
    for n in numbers:
        for z in n["pairs"]["trees"]["zones"]:
            lines.append(f"- {n['scene']} zone {z['zkey']}: timed views {z['views']}, counted pairs {z['pairs']}, miss "
                         f"frames on route model {z['miss_model']}, read frames on route written {z['read_written']}, "
                         f"rung {z['rung_min']} to {z['rung_max']}, model then written {z['model_then_written']}.")
    lines.append("")
    lines.append("## Pictures to read before any result is accepted")
    for n in numbers:
        lines.append(f"- {n['scene']}: review sheet `{n['review_sheet'] or 'none'}`; {len(n['screenshots'])} screenshots")
    lines.append("")
    lines.append("## Limits")
    lines += [
        "- One CPU thread, reference renderer; orbit views only, the 32 timed views of winner 231.",
        "- Every miss frame is forced: the stored layers are removed from the onion file. Winner 231's hit share on new "
        "views was 100 %.",
        "- The network and the trees are measured on every scene here; nothing is trained, fitted or re-chosen.",
        "- Not claimed: a new method or a new winner; a free camera; a GPU renderer; a miss rate of real use.",
    ]
    lines.append("")
    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path = report_dir / "summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    gate_rows = [{"unit": n["scene"], "scene": n["scene"],
                  "validity_ok": 1 if all(per_scene[n["scene"]].values()) else 0} for n in numbers]
    result = GATE_SPEC.evaluate(gate_rows)
    js_path = report_dir / "summary.json"
    js_path.write_text(json.dumps({"validity": per_scene, "broken": broken, "gate_rows": gate_rows,
                                   "verdict": result.verdict, "tree_gate_rows": [n["tree_gate_row"] for n in numbers]},
                                  indent=2, default=str), encoding="utf-8")
    for n in numbers:
        ctx.metrics[f"median_ratio_miss_trees_{n['scene']}"] = float(n["arms"][DECIDING]["const_median"])

    if ctx.mode == "quick":
        quick_fail: List[str] = []
        if not all(n["model_then_written"] >= 1 for n in numbers):
            quick_fail.append("no zone with a miss frame on route model followed by a read frame on route written")
        if not all(n["csv_columns_ok"] for n in numbers):
            quick_fail.append("the timing CSV lacks used_after or store_full")
        if not all(n["replay_equal"] for n in numbers):
            quick_fail.append("the replay does not equal winner 231's quick rows")
        if quick_fail:
            raise fc.StepFailed("quick run checks failed: " + "; ".join(quick_fail))
        raise Incomplete("quick run: wiring only; the verdict is not judged (one scene, few views). Report: "
                         + str(md_path))
    if broken:
        raise Incomplete("INCOMPLETE: validity line(s) broken: " + "; ".join(broken[:6]) + f" (see {md_path})")
    return {**Context.decide_gate(result, report=str(md_path), note="validity lines only; speed reported"),
            "summary_json": str(js_path), "summary_md": str(md_path)}


def _fmt_ratio(x: Any) -> str:
    """A ratio with four decimals, n/a when it is not a number."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return f"{v:.4f}" if math.isfinite(v) else "n/a"


# -- stages -----------------------------------------------------------------------------------------------------------

def _quality_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_quality_slot(ctx, slot)


def _time_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_time_slot(ctx, slot)


STAGES = [
    _stage("source", body_source, "the tool, winner 231's sources and scene files pinned, the MANIFEST, the parent "
                                  "state and every reused file checked, power plan recorded"),
    _stage("miss_files", body_miss_files, "per scene: winner 231's onion file without its entries; validity 8 and 9"),
    *[_stage(f"quality_{nm}", _quality_body(i), f"{nm}: cells file, quality pass of all arms untimed, replay of "
                                                "winner 231's rows, twins, pictures of the screened arms")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"time_{nm}", _time_body(i), f"timed frames of {nm}: seeded shuffled arm order, every frame ok, route and "
                                          "tile checks, Turbo before and after")
      for i, nm in enumerate(SCENE_NAMES)],
    _stage("summary", body_summary, "numbers per scene, validity lines, reported lines, reported_arms.json, the verdict"),
]

_CONFIG_FOR_RESUME = {k: v for k, v in CFG.items() if k != "stages" and not k.startswith("_")}

PARAMS = Params(
    common=dict(config=_CONFIG_FOR_RESUME),
    full=dict(res=int(CFG["res"]), cells_depth=int(CFG["cells_depth"]), repeats=int(CFG["timing"]["repeats"])),
    quick=dict(res=int(CFG["quick"]["res"]), cells_depth=int(CFG["quick"]["cells_depth"]),
               repeats=int(CFG["quick"]["repeats"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=[f"time_{nm}" for nm in SCENE_NAMES])


def _main(argv: List[str]) -> int:
    """Command line: --quick (wiring run), --full (long run), --list and --describe-gate (no run)."""
    introspect = "--list" in argv or "--describe-gate" in argv
    full, quick = "--full" in argv, "--quick" in argv
    if full and quick:
        print("use --quick (wiring run) or --full (long run), not both", flush=True)
        return 1
    if not introspect and not (full or quick):
        print("usage: run_all.bat --quick | --full   (--full is required for the long run; --list shows the stages)",
              flush=True)
        return 1
    if full:
        print(f"FULL RUN: CPU renderer, one thread, Turbo plan required, {int(CFG['res'])} x {int(CFG['res'])}.",
              flush=True)
        for name, rec in CFG["stages"].items():
            if isinstance(rec, dict):
                print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                      f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
