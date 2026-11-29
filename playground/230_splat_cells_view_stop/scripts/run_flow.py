"""Idea 230 -- splat cells and a per-view stop level on top of winner 220 (CPU reference renderer, one thread).

Plan: .ignore/implementation/plan_230_splat_cells_view_stop.md (sections 1, 3.6 to 3.9, 5 and 7).

Arms (configs/splat_cells.json): full (reference), base_t03 (winner 220's arm, the BASELINE), base_twin (control),
frustum_t03 (reported), cells, level, both (judged; both DECIDES), both_model and oracle_both (reported).
A pixel stop at 0.03 is the baseline; a per-view level is read from a stored cache (idea 220's onion-cache pattern),
with trees as the fall-back on a miss. Nothing trains on a GPU: the trees are fitted on the CPU in the tabular venv.

Stages (the engine numbers the output folders):
  source            pins (this idea's config, idea 220's config and idea 219's decode hashes), header checks, the
                    tabular library versions, the power plan
  views             per scene: decode, the view lists in the order judged, calib, train; separation checks; a sheet
  truth_<scene>     the cells file, the reorder check, the ladder pass on train and calib (cell features too)
  policy_<scene>    tree fits (tabular venv), the calibration picks on calib views, the preliminary and final policy
                    files, the inference timing, the parity checks, the calib renders
  quality_<scene>   the judged truth, the oracle file, every judged view and arm (untimed), screenshots, review sheet
  time_<scene>     the timed frames (seeded shuffled arm order), Turbo before and after
  summary           the deciding numbers, validity lines, the three judged verdicts, time by part, reported_arms.json

Contracts with the other workers' files (names from the plan; the exact formats are theirs):
  cells_core (CC)   needed, dilate, loosest_rung, lstar_log10, rung_of, build_cache (returns keys/rungs/masks),
                    mask_misses, kept_share, pick_mask_setting, pick_level_margin, pick_cache_extra_rungs, pick_tau,
                    pick_mask_family, pack_mask, unpack_mask, write_policy (returns sha256), write_oracle.
  fit_trees.py      --versions OUT.json; --job JOB.json writes level_rf.npz, level_gbt.npz, mask_rf_leaf{L}.npz,
                    mask_gbt.npz (the 3.4 array names) and result.json with worst_parity.
  tool              the flags of plan 3.6 (cells, policy, oracle, ladder, truth, infer, reorder check).

Verdict: decided only by ctx.decide_gate. A broken validity line is INCOMPLETE (environment, pins) or ERROR (code),
never a FAIL of the idea. The quick run ends INCOMPLETE by design.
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
for _p in (_playground / "_shared", _scripts, _playground / "220_opacity_stop_real_scenes" / "scripts",
           _playground / "219_constant_splat_cutoff_real_scenes" / "scripts", _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402  (idea 220's helpers; they import idea 219's scene_core by path, read only)
import scene_core as SC  # noqa: E402  (idea 219's pure helpers, read only)
import ksplat_header as KH  # noqa: E402  (idea 219's header reader, read only)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import cells_core as CC  # noqa: E402  (this idea's pure helpers)
import reported_arms as RA  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "splat_cells.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
TABULAR = fc.REPO / CFG["tabular_python"]
REF220 = fc.REPO / "playground" / "220_opacity_stop_real_scenes" / "configs" / "opacity_stop.json"
REF219 = fc.REPO / "playground" / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json"
LADDER: List[float] = [float(v) for v in CFG["ladder"]]
RUNGS = len(LADDER)
MASK_WORDS = 64  # a cell mask is 4096 bits = 64 words of 64 bits (plan 3.3)
CACHE_ENTRY_BYTES = 4 + 4 + 8 * MASK_WORDS  # per cache entry (plan 3.4): uint32 key, int32 rung, 64 uint64 mask words
LEVEL_DB = float(CFG["quality"]["level_db"])
LEVEL_KEY = f"at_{int(LEVEL_DB)}"  # the key of the counts at the floor (DB_LEVELS holds it)
SLACK_DB = float(CFG["quality"]["truth_slack_db"])
CALIB_DB = float(CFG["quality"]["calib_level_db"])
BAD_LEVEL = float(CFG["quality"]["bad_level"])
DB_LEVELS: Tuple[float, ...] = tuple(float(v) for v in CFG["quality"]["db_levels"])
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
SPEC_OF: Dict[str, str] = {a["name"]: a["spec"] for a in ARMS}
FULL: str = CFG["full_arm"]
CONST: str = CFG["gate_baseline_arm"]  # const_best: the gate's baseline, the best constant of each scene (decision 397)
CONST_TWIN: str = CFG["const_twin_arm"]
BASE: str = CFG["reported_baseline_arm"]  # winner 220's arm: timed and reported, never a criterion
TWIN: str = CFG["twin_arm"]
GATE_RATIO_MAX: float = float(CFG["gate_ratio_max"])  # 1.015: faster or equal to the best constant (decision 397)
JUDGED: List[str] = list(CFG["judged_arms"])
DECIDING: str = CFG["deciding_arm"]
REPORTED: List[str] = list(CFG["reported_arms"])
SCENE_NAMES: List[str] = [s["name"] for s in CFG["scenes"]]
SETS: Tuple[str, ...] = ("train", "calib", "timed", "quality_only")
GATE = CFG["gate_text"]
KEY = CFG["key"]
COST = CFG["cost_model"]

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene",
    criteria=(Criterion("median_ratio_vs_const_ok", "==", 1), Criterion("ci_upper_vs_const_ok", "==", 1),
              Criterion("all_views_at_level", "==", 1)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SCENE_NAMES), model_scored=False,
    baseline=CFG["gate_baseline"], notes=CFG["gate_notes"],
)

_STAGE: Dict[str, float] = {"deadline": float("inf")}
_SPEC_RE = re.compile(r"^(none|const|level|both|both_model|oracle_both|(stop|frustum|cells):[0-9.]+)$")


def limit(stage: str) -> float:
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
    return [CFG["quick_scene"]] if mode == "quick" else list(CFG["scenes"])


def _scene_or_none(mode: str, slot: int) -> Optional[Dict[str, Any]]:
    scs = _scenes(mode)
    return scs[slot] if slot < len(scs) else None


def _spec_level(spec: str) -> Optional[float]:
    """The fixed stop level of a stop, frustum or cells spec; None for the arms with a per-view level."""
    kind, _, rest = str(spec).partition(":")
    if kind not in ("stop", "frustum", "cells"):
        return None
    level = float(rest)
    if not (0.0 < level < 1.0):
        raise ValueError(f"stop level must be between 0 and 1: {spec!r}")
    return level


def _arm_problems(arms: Sequence[Dict[str, str]]) -> List[str]:
    """Empty when the arm list is well formed: unique names, the reference first, every spec of plan 3.6 known."""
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


def _specs(const_level: float) -> Dict[str, str]:
    """Arm name -> tool spec for one scene. The two constant arms take the scene's best constant level (decision 397),
    so the arm list given to the tool is built per scene."""
    out = dict(SPEC_OF)
    out[CONST] = out[CONST_TWIN] = f"stop:{float(const_level):.9g}"
    return out


def _pairs(const_level: float) -> List[Tuple[str, str]]:
    problems = _arm_problems(ARMS)
    if problems:
        raise fc.StepFailed("the arm list is broken: " + "; ".join(problems))
    specs = _specs(const_level)
    return [(a["name"], specs[a["name"]]) for a in ARMS]


def _arm_args(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    args: List[str] = []
    for name, spec in pairs:
        args += ["--arm", f"{name}={spec}"]
    return args


def _floor_db(spec: str, rung: int) -> Optional[float]:
    """The mathematical PSNR lower bound for arms that cannot drop contributing splats: -20 log10 of the stop
    level, rounded DOWN to 0.01 dB. None for reference or masked arms (cells, both, both_model), whose mask holes
    are judged by the 30 dB gate in summary rather than treated as renderer errors."""
    kind, _, _ = str(spec).partition(":")
    if kind in ("cells", "both", "both_model"):
        return None
    level = _spec_level(spec)
    if level is None:
        if rung < 0:
            return None
        level = LADDER[rung]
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
    """The power plan reading as a record. A timed stage needs Turbo, read before and after (never trusted alone)."""
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _vec(xs: Any) -> str:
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
    """The cell build of the scene's run: the same depth in every run that uses cells (the build is deterministic)."""
    return ["--cells-depth", str(int(ctx.p["cells_depth"]))]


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
    """fit_trees.py in the tabular venv (-B: no bytecode writes). A missing or other library version is exit 4:
    INCOMPLETE here, and no arm is dropped."""
    if not TABULAR.is_file():
        raise Incomplete(f"the tabular venv is missing ({CFG['tabular_python']}); the trees cannot be fitted")
    timeout_s = max(5.0, _STAGE["deadline"] - time.time() - 5.0)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        try:
            proc = subprocess.run([str(TABULAR), "-B", str(_scripts / "fit_trees.py")] + [str(a) for a in args],
                                  cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT, timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise fc.StepFailed(f"timeout: fit_trees.py passed its {timeout_s:.0f} s limit (see {log.name})") from exc
    if proc.returncode == 4:
        raise Incomplete(f"INCOMPLETE: the tabular library check failed (fit_trees.py exit 4; see {log.name})")
    if proc.returncode != 0:
        raise fc.StepFailed(f"fit_trees.py exit {proc.returncode}; see {log}")


def _read_rows(path: Path) -> List[Dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _kv(path: Path) -> Dict[str, str]:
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
    data = np.fromfile(path, dtype=np.float32)
    if data.size != res * res * 3:
        raise fc.StepFailed(f"{Path(path).name} holds {data.size} values, expected {res * res * 3}")
    return data.reshape(res, res, 3)


def _save_png(path: Path, image: np.ndarray) -> None:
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
    if math.isnan(a) or math.isnan(b):
        return False
    return abs(a - b) <= 1e-9


def _check_render_rows(rows: List[Dict[str, str]], name: str, expected: int, specs: Dict[str, str]) -> None:
    """Counts complete, every render ok (no tile key overflow), the engine parity: the reference arm 1, the others -1."""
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
        floor = _floor_db(specs[r["arm"]], int(float(r.get("rung", -1) or -1)))
        if floor is not None and not (float(r["psnr_vs_full"]) >= floor):
            raise fc.StepFailed(f"{name}: view {r['view_id']} arm {r['arm']} is under its guaranteed "
                                f"{floor:g} dB ({r['psnr_vs_full']} dB)")


# -- 01 source --------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    mode = ctx.mode
    scs = _scenes(mode)
    targets: Dict[str, Path] = {"tool": TOOL}
    pins: Dict[str, str] = {"tool": CFG["tool_sha256"]}
    for sc in scs:
        targets[f"scene {sc['name']}"] = fc.REPO / sc["file"]
        pins[f"scene {sc['name']}"] = sc["sha256"]
    missing = [f"{k} ({p})" for k, p in targets.items() if not p.is_file()]
    if missing:
        raise Incomplete(f"not set up: {len(missing)} input(s) missing, for example {missing[0]}; the run needs the "
                         "built tool and the scene files under external/splat_scenes/markkellogg")
    unpinned, bad = pin_problems(pins, targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned) + " (configs/splat_cells.json)")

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
    if JUDGED != ["cells", "level", "both"] or DECIDING != "both" or CONST != "const_best" or BASE != "base_t03":
        raise fc.StepFailed("the judged arms, the deciding arm or the baselines differ from decision 397")
    if GATE_RATIO_MAX != 1.015:
        raise fc.StepFailed("the gate ratio must be 1.015 (decision 397)")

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

    # The tabular library versions (plan 2.4): the fit script checks them and stops on any other version.
    if not TABULAR.is_file():
        raise Incomplete(f"the tabular venv is missing ({CFG['tabular_python']}); run tools/tabular setup first")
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
              "key": KEY, "calibration": CFG["calibration"], "sizes": CFG["sizes"], "timing": CFG["timing"],
              "gate_text": GATE, "res": int(ctx.p["res"]), "cells_depth": int(ctx.p["cells_depth"]),
              "stop_floor_db": {a["name"]: _floor_db(a["spec"], -1) for a in ARMS if _floor_db(a["spec"], -1) is not None}}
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
        # Each set avoids idea 219's and idea 220's lists and every set emitted before it (judged first).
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
    """One truth folder: the rows (view id, key, features, PSNR per rung), the per-cell maximum contribution and,
    when asked, the per-cell features (views x cells x 5)."""
    rows = _read_rows(d / "truth.csv")
    if any(str(r.get("ok", "")).strip() != "1" for r in rows):
        raise fc.StepFailed(f"{d.name}: a truth row has ok != 1")
    v = len(rows)
    out: Dict[str, Any] = {
        "view_id": np.array([int(r["view_id"]) for r in rows], dtype=np.int64),
        "key": np.array([int(r["key"]) for r in rows], dtype=np.uint32),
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
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"truth_slot_{slot}": None}  # quick mode runs its one scene in the first slot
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
        d.mkdir(parents=True, exist_ok=True)  # the tool writes its three truth files into this folder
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


