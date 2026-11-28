"""Idea 219 -- the constant splat cutoff of idea 215 on real captured scenes (CPU tile renderer only, one thread).

Four scenes (bonsai, truck, garden, stump) read from `.ksplat` files by this idea's own reader. Per scene: three fixed
view sets on an orbit round the viewer demo's look-at point (tuning, timed, quality-only); the engine's oracle sweep on
the tuning views gives five candidate constants; the deepest one that holds the quality level on the tuning views is
the scene's gated arm, frozen before any judged view is rendered (no fallback: a scene where none holds has no gated
arm and is a FAIL in that scene); quality is measured untimed on the judged views; the frames are timed scene by
scene; the gate is idea 215's gate in every scene (decisions 351 and 352, configs/flow.json).

  run_all.bat --quick     wiring only: bonsai_trimmed, 256 x 256, 4 tuning and 6 judged views; ends INCOMPLETE by design
  run_all.bat --full      the full run (--full is required on purpose)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_source ... 18_summary):
  source    the tool and the scene files pinned; the header checks from Python; arm rules; the 512 or 384 choice
            recorded from the pilot; the power plan (Turbo)
  decode    the tool decodes each scene: round numbers, value sanity, decode_report.json, the robust radius
  look      twelve pictures per scene with the full sort (six from the demo distance, six from the closest camera
            band), as one contact sheet per reading (rotation order x colour bytes); the run goes on only when
            configs/flow.json holds the sha256 of the confirmed sheet
  views     refuses unconfirmed decode pictures; seeded camera candidates with the clutter guard; three fixed lists
            per scene, hashed; a contact sheet of the accepted views
  tune_bonsai, tune_truck, tune_garden, tune_stump
            one scene each: the engine's oracle sweep on the tuning views (down to 25 dB); the five candidate
            constants; their quality on the tuning views
  freeze    the gated arm per scene (the deepest candidate that holds the level on the tuning views, or none); the
            constants file written and hashed
  quality_bonsai, quality_truck, quality_garden, quality_stump
            one scene each: every judged view and arm, untimed: PSNR, lost parts, counters, engine parity, screenshots
  time_bonsai, time_truck, time_garden, time_stump
            the timed frames of one scene: arms in a seeded shuffled order, every frame ok, tile keys equal to the
            quality pass, the power plan read before and after
  summary   the deciding numbers per scene, validity lines, time by part, quality tables, lost regions, the gate

The verdict is decided only by ctx.decide_gate; a broken validity line is INCOMPLETE or ERROR, never a FAIL.
No network exists in this idea: nothing is trained and nothing is inferred.
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np  # pictures and one 3 x 3 eigen solve only; no random numbers in this flow

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ksplat_header as KH  # noqa: E402  (this idea's header reader)
import scene_core as SC  # noqa: E402  (this idea's pure helpers)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
CONST_ARMS: List[str] = [a["name"] for a in ARMS if a["spec"] == "const"]
TWIN_ARM: str = CFG["twin_arm"]
LEAN_ARM: str = CFG["lean_arm"]
INF_ARM: str = CFG["inf_arm"]
STOP_ARM: str = CFG["stop_arm"]
FLOOR_ARM: str = CFG["floor_arm"]
NEAR_FRAC = float(CFG["near_frac_of_demo_distance"])
LEVEL: Dict[str, Any] = CFG["gate_level"]
DECLARED = CFG["declared"]
GATE = CFG["gate_text"]
DB_LEVELS = tuple(float(v) for v in CFG["quality"]["db_levels"])
SCREEN_ARMS: List[str] = list(CFG["screenshot_arms"])
SLOTS: List[str] = [s["name"] for s in CFG["scenes"]]
READINGS: List[Tuple[str, str]] = [(r, c) for r in ("wxyz", "xyzw") for c in ("display", "linear")]
SETS = ("tuning", "timed", "quality_only")
RES_FULL = int(CFG["res_switch"]["fallback_res"] if CFG["res_switch"]["use_fallback"] else CFG["res"])

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene",
    criteria=(Criterion("faster_ci_upper_below_1", "==", 1), Criterion("quality_level_holds", "==", 1),
              Criterion("no_view_under_floor", "==", 1)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SLOTS), model_scored=False,
    baseline=CFG["gate_baseline"], notes=CFG["gate_notes"],
)

_STAGE: Dict[str, float] = {"deadline": float("inf")}


def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout. Past the limit the stage is a step failure."""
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


# -- scenes, pins, tool, power ------------------------------------------------------------------------------------

def _scenes(mode: str) -> List[Dict[str, Any]]:
    return [CFG["quick_scene"]] if mode == "quick" else list(CFG["scenes"])


def _reading_key(reading: Optional[Dict[str, str]] = None) -> str:
    rd = reading or CFG["decode_reading"]
    return f"{rd['rot_order']}/{rd['colour_bytes']}"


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
    """The power plan reading, as a record: a timed stage needs Turbo, read before and after (never trusted alone)."""
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _vec(xs: Any) -> str:
    return ",".join(f"{float(x):.9g}" for x in xs)


def _scene_args(ctx: Context, sc: Dict[str, Any], *, reading: Optional[Dict[str, str]] = None,
                radius: Optional[float] = None, max_keys: Optional[int] = None) -> List[str]:
    """The tool's common arguments for one scene: the file, the size, the demo camera, the reading, the reserve."""
    rd = reading or CFG["decode_reading"]
    args = [str(TOOL), "--scene", str(fc.REPO / sc["file"]), "--res", str(int(ctx.p["res"])),
            "--look-at", _vec(sc["look_at"]), "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]),
            "--rot-order", rd["rot_order"], "--colour", rd["colour_bytes"],
            "--near-frac", f"{NEAR_FRAC:.9g}",  # a share of the demo camera distance (not of the robust radius)
            "--max-keys", str(int(max_keys or CFG["max_tile_keys_default"]))]
    if radius is not None:
        args += ["--robust-radius", f"{float(radius):.9g}"]
    return args


def _run_tool(args: List[str], log: Path) -> None:
    """The tool with a hard limit (what is left of the stage's own limit): past it the process is killed and the
    step fails. Exit 0 only. The output goes to the log file as it is written, so a watcher can read the progress
    lines. The binary goes into the ledger."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with "
                         "playground/219_constant_splat_cutoff_real_scenes/cpp/build_tool.bat")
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
    with Path(path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _slot_out(ctx: Context, prefix: str, name: str) -> Dict[str, Any]:
    """The output of the per-scene stage of a scene (tune, quality or time): the slot whose "scene" is `name`."""
    for i in range(len(SLOTS)):
        rec = ctx.out.get(f"{prefix}_slot_{i}")
        if rec and rec.get("scene") == name:
            return rec
    raise fc.StepFailed(f"{name}: no {prefix} stage output for it")


def _arm_pairs(constants: Dict[str, str], names: Optional[List[str]] = None) -> List[Tuple[str, str]]:
    """(name, tool spec) of the arms of one scene, from its frozen constants (text form)."""
    floats = {k: (SC.INF if v == "inf" else float(v)) for k, v in constants.items()}
    pairs = SC.resolve_arms(ARMS, floats)
    return [p for p in pairs if names is None or p[0] in names]


# -- pictures ------------------------------------------------------------------------------------------------------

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


# -- 01 source -----------------------------------------------------------------------------------------------------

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
        raise Incomplete(f"not set up: {len(missing)} input(s) missing, for example {missing[0]}; the run needs "
                         "the built tool and the scene files under external/splat_scenes/markkellogg")
    unpinned, bad = pin_problems(pins, targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned) + " (configs/flow.json, see the _todo keys)")

    # The header checks from Python (round numbers), before the tool decodes anything.
    headers: Dict[str, Any] = {}
    for sc in scs:
        hd = KH.read_header(fc.REPO / sc["file"])
        problems = list(hd["problems"])
        if not problems and int(hd["splat_count"]) != int(sc["splats"]):
            problems.append(f"the header holds {hd['splat_count']} splats, the config says {sc['splats']}")
        if not problems and any(int(s["bytes_per_splat"]) != 24 for s in hd["sections"]):
            problems.append("a section does not use 24 bytes per splat (this idea reads the degree 0 files)")
        if problems:
            raise fc.StepFailed(f"{sc['name']}: the file header fails the checks: " + "; ".join(problems))
        headers[sc["name"]] = {"splats": hd["splat_count"], "sections": hd["section_count"],
                               "level": hd["compression_level"], "file_bytes": hd["file_bytes"],
                               "scene_centre": hd["scene_centre"]}

    # The arm rules, checked before any run (with a stand-in constant).
    SC.arm_args(SC.resolve_arms(ARMS, {a: 0.5 for a in CONST_ARMS}))
    for name in (TWIN_ARM, LEAN_ARM, INF_ARM, STOP_ARM, FLOOR_ARM, "full", *SCREEN_ARMS):
        if name not in ARM_NAMES:
            raise fc.StepFailed(f"configs/flow.json names the arm {name}, but the arm list does not hold it")
    tcfg = CFG["tune"]
    if (tcfg["floor_constant"]["name"] != FLOOR_ARM
            or sorted([*tcfg["percentiles"], FLOOR_ARM]) != sorted(CONST_ARMS)):
        raise fc.StepFailed("the tuned constants in the arm list do not match tune.percentiles plus the floor constant")
    levels = [float(v) for v in tcfg["report_levels_db"]]
    for need in (tcfg["floor_db"], tcfg["floor_constant"]["floor_db"], tcfg["floor_constant"]["share_db"]):
        if float(need) not in levels or float(need) < float(tcfg["sweep_floor_db"]):
            raise fc.StepFailed(f"tune.report_levels_db must hold {need} dB, and the sweep must reach down to it")

    # The image size: decided from the pilot before the full run (decision 351).
    sw = CFG["res_switch"]
    if mode == "full":
        want = SC.res_choice(sw.get("pilot_frame_s"), float(sw["threshold_s"]), int(CFG["res"]),
                             int(sw["fallback_res"]))
        if want is None:
            raise Incomplete("the image size is not decided: run scripts/pilot_frame_time.py and record its seconds "
                             "per frame in configs/flow.json (res_switch.pilot_frame_s; see _res_switch_todo)")
        if want != RES_FULL:
            raise Incomplete(f"the pilot's {float(sw['pilot_frame_s']):.2f} s per frame asks for {want} x {want}, "
                             f"but res_switch.use_fallback gives {RES_FULL} x {RES_FULL}; set it and start again")
    power = _power(mode)
    if not power["ok"]:
        raise Incomplete("BLOCKED: power plan: " + power["message"] + " (the timed stages need Turbo)")
    frozen = {"arms": ARMS, "scenes": scs, "gate_level": LEVEL, "twin_tolerance": CFG["twin_tolerance"],
              "views": CFG["views"], "tune": CFG["tune"], "timing": CFG["timing"], "quality": CFG["quality"],
              "decode_reading": CFG["decode_reading"], "res": int(ctx.p["res"]), "res_switch": sw,
              "near_frac_of_demo_distance": NEAR_FRAC, "key_reserve_factor": CFG["key_reserve_factor"],
              "key_reserve_floor": CFG["key_reserve_floor"], "no_gate_rule": CFG["no_gate_rule"]}
    (ctx.stage_dir / "frozen.json").write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    return {"tool": str(TOOL), "pins_match": True, "headers": headers, "power_source": power,
            "res_used": int(ctx.p["res"])}


# -- 02 decode -----------------------------------------------------------------------------------------------------

def _interval_215(report: Dict[str, Any], sc: Dict[str, Any]) -> List[float]:
    """What idea 215's bounds-based depth interval would be for the demo camera (shown to say why it is not used)."""
    pos = np.asarray(sc["position"], dtype=np.float64)
    fwd = np.asarray(sc["look_at"], dtype=np.float64) - pos
    fwd /= np.linalg.norm(fwd)
    lo = np.asarray(report["bounds_3sigma_min"], dtype=np.float64)
    hi = np.asarray(report["bounds_3sigma_max"], dtype=np.float64)
    zs = [float(np.dot(np.where([c & 1, c & 2, c & 4], hi, lo) - pos, fwd)) for c in range(8)]
    return [min(zs), max(zs)]


def body_decode(ctx: Context) -> Dict[str, Any]:
    info: Dict[str, Any] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        report_path = ctx.stage_dir / name / "decode_report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        _run_tool(_scene_args(ctx, sc) + ["--decode-report", str(report_path)], ctx.stage_dir / name / "decode.log")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        problems = SC.sanity_problems(report, CFG["sanity"])
        if problems:
            raise fc.StepFailed(f"{name}: the decoded values fail the checks: " + "; ".join(problems)
                                + f" (see {report_path})")
        # Cross-checks from the splats themselves: reported, not used.
        centre = np.asarray(report["opacity_weighted_median_centre"], dtype=np.float64)
        centre_offset = float(np.linalg.norm(centre - np.asarray(sc["look_at"], dtype=np.float64)))
        xx, xy, xz, yy, yz, zz = [float(v) for v in report["spread_about_look_at_xx_xy_xz_yy_yz_zz"]]
        _vals, vecs = np.linalg.eigh(np.asarray([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]], dtype=np.float64))
        a = SC.angle_deg(vecs[:, 0].tolist(), sc["up"])
        up_angle = min(a, 180.0 - a) if math.isfinite(a) else float("nan")
        info[name] = {"report": str(report_path), "robust_radius": float(report["robust_radius"]),
                      "demo_distance": float(report["demo_distance"]),
                      "demo_elevation_deg": float(report["demo_elevation_deg"]),
                      "near_dist": float(report["near_dist"]), "splats": int(report["decoded_splats"]),
                      "sections": int(report["section_count"]), "opacity_zero": int(report["opacity_zero"]),
                      "rot_length_in_range_share": float(report["rot_length_in_range_share"]),
                      "scene_centre_header": report["scene_centre"],
                      "median_centre_to_look_at": centre_offset, "up_to_least_spread_deg": up_angle,
                      "interval_215": _interval_215(report, sc), "load_seconds": float(report["load_seconds"])}
        print(f"  decode: {name}: {info[name]['splats']} splats, robust radius {info[name]['robust_radius']:.4f}, "
              f"demo distance {info[name]['demo_distance']:.3f}", flush=True)
    return {"scene_info": info, "reader_checks_pass": True}


# -- 03 look (the decode pictures; read by eye before anything else is accepted) --------------------------------

def body_look(ctx: Context) -> Dict[str, Any]:
    res = int(ctx.p["res"])
    sheets: Dict[str, Dict[str, Dict[str, str]]] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        sheets[name] = {}
        for rot, col in READINGS:
            reading = {"rot_order": rot, "colour_bytes": col}
            work = ctx.stage_dir / name / f"rot-{rot}_colour-{col}"
            work.mkdir(parents=True, exist_ok=True)
            _run_tool(_scene_args(ctx, sc, reading=reading, radius=ctx.out["scene_info"][name]["robust_radius"])
                      + ["--look-dir", str(work), "--look-near-scale", f"{float(CFG['look_near_scale']):.9g}"],
                      work / "look.log")
            # Row 1: the demo distance. Row 2: the closest camera band (what the near plane does to the foreground).
            images = [_load_f32(work / f"look_{k}.f32", res) for k in range(12)]
            sheet = ctx.stage_dir / f"look_{name}_rot-{rot}_colour-{col}.png"
            _save_png(sheet, _grid(images, 6))
            sheets[name][_reading_key(reading)] = {"path": str(sheet), "sha256": fc.sha256_file(sheet)}
    (ctx.stage_dir / "look_sheets.json").write_text(json.dumps(sheets, indent=2), encoding="utf-8")
    key = _reading_key()
    print("  look: contact sheets written. Top row: the demo camera, then five views round the orbit. Bottom row: "
          f"the same six directions from {float(CFG['look_near_scale']):g} of the demo distance (the closest camera "
          "band): look there for a torn or missing foreground.", flush=True)
    print(f"  look: the configured reading is {key}. Read the sheets by eye, then put the sha256 of the right one "
          "per scene into configs/flow.json (decode_confirmed):", flush=True)
    for name, by_reading in sheets.items():
        for k, rec in by_reading.items():
            mark = " <- configured reading" if k == key else ""
            print(f"    {name} {k}: {rec['sha256']}  {rec['path']}{mark}", flush=True)
    return {"look_sheets": sheets}


def _confirm_decode(ctx: Context) -> None:
    """Later stages refuse to run until the config holds the sha256 of each confirmed contact sheet."""
    key = _reading_key()
    unconfirmed: List[str] = []
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        rec = ctx.out["look_sheets"][name].get(key)
        if rec is None or not Path(rec["path"]).is_file() or fc.sha256_file(Path(rec["path"])) != rec["sha256"]:
            raise fc.StepFailed(f"{name}: the contact sheet of reading {key} is missing or changed since the look stage")
        want = str(CFG["decode_confirmed"].get(name, "")).strip()
        if not want:
            unconfirmed.append(f"{name} ({rec['path']}, sha256 {rec['sha256']})")
        elif want != rec["sha256"]:
            raise fc.StepFailed(f"{name}: decode_confirmed holds {want}, but the sheet of reading {key} is "
                                f"{rec['sha256']} (confirmed for another reading or another render)")
    if unconfirmed:
        raise Incomplete("the decode pictures are not confirmed: read each sheet by eye, then put its sha256 into "
                         "configs/flow.json (decode_confirmed): " + "; ".join(unconfirmed))


# -- 04 views ------------------------------------------------------------------------------------------------------

def _directions(rows: List[Dict[str, str]]) -> List[List[float]]:
    return [[float(r["pos_x"]) - float(r["tgt_x"]), float(r["pos_y"]) - float(r["tgt_y"]),
             float(r["pos_z"]) - float(r["tgt_z"])] for r in rows]