# -- policy (fit, calibrate on calib views, write the policy file, time the inference, parity) ---------------------------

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
    """The OR of the leaf masks the trees reach (undilated), packed: rows x 64 words."""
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
    """The dict that cells_core.write_policy writes (plan 3.4 layout). Keys: see the plan."""
    key = CFG["key"]
    return {"cells": cells, "ladder": LADDER,
            "az_step_deg": float(key["az_step_deg"]), "el_step_deg": float(key["el_step_deg"]),
            "dist_log_step": float(key["dist_log_step"]), "off_axis_deg": float(key["off_axis_deg"]),
            "level_margin": float(margin), "gbt_tau": float(tau), "mask_model": int(mask_model),
            "both_extra_rungs": int(both_extra), "lvl_mode": int(lvl_mode),
            "cache_key": cache["keys"], "cache_rung": cache["rungs"], "cache_mask": cache["masks"],
            "rf": rf, "gbt": gbt, "lvl": lvl}


def _cache_build(tr: Dict[str, Any], need_tr: np.ndarray, L_tr: np.ndarray, nbr_start: np.ndarray, nbr: np.ndarray,
                 zone_ring: int, cell_ring: int, extra: int) -> Dict[str, Any]:
    return CC.build_cache(tr["key"], need_tr, L_tr, zone_ring=zone_ring, cell_ring=cell_ring, nbr_start=nbr_start,
                          nbr=nbr, az_bins=int(KEY["az_bins"]), min_views=int(KEY["min_views"]), extra_rungs=extra)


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


def body_policy_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"policy_slot_{slot}": None}
    name = sc["name"]
    views = _require_views(ctx, name)
    truth = _slot_out(ctx, "truth", name)
    work = ctx.stage_dir / name
    models = work / "models"
    work.mkdir(parents=True, exist_ok=True)
    eps = float(CFG["contrib_eps"])
    C = int(truth["cells"])
    cj = json.loads(Path(truth["cells_json"]).read_text(encoding="utf-8"))
    nbr_start = np.asarray(cj["nbr_start"], dtype=np.int64)
    nbr = np.asarray(cj["nbr"], dtype=np.int64)
    start = np.asarray(cj["start"], dtype=np.int64)
    cell_splats = np.diff(start).astype(np.float64)
    cal = CFG["calibration"]
    tree_cap = int(ctx.p["tree_cap"])

    tr = _load_truth(Path(truth["truth"]["train"]), C, True)
    ca = _load_truth(Path(truth["truth"]["calib"]), C, True)
    need_tr = CC.needed(tr["cellmax"], eps)
    need_ca = CC.needed(ca["cellmax"], eps)
    L_tr = CC.loosest_rung(tr["psnr"], LEVEL_DB, SLACK_DB)
    L_ca = CC.loosest_rung(ca["psnr"], LEVEL_DB, SLACK_DB)
    # The best constant of the scene (decision 397): the loosest rung at which every calib view is at the calib bar.
    # Chosen here, on calib views only, before any timing. Rung 0 failing stops the run INCOMPLETE.
    try:
        const_rung = int(CC.pick_const_best(ca["psnr"], CALIB_DB))
    except ValueError as exc:
        raise Incomplete(f"INCOMPLETE: {name}: no fair constant baseline ({exc})") from exc
    const_level = LADDER[const_rung]

    # 1. the tree fits (library in the tabular venv; a missing library ends the stage with INCOMPLETE)
    sizes = {k: (min(int(v), tree_cap) if "trees" in k else v) for k, v in CFG["sizes"].items()
             if not k.startswith("_") and not isinstance(v, list)}
    sizes["mask_rf_leaf_sizes"] = [int(v) for v in cal["leaf_sizes"]]
    job = {"truth_dir_train": truth["truth"]["train"], "truth_dir_calib": truth["truth"]["calib"],
           "ladder": LADDER, "level_db": LEVEL_DB, "slack_db": SLACK_DB, "eps": eps,
           "seed": int(CFG["fit_seed"]), "sizes": sizes, "require_versions": CFG["tabular_versions"],
           "out_dir": str(models), "result": str(models / "result.json")}
    models.mkdir(parents=True, exist_ok=True)
    (work / "fit_job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")
    _run_fit(["--job", str(work / "fit_job.json")], work / "fit.log")
    fit = json.loads((models / "result.json").read_text(encoding="utf-8"))
    if float(fit.get("worst_parity", float("inf"))) > 1e-4:
        raise fc.StepFailed(f"{name}: the flat trees differ from the library by {fit.get('worst_parity')} (limit 1e-4)")

    def npz(path: Path) -> Dict[str, np.ndarray]:
        with np.load(path) as f:
            return {k: np.asarray(f[k]) for k in f.files}

    lvl_rf = npz(models / "level_rf.npz")
    lvl_gbt = npz(models / "level_gbt.npz")
    mrf = {int(L): npz(models / f"mask_rf_leaf{int(L)}.npz") for L in cal["leaf_sizes"]}
    mgbt = npz(models / "mask_gbt.npz")

    # 2. level: the margin per family on calib views; the family with the higher mean rung (a tie goes to the forest)
    grid = [round(float(cal["level_margin_grid"]["min"]) + i * float(cal["level_margin_grid"]["step"]), 4)
            for i in range(int(round((float(cal["level_margin_grid"]["max"]) - float(cal["level_margin_grid"]["min"]))
                                     / float(cal["level_margin_grid"]["step"]))) + 1)]
    extra_margin = float(cal["level_margin_extra"])
    pred_rf = _level_pred(lvl_rf, ca["feat"], 0)
    pred_gbt = _level_pred(lvl_gbt, ca["feat"], 1)
    m_rf = float(CC.pick_level_margin(pred_rf, L_ca, LADDER, grid, extra_margin))
    m_gbt = float(CC.pick_level_margin(pred_gbt, L_ca, LADDER, grid, extra_margin))
    mean_rf = float(np.mean(CC.rung_of(pred_rf, LADDER, m_rf)))
    mean_gbt = float(np.mean(CC.rung_of(pred_gbt, LADDER, m_gbt)))
    if mean_rf >= mean_gbt:
        lvl_family, lvl_arrays, lvl_mode, margin, lvl_pred = "forest", lvl_rf, 0, m_rf, pred_rf
    else:
        lvl_family, lvl_arrays, lvl_mode, margin, lvl_pred = "boosted", lvl_gbt, 1, m_gbt, pred_gbt

    # 3. cache: the zone and cell ring on the calib views that hit (rule of section 2.5), then the extra rungs
    cache_cands: List[Dict[str, Any]] = []
    for zr in cal["zone_ring"]:
        for cr in cal["cell_ring"]:
            cache = _cache_build(tr, need_tr, L_tr, nbr_start, nbr, int(zr), int(cr), 0)
            idx, hit = _cache_hit(cache, ca["key"])
            hits = np.nonzero(hit)[0]
            keep = CC.unpack_mask(np.asarray(cache["masks"])[idx[hits]], C) if hits.size else np.zeros((0, C), bool)
            missed, worst = CC.mask_misses(keep, ca["cellmax"][hits], eps)
            share = float(np.mean(CC.kept_share(keep, cell_splats))) if hits.size else 1.0
            cache_cands.append({"setting": {"zone_ring": int(zr), "cell_ring": int(cr)}, "hits": int(hits.size),
                                "missed": np.asarray(missed), "worst": np.asarray(worst), "kept_share": share})
    chosen_cache = CC.pick_mask_setting(cache_cands)
    cache_clean = bool(np.all(np.asarray(chosen_cache["missed"]) == 0))
    zr_pick = int(chosen_cache["setting"]["zone_ring"])
    cr_pick = int(chosen_cache["setting"]["cell_ring"])
    cache0 = _cache_build(tr, need_tr, L_tr, nbr_start, nbr, zr_pick, cr_pick, 0)
    idx0, hit0 = _cache_hit(cache0, ca["key"])
    hits0 = np.nonzero(hit0)[0]
    e_cache = int(CC.pick_cache_extra_rungs(np.asarray(cache0["rungs"])[idx0[hits0]], L_ca[hits0],
                                            [int(v) for v in cal["cache_extra_choices"]]))
    cache = _cache_build(tr, need_tr, L_tr, nbr_start, nbr, zr_pick, cr_pick, e_cache)

    # 4. family A, rf_union: leaf size and cell ring, every calib view forced to miss (section 2.5)
    rf_cands: List[Dict[str, Any]] = []
    rf_masks: Dict[Tuple[int, int], np.ndarray] = {}
    for L in cal["leaf_sizes"]:
        raw = CC.unpack_mask(_rf_union(mrf[int(L)], ca["feat"]), C)
        for cr in cal["cell_ring"]:
            keep = np.asarray(CC.dilate(raw, nbr_start, nbr, int(cr)), dtype=bool)
            rf_masks[(int(L), int(cr))] = keep
            missed, worst = CC.mask_misses(keep, ca["cellmax"], eps)
            rf_cands.append({"setting": {"leaf_size": int(L), "cell_ring": int(cr)}, "hits": int(keep.shape[0]),
                             "missed": np.asarray(missed), "worst": np.asarray(worst),
                             "kept_share": float(np.mean(CC.kept_share(keep, cell_splats)))})
    chosen_rf = CC.pick_mask_setting(rf_cands)
    rf_clean = bool(np.all(np.asarray(chosen_rf["missed"]) == 0))
    L_pick = int(chosen_rf["setting"]["leaf_size"])
    cr_rf = int(chosen_rf["setting"]["cell_ring"])
    rf_keep = rf_masks[(L_pick, cr_rf)]

    # 5. family B, gbt_cell: tau on calib scores (a clean tau, else the fall-back and calibration_clean false)
    scores_ca = _gbt_scores(mgbt, ca["feat"], ca["cellfeat"])
    tau, gbt_clean = CC.pick_tau(scores_ca, need_ca, np.ones_like(need_ca, dtype=bool),
                                 [float(v) for v in cal["gbt_tau_grid"]])
    if not gbt_clean:
        tau = float(cal["gbt_tau_fallback"])
    gbt_keep = scores_ca >= float(tau)
    gbt_missed, gbt_worst = CC.mask_misses(gbt_keep, ca["cellmax"], eps)
    gbt_share = float(np.mean(CC.kept_share(gbt_keep, cell_splats)))
    rf_share = float(np.mean(CC.kept_share(rf_keep, cell_splats)))
    # the leaf masks are stored dilated by the chosen cell ring (plan 2.4); dilation is OR-linear, so this equals the
    # calib union above
    rf_arrays = {k: v for k, v in mrf[L_pick].items()}
    leaf_undilated = CC.unpack_mask(np.asarray(rf_arrays["leaf_mask"], dtype=np.uint64).reshape(-1, MASK_WORDS), C)
    rf_arrays["leaf_mask"] = CC.pack_mask(np.asarray(CC.dilate(leaf_undilated, nbr_start, nbr, cr_rf), dtype=bool))
    gbt_arrays = {k: v for k, v in mgbt.items()}

    # 6. preliminary policy (forest mask model for the timing) and the inference timing of the tool
    prelim = work / "policy_prelim.bin"
    pol = _policy_dict(C, margin=margin, tau=tau, mask_model=0, both_extra=0, cache=cache, rf=rf_arrays,
                       gbt=gbt_arrays, lvl=lvl_arrays, lvl_mode=lvl_mode)
    CC.write_policy(str(prelim), pol)
    infer_txt = work / "infer.txt"
    infer_csv = work / "infer.csv"
    infer_calls = int(ctx.p["infer_calls"])
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", views["calib"]["path"], "--policy", str(prelim),
                                                         "--infer-out", str(infer_txt), "--infer-dump", str(infer_csv),
                                                         "--infer-calls", str(infer_calls)], work / "infer.log")
    ik = _kv(infer_txt)
    ns = {p: float(ik.get(f"{p}_ns_median", "nan")) for p in
          ("key_lookup", "frustum_cells", "mask_rf", "mask_gbt", "level")}
    dump = _read_rows(infer_csv)
    if len(dump) != int(views["calib"]["count"]):
        raise fc.StepFailed(f"{name}: the inference dump holds {len(dump)} rows, expected {views['calib']['count']}")
    pos = {int(v): i for i, v in enumerate(ca["view_id"])}
    key_bad = 0
    level_diff = 0.0
    rung_bad = 0
    bits_bad = 0
    for r in dump:
        i = pos[int(r["view_id"])]
        key_bad += int(int(r["key"]) != int(ca["key"][i]))
        level_diff = max(level_diff, abs(float(r["level_pred"]) - float(lvl_pred[i])))
        rung_bad += int(int(r["rung_model"]) != int(CC.rung_of(np.array([float(r["level_pred"])]), LADDER, margin)[0]))
        bits_bad += int(int(r["rf_bits"]) != int(np.sum(rf_keep[i])))
    parity = {"keys_equal": key_bad == 0, "level_max_abs_diff": level_diff, "rung_rule_equal": rung_bad == 0,
              "rf_bits_equal": bits_bad == 0}
    if key_bad or level_diff > 1e-4 or rung_bad or bits_bad:
        raise fc.StepFailed(f"{name}: the C++ scorer and the flat reference differ: keys {key_bad} rows, level "
                            f"{level_diff:.3g}, rung {rung_bad} rows, rf bits {bits_bad} rows")

    # 7. mask family by estimated cost (plan 2.5): kept share x pre-blend ms + measured inference ms
    pre_ms = float(COST["pre_blend_ms_record"].get(name, COST["pre_blend_ms_record"][CFG["quick"]["reference_scene"]]))
    family = CC.pick_mask_family(
        {"clean": rf_clean, "kept_share": rf_share, "infer_ms": ns["mask_rf"] / 1e6, "pre_blend_ms": pre_ms},
        {"clean": bool(gbt_clean), "kept_share": gbt_share, "infer_ms": ns["mask_gbt"] / 1e6, "pre_blend_ms": pre_ms})
    mask_model = 1 if family == "gbt_cell" else 0

    # 8. both_extra_rungs: the smallest e for which every calib view renders at the calib bar (30.5 dB) or more with arm both
    both_pick = None
    calib_clean = True
    for e in [int(v) for v in cal["both_extra_choices"]]:
        trial = work / f"policy_both_e{e}.bin"
        CC.write_policy(str(trial), _policy_dict(C, margin=margin, tau=tau, mask_model=mask_model, both_extra=e,
                                                 cache=cache, rf=rf_arrays, gbt=gbt_arrays, lvl=lvl_arrays,
                                                 lvl_mode=lvl_mode))
        rows_e = _calib_render(ctx, sc, views["calib"]["path"], [(FULL, "none"), (DECIDING, SPEC_OF[DECIDING])],
                               work / f"calib_both_e{e}.csv", policy=trial)
        psn = [float(r["psnr_vs_full"]) for r in rows_e if r["arm"] == DECIDING]
        if psn and all(math.isfinite(p) and p >= CALIB_DB for p in psn):
            both_pick = e
            break
    if both_pick is None:
        both_pick = int(cal["both_extra_choices"][-1])
        calib_clean = False

    # 9. the final policy file, its sha256 recorded here; calib renders of every arm with the oracle at rung 0
    policy_path = work / "policy.bin"
    final = _policy_dict(C, margin=margin, tau=tau, mask_model=mask_model, both_extra=both_pick, cache=cache,
                         rf=rf_arrays, gbt=gbt_arrays, lvl=lvl_arrays, lvl_mode=lvl_mode)
    sha = CC.write_policy(str(policy_path), final)
    if fc.sha256_file(policy_path) != sha:
        raise fc.StepFailed(f"{name}: the policy file changed after it was written")
    oracle0 = work / "oracle_rung0_calib.bin"
    order = np.argsort(ca["view_id"])
    CC.write_oracle(str(oracle0), ca["view_id"][order], np.zeros(len(order), dtype=np.int32),
                    CC.pack_mask(need_ca[order]))
    calib_rows = _calib_render(ctx, sc, views["calib"]["path"], _pairs(const_level), work / "calib_all.csv",
                               policy=policy_path, oracle=oracle0)
    calib_psnr: Dict[str, Any] = {}
    for arm in ARM_NAMES:
        psn = [float(r["psnr_vs_full"]) for r in calib_rows if r["arm"] == arm]
        calib_psnr[arm] = {"median": SC.median(psn), "worst": min(psn), "at_calib_db": sum(p >= CALIB_DB for p in psn),
                           "views": len(psn)}
    base_psn = {r["view_id"]: float(r["psnr_vs_full"]) for r in calib_rows if r["arm"] == BASE}
    oracle_equal = all(_same_psnr(float(r["psnr_vs_full"]), base_psn[r["view_id"]])
                       for r in calib_rows if r["arm"] == "oracle_both")
    if not oracle_equal:
        raise fc.StepFailed(f"{name}: oracle_both at rung 0 differs from base_t03 on a calib view (the mask is wrong)")

    hit_calib = float(np.mean(hit0)) if hit0.size else 0.0
    picks = {"const_rung": const_rung, "const_level": const_level,
             "cache_setting": chosen_cache["setting"], "cache_clean": cache_clean, "cache_extra_rungs": e_cache,
             "cache_entries": int(np.asarray(cache["keys"]).size), "rf_setting": chosen_rf["setting"],
             "rf_clean": rf_clean, "gbt_tau": float(tau), "gbt_clean": bool(gbt_clean),
             "mask_family": family, "level_family": lvl_family, "level_margin": float(margin),
             "both_extra_rungs": both_pick}
    cal_clean = bool(cache_clean and rf_clean and gbt_clean and calib_clean)
    rec = {"scene": name, "policy": str(policy_path), "policy_sha256": sha, "oracle_calib": str(oracle0),
           "calibration": picks, "const_rung": const_rung, "const_level": const_level,
           "calibration_clean": cal_clean, "calib_psnr": calib_psnr,
           "oracle_both_rung0_equal_base": oracle_equal, "parity": parity, "fit": fit,
           "infer_ns_median": ns, "pre_blend_ms": pre_ms, "calib_hit_rate": hit_calib,
           "kept_share_calib": {"rf_union": rf_share, "gbt_cell": gbt_share}, "models": str(models),
           "cells": C}
    print(f"  policy: {name}: best constant rung {const_rung} (stop {const_level:g}); mask {family}, level {lvl_family} (margin {margin:.2f}), cache entries "
          f"{picks['cache_entries']}, calibration clean {cal_clean}, parity ok", flush=True)
    return {f"policy_slot_{slot}": rec}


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