def body_views(ctx: Context) -> Dict[str, Any]:
    _confirm_decode(ctx)
    vcfg = CFG["views"]
    guard = ctx.p["guard"]
    bands = ",".join(f"{float(b):.9g}" for b in vcfg["bands"])
    out_sets: Dict[str, Any] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        work = ctx.stage_dir / name
        dumps = work / "accepted"
        dumps.mkdir(parents=True, exist_ok=True)
        radius = ctx.out["scene_info"][name]["robust_radius"]
        paths: Dict[str, Path] = {}
        for set_name in SETS:
            rec = vcfg[set_name]
            count = int(ctx.p[set_name])
            paths[set_name] = work / f"{set_name}.csv"
            args = _scene_args(ctx, sc, radius=radius) + [
                "--emit-views", str(paths[set_name]), "--count", str(count), "--seed", str(int(rec["seed"])),
                "--id-base", str(int(rec["id_base"])), "--set", set_name, "--bands", bands,
                "--elev-band", f"{float(vcfg['elev_band_deg']):.9g}", "--elev-min", f"{float(vcfg['elev_min_deg']):.9g}",
                "--guard-res", str(int(guard["res"])), "--guard-fog-share", f"{float(guard['fog_share']):.9g}",
                "--guard-fog-depth", f"{float(guard['fog_depth_frac']):.9g}",
                "--guard-filled", f"{float(guard['min_filled_share']):.9g}",
                "--guard-boxes", str(int(guard["max_boxes"])),
                "--emit-log", str(work / f"{set_name}_candidates.csv"), "--emit-dump-dir", str(dumps)]
            if set_name != "tuning":  # every judged view keeps its distance from every tuning view
                args += ["--avoid", str(paths["tuning"]), "--min-angle", f"{float(vcfg['min_angle_deg']):.9g}"]
            _run_tool(args, work / f"{set_name}.log")
        rows = {s: _read_rows(paths[s]) for s in SETS}
        for s in SETS:
            if len(rows[s]) != int(ctx.p[s]):
                raise fc.StepFailed(f"{name}: the tool wrote {len(rows[s])} {s} views, expected {int(ctx.p[s])}")
        ids = [int(r["view_id"]) for s in SETS for r in rows[s]]
        if len(set(ids)) != len(ids):
            raise fc.StepFailed(f"{name}: a view id appears in more than one set")
        smallest = SC.smallest_angle(_directions(rows["timed"]) + _directions(rows["quality_only"]),
                                     _directions(rows["tuning"]))
        if not (smallest >= float(vcfg["min_angle_deg"])):
            raise fc.StepFailed(f"{name}: a judged view is {smallest:.4f} degrees from a tuning view; the floor is "
                                f"{float(vcfg['min_angle_deg']):g} degrees")
        # The judged list: the timed views, then the quality-only views (one file for the quality stage).
        judged = work / "judged.csv"
        t_lines = paths["timed"].read_text(encoding="utf-8").splitlines()
        q_lines = paths["quality_only"].read_text(encoding="utf-8").splitlines()
        judged.write_text("\n".join(t_lines + q_lines[1:]) + "\n", encoding="utf-8")
        gres = int(guard["res"])
        images = [_load_f32(dumps / f"view{int(r['view_id'])}.f32", gres) for s in SETS for r in rows[s]]
        sheet = ctx.stage_dir / f"views_{name}.png"
        _save_png(sheet, _grid(images, 16, pad=2))
        rec_out: Dict[str, Any] = {s: {"path": str(paths[s]), "sha256": fc.sha256_file(paths[s]),
                                       "count": len(rows[s])} for s in SETS}
        rec_out["judged"] = {"path": str(judged), "sha256": fc.sha256_file(judged),
                             "count": len(rows["timed"]) + len(rows["quality_only"])}
        rec_out["smallest_angle_deg"] = smallest
        rec_out["sheet"] = str(sheet)
        out_sets[name] = rec_out
        print(f"  views: {name}: {rec_out['tuning']['count']} tuning, {rec_out['timed']['count']} timed, "
              f"{rec_out['quality_only']['count']} quality-only; smallest judged-to-tuning angle {smallest:.2f} "
              f"degrees; sheet {sheet.name} (tuning first, then timed, then quality-only)", flush=True)
    return {"view_sets": out_sets, "decode_confirmed": True}


def _views_unchanged(ctx: Context, name: str) -> List[str]:
    """The view lists whose file no longer matches the hash written by the views stage."""
    changed = []
    for key in (*SETS, "judged"):
        rec = ctx.out["view_sets"][name][key]
        if not Path(rec["path"]).is_file() or fc.sha256_file(Path(rec["path"])) != rec["sha256"]:
            changed.append(f"{name} {key}")
    return changed


def _require_views(ctx: Context, name: str) -> None:
    changed = _views_unchanged(ctx, name)
    if changed:
        raise fc.StepFailed("view lists changed since the views stage: " + ", ".join(changed))


# -- 05 to 08 tune, one scene per stage (a count on the tuning views; nothing timed) --------------------------------

def _spread(ts: List[float]) -> Dict[str, Any]:
    finite = sorted(v for v in ts if math.isfinite(v))
    def at(q: float) -> float:
        return finite[min(len(finite) - 1, int(q * len(finite)))] if finite else float("nan")
    return {"views": len(ts), "no_cut_share": (len(ts) - len(finite)) / len(ts) if ts else float("nan"),
            "smallest": at(0.0), "q25": at(0.25), "median": at(0.5), "q75": at(0.75),
            "largest": finite[-1] if finite else float("nan")}


def _tune_scene(ctx: Context, slot: int) -> Dict[str, Any]:
    """The tune stage of one scene (one stage per scene, so a timeout or a cooldown costs one scene only)."""
    key = f"tune_slot_{slot}"
    scs = _scenes(ctx.mode)
    if slot >= len(scs):
        return {key: None}  # quick mode tunes its one scene in the first slot
    tcfg = CFG["tune"]
    levels = [float(v) for v in tcfg["report_levels_db"]]
    floor = float(tcfg["floor_db"])
    sweep_floor = float(tcfg["sweep_floor_db"])
    fcfg = tcfg["floor_constant"]
    if floor not in levels:
        raise fc.StepFailed("tune.report_levels_db must hold tune.floor_db")
    result: Dict[str, Any] = {}
    for sc in [scs[slot]]:
        name = sc["name"]
        _require_views(ctx, name)
        work = ctx.stage_dir / name
        work.mkdir(parents=True, exist_ok=True)
        radius = ctx.out["scene_info"][name]["robust_radius"]
        tuning_csv = ctx.out["view_sets"][name]["tuning"]["path"]
        tune_csv = work / "tune.csv"
        _run_tool(_scene_args(ctx, sc, radius=radius) + ["--views", tuning_csv, "--tune-out", str(tune_csv),
                  "--stations", str(int(tcfg["stations"])), "--floor", f"{sweep_floor:.9g}"], work / "tune.log")
        rows = _read_rows(tune_csv)
        failed = SC.render_problems(rows, "tune")
        if failed:
            raise fc.StepFailed(f"{name}: " + "; ".join(failed) + " (a render failed; when the tile keys passed the "
                                "reserve, raise max_tile_keys_default in configs/flow.json; see tune.log)")
        by_view: Dict[int, List[Dict[str, str]]] = {}
        for r in rows:
            by_view.setdefault(int(r["view_id"]), []).append(r)
        if len(by_view) != int(ctx.p["tuning"]):
            raise fc.StepFailed(f"{name}: the sweep covers {len(by_view)} tuning views, expected {int(ctx.p['tuning'])}")
        ts: Dict[float, List[float]] = {lv: [] for lv in levels}
        band_of: Dict[int, int] = {}
        oracle_keys = 0.0
        full_keys = 0.0
        largest_keys = 0
        for vid, vrows in sorted(by_view.items()):
            stations = sorted((r for r in vrows if int(r["station"]) >= 0), key=lambda r: int(r["station"]))
            pairs = [(float(r["z"]), float(r["psnr"])) for r in stations]
            lo, span = float(vrows[0]["cut_lo"]), float(vrows[0]["cut_span"])
            band_of[vid] = int(vrows[0]["band"])
            fk = int(vrows[0]["full_tile_keys"])
            largest_keys = max(largest_keys, fk)
            full_keys += fk
            for lv in levels:
                ts[lv].append(SC.t_of_depth(SC.oracle_cut(pairs, lv), lo, span))
            z_floor = SC.oracle_cut(pairs, floor)
            at = [r for r in stations if float(r["z"]) == z_floor]
            oracle_keys += float(at[-1]["tile_keys"]) if (at and math.isfinite(z_floor)) else float(fk)
        view_ids = sorted(by_view)
        constants = SC.scene_constants(ts[floor], tcfg["percentiles"], float(tcfg["t_pad"]))
        # The fifth, most cautious candidate (decision 352): every tuning view at the floor level, 90 % at 30 dB.
        constants[FLOOR_ARM] = SC.floor_constant(ts[float(fcfg["floor_db"])], ts[float(fcfg["share_db"])],
                                                 float(fcfg["share"]), float(tcfg["t_pad"]))
        const_text = {k: SC.t_text(v) for k, v in constants.items()}
        spread = {f"{lv:g}": _spread(ts[lv]) for lv in levels}
        per_band = {str(b): _spread([t for t, v in zip(ts[floor], view_ids) if band_of[v] == b])
                    for b in sorted(set(band_of.values()))}
        oracle_removal = SC.removal_pct(oracle_keys, full_keys)
        # Printed first, before any constant is used: what the oracle allows on this scene.
        s30 = spread[f"{floor:g}"]
        print(f"  tune: {name}: oracle t at {floor:g} dB over {s30['views']} tuning views: smallest "
              f"{s30['smallest']:.3f}, quartiles {s30['q25']:.3f} / {s30['median']:.3f} / {s30['q75']:.3f}, largest "
              f"{s30['largest']:.3f}; no cut possible on {100.0 * s30['no_cut_share']:.1f} % of views; the oracle "
              f"removes {oracle_removal:.1f} % of the tile keys", flush=True)
        if oracle_removal < float(tcfg["oracle_low_removal_pct"]):
            print(f"  tune: {name}: the oracle removes under {float(tcfg['oracle_low_removal_pct']):g} % of the keys "
                  "at this level; no constant can do better here", flush=True)
        print(f"  tune: {name}: constants " + ", ".join(f"{k} = {v}" for k, v in const_text.items()), flush=True)

        # The constants on the tuning views (untimed): the quality that picks the gated arm in the freeze stage.
        check_csv = work / "tuning_quality.csv"
        pairs_arms = _arm_pairs(const_text, ["full", *CONST_ARMS])
        _run_tool(_scene_args(ctx, sc, radius=radius) + ["--views", tuning_csv, *SC.arm_args(pairs_arms),
                  "--quality-out", str(check_csv), "--bad-level", f"{float(CFG['quality']['bad_level']):.9g}"],
                  work / "tuning_quality.log")
        qrows = _read_rows(check_csv)
        if len(qrows) != len(by_view) * len(pairs_arms):
            raise fc.StepFailed(f"{name}: {len(qrows)} tuning quality rows, expected {len(by_view) * len(pairs_arms)}")
        issues = SC.render_problems(qrows, "tuning quality") + SC.parity_problems(qrows, [])
        if issues:
            raise fc.StepFailed(f"{name}: " + "; ".join(issues))
        tuning_psnr = {a: [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == a] for a in CONST_ARMS}
        result[name] = {"constants": const_text, "spread": spread, "spread_per_band": per_band,
                        "oracle_key_removal_pct": oracle_removal, "tuning_psnr": tuning_psnr,
                        "key_reserve": SC.key_reserve(largest_keys, float(CFG["key_reserve_factor"]),
                                                      int(CFG["key_reserve_floor"])),
                        "largest_tuning_keys": largest_keys, "tune_csv": str(tune_csv),
                        "tuning_quality_csv": str(check_csv)}
    name = scs[slot]["name"]
    return {key: {"scene": name, **result[name]}}