def _twin_problems(rows: List[Dict[str, str]], pairs_: List[Tuple[str, str]]) -> List[str]:
    """Each control arm must give exactly the picture of its reference arm, view by view (empty when all do)."""
    out: List[str] = []
    for control, reference in pairs_:
        ref = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == reference}
        for r in rows:
            if r["arm"] == control and not _same_psnr(float(r["psnr_vs_full"]), ref[r["view_id"]]):
                out.append(f"{control} differs from {reference} on view {r['view_id']}")
    return out


def _quick_ladder_check(base: List[str], judged: Dict[str, Any], jt: Dict[str, Any], work: Path) -> Dict[str, Any]:
    """Quick run only (plan section 5): the tool's own stop:<level> render of every ladder level must give the same
    PSNR as the ladder pass (the truth file). A PSNR of 200 (the cap) on both sides counts as equal."""
    pairs = [(FULL, "none")] + [(f"lad{r}", f"stop:{LADDER[r]:.9g}") for r in range(RUNGS)]
    out = work / "quality_ladder.csv"
    _run_tool(base + ["--views", judged["path"], *_arm_args(pairs), "--quality-out", str(out)], work / "quality_ladder.log")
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
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"quality_slot_{slot}": None}
    name = sc["name"]
    views = _require_views(ctx, name)
    pol = _slot_out(ctx, "policy", name)
    policy_path = Path(pol["policy"])
    if fc.sha256_file(policy_path) != pol["policy_sha256"]:
        raise fc.StepFailed(f"{name}: the policy file changed since the policy stage")
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    res = int(ctx.p["res"])
    eps = float(CFG["contrib_eps"])
    C = int(pol["cells"])
    judged = views["judged"]
    pairs = _pairs(pol["const_level"])
    base = _scene_args(ctx, sc) + _cells_args(ctx)

    # the judged truth (untimed, no policy): per view the loosest passing rung and its own needed cells (the oracle)
    jt_dir = work / "truth_judged"
    jt_dir.mkdir(parents=True, exist_ok=True)
    ladder_arg = ",".join(f"{v:.9g}" for v in LADDER)
    _run_tool(base + ["--views", judged["path"], "--ladder", ladder_arg, "--truth-out", str(jt_dir),
                      "--truth-cellfeat", "0"], work / "truth_judged.log")
    jt = _load_truth(jt_dir, C, False)
    if len(jt["view_id"]) != int(judged["count"]):
        raise fc.StepFailed(f"{name}: {len(jt['view_id'])} judged truth rows, expected {judged['count']}")
    order = np.argsort(jt["view_id"])
    rungs = np.maximum(CC.loosest_rung(jt["psnr"], LEVEL_DB, SLACK_DB), 0).astype(np.int32)
    oracle = work / "oracle_judged.bin"
    CC.write_oracle(str(oracle), jt["view_id"][order], rungs[order],
                    CC.pack_mask(CC.needed(jt["cellmax"], eps)[order]))

    quality = work / "quality.csv"
    _run_tool(base + ["--views", judged["path"], "--policy", str(policy_path), "--oracle", str(oracle),
                      *_arm_args(pairs), "--quality-out", str(quality), "--bad-level", f"{BAD_LEVEL:.9g}"],
              work / "quality.log")
    rows = _read_rows(quality)
    _check_render_rows(rows, name, int(judged["count"]) * len(pairs), _specs(pol["const_level"]))
    twin_bad = _twin_problems(rows, [(TWIN, BASE), (CONST_TWIN, CONST)])
    if twin_bad:
        raise fc.StepFailed(f"{name}: control pictures differ from their baseline: " + "; ".join(twin_bad[:4]))
    ladder_check = _quick_ladder_check(base, judged, jt, work) if ctx.mode == "quick" else None

    picks = _screenshot_ids(rows, list(CFG["quality"]["screenshot_arms"]))
    ids = sorted({i for p in picks.values() for i in p.values()})
    shots: List[str] = []
    review_path = ""
    if ids:
        dumps = work / "dumps"
        dumps.mkdir(parents=True, exist_ok=True)
        dump_pairs = [p for p in pairs if p[0] == FULL or p[0] in picks]
        _run_tool(base + ["--views", judged["path"], "--policy", str(policy_path), "--oracle", str(oracle),
                          *_arm_args(dump_pairs), "--dump-views", ",".join(str(i) for i in ids),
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
    out_q = {"scene": name, "quality_csv": str(quality), "rows": len(rows), "screenshots": shots,
             "ladder_check": ladder_check,
             "screenshot_ids": picks, "review_sheet": review_path, "oracle": str(oracle), "policy_sha256": pol["policy_sha256"]}
    print(f"  quality: {name}: {len(rows)} rows; the review sheet {review_path or 'none'} holds the worst view of each "
          "arm: read it before any result is accepted", flush=True)
    ctx.metrics[f"quality_rows_{name}"] = float(len(rows))
    return {f"quality_slot_{slot}": out_q}


# -- time (one scene per stage) -----------------------------------------------------------------------------------------

def body_time_slot(ctx: Context, slot: int) -> Dict[str, Any]:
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
    if fc.sha256_file(Path(pol["policy"])) != pol["policy_sha256"]:
        raise fc.StepFailed(f"{name}: the policy file changed since the policy stage")
    work = ctx.stage_dir
    pairs = _pairs(pol["const_level"])
    timed = views["timed"]
    timing = work / f"timing_{name}.csv"
    overhead = work / f"overhead_{name}.txt"
    repeats = int(ctx.p["repeats"])
    order_seed = int(CFG["timing"]["order_seed"]) + slot
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", timed["path"], "--policy", pol["policy"],
                                                         "--oracle", q["oracle"], *_arm_args(pairs),
                                                         "--timing-out", str(timing), "--repeats", str(repeats),
                                                         "--order-seed", str(order_seed),
                                                         "--overhead-out", str(overhead)],
              work / f"time_{name}.log")
    rows = _read_rows(timing)
    n_expected = int(timed["count"]) * repeats * len(pairs)
    if len(rows) != n_expected:
        raise fc.StepFailed(f"{name}: {len(rows)} timed frames, expected {n_expected}")
    timed_ids = {int(r["view_id"]) for r in _read_rows(Path(timed["path"]))}
    qrows = [r for r in _read_rows(Path(q["quality_csv"])) if int(r["view_id"]) in timed_ids]
    bad = [r for r in rows if str(r.get("ok", "")).strip() != "1"]
    if bad:
        raise fc.StepFailed(f"{name}: {len(bad)} timed frames are not ok")
    problems = SC.timing_problems(rows, qrows, ARM_NAMES)
    if problems:
        raise fc.StepFailed(f"{name}: " + "; ".join(problems))
    after = _power(ctx.mode)
    if not after["ok"]:
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + after["message"])
    return {f"time_slot_{slot}": {"scene": name, "timing_csv": str(timing), "overhead_file": str(overhead),
                                  "frames": len(rows), "order_seed": order_seed, "power_before": before,
                                  "power_after": after}}


# -- summary (the deciding stage) ---------------------------------------------------------------------------------------

def _pct(x: Any, nd: int = 2) -> str:
    return "n/a" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{float(x):.{nd}f} %"


PART_KEYS = ("decide_ns", "frustum_ns", "emit_ns", "sort_ns", "blend_ns")


def _scene_numbers(ctx: Context, sc: Dict[str, Any], warm: int) -> Dict[str, Any]:
    name = sc["name"]
    q = _slot_out(ctx, "quality", name)
    t = _slot_out(ctx, "time", name)
    pol = _slot_out(ctx, "policy", name)
    qrows = _read_rows(Path(q["quality_csv"]))
    trows = _read_rows(Path(t["timing_csv"]))
    judged_n = int(ctx.out["views"][name]["judged"]["count"])
    per_view = SC.view_medians(trows, warm_repeats=warm)
    # The ratio of every arm against the gate's baseline (const_best) and against winner 220's arm (reported only):
    # the same routine for both, with the same seeded 95 % range.
    ratios = SC.ratio_table(per_view, CONST)
    ratios_base = SC.ratio_table(per_view, BASE)
    const_views = sum(1 for (_, a) in per_view if a == CONST)
    base_views = sum(1 for (_, a) in per_view if a == BASE)
    specs = _specs(pol["const_level"])
    arms: Dict[str, Any] = {}
    for arm in ARM_NAMES:
        rs = [1.0] * const_views if arm == CONST else ratios.get(arm, [])
        rs_base = [1.0] * base_views if arm == BASE else ratios_base.get(arm, [])
        med_c, lo_c, hi_c = _ratio_stats(rs)
        med_b, lo_b, hi_b = _ratio_stats(rs_base)
        psn = [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == arm]
        mine = [r for r in trows if r["arm"] == arm and int(r["repeat"]) >= warm]
        tot = sum(float(r["total_ns"]) for r in mine)
        parts = {p: (sum(float(r[p]) for r in mine) / len(mine) if mine else float("nan")) for p in PART_KEYS}
        arms[arm] = {"median_ratio": med_c, "ci_lo": lo_c, "ci_hi": hi_c,
                     "saving_pct": (1.0 - med_c) * 100.0 if rs else float("nan"),
                     "base_median_ratio": med_b, "base_ci_lo": lo_b, "base_ci_hi": hi_b,
                     "views": len(psn), "counts": {f"at_{int(db)}": sum(1 for p in psn if p >= db) for db in DB_LEVELS},
                     "worst_db": min(psn) if psn else float("nan"),
                     "median_db": SC.median(psn) if psn else float("nan"),
                     "ms_per_frame": (tot / len(mine) / 1e6) if mine else float("nan"),
                     "part_ns": parts,
                     "hit_share": (sum(int(float(r["hit"])) == 1 for r in mine) / len(mine)) if mine else float("nan"),
                     "rung_hist": [sum(int(float(r["rung"])) == k for r in mine) for k in range(RUNGS)]}
    gate_rows = {arm: _gate_row(name, arms[arm]["median_ratio"], arms[arm]["ci_hi"],
                                [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == arm])
                 for arm in JUDGED}
    for arm in JUDGED:
        if arms[arm]["views"] != judged_n:
            gate_rows[arm]["all_views_at_level"] = 0.0  # a missing judged view never passes
        mine_lost = [float(r["largest_lost_region_share"]) for r in qrows if r["arm"] == arm]
        arms[arm]["lost_median_share"] = SC.median(mine_lost) if mine_lost else float("nan")
        arms[arm]["lost_max_share"] = max(mine_lost) if mine_lost else float("nan")
    # Benefit over the constant (counted and stated, not criteria): rungs used on the judged views against const_best.
    const_rung_of = {r["view_id"]: _rung_of_row(r, specs) for r in qrows if r["arm"] == CONST}
    const_psn = {r["view_id"]: float(r["psnr_vs_full"]) for r in qrows if r["arm"] == CONST}
    benefit: Dict[str, Any] = {}
    for arm in JUDGED:
        rows_a = [r for r in qrows if r["arm"] == arm]
        rungs = [_rung_of_row(r, specs) for r in rows_a]
        looser = sum(1 for r, k in zip(rows_a, rungs) if k > const_rung_of[r["view_id"]])
        tighter = sum(1 for r, k in zip(rows_a, rungs) if k < const_rung_of[r["view_id"]])
        benefit[arm] = {"rung_hist": [rungs.count(k) for k in range(RUNGS)], "distinct_rungs": len(set(rungs)),
                        "views": len(rows_a), "looser": looser, "equal": len(rows_a) - looser - tighter,
                        "tighter": tighter,
                        "arm_ok_const_under": sum(1 for r in rows_a if const_psn[r["view_id"]] < LEVEL_DB
                                                  and float(r["psnr_vs_full"]) >= LEVEL_DB)}
    under = sorted(vid for vid, p in const_psn.items() if p < LEVEL_DB)
    twin_ok = (STOP.check_twin(arms[TWIN]["base_median_ratio"], float(CFG["twin_tolerance"]))
               and STOP.check_twin(arms[CONST_TWIN]["median_ratio"], float(CFG["twin_tolerance"])))
    truth = _slot_out(ctx, "truth", name)
    entries = int(pol["calibration"]["cache_entries"])
    return {"scene": name, "judged_views": judged_n, "arms": arms, "gate_rows": gate_rows,
            "const_rung": int(pol["const_rung"]), "const_level": float(pol["const_level"]),
            "benefit": benefit, "const_under_floor_views": under,
            "twin_ok": twin_ok, "per_view": {f"{k[0]}|{k[1]}": v for k, v in per_view.items()},
            "screenshots": q["screenshots"], "review_sheet": q["review_sheet"], "policy": pol,
            "policy_bytes": os.path.getsize(pol["policy"]), "cells_bytes": os.path.getsize(truth["cells_json"]),
            "cache_entries": entries, "cache_bytes": entries * CACHE_ENTRY_BYTES,
            "ladder_check": q.get("ladder_check"),
            "power_before": t["power_before"], "power_after": t["power_after"]}