def _tune_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: _tune_scene(ctx, slot)


# -- 09 freeze -----------------------------------------------------------------------------------------------------

def body_freeze(ctx: Context) -> Dict[str, Any]:
    scenes_out: Dict[str, Any] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        _require_views(ctx, name)
        t = _slot_out(ctx, "tune", name)
        floats = {k: (SC.INF if v == "inf" else float(v)) for k, v in t["constants"].items()}
        # No fallback (decision 352): arm is None when no finite candidate holds the level on the tuning views.
        arm, reason = SC.pick_gate_arm(floats, t["tuning_psnr"], LEVEL)
        on_tuning = {}
        for a in CONST_ARMS:
            hits, n = SC.count_at_db(t["tuning_psnr"][a], float(LEVEL["psnr_db"]))
            on_tuning[a] = {"hits": hits, "views": n, "worst_db": SC.worst_db(t["tuning_psnr"][a])}
        scenes_out[name] = {"robust_radius": ctx.out["scene_info"][name]["robust_radius"],
                            "constants": t["constants"], "gate_arm": arm, "gate_reason": reason,
                            "on_tuning_views": on_tuning, "key_reserve": t["key_reserve"],
                            "views": {k: ctx.out["view_sets"][name][k]["sha256"] for k in (*SETS, "judged")}}
        if arm is None:
            print(f"  freeze: {name}: NO GATED ARM ({SC.GATE_REASON_WORDS[reason]}); the scene counts as a FAIL of "
                  "the idea in this scene; its reported arms are still timed", flush=True)
        else:
            print(f"  freeze: {name}: gated arm {arm} (t = {t['constants'][arm]})", flush=True)
    frozen = {"decode_reading": CFG["decode_reading"], "res": int(ctx.p["res"]), "gate_level": LEVEL,
              "scenes": scenes_out}
    path = ctx.stage_dir / "constants.json"
    path.write_text(json.dumps(frozen, indent=2, sort_keys=True), encoding="utf-8")
    return {"constants_file": str(path), "constants_sha256": fc.sha256_file(path),
            "gate_arms": {n: s["gate_arm"] for n, s in scenes_out.items()},
            "gate_reasons": {n: s["gate_reason"] for n, s in scenes_out.items()}}


def _constants_ok(ctx: Context) -> bool:
    path = Path(ctx.out["constants_file"])
    return path.is_file() and fc.sha256_file(path) == ctx.out["constants_sha256"]


def _constants(ctx: Context) -> Dict[str, Any]:
    """The frozen constants; nothing later may change the file."""
    if not _constants_ok(ctx):
        raise fc.StepFailed("the frozen constants file changed since the freeze stage")
    return json.loads(Path(ctx.out["constants_file"]).read_text(encoding="utf-8"))["scenes"]


# -- 10 to 13 quality, one scene per stage (untimed) ----------------------------------------------------------

def _screenshot_ids(rows: List[Dict[str, str]]) -> Dict[str, Dict[str, int]]:
    """Per screenshot arm: the worst view by PSNR, the worst by lost region, the median view and one typical
    (median) view per band, as label -> view id."""
    out: Dict[str, Dict[str, int]] = {}
    for arm in SCREEN_ARMS:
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


def _quality_scene(ctx: Context, slot: int) -> Dict[str, Any]:
    """The quality stage of one scene (one stage per scene, so a timeout or a cooldown costs one scene only)."""
    key = f"quality_slot_{slot}"
    scs = _scenes(ctx.mode)
    if slot >= len(scs):
        return {key: None}  # quick mode measures its one scene in the first slot
    consts = _constants(ctx)
    res = int(ctx.p["res"])
    bad_level = float(CFG["quality"]["bad_level"])
    out_q: Dict[str, Any] = {}
    for sc in [scs[slot]]:
        name = sc["name"]
        _require_views(ctx, name)
        frozen = consts[name]
        work = ctx.stage_dir / name
        work.mkdir(parents=True, exist_ok=True)
        pairs = _arm_pairs(frozen["constants"])
        base = _scene_args(ctx, sc, radius=frozen["robust_radius"], max_keys=int(frozen["key_reserve"]))
        judged = ctx.out["view_sets"][name]["judged"]
        quality = work / "quality.csv"
        _run_tool(base + ["--views", judged["path"], *SC.arm_args(pairs), "--quality-out", str(quality),
                          "--bad-level", f"{bad_level:.9g}"], work / "quality.log")
        rows = _read_rows(quality)
        n_expected = int(judged["count"]) * len(pairs)
        if len(rows) != n_expected:
            raise fc.StepFailed(f"{name}: {len(rows)} quality rows, expected {n_expected} (every judged view and arm)")
        issues = (SC.render_problems(rows) + SC.parity_problems(rows, [STOP_ARM])
                  + SC.equal_full_problems(rows, [TWIN_ARM, LEAN_ARM, INF_ARM])
                  + SC.stop_guard_problems(rows, STOP_ARM, float(CFG["stop_guard_floor_db"])))
        if issues:
            raise fc.StepFailed(f"{name}: " + "; ".join(issues) + " (a failed render is never compared; a key "
                                "overflow is an error, never a resize)")
        picks = _screenshot_ids(rows)
        ids = sorted({i for p in picks.values() for i in p.values()})
        shots: List[str] = []
        review: List[np.ndarray] = []
        if ids:
            dumps = work / "dumps"
            dumps.mkdir(parents=True, exist_ok=True)
            # Only the full sort and the screenshot arms are rendered again for the pictures.
            dump_pairs = [p for p in pairs if p[0] == "full" or p[0] in picks]
            _run_tool(base + ["--views", judged["path"], *SC.arm_args(dump_pairs), "--dump-views",
                              ",".join(str(i) for i in ids), "--dump-dir", str(dumps)], work / "dump.log")
            shot_dir = work / "screenshots"
            for arm, by_label in picks.items():
                for label, vid in by_label.items():
                    panels = _three_panels(_load_f32(dumps / f"view{vid}_full.f32", res),
                                           _load_f32(dumps / f"view{vid}_{arm}.f32", res), bad_level)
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
        out_q[name] = {"quality_csv": str(quality), "rows": len(rows), "screenshots": shots,
                       "screenshot_ids": picks, "review_sheet": review_path}
        print(f"  quality: {name}: {len(rows)} rows, {len(shots)} screenshots (full | arm | difference x 4, the "
              "largest lost region outlined); read them before any result is accepted", flush=True)
    name = scs[slot]["name"]
    ctx.metrics[f"quality_rows_{name}"] = float(out_q[name]["rows"])
    return {key: {"scene": name, **out_q[name]}}


def _quality_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: _quality_scene(ctx, slot)


# -- 14 to 17 time (one scene per stage) ---------------------------------------------------------------------------