def _ratio_stats(rs: Sequence[float]) -> Tuple[float, float, float]:
    """(median, lower and upper end of the seeded 95 % range) of per-view ratios; NaN when there are none."""
    if not rs:
        return float("nan"), float("nan"), float("nan")
    lo, hi = STOP.split_bootstrap_ci(list(rs), resamples=int(CFG["timing"]["bootstrap_resamples"]),
                                     seed=int(CFG["timing"]["bootstrap_seed"]),
                                     alpha=float(CFG["timing"]["bootstrap_alpha"]))
    return SC.median(rs), lo, hi


def _gate_row(name: str, median: float, ci_hi: float, psnrs: Sequence[float]) -> Dict[str, Any]:
    """One scene's row of the gate (decision 397): the median per-view ratio against const_best and the upper end of
    its 95 % range both at or below GATE_RATIO_MAX, and every judged view at the floor. NaN is never a pass."""
    m_ok = math.isfinite(median) and median <= GATE_RATIO_MAX
    h_ok = math.isfinite(ci_hi) and ci_hi <= GATE_RATIO_MAX
    return {"unit": name, "median_ratio_vs_const_ok": 1.0 if m_ok else 0.0,
            "ci_upper_vs_const_ok": 1.0 if h_ok else 0.0,
            "all_views_at_level": 1.0 if STOP.all_at_level(psnrs, LEVEL_DB) else 0.0}


def _rung_of_row(r: Dict[str, str], specs: Dict[str, str]) -> int:
    """The ladder rung a quality row used: its rung column, or for a fixed-level arm the rung of its level (cells at
    0.03 is rung 0). -1 when the arm has no ladder level."""
    rung = int(float(r.get("rung", -1) or -1))
    if rung >= 0:
        return rung
    level = _spec_level(specs[r["arm"]])
    return LADDER.index(level) if level is not None and level in LADDER else -1


def _md_table(header: List[str], rows: List[List[str]]) -> List[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return out


def body_summary(ctx: Context) -> Dict[str, Any]:
    scs = _scenes(ctx.mode)
    warm = int(CFG["timing"]["warm_repeats"])
    source = ctx.out.get("source_check", {})
    numbers = [_scene_numbers(ctx, sc, warm) for sc in scs]
    offline = sum(float(v) for k, v in ctx.out.items() if k.startswith(("elapsed_truth_", "elapsed_policy_")))

    views_ok = all(min(ctx.out["views"][sc["name"]]["smallest_angle_deg"].values()) >= float(CFG["views"]["min_angle_deg"])
                   for sc in scs)
    reorder_ok = all(float(_slot_out(ctx, "truth", sc["name"])["reorder"]["psnr_min"]) >= 60.0 for sc in scs)
    twin_ok = all(n["twin_ok"] for n in numbers)
    power_ok = all(n["power_before"]["ok"] and n["power_after"]["ok"] for n in numbers)
    parity_ok = all(_slot_out(ctx, "policy", sc["name"])["oracle_both_rung0_equal_base"] for sc in scs)
    validity: Dict[str, Optional[bool]] = {
        "pins and decode hashes equal winner 220's and idea 219's": bool(source.get("pins_match")) and bool(source.get("decode_equal_219_220")),
        "new views at least 2 degrees from every reference view and between sets": views_ok,
        "reorder check (cell order against file order) at 60 dB or more": reorder_ok,
        "base_twin and const_twin: picture equal and time within 1.5 % of their baselines": twin_ok,
        "const_best at 30 dB or more on every judged view (else no fair constant: INCOMPLETE for the owner)":
            all(not n["const_under_floor_views"] for n in numbers),
        "oracle_both at rung 0 equal to base_t03 on calib views": parity_ok,
        "Turbo before and after each timed stage": power_ok,
        "every stage ran (renders, parity, counts, C++ against the flat reference)": all(n["judged_views"] > 0 for n in numbers),
    }
    broken = [k for k, v in validity.items() if v is False]
    deciding_rows = [n["gate_rows"][DECIDING] for n in numbers]
    result = GATE_SPEC.evaluate(deciding_rows)

    # reported_arms.json: the gated baseline is const_best (decision 397); each arm's ratio against it, per scene
    # (median over the timed views of the scene)
    report_arms: List[Dict[str, Any]] = []
    notes = {
        "full": "reference picture (the engine's stop level 0.0001); time reported",
        "base_t03": "reported: winner 220's arm (stop 0.03, no cells); not a criterion",
        "base_twin": "reported control: winner 220's arm again",
        "const_best": "GATED baseline: the best constant stop level of the scene (chosen on calib views)",
        "const_twin": "control: the best constant again",
        "frustum_t03": "reported: cells skipped by the exact box test against the frustum only",
        "cells": "judged: cache mask (model on a miss), stop 0.03",
        "level": "judged: stop level per view from the cache (model on a miss)",
        "both": "judged, DECIDES: cells and level together",
        "both_model": "reported: as both with the cache off (the model answers every view)",
        "oracle_both": "reported ceiling: own measured mask and loosest level, no error",
    }
    for arm in ARM_NAMES:
        per: Dict[str, float] = {}
        for n in numbers:
            pv = n["per_view"]
            vals = []
            for k in [k for k in pv if k.endswith("|" + CONST)]:
                vid = k.split("|")[0]
                a_key, g_key = f"{vid}|{arm}", f"{vid}|{CONST}"
                if a_key in pv and pv[g_key] > 0:
                    vals.append(pv[a_key] / pv[g_key])
            per[n["scene"]] = SC.median(vals) if vals else float("nan")
        report_arms.append({"name": arm, "ratio_vs_gated": per, "real_method": arm not in (FULL, "oracle_both"),
                            "winner": None, "note": notes.get(arm, "")})
    RA.write_reported_arms(ctx.root, gated=CONST, arms=report_arms, written_by="flow",
                           evidence="every arm timed on the same timed views in one run; ratio against const_best "
                                    "(median over the timed views of each scene)")

    # The summary text.
    lines: List[str] = [f"# Idea 230: splat cells and a per-view stop level ({ctx.mode} run)", ""]
    lines.append("## Deciding numbers (arm both, the idea)")
    lines.append("")
    for n in numbers:
        g = n["arms"][DECIDING]
        lines.append(f"- **{n['scene']}**: best constant stop {n['const_level']:g} (rung {n['const_rung']}); both is "
                     f"{_pct(g['saving_pct'])} faster than it (median per-view ratio {g['median_ratio']:.4f}, 95 % range "
                     f"{g['ci_lo']:.4f} to {g['ci_hi']:.4f}; gate at or below {GATE_RATIO_MAX:g}); "
                     f"{g['counts'][LEVEL_KEY]} of {g['views']} judged views at {LEVEL_DB:g} dB or more (worst {g['worst_db']:.2f} dB)")
    lines.append("")
    lines.append("Validity: " + ", ".join(f"{k} {'yes' if v else ('NO' if v is False else 'not run')}"
                                          for k, v in validity.items()) + ".")
    lines.append("")
    lines.append("## Three judged arms (own verdict each, same function)")
    for arm in JUDGED:
        verdict = GATE_SPEC.evaluate([n["gate_rows"][arm] for n in numbers]).verdict
        lines.append(f"- {arm}: reported verdict {verdict.lower()} (" +
                     "; ".join(f"{n['scene']} {n['arms'][arm]['saving_pct']:.2f} % faster, worst {n['arms'][arm]['worst_db']:.2f} dB"
                               for n in numbers) + ")")
    lines.append("")
    lines.append(f"## Quality given up and memory used (stated, not a criterion beyond the {LEVEL_DB:g} dB floor)")
    lines.append("")
    lines.append("Memory in MB (1 MB = 1,000,000 bytes): file sizes on disk and the cache entry count times the entry "
                 f"size of {CACHE_ENTRY_BYTES} bytes. All judged arms read the same policy and cells files.")
    for n in numbers:
        b = n["arms"][BASE]
        for arm in JUDGED:
            a = n["arms"][arm]
            lines.append(f"- {n['scene']} {arm}: worst view {a['worst_db']:.2f} dB (base_t03 {b['worst_db']:.2f} dB), "
                         f"median view {a['median_db']:.2f} dB (base_t03 {b['median_db']:.2f} dB); policy file "
                         f"{n['policy_bytes'] / 1e6:.2f} MB, cells file {n['cells_bytes'] / 1e6:.2f} MB, cache "
                         f"{n['cache_entries']} entries = {n['cache_bytes'] / 1e6:.2f} MB")
    lines.append("")
    lines.append("## Benefit over the best constant (counted and stated, not criteria)")
    lines.append("")
    lines.append("Best constant per scene: " + "; ".join(f"{n['scene']} stop {n['const_level']:g} (rung {n['const_rung']})"
                                                       for n in numbers)
                 + ". Do the scenes need different constants? "
                 + ("yes" if len({n["const_rung"] for n in numbers}) > 1 else "no") + ".")
    for n in numbers:
        for arm in JUDGED:
            b = n["benefit"][arm]
            lines.append(f"- {n['scene']} {arm}: rungs used {b['rung_hist']} ({b['distinct_rungs']} distinct); "
                         f"looser than const_best on {b['looser']} of {b['views']} judged views, equal on {b['equal']}, "
                         f"tighter on {b['tighter']}; {b['arm_ok_const_under']} views where const_best is under "
                         f"{LEVEL_DB:g} dB and the arm is at {LEVEL_DB:g} dB or more; const_best under the floor on "
                         f"{len(n['const_under_floor_views'])} views")
    lines.append("")
    lines.append("## Arms (per scene)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        specs_n = _specs(n["const_level"])
        for arm in ARM_NAMES:
            a = n["arms"][arm]
            body.append([arm, specs_n[arm], f"{a['median_ratio']:.4f}", f"{a['ci_lo']:.4f} to {a['ci_hi']:.4f}",
                         f"{a['base_median_ratio']:.4f}", _pct(a["saving_pct"]),
                         f"{a['counts'][LEVEL_KEY]}/{a['views']}", f"{a['worst_db']:.2f}"])
        lines += _md_table(["arm", "spec", "time ratio vs const_best", "95 % range", "time ratio vs base_t03", "saving",
                            f"at {LEVEL_DB:g} dB", "worst view dB"], body)
        lines.append("")
    lines.append("")
    lines.append("## Time by part (ms per frame and share, decide included; measured, reported)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm in ARM_NAMES:
            a = n["arms"][arm]
            tot = sum(a["part_ns"][p] for p in PART_KEYS) or float("nan")
            body.append([arm, f"{a['ms_per_frame']:.2f}"] + [_pct(100 * a["part_ns"][p] / tot) for p in PART_KEYS]
                        + [_pct(100 * a["hit_share"]) if math.isfinite(a["hit_share"]) else "n/a"])
        lines += _md_table(["arm", "ms per frame", "decide", "frustum", "projection and emit", "sort", "blend",
                            "cache hits"], body)
    lines.append("")
    lines.append("## Hit rate and rung histogram (timed views)")
    for n in numbers:
        for arm in ("cells", "level", "both"):
            lines.append(f"- {n['scene']} {arm}: rungs {n['arms'][arm]['rung_hist']}, hit share "
                         f"{_pct(100 * n['arms'][arm]['hit_share'])}")
    lines.append("")
    lines.append("## Inference per part (CPU, microseconds, median)")
    for n in numbers:
        ns = _slot_out(ctx, "policy", n["scene"])["infer_ns_median"]
        lines.append(f"- {n['scene']}: " + ", ".join(f"{k} {v / 1000.0:.2f}" for k, v in ns.items()))
    lines.append("")
    lines.append("## Calibration picks (calib views only) and calibration_clean")
    for n in numbers:
        pol = _slot_out(ctx, "policy", n["scene"])
        lines.append(f"- {n['scene']}: {json.dumps(pol['calibration'])}; calibration_clean {pol['calibration_clean']}")
    lines.append("")
    lines.append("## Parity (C++ scorer against the flat reference, calib views)")
    for n in numbers:
        lines.append(f"- {n['scene']}: {json.dumps(_slot_out(ctx, 'policy', n['scene'])['parity'])}")
    lines.append("")
    lines.append("## Offline cost")
    lines.append(f"- truth and policy stages together: {offline / 60.0:.1f} minutes (not in any frame)")
    lines.append("")
    lines.append("## Lost parts (reported only, never a criterion)")
    for n in numbers:
        lines.append(f"- {n['scene']}: " + "; ".join(
            f"{arm} median lost share {_pct(100 * n['arms'][arm]['lost_median_share'])}, largest "
            f"{_pct(100 * n['arms'][arm]['lost_max_share'])}" for arm in JUDGED))
    lines.append("")
    lines.append("## Pictures to read before any result is accepted")
    for n in numbers:
        lines.append(f"- {n['scene']}: review sheet `{n['review_sheet'] or 'none'}`; {len(n['screenshots'])} screenshots")
    lines.append("")
    lines.append("## Limits")
    lines += [
        "- One CPU thread, reference renderer; orbit views only (three distance bands, all looking at the scene centre).",
        "- No flicker test between frames; the cache covers the orbit zones only; one colour per splat.",
        "- No GPU, no multi-thread renderer; nothing trains on a GPU; trees are fitted on the CPU.",
        "- Not claimed: a new technique; views from inside the scene; that the model is needed; that the saving carries to other scenes.",
    ]
    lines.append("")
    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path = report_dir / "summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    js_path = report_dir / "summary.json"
    js_path.write_text(json.dumps({"validity": validity, "broken": broken,
                                   "gate_rows": deciding_rows, "scenes": numbers, "verdict": result.verdict},
                                  indent=2, default=str), encoding="utf-8")
    for n in numbers:
        ctx.metrics[f"median_ratio_both_{n['scene']}"] = float(n["arms"][DECIDING]["median_ratio"])
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only; the gate is not judged (one scene, few views). Report: " + str(md_path))
    if broken:
        raise Incomplete("INCOMPLETE: validity line(s) broken: " + ", ".join(broken) + f" (see {md_path})")
    return {**Context.decide_gate(result, report=str(md_path), note="arm both decides; see summary.md"),
            "summary_json": str(js_path), "summary_md": str(md_path)}


# -- stages -----------------------------------------------------------------------------------------------------------

def _truth_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_truth_slot(ctx, slot)


def _policy_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_policy_slot(ctx, slot)


def _quality_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_quality_slot(ctx, slot)


def _time_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: body_time_slot(ctx, slot)


STAGES = [
    _stage("source", body_source, "the tool and the scene files pinned (equal to winner 220's and idea 219's), decode "
                                  "hashes equal, header checks, arm list, tabular versions, power plan recorded"),
    _stage("views", body_views, "per scene: decode; judged view lists, then calib, then train, clear of the reference "
                                "lists and of each other by 2 degrees; a contact sheet"),
    *[_stage(f"truth_{nm}", _truth_body(i), f"{nm}: cells file, reorder check, ladder pass on train and calib, cell features")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"policy_{nm}", _policy_body(i), f"{nm}: tree fits (tabular venv), calibration on calib views, policy "
                                              "file and its sha256, inference timing, parity, calib renders")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"quality_{nm}", _quality_body(i), f"{nm}: judged truth, oracle file, every judged view and arm untimed, "
                                                "screenshots and review sheet")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"time_{nm}", _time_body(i), f"timed frames of {nm}: seeded shuffled arm order, every frame ok, tile keys "
                                          "equal to the quality pass, Turbo before and after")
      for i, nm in enumerate(SCENE_NAMES)],
    _stage("summary", body_summary, "deciding numbers, validity lines, the three judged verdicts, time by part, hit "
                                    "rate, calibration picks, lost parts; reported_arms.json; the GateSpec decision"),
]