def _time_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    def body(ctx: Context) -> Dict[str, Any]:
        scs = _scenes(ctx.mode)
        key = f"time_slot_{slot}"
        if slot >= len(scs):
            return {key: None}  # quick mode times its one scene in the first slot
        sc = scs[slot]
        name = sc["name"]
        before = _power(ctx.mode)
        if not before["ok"]:
            raise Incomplete("BLOCKED: power plan: " + before["message"] + " (a timed stage needs Turbo)")
        _require_views(ctx, name)
        frozen = _constants(ctx)[name]
        work = ctx.stage_dir
        pairs = _arm_pairs(frozen["constants"])
        timed = ctx.out["view_sets"][name]["timed"]
        timing = work / f"timing_{name}.csv"
        overhead = work / f"overhead_{name}.txt"
        repeats = int(ctx.p["repeats"])
        order_seed = int(CFG["timing"]["order_seed"]) + slot
        _run_tool(_scene_args(ctx, sc, radius=frozen["robust_radius"], max_keys=int(frozen["key_reserve"]))
                  + ["--views", timed["path"], *SC.arm_args(pairs), "--timing-out", str(timing),
                     "--repeats", str(repeats), "--order-seed", str(order_seed), "--overhead-out", str(overhead)],
                  work / f"time_{name}.log")
        rows = _read_rows(timing)
        n_expected = int(timed["count"]) * repeats * len(pairs)
        if len(rows) != n_expected:
            raise fc.StepFailed(f"{name}: {len(rows)} timed frames, expected {n_expected}")
        # Every frame ok, every arm once per (view, repeat), and the tile keys of every timed frame equal to the
        # parity-checked quality pass of the same view and arm.
        timed_ids = {int(r["view_id"]) for r in _read_rows(Path(timed["path"]))}
        qrows = [r for r in _read_rows(Path(_slot_out(ctx, "quality", name)["quality_csv"]))
                 if int(r["view_id"]) in timed_ids]
        problems = SC.timing_problems(rows, qrows, ARM_NAMES)
        if problems:
            raise fc.StepFailed(f"{name}: " + "; ".join(problems))
        after = _power(ctx.mode)
        if not after["ok"]:
            raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + after["message"])
        return {key: {"scene": name, "timing_csv": str(timing), "overhead_file": str(overhead),
                      "frames": len(rows), "order_seed": order_seed, "power_before": before, "power_after": after}}
    return body


# -- 18 summary (the deciding stage) ---------------------------------------------------------------------------

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else float("nan")