# The confirmed decode hashes and the stage limits are left out of the resume key (as idea 220): a raised limit or a
# filled-in hash must not re-run the finished stages.
_CONFIG_FOR_RESUME = {k: v for k, v in CFG.items()
                      if k not in ("decode_confirmed", "stages") and not k.startswith("_")}

PARAMS = Params(
    common=dict(config=_CONFIG_FOR_RESUME),
    full=dict(res=int(CFG["res"]), cells_depth=int(CFG["cells_depth"]), train=int(CFG["views"]["train"]["count"]),
              calib=int(CFG["views"]["calib"]["count"]), timed=int(CFG["views"]["timed"]["count"]),
              quality_only=int(CFG["views"]["quality_only"]["count"]), repeats=int(CFG["timing"]["repeats"]),
              infer_calls=int(CFG["timing"]["infer_calls"]), tree_cap=1000000, guard=dict(CFG["views"]["guard"])),
    quick=dict(res=int(CFG["quick"]["res"]), cells_depth=int(CFG["quick"]["cells_depth"]),
               train=int(CFG["quick"]["train"]), calib=int(CFG["quick"]["calib"]), timed=int(CFG["quick"]["timed"]),
               quality_only=int(CFG["quick"]["quality_only"]), repeats=int(CFG["quick"]["repeats"]),
               infer_calls=int(CFG["quick"]["infer_calls"]), tree_cap=int(CFG["quick"]["tree_cap"]),
               guard=dict(CFG["quick"]["guard"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=[f"time_{nm}" for nm in SCENE_NAMES])


def _main(argv: List[str]) -> int:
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