def _fmt(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if math.isinf(v):
        return "no cut" if v > 0 else "n/a"
    return "n/a" if math.isnan(v) else f"{v:.{nd}f}"


def _pct(x: Any, nd: int = 2) -> str:
    """A share (0 to 1) as a percentage; n/a when it is not a finite number."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{100.0 * v:.{nd}f} %"


def _saving(ratio: Any) -> str:
    """The time saving of a ratio against the base, in percent (positive = faster)."""
    try:
        v = float(ratio)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{100.0 * (1.0 - v):+.2f} %"


def _ms(ns: Any) -> str:
    try:
        v = float(ns)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{v / 1e6:.1f}"


def _metric(ctx: Context, key: str, value: Any) -> None:
    """A metric is stored only when it is a finite number."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return
    if math.isfinite(v):
        ctx.metrics[key] = v


def _scene_stats(ctx: Context, name: str, slot_out: Dict[str, Any], frozen: Dict[str, Any]) -> Dict[str, Any]:
    """Everything the summary says about one scene, from its timing and quality rows."""
    timing_rows = _read_rows(Path(slot_out["timing_csv"]))
    quality_rows = _read_rows(Path(_slot_out(ctx, "quality", name)["quality_csv"]))
    warm = int(CFG["timing"]["warm_repeats"])
    resamples = int(CFG["timing"]["bootstrap_resamples"])
    seed = int(CFG["timing"]["bootstrap_seed"])
    alpha = float(CFG["timing"]["bootstrap_alpha"])
    gate_arm = frozen["gate_arm"]
    per_view = SC.view_medians(timing_rows, warm_repeats=warm)
    band_of = {int(r["view_id"]): int(r["band"]) for r in quality_rows}
    bands = sorted(set(band_of.values()))
    ratios = SC.ratio_table(per_view, "full")
    timed_ids = sorted({v for v, _ in per_view})

    def band_ratios(arm: str, band: int) -> List[float]:
        return [per_view[(v, arm)] / per_view[(v, "full")] for v in timed_ids
                if band_of.get(v) == band and (v, arm) in per_view and per_view.get((v, "full"), 0.0) > 0.0]

    time_rows: Dict[str, Dict[str, Any]] = {}
    for arm in ARM_NAMES:
        if arm == "full":
            continue
        vals = ratios.get(arm, [])
        lo, hi = SC.split_bootstrap_ci(vals, resamples=resamples, seed=seed, alpha=alpha)
        time_rows[arm] = {"ratio_median": SC.median(vals), "ci_lo": lo, "ci_hi": hi, "views": len(vals),
                          "band_ratio_median": {str(b): SC.median(band_ratios(arm, b)) for b in bands}}
    # The gated arm against the lean full sort (reported, not gated). gate_arm is None when no constant holds here.
    lean_vals = SC.ratio_table(per_view, LEAN_ARM).get(gate_arm, []) if gate_arm else []
    lean_lo, lean_hi = SC.split_bootstrap_ci(lean_vals, resamples=resamples, seed=seed, alpha=alpha)
    vs_lean = {"ratio_median": SC.median(lean_vals), "ci_lo": lean_lo, "ci_hi": lean_hi, "views": len(lean_vals),
               "faster": SC.faster_than(SC.median(lean_vals), lean_hi)}

    part_cols = ("total_ns",) + SC.PARTS
    parts: Dict[str, Dict[str, Any]] = {}
    for arm in ARM_NAMES:
        kept = [r for r in timing_rows if r["arm"] == arm and int(r["repeat"]) >= warm]
        if not kept:
            continue
        cols = {k: SC.median([float(r[k]) for r in kept]) for k in part_cols}
        total = cols["total_ns"]
        parts[arm] = {"median_ns": cols, "mean_total_ns": _mean([float(r["total_ns"]) for r in kept]),
                      "shares_pct": {k: (100.0 * cols[k] / total if total > 0.0 else float("nan"))
                                     for k in SC.PARTS}}
    savings = {arm: SC.part_savings(parts["full"]["median_ns"], parts[arm]["median_ns"])
               for arm in (gate_arm, STOP_ARM) if "full" in parts and arm in parts}

    level_db = float(LEVEL["psnr_db"])
    lost_level = float(CFG["quality"]["part_lost_region_share"])
    full_rows = [r for r in quality_rows if r["arm"] == "full"]
    full_sum = {k: sum(float(r[k]) for r in full_rows) for k in ("tile_keys", "splats_after_cutoff", "blend_ops")}
    quality: Dict[str, Dict[str, Any]] = {}
    quality_count: Dict[str, int] = {}
    for arm in ARM_NAMES:
        mine = [r for r in quality_rows if r["arm"] == arm]
        quality_count[arm] = len(mine)
        psnr = [float(r["psnr_vs_full"]) for r in mine]
        finite = [p for p in psnr if not math.isnan(p)]
        levels: Dict[str, Any] = {}
        for db in DB_LEVELS:
            hits, n = SC.count_at_db(psnr, db)
            w_lo, w_hi = SC.wilson_interval(hits, n)
            levels[f"{db:g}"] = {"hits": hits, "views": n, "share": hits / n if n else float("nan"),
                                 "lo": w_lo, "hi": w_hi}
        regions = [(float(r["largest_lost_region_share"]), int(r["view_id"])) for r in mine]
        flagged = sorted(v for s, v in regions if not math.isnan(s) and s > lost_level)
        band_level: Dict[str, Any] = {}
        for b in bands:
            bp = [float(r["psnr_vs_full"]) for r in mine if int(r["band"]) == b]
            hits, n = SC.count_at_db(bp, level_db)
            band_level[str(b)] = {"hits": hits, "views": n, "worst_db": SC.worst_db(bp)}
        quality[arm] = {
            "psnr": psnr, "levels": levels, "band_level": band_level,
            "worst_db": min(finite) if finite else float("nan"), "median_db": SC.median(finite),
            "mean_db": _mean(finite),
            "keys_removed_pct": SC.removal_pct(sum(float(r["tile_keys"]) for r in mine), full_sum["tile_keys"]),
            "splats_removed_pct": SC.removal_pct(sum(float(r["splats_after_cutoff"]) for r in mine),
                                                 full_sum["splats_after_cutoff"]),
            "blends_removed_pct": SC.removal_pct(sum(float(r["blend_ops"]) for r in mine), full_sum["blend_ops"]),
            "part_lost_views": flagged, "part_lost_share": len(flagged) / len(mine) if mine else float("nan"),
            "worst_region_share": max((s for s, _ in regions if not math.isnan(s)), default=float("nan")),
            "worst_region_view": max(regions, default=(float("nan"), -1))[1],
            "median_bad_pixel_share": SC.median([float(r["bad_pixel_share"]) for r in mine
                                                 if not math.isnan(float(r["bad_pixel_share"]))]),
            "worst_lost_coverage_share": max((float(r["lost_coverage_share"]) for r in mine
                                              if not math.isnan(float(r["lost_coverage_share"]))),
                                             default=float("nan")),
        }

    g = time_rows.get(gate_arm) if gate_arm else None
    twin = time_rows[TWIN_ARM]
    twin_ratio = float(twin["ratio_median"])
    twin_ok = twin["views"] > 0 and math.isfinite(twin_ratio) and abs(twin_ratio - 1.0) <= float(CFG["twin_tolerance"])
    timed_count = int(ctx.out["view_sets"][name]["timed"]["count"])
    judged_count = int(ctx.out["view_sets"][name]["judged"]["count"])
    needed = [a for a in (gate_arm, TWIN_ARM) if a]
    count_issues = SC.count_problems(name, timed_count, judged_count,
                                     {a: len(ratios.get(a, [])) for a in needed}, quality_count, ARM_NAMES, needed,
                                     (float(g["ci_lo"]), float(g["ci_hi"])) if g else None)
    timed_set = set(timed_ids)
    link_issues = SC.timing_problems(timing_rows, [r for r in quality_rows if int(r["view_id"]) in timed_set],
                                     ARM_NAMES)
    # No gated arm (no constant holds on the tuning views): every leg is 0, the scene is a FAIL in that scene.
    row = (SC.scene_gate_row(name, float(g["ratio_median"]), float(g["ci_hi"]), quality[gate_arm]["psnr"], LEVEL)
           if g else SC.no_gate_row(name))
    overhead_path = Path(slot_out["overhead_file"])
    return {
        "name": name, "gate_arm": gate_arm, "gate_reason": frozen.get("gate_reason", SC.GATE_HOLDS),
        "time_rows": time_rows, "vs_lean": vs_lean, "parts": parts,
        "savings": savings, "quality": quality, "bands": bands, "twin_ok": twin_ok, "row": row,
        "count_issues": count_issues, "link_issues": link_issues,
        "render_issues": SC.render_problems(quality_rows),
        "parity_issues": SC.parity_problems(quality_rows, [STOP_ARM]),
        "equal_issues": SC.equal_full_problems(quality_rows, [TWIN_ARM, LEAN_ARM, INF_ARM]),
        "stop_issues": SC.stop_guard_problems(quality_rows, STOP_ARM, float(CFG["stop_guard_floor_db"])),
        "turbo_ok": bool(slot_out["power_before"]["ok"]) and bool(slot_out["power_after"]["ok"]),
        "overhead": overhead_path.read_text(encoding="utf-8").strip().replace("\n", ", ")
        if overhead_path.is_file() else "not written",
        "timed_views": timed_count, "judged_views": judged_count,
    }


def body_summary(ctx: Context) -> Dict[str, Any]:
    scs = _scenes(ctx.mode)
    constants_ok = _constants_ok(ctx)
    consts = json.loads(Path(ctx.out["constants_file"]).read_text(encoding="utf-8"))["scenes"]
    level_db, level_share, floor_db = float(LEVEL["psnr_db"]), float(LEVEL["share"]), float(LEVEL["floor_db"])
    res = int(ctx.p["res"])
    stats: List[Dict[str, Any]] = []
    changed_views: List[str] = []
    for i, sc in enumerate(scs):
        slot_out = ctx.out.get(f"time_slot_{i}")
        if not slot_out or slot_out.get("scene") != sc["name"]:
            raise fc.StepFailed(f"{sc['name']}: no timed stage output for it")
        changed_views += _views_unchanged(ctx, sc["name"])
        stats.append(_scene_stats(ctx, sc["name"], slot_out, consts[sc["name"]]))

    def none_have(key: str) -> bool:
        return all(not s[key] for s in stats)

    min_angle = float(CFG["views"]["min_angle_deg"])
    validity: Dict[str, Optional[bool]] = {
        "pins_match": bool(ctx.out.get("pins_match")),
        "reader_checks_pass": bool(ctx.out.get("reader_checks_pass")),
        "decode_pictures_confirmed": bool(ctx.out.get("decode_confirmed")),
        "view_lists_unchanged": not changed_views,
        "constants_unchanged": constants_ok,
        "tuning_views_apart_from_judged": all(
            float(ctx.out["view_sets"][sc["name"]]["smallest_angle_deg"]) >= min_angle for sc in scs),
        "parity_exact": none_have("parity_issues"),
        "controls_equal_full": none_have("equal_issues"),
        "every_render_ok": none_have("render_issues"),
        "view_counts_complete_and_range_finite": none_have("count_issues"),
        "timed_frames_ok_and_keys_equal_quality": none_have("link_issues"),
        "full_twin_within_tolerance": all(s["twin_ok"] for s in stats),
        "turbo_before_and_after": all(s["turbo_ok"] for s in stats),
        "stop_guard_holds": none_have("stop_issues"),
    }
    broken = SC.validity_broken(validity, ctx.mode)
    issues = [x for s in stats for k in ("count_issues", "link_issues", "render_issues", "parity_issues",
                                         "equal_issues", "stop_issues") for x in s[k]] + changed_views
    rows = [s["row"] for s in stats]
    result = GATE_SPEC.evaluate(rows, expected=len(scs))  # the only place the rows become a verdict word

    # The deciding numbers, first: per scene, the gated arm's time ratio with its range and the counts behind quality.
    lead: List[str] = []
    for s in stats:
        f = consts[s["name"]]
        if s["gate_arm"] is None:
            # Decision 352: no fallback. Said plainly; an infinite constant is never printed as if it were a cut.
            why = SC.GATE_REASON_WORDS[s["gate_reason"]]
            fl = f["on_tuning_views"][FLOOR_ARM]
            stop_t = s["time_rows"][STOP_ARM]
            lead.append(
                f"- **{s['name']}**: {why}. Nothing is gated for this scene and it counts as a FAIL of the idea in "
                f"this scene. The most cautious candidate `{FLOOR_ARM}` (t = "
                f"{'no cut' if f['constants'][FLOOR_ARM] == 'inf' else f['constants'][FLOOR_ARM]}) has "
                f"{fl['hits']} of {fl['views']} tuning views at {level_db:g} dB or more, worst tuning view "
                f"{_fmt(fl['worst_db'], 2)} dB. The reported arms were still timed (for example `{STOP_ARM}`: "
                f"{_saving(stop_t['ratio_median'])} saving). MISSES.")
            continue
        g = s["time_rows"][s["gate_arm"]]
        q = s["quality"][s["gate_arm"]]
        lv = q["levels"][f"{level_db:g}"]
        vl = s["vs_lean"]
        legs = s["row"]
        words = ("holds" if all(legs[k] == 1.0 for k in ("faster_ci_upper_below_1", "quality_level_holds",
                                                           "no_view_under_floor")) else "MISSES")
        missed = [w for k, w in (("faster_ci_upper_below_1", "time"), ("quality_level_holds", "share at the level"),
                                 ("no_view_under_floor", "floor")) if legs[k] != 1.0]
        lead.append(
            f"- **{s['name']}** (gated arm `{s['gate_arm']}`, t = {f['constants'][s['gate_arm']]}"
            f"): frame time over the full sort {_fmt(g['ratio_median'])} (95 % range {_fmt(g['ci_lo'])} to "
            f"{_fmt(g['ci_hi'])}, {_saving(g['ratio_median'])} saving, {g['views']} timed views); also faster than "
            f"`{LEAN_ARM}` (reported, not gated): {'yes' if vl['faster'] else 'NO'} (ratio "
            f"{_fmt(vl['ratio_median'])}, upper end of its range {_fmt(vl['ci_hi'])}); "
            f"{lv['hits']} of {lv['views']} judged views at {level_db:g} dB or more ({_pct(lv['share'])}, 95 % range "
            f"{_pct(lv['lo'])} to {_pct(lv['hi'])}; needed {_pct(level_share, 0)}); worst view "
            f"{_fmt(q['worst_db'], 2)} dB (floor {floor_db:g}); {len(q['part_lost_views'])} views with a part lost. "
            f"{words}" + (f" ({', '.join(missed)})" if missed else "") + ".")
    detail = (f"{result.passed} of {result.total} scenes hold; per scene below.")
    sw = CFG["res_switch"]
    if ctx.mode == "quick":
        scope = (f"**Scope (QUICK run, wiring only).** Scene {scs[0]['name']} only, {res} x {res}, "
                 f"{ctx.p['tuning']} tuning, {ctx.p['timed']} timed and {ctx.p['quality_only']} quality-only views, "
                 f"{ctx.p['repeats']} repeats. The full run uses the four scenes at {RES_FULL} x {RES_FULL} with "
                 f"{CFG['views']['tuning']['count']} tuning, {CFG['views']['timed']['count']} timed and "
                 f"{CFG['views']['quality_only']['count']} quality-only views per scene and "
                 f"{CFG['timing']['repeats']} repeats. No number below is a result.")
    else:
        scope = (f"**Scope.** Four scenes, {res} x {res}, {ctx.p['tuning']} tuning, {ctx.p['timed']} timed and "
                 f"{ctx.p['quality_only']} quality-only views per scene, {ctx.p['repeats']} repeats (the first "
                 f"{CFG['timing']['warm_repeats']} dropped).")
    scope += (" CPU tile renderer only (the engine's reference renderer, copied with timers), one thread. Frame = "
              "one view of the splat pass, camera to image. Device: CPU; no network exists, so nothing is trained "
              "and there is no inference time on any device.")
    if sw.get("pilot_frame_s") is None:
        size_line = (f"Image size: {res} x {res}. The pilot figure is not recorded (allowed in a quick run only).")
    else:
        size_line = (f"Image size: {res} x {res}, decided before the timed stages: the pilot measured "
                     f"{float(sw['pilot_frame_s']):.2f} s per full frame at {int(CFG['res'])} x {int(CFG['res'])} "
                     f"({sw.get('pilot_scene', 'garden')}); the rule is {int(sw['fallback_res'])} x "
                     f"{int(sw['fallback_res'])} above {float(sw['threshold_s']):g} s.")
    rd = CFG["decode_reading"]
    reading_line = (f"Scene reading (picked by eye from the decode pictures): rotation order {rd['rot_order']}, "
                    f"colour bytes taken as {rd['colour_bytes']} values.")

    lines: List[str] = [
        f"# Idea 219 summary ({ctx.mode} run): the constant splat cutoff on real captured scenes", "",
        SC.gate_sentence(ctx.mode, broken, verdict=str(result.verdict), passed=result.passed, total=result.total,
                         detail=detail), ""]
    lines += lead + ["", DECLARED, "", f"Gate status: {CFG['gate_status']}.", "", scope, "", size_line, "",
                     reading_line, "", "**Validity lines:** " + SC.validity_text(validity) + ".", ""]
    if issues:
        lines += ["Validity details: " + "; ".join(issues) + ".", ""]
    lines += ["On the bunny, for comparison: " + CFG["quality"]["bunny_215"], ""]

    for s in stats:
        name = s["name"]
        f = consts[name]
        info = ctx.out["scene_info"][name]
        tune = _slot_out(ctx, "tune", name)
        s30 = tune["spread"][f"{float(CFG['tune']['floor_db']):g}"]
        full_parts = s["parts"].get("full")
        closest = min(float(b) for b in CFG["views"]["bands"]) * float(info["demo_distance"])
        lines += [f"## {name}", "",
                  f"{info['splats']:,} splats in {info['sections']} section(s); demo camera distance "
                  f"{_fmt(info['demo_distance'], 3)}, elevation {_fmt(info['demo_elevation_deg'], 1)} degrees. Near "
                  f"distance {_fmt(info['near_dist'], 4)}: {_pct(NEAR_FRAC, 1)} of the demo camera distance, "
                  f"{_pct(float(info['near_dist']) / closest, 1)} of the closest camera band's distance "
                  f"({_fmt(closest, 3)}); a splat whose centre is nearer than that is dropped by every arm. Depth "
                  f"scale of the cut: R = {_fmt(info['robust_radius'], 4)}, the distance from the look-at point "
                  f"that holds 95 % of the opacity-weighted splats. R is set largely by the background "
                  f"({_pct(float(info['robust_radius']) / closest, 0)} of the closest band's distance here); it is "
                  f"a unit for t, not the extent of the subject. Cut depth of a constant t on a view at distance d "
                  f"from the look-at point: (d - R) + t x 2R, so t = 0.5 is the depth of the look-at point. For "
                  f"scale only: idea 215's bounds-based interval for the demo camera would span "
                  f"{_fmt(info['interval_215'][0], 2)} to {_fmt(info['interval_215'][1], 2)} (set by stray far "
                  f"splats); t = 0 to 1 spans {_fmt(info['demo_distance'] - info['robust_radius'], 2)} to "
                  f"{_fmt(info['demo_distance'] + info['robust_radius'], 2)} here (a negative depth is behind the "
                  f"camera). Cross-checks, reported only: the "
                  f"opacity-weighted median centre is {_fmt(info['median_centre_to_look_at'], 3)} from the look-at "
                  f"point; the up vector is {_fmt(info['up_to_least_spread_deg'], 1)} degrees from the direction of "
                  "least spread.", "",
                  f"Full frame: median {_ms(full_parts['median_ns']['total_ns']) if full_parts else 'n/a'} ms "
                  f"(mean {_ms(full_parts['mean_total_ns']) if full_parts else 'n/a'} ms). Scene load and decode: "
                  f"{_fmt(info['load_seconds'], 2)} s, not in a frame.", "",
                  f"Tuning ({s30['views']} tuning views, oracle at {float(CFG['tune']['floor_db']):g} dB): oracle t "
                  f"smallest {_fmt(s30['smallest'])}, quartiles {_fmt(s30['q25'])} / {_fmt(s30['median'])} / "
                  f"{_fmt(s30['q75'])}, largest {_fmt(s30['largest'])}; no cut possible on "
                  f"{_pct(s30['no_cut_share'], 1)} of the views; the oracle removes "
                  f"{_fmt(tune['oracle_key_removal_pct'], 1)} % of the tile keys."
                  + (" That is under 10 %: no constant can do better on this scene."
                     if float(tune["oracle_key_removal_pct"]) < float(CFG["tune"]["oracle_low_removal_pct"]) else ""),
                  "", "Constants and what each removes (judged views), with their quality on the tuning views:", "",
                  f"| arm | t | depth behind the look-at point (share of R) | splats removed | tile keys removed | "
                  f"blends removed | tuning views at {level_db:g} dB | worst tuning view (dB) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for arm in CONST_ARMS:
            t_txt = f["constants"][arm]
            t_val = SC.INF if t_txt == "inf" else float(t_txt)
            ot = f["on_tuning_views"][arm]
            q = s["quality"][arm]
            lines.append(f"| {arm}{' (gated)' if arm == s['gate_arm'] else ''} | {_fmt(t_val, 4)} | "
                         f"{_fmt(2.0 * t_val - 1.0, 3)} | {_fmt(q['splats_removed_pct'], 1)} % | "
                         f"{_fmt(q['keys_removed_pct'], 1)} % | {_fmt(q['blends_removed_pct'], 1)} % | "
                         f"{ot['hits']} of {ot['views']} | {_fmt(ot['worst_db'], 2)} |")
        lines += ["", "### Time per frame, against the full sort (median per view, 95 % range over views)", "",
                  f"| arm | time ratio | 95 % range | saving | views at {level_db:g} dB | count | range of the share "
                  "| worst view (dB) | tile keys removed |",
                  "|---|---:|---|---:|---:|---:|---|---:|---:|"]
        for arm, t in s["time_rows"].items():
            q = s["quality"][arm]
            lv = q["levels"][f"{level_db:g}"]
            lines.append(f"| {arm}{' (gated)' if arm == s['gate_arm'] else ''} | {_fmt(t['ratio_median'])} | "
                         f"{_fmt(t['ci_lo'])} to {_fmt(t['ci_hi'])} | {_saving(t['ratio_median'])} | "
                         f"{_pct(lv['share'])} | {lv['hits']} of {lv['views']} | {_pct(lv['lo'])} to "
                         f"{_pct(lv['hi'])} | {_fmt(q['worst_db'], 2)} | {_fmt(q['keys_removed_pct'], 1)} % |")
        vl = s["vs_lean"]
        # Per band: the gated arm, or the most cautious candidate when nothing is gated in this scene.
        band_arm = s["gate_arm"] or FLOOR_ARM
        if s["gate_arm"] is None:
            lines += ["", f"No gated arm in this scene ({SC.GATE_REASON_WORDS[s['gate_reason']]}); the rows above "
                      "are reported arms only."]
        else:
            lines += ["", f"{s['gate_arm']} against {LEAN_ARM} (the full sort without the per-splat near-depth "
                      f"call, which only a cutoff needs; reported, not gated): ratio {_fmt(vl['ratio_median'])}, "
                      f"95 % range {_fmt(vl['ci_lo'])} to {_fmt(vl['ci_hi'])}, {_saving(vl['ratio_median'])} "
                      f"saving; faster than {LEAN_ARM} with the upper end below 1: "
                      f"{'yes' if vl['faster'] else 'no'}."]
        lines += ["", f"Per distance band, `{band_arm}` (band = share of the demo distance: "
                  f"{', '.join(f'{float(b):g}' for b in CFG['views']['bands'])}; reported only):", "",
                  f"| band | time ratio (median) | judged views at {level_db:g} dB | worst view (dB) |",
                  "|---|---:|---:|---:|"]
        gq = s["quality"][band_arm]
        for b in s["bands"]:
            bl = gq["band_level"][str(b)]
            lines.append(f"| {b} | {_fmt(s['time_rows'][band_arm]['band_ratio_median'].get(str(b)))} | "
                         f"{bl['hits']} of {bl['views']} | {_fmt(bl['worst_db'], 2)} |")
        lines += ["", "### Time by part (median per frame in ms, with its share of the frame)", "",
                  "The frustum part includes clearing the buffers. A share is the median of the part over the median "
                  "of the frame, so the four shares need not add up to 100.", "",
                  "| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile "
                  "ranges | blend |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for arm, p in s["parts"].items():
            sh, m = p["shares_pct"], p["median_ns"]
            cells = " | ".join(f"{_ms(m[k])} ({_fmt(sh[k], 1)} %)" for k in SC.PARTS)
            lines.append(f"| {arm} | {_ms(m['total_ns'])} | {_ms(p['mean_total_ns'])} | {cells} |")
        for arm, sv in s["savings"].items():
            if sv["main_part"] is None:
                lines += ["", f"Where the saving of {arm} comes from: there is none to explain; its four parts "
                          f"together take no less time than the full sort's."]
            else:
                per_part = "; ".join(f"{SC.PART_NAMES[k]} {_fmt(sv['share_pct'][k], 1)} % "
                                     f"({_ms(sv['saved_ns'][k])} ms)" for k in SC.PARTS)
                lines += ["", f"Where the saving of {arm} comes from (against the full sort; median per part, shares "
                          f"of the sum of the four part savings, {_ms(sv['total_saved_ns'])} ms): {per_part}. The "
                          f"largest share is the {SC.PART_NAMES[sv['main_part']]} part."]
        lines += ["", "### Quality at each level (judged views; count, share and its 95 % range)", "",
                  "| arm | " + " | ".join(f"{db:g} dB" for db in DB_LEVELS)
                  + " | worst (dB) | median (dB) | mean (dB) |",
                  "|---|" + "---|" * len(DB_LEVELS) + "---:|---:|---:|"]
        for arm, q in s["quality"].items():
            if arm == "full":
                continue
            cells = " | ".join(f"{q['levels'][f'{db:g}']['hits']} of {q['levels'][f'{db:g}']['views']} "
                               f"({_pct(q['levels'][f'{db:g}']['share'], 1)}; {_pct(q['levels'][f'{db:g}']['lo'], 1)} "
                               f"to {_pct(q['levels'][f'{db:g}']['hi'], 1)})" for db in DB_LEVELS)
            lines.append(f"| {arm} | {cells} | {_fmt(q['worst_db'], 2)} | {_fmt(q['median_db'], 2)} | "
                         f"{_fmt(q['mean_db'], 2)} |")
        lost_level = float(CFG["quality"]["part_lost_region_share"])
        lines += ["", "### Lost parts (reported, never a criterion)", "",
                  f"Bad pixel: the largest channel error is above {float(CFG['quality']['bad_level']):g}. Largest "
                  "lost region: the largest connected group of bad pixels, as a share of the picture. A view is "
                  f"flagged \"part lost\" when that region is above {_pct(lost_level, 1)} of the picture. Lost "
                  "coverage: pixels at least half opaque in the full picture and under half opaque in the arm's.", "",
                  "| arm | views with a part lost | largest lost region (worst view) | median bad-pixel share | "
                  "worst lost coverage | flagged views |",
                  "|---|---:|---:|---:|---:|---|"]
        for arm, q in s["quality"].items():
            if arm == "full":
                continue
            flagged = ", ".join(str(v) for v in q["part_lost_views"][:12]) + (
                " ..." if len(q["part_lost_views"]) > 12 else "")
            lines.append(f"| {arm} | {len(q['part_lost_views'])} of {s['judged_views']} "
                         f"({_pct(q['part_lost_share'], 1)}) | {_pct(q['worst_region_share'], 2)} (view "
                         f"{q['worst_region_view']}) | {_pct(q['median_bad_pixel_share'], 2)} | "
                         f"{_pct(q['worst_lost_coverage_share'], 2)} | {flagged or 'none'} |")
        shots = _slot_out(ctx, "quality", name)
        lines += ["", f"Screenshots ({len(shots['screenshots'])} files; full | arm | difference x 4 with the largest "
                  f"lost region outlined): the worst view by PSNR, the worst by lost region, the median view and one "
                  f"typical view per band, for {', '.join(SCREEN_ARMS)}. Review sheet (the worst view of each cut): "
                  f"`{shots['review_sheet'] or 'not written'}`. Clock read cost: {s['overhead']}.", ""]

    lines += ["## Timer and order", "",
              f"Arm order: a seeded shuffle of the arms per (view, repeat) inside the tool (seed "
              f"{CFG['timing']['order_seed']} plus the scene's index). The first {CFG['timing']['warm_repeats']} "
              "repeat(s) are dropped as warm-up. For a constant arm the cut depth (the camera's distance to the "
              "look-at point, then the constant turned into a view depth) is computed inside the timed frame. The "
              "timed frame makes no heap allocation; a tile key overflow is an error, never a resize.", "",
              "## Limits", "",
              "- The engine's one-thread CPU reference renderer only: not a GPU renderer and not a tuned CPU one.",
              "- One colour per splat (the four files hold degree 0 only); the `_high` files are not used.",
              "- Views are still frames on an orbit round the demo's look-at point; the files carry no capture "
              "cameras; views from deep inside the scene or looking outward are not tested; flicker between frames "
              "is not measured.",
              "- The reference picture is the full sort's picture of the same renderer, not a photograph.",
              "- One constant per scene, tuned on that scene's own tuning views; nothing says it carries over to "
              "another scene.",
              f"- The gated arm is picked among {len(CONST_ARMS)} candidate constants on the tuning views, before any "
              "judged view is rendered; the judged views take no part in the pick. There is no fallback: a scene "
              "where no finite candidate holds the level on the tuning views has no gated arm and is a FAIL in "
              "that scene.",
              f"- The near distance is {_pct(NEAR_FRAC, 1)} of the demo camera distance; splats nearer than that "
              "are dropped by every arm alike. The robust radius R is only the unit of the constant t; it is set "
              "largely by the background and says nothing about the size of the subject.",
              f"- With {CFG['views']['timed']['count']} timed and "
              f"{CFG['views']['timed']['count'] + CFG['views']['quality_only']['count']} judged views per scene the "
              "ranges are wide: a share truly at 90 % misses by chance about half the time. The range of a time "
              "ratio is a bootstrap over views and the range of a share is a Wilson range; both take the views as "
              "independent.",
              f"- The tile key reserve is {float(CFG['key_reserve_factor']):g} times the largest tuning view (at "
              f"least {int(CFG['key_reserve_floor']):,} keys); a judged or timed view above it ends the run ERROR.",
              "- No thread is pinned to a core and no priority is set; the twin arm shows the noise this leaves. "
              "The power check reads the name of the power plan only (Turbo).",
              "- Wrongly hidden parts are reported in the lost-part table and the screenshots; they are not a gate "
              "criterion.", ""]
    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    summary_json = {s["name"]: {"gate_arm": s["gate_arm"], "gate_reason": s["gate_reason"], "row": s["row"],
                                "vs_lean": s["vs_lean"],
                                "time": {a: {k: v for k, v in t.items()} for a, t in s["time_rows"].items()},
                                "quality": {a: {k: v for k, v in q.items() if k != "psnr"}
                                            for a, q in s["quality"].items()}} for s in stats}
    (report_dir / "summary.json").write_text(json.dumps({"validity": validity, "scenes": summary_json}, indent=2,
                                                        default=str), encoding="utf-8")
    for s in stats:
        _metric(ctx, f"has_gated_arm_{s['name']}", 0.0 if s["gate_arm"] is None else 1.0)
        if s["gate_arm"] is not None:
            g = s["time_rows"][s["gate_arm"]]
            gq = s["quality"][s["gate_arm"]]
            _metric(ctx, f"ratio_median_gate_{s['name']}", g["ratio_median"])
            _metric(ctx, f"ratio_ci_hi_gate_{s['name']}", g["ci_hi"])
            _metric(ctx, f"share_30db_gate_{s['name']}", gq["levels"][f"{level_db:g}"]["share"])
            _metric(ctx, f"worst_db_gate_{s['name']}", gq["worst_db"])
            _metric(ctx, f"ratio_median_gate_vs_{LEAN_ARM}_{s['name']}", s["vs_lean"]["ratio_median"])
        _metric(ctx, f"ratio_median_{STOP_ARM}_{s['name']}", s["time_rows"][STOP_ARM]["ratio_median"])
        full_parts = s["parts"].get("full")
        if full_parts:
            _metric(ctx, f"full_frame_s_{s['name']}", full_parts["median_ns"]["total_ns"] / 1e9)

    if broken:
        raise fc.StepFailed("validity line(s) broken: " + ", ".join(broken)
                            + (" (" + "; ".join(issues) + ")" if issues else ""))
    if ctx.mode == "quick":
        raise Incomplete(f"quick run: wiring only, scene {scs[0]['name']} on {res} x {res}, never a verdict")
    return ctx.decide_gate(result, report="reports/summary.md", note=DECLARED)


# -- wiring --------------------------------------------------------------------------------------------------------

STAGES = [
    _stage("source", body_source, "the tool and the scene files pinned, header checks, arm rules, the image size "
                                  "choice, power plan"),
    _stage("decode", body_decode, "each scene decoded by the tool: round numbers, value sanity, the robust radius"),
    _stage("look", body_look, "twelve pictures per scene and reading as contact sheets, demo distance and closest "
                              "band (read by eye, then confirmed in the config)"),
    _stage("views", body_views, "refuses unconfirmed decode pictures; three fixed, hashed view lists per scene with "
                                "the clutter guard"),
    *[_stage(f"tune_{slot_name}", _tune_body(i), f"{slot_name}: the oracle sweep on the tuning views, the five "
                                                 "candidate constants, their quality on the tuning views")
      for i, slot_name in enumerate(SLOTS)],
    _stage("freeze", body_freeze, "the gated arm per scene (or none: no fallback) and the constants file, hashed"),
    *[_stage(f"quality_{slot_name}", _quality_body(i), f"{slot_name}: every judged view and arm, untimed: PSNR, lost "
                                                       "parts, counters, engine parity, screenshots")
      for i, slot_name in enumerate(SLOTS)],
    *[_stage(f"time_{slot_name}", _time_body(i), f"the timed frames of {slot_name}: seeded shuffled arm order, every "
                                                 "frame ok, tile keys equal to the quality pass, power plan before "
                                                 "and after") for i, slot_name in enumerate(SLOTS)],
    _stage("summary", body_summary, "the deciding numbers per scene, validity lines, parts, quality, lost regions, "
                                    "gate (GateSpec)"),
]

# The confirmed-sheet hashes are left out of the parameters on purpose: filling them in must not re-run the decode
# and look stages (their pictures are what was confirmed).
_CONFIG_FOR_RESUME = {k: v for k, v in CFG.items() if k != "decode_confirmed" and not k.startswith("_")}

PARAMS = Params(
    common=dict(config=_CONFIG_FOR_RESUME),
    full=dict(res=RES_FULL, tuning=int(CFG["views"]["tuning"]["count"]), timed=int(CFG["views"]["timed"]["count"]),
              quality_only=int(CFG["views"]["quality_only"]["count"]), repeats=int(CFG["timing"]["repeats"]),
              guard=dict(CFG["views"]["guard"])),
    quick=dict(res=int(CFG["quick"]["res"]), tuning=int(CFG["quick"]["tuning"]), timed=int(CFG["quick"]["timed"]),
               quality_only=int(CFG["quick"]["quality_only"]), repeats=int(CFG["quick"]["repeats"]),
               guard=dict(CFG["quick"]["guard"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=[f"time_{slot_name}" for slot_name in SLOTS])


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
        print(f"FULL RUN: the tool times the CPU renderer, one thread, Turbo plan required, {RES_FULL} x {RES_FULL}. "
              "Stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
