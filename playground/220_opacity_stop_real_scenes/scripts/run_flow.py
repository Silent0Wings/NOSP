"""Idea 220 -- the opacity stop on the four real captured scenes of idea 219 (CPU tile renderer only, one thread).

A pixel stops blending once its remaining light is below the stop level (stop:0.03 = 97 % opaque). No depth cut is
made. The gated arm is stop_t03 (owner's pick, decision 358); the other stop levels are reported. Per scene: 32 timed
and 64 quality-only views, all new (seeds 22001 and 22002), each at least 2 degrees from every view idea 219 used.
Quality is measured untimed on all 96 judged views; the frames are timed scene by scene. The gate, in every scene:
the median per-view time ratio stop_t03 / full below 1 AND the upper end of its 95 % bootstrap range below 1 AND every
judged view at 35 dB or more. No tuning stage, no fallback, no per-scene choice. See README.md.

  run_all.bat --quick     wiring only: bonsai_trimmed, 256 x 256, 3 timed and 3 quality-only views; ends INCOMPLETE
  run_all.bat --full      the full run (--full is required on purpose)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_source ... 10_summary):
  source                  the tool and the scene files pinned (and equal to idea 219's pins); decode hashes equal
                          idea 219's confirmed ones; header checks; arm rules; power plan recorded
  views                   per scene: the tool decodes the scene (round numbers, robust radius); two new view lists
                          (timed, quality-only) with idea 219's lists as the avoid list; the 2-degree check; a sheet
  quality_<scene>         every judged view and arm, untimed: PSNR against full, parity, control pictures, stop
                          guards, lost regions, screenshots (full | arm | difference) and one review sheet
  time_<scene>            the timed frames of one scene: arms in a seeded shuffled order; every frame ok; tile keys
                          equal to the quality pass; the power plan read (Turbo) before and after
  summary                 the deciding numbers per scene, validity lines, the arms table, time by part, lost parts,
                          screenshots, the gate (GateSpec); reports/summary.md and summary.json

The verdict is decided only by ctx.decide_gate. A broken validity line is INCOMPLETE or ERROR, never a FAIL.
No network exists in this idea: nothing is trained and nothing is inferred on any device.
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

import numpy as np  # pictures only; no random numbers in this flow

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402  (this idea's helpers; they import idea 219's scene_core by path, read only)
import scene_core as SC  # noqa: E402  (idea 219's pure helpers, read only)
import ksplat_header as KH  # noqa: E402  (idea 219's header reader, read only)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "opacity_stop.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
REF_CONFIG = fc.REPO / CFG["reference_idea"]["config"]
REF_VIEWS_ROOT = fc.REPO / CFG["reference_idea"]["views_root"]
REF_SETS: Tuple[str, ...] = tuple(CFG["reference_idea"]["view_sets"])
NEW_SETS: Tuple[str, ...] = ("timed", "quality_only")
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
SPEC_OF: Dict[str, str] = {a["name"]: a["spec"] for a in ARMS}
FULL: str = CFG["full_arm"]
TWIN: str = CFG["twin_arm"]
GATED: str = CFG["gated_arm"]
STOP_ARMS: List[str] = list(CFG["stop_arms"])
SLOTS: List[str] = [s["name"] for s in CFG["scenes"]]
LEVEL_DB: float = float(CFG["quality"]["level_db"])
DB_LEVELS: Tuple[float, ...] = tuple(float(v) for v in CFG["quality"]["db_levels"])
GATE = CFG["gate_text"]

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene",
    criteria=(Criterion("median_ratio_below_1", "==", 1), Criterion("ci_upper_below_1", "==", 1),
              Criterion("all_views_at_level", "==", 1)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SLOTS), model_scored=False,
    baseline=CFG["gate_baseline"], notes=CFG["gate_notes"],
)

_STAGE: Dict[str, float] = {"deadline": float("inf")}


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


# -- scenes, pins, tool, power ---------------------------------------------------------------------------------------

def _scenes(mode: str) -> List[Dict[str, Any]]:
    return [CFG["quick_scene"]] if mode == "quick" else list(CFG["scenes"])


def _arm_pairs() -> List[Tuple[str, str]]:
    """(name, tool spec) of every arm, in the config's order (the first is the baseline)."""
    problem = STOP.arm_specs(ARMS)
    if problem:
        raise fc.StepFailed(f"the arm list is broken: {problem}")
    return [(a["name"], a["spec"]) for a in ARMS]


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
    """The tool's common arguments for one scene: the file, the size, the demo camera, the reading (the same as
    idea 219's configs/flow.json decode_reading), the tile key limit."""
    rd = {"rot_order": "wxyz", "colour_bytes": "display"}
    args = [str(TOOL), "--scene", str(fc.REPO / sc["file"]), "--res", str(int(ctx.p["res"])),
            "--look-at", _vec(sc["look_at"]), "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]),
            "--rot-order", rd["rot_order"], "--colour", rd["colour_bytes"],
            "--max-keys", str(int(CFG["max_tile_keys"]))]
    if radius is not None:
        args += ["--robust-radius", f"{float(radius):.9g}"]
    return args


def _run_tool(args: List[str], log: Path) -> None:
    """The tool with a hard limit (what is left of the stage's own limit): past it the process is killed and the step
    fails. Exit 0 only. The output goes to the log file as it is written. The binary goes into the ledger."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built (idea 219's cpp/build_tool.bat builds it)")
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
    """The output of the per-scene stage of a scene (quality or time): the slot whose "scene" is `name`."""
    for i in range(len(SLOTS)):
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
        raise Incomplete(f"not set up: {len(missing)} input(s) missing, for example {missing[0]}; the run needs "
                         "the built tool (idea 219) and the scene files under external/splat_scenes/markkellogg")
    unpinned, bad = pin_problems(pins, targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned) + " (configs/opacity_stop.json)")

    # Idea 219's pins and decode hashes (its config, read only): ours must be equal.
    ref = json.loads(REF_CONFIG.read_text(encoding="utf-8"))
    ref_pins = {f"scene {s['name']}": s["sha256"] for s in ref["scenes"]}
    ref_pins[f"scene {CFG['quick_scene']['name']}"] = ref["quick_scene"]["sha256"]
    mismatch: List[str] = []
    if CFG["tool_sha256"] != ref["tool_sha256"]:
        mismatch.append("tool_sha256 differs from idea 219's")
    for sc in scs:
        key = f"scene {sc['name']}"
        if key in ref_pins and ref_pins[key] != sc["sha256"]:
            mismatch.append(f"{sc['name']} sha256 differs from idea 219's")
        want = CFG["decode_confirmed"].get(sc["name"], "")
        if not want:
            raise Incomplete(f"decode_confirmed has no value for {sc['name']}")
        if want != ref["decode_confirmed"].get(sc["name"]):
            mismatch.append(f"{sc['name']} decode hash differs from idea 219's confirmed one")
    if mismatch:
        raise fc.StepFailed("idea 219's pins or decode hashes disagree: " + "; ".join(mismatch))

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
                               "level": hd["compression_level"], "file_bytes": hd["file_bytes"]}

    # The arm rules, and the gated arm is in the list.
    _arm_pairs()
    if GATED not in ARM_NAMES or GATED not in STOP_ARMS:
        raise fc.StepFailed(f"the gated arm {GATED} is not a stop arm of the list")
    if SPEC_OF[GATED] != "stop:0.03":
        raise fc.StepFailed("the gated arm must be stop:0.03 (owner's pick, decision 358)")

    power = _power(mode)
    if mode != "quick" and not power["ok"]:
        raise Incomplete("BLOCKED: power plan: " + power["message"] + " (checked at the start so a wrong plan is not found after the quality stages)")
    frozen = {"arms": ARMS, "scenes": scs, "gated_arm": GATED, "quality_level_db": LEVEL_DB,
              "views": CFG["views"], "quality": CFG["quality"], "timing": CFG["timing"], "res": int(ctx.p["res"]),
              "stop_floors_db": {a["name"]: STOP.stop_floor_db(a["spec"]) for a in ARMS if a["name"] in STOP_ARMS},
              "gate_text": GATE}
    (ctx.stage_dir / "frozen.json").write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    return {"tool": str(TOOL), "source_check": {"pins_match": True, "decode_equal_219": True},
            "headers": headers, "power_source": power, "res_used": int(ctx.p["res"])}


# -- 02 views (new, fresh, 2 degrees from idea 219's views) -----------------------------------------------------------

def _ref_path(ref_scene: str, set_name: str) -> Path:
    return REF_VIEWS_ROOT / ref_scene / f"{set_name}.csv"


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
    out_sets: Dict[str, Any] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        ref_scene = name if ctx.mode != "quick" else CFG["quick"]["reference_scene"]
        work = ctx.stage_dir / name
        dumps = work / "accepted"
        dumps.mkdir(parents=True, exist_ok=True)

        # The tool decodes the scene once (round numbers and value sanity, as idea 219) and gives the robust radius
        # that sets the distance bands. The stop itself does not use the radius.
        report_path = work / "decode_report.json"
        _run_tool(_scene_args(ctx, sc) + ["--decode-report", str(report_path)], work / "decode.log")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        problems = SC.sanity_problems(report, CFG["sanity"])
        if problems:
            raise fc.StepFailed(f"{name}: the decoded values fail the checks: " + "; ".join(problems))
        radius = float(report["robust_radius"])

        # Idea 219's view lists (read only): every new view must stay clear of all of them.
        ref_files = [_ref_path(ref_scene, s) for s in REF_SETS]
        missing = [str(p) for p in ref_files if not p.is_file()]
        if missing:
            raise Incomplete(f"idea 219's written view lists are missing (run idea 219 first): {missing[0]}")
        ref_sha = {p.name: fc.sha256_file(p) for p in ref_files}
        avoid = work / "avoid_idea219.csv"
        _merge_csv(ref_files, avoid)

        paths: Dict[str, Path] = {}
        for set_name in NEW_SETS:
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
                "--emit-log", str(work / f"{set_name}_candidates.csv"), "--emit-dump-dir", str(dumps),
                "--avoid", str(avoid), "--min-angle", f"{float(vcfg['min_angle_deg']):.9g}"]
            _run_tool(args, work / f"{set_name}.log")
        rows = {s: _read_rows(paths[s]) for s in NEW_SETS}
        for s in NEW_SETS:
            if len(rows[s]) != int(ctx.p[s]):
                raise fc.StepFailed(f"{name}: the tool wrote {len(rows[s])} {s} views, expected {int(ctx.p[s])}")
        ids = [int(r["view_id"]) for s in NEW_SETS for r in rows[s]]
        if len(set(ids)) != len(ids):
            raise fc.StepFailed(f"{name}: a view id appears in more than one set")
        ref_rows = [r for f in ref_files for r in _read_rows(f)]
        new_dirs = STOP.directions(rows["timed"]) + STOP.directions(rows["quality_only"])
        sep = STOP.separation_problems(new_dirs, STOP.directions(ref_rows), float(vcfg["min_angle_deg"]))
        if sep:
            raise fc.StepFailed(f"{name}: " + "; ".join(sep))
        smallest = SC.smallest_angle(new_dirs, STOP.directions(ref_rows))

        # The judged list: the timed views, then the quality-only views (one file for the quality stage).
        judged = work / "judged.csv"
        t_lines = [ln for ln in paths["timed"].read_text(encoding="utf-8").splitlines() if ln.strip()]
        q_lines = [ln for ln in paths["quality_only"].read_text(encoding="utf-8").splitlines() if ln.strip()]
        judged.write_text("\n".join(t_lines + q_lines[1:]) + "\n", encoding="utf-8")
        gres = int(guard["res"])
        images = [_load_f32(dumps / f"view{int(r['view_id'])}.f32", gres) for s in NEW_SETS for r in rows[s]]
        sheet = ctx.stage_dir / f"views_{name}.png"
        _save_png(sheet, _grid(images, 16, pad=2))
        rec_out: Dict[str, Any] = {s: {"path": str(paths[s]), "sha256": fc.sha256_file(paths[s]),
                                       "count": len(rows[s])} for s in NEW_SETS}
        rec_out["judged"] = {"path": str(judged), "sha256": fc.sha256_file(judged),
                             "count": len(rows["timed"]) + len(rows["quality_only"])}
        rec_out["reference_sha256"] = ref_sha
        rec_out["smallest_angle_deg"] = smallest
        rec_out["sheet"] = str(sheet)
        out_sets[name] = rec_out
        print(f"  views: {name}: {rec_out['timed']['count']} timed, {rec_out['quality_only']['count']} quality-only; "
              f"smallest angle to idea 219's views {smallest:.2f} degrees; sheet {sheet.name}", flush=True)
    return {"view_sets": out_sets}


def _views_unchanged(ctx: Context, name: str) -> List[str]:
    """The view lists whose file no longer matches the hash written by the views stage."""
    changed = []
    for key in (*NEW_SETS, "judged"):
        rec = ctx.out["view_sets"][name][key]
        if not Path(rec["path"]).is_file() or fc.sha256_file(Path(rec["path"])) != rec["sha256"]:
            changed.append(f"{name} {key}")
    return changed


def _require_views(ctx: Context, name: str) -> None:
    changed = _views_unchanged(ctx, name)
    if changed:
        raise fc.StepFailed("view lists changed since the views stage: " + ", ".join(changed))


# -- quality (untimed) ------------------------------------------------------------------------------------------------

def _screenshot_ids(rows: List[Dict[str, str]], arms: List[str]) -> Dict[str, Dict[str, int]]:
    """Per screenshot arm: the worst view by PSNR, the worst by lost region, the median view and one typical
    (median) view per band, as label -> view id."""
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


def _quality_scene(ctx: Context, slot: int) -> Dict[str, Any]:
    """The quality stage of one scene (one stage per scene, so a timeout costs one scene only)."""
    key = f"quality_slot_{slot}"
    scs = _scenes(ctx.mode)
    if slot >= len(scs):
        return {key: None}  # quick mode measures its one scene in the first slot
    sc = scs[slot]
    name = sc["name"]
    _require_views(ctx, name)
    res = int(ctx.p["res"])
    bad_level = float(CFG["quality"]["bad_level"])
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    pairs = _arm_pairs()
    base = _scene_args(ctx, sc)
    judged = ctx.out["view_sets"][name]["judged"]
    quality = work / "quality.csv"
    _run_tool(base + ["--views", judged["path"], *SC.arm_args(pairs), "--quality-out", str(quality),
                      "--bad-level", f"{bad_level:.9g}"], work / "quality.log")
    rows = _read_rows(quality)
    n_expected = int(judged["count"]) * len(pairs)
    if len(rows) != n_expected:
        raise fc.StepFailed(f"{name}: {len(rows)} quality rows, expected {n_expected} (every judged view and arm)")
    issues = (SC.render_problems(rows) + SC.parity_problems(rows, STOP_ARMS)
              + SC.equal_full_problems(rows, [TWIN]))
    for arm in STOP_ARMS:
        issues += SC.stop_guard_problems(rows, arm, STOP.stop_floor_db(SPEC_OF[arm]))
    if issues:
        raise fc.StepFailed(f"{name}: " + "; ".join(issues) + " (a failed render is never compared; a key overflow is "
                            "an error, never a resize)")
    picks = _screenshot_ids(rows, list(CFG["quality"]["screenshot_arms"]))
    ids = sorted({i for p in picks.values() for i in p.values()})
    shots: List[str] = []
    review_path = ""
    if ids:
        dumps = work / "dumps"
        dumps.mkdir(parents=True, exist_ok=True)
        # Only the full sort and the screenshot arms are rendered again for the pictures.
        dump_pairs = [p for p in pairs if p[0] == FULL or p[0] in picks]
        _run_tool(base + ["--views", judged["path"], *SC.arm_args(dump_pairs), "--dump-views",
                          ",".join(str(i) for i in ids), "--dump-dir", str(dumps)], work / "dump.log")
        shot_dir = work / "screenshots"
        review: List[np.ndarray] = []
        for arm, by_label in picks.items():
            for label, vid in by_label.items():
                panels = _three_panels(_load_f32(dumps / f"view{vid}_{FULL}.f32", res),
                                       _load_f32(dumps / f"view{vid}_{arm}.f32", res), bad_level)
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
             "screenshot_ids": picks, "review_sheet": review_path}
    print(f"  quality: {name}: {len(rows)} rows, {len(shots)} screenshots (full | arm | difference x 4); the review "
          f"sheet {review_path or 'none'} holds the worst view of each arm: read it before any result is accepted",
          flush=True)
    ctx.metrics[f"quality_rows_{name}"] = float(len(rows))
    return {key: out_q}


def _quality_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: _quality_scene(ctx, slot)


# -- time (one scene per stage) ---------------------------------------------------------------------------------------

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
        work = ctx.stage_dir
        pairs = _arm_pairs()
        timed = ctx.out["view_sets"][name]["timed"]
        timing = work / f"timing_{name}.csv"
        overhead = work / f"overhead_{name}.txt"
        repeats = int(ctx.p["repeats"])
        order_seed = int(CFG["timing"]["order_seed"]) + slot
        _run_tool(_scene_args(ctx, sc) + ["--views", timed["path"], *SC.arm_args(pairs), "--timing-out", str(timing),
                                          "--repeats", str(repeats), "--order-seed", str(order_seed),
                                          "--overhead-out", str(overhead)], work / f"time_{name}.log")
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


# -- summary (the deciding stage) -------------------------------------------------------------------------------------

def _ms(ns: float) -> str:
    return "n/a" if not math.isfinite(ns) else f"{ns / 1e6:.2f} ms"


def _pct(x: Any, nd: int = 2) -> str:
    return "n/a" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{float(x):.{nd}f} %"


def split_bootstrap_range(values: List[float]) -> Tuple[float, float]:
    """The seeded 95 % range of the median over the views (idea 219's routine, this idea's seed and count)."""
    return STOP.split_bootstrap_ci(values, resamples=int(CFG["timing"]["bootstrap_resamples"]),
                                   seed=int(CFG["timing"]["bootstrap_seed"]), alpha=float(CFG["timing"]["bootstrap_alpha"]))


def _scene_numbers(ctx: Context, sc: Dict[str, Any], warm: int) -> Dict[str, Any]:
    """Every number of one scene that the summary reports: the stats of each stop arm against full (time, quality,
    lost parts), the time by part of every arm, and the gate row of the gated arm."""
    name = sc["name"]
    q = _slot_out(ctx, "quality", name)
    t = _slot_out(ctx, "time", name)
    qrows = _read_rows(Path(q["quality_csv"]))
    trows = _read_rows(Path(t["timing_csv"]))
    judged_n = int(ctx.out["view_sets"][name]["judged"]["count"])
    timed_n = int(ctx.out["view_sets"][name]["timed"]["count"])
    per_view = SC.view_medians(trows, warm_repeats=warm)
    ratios = SC.ratio_table(per_view, FULL)
    thr = float(CFG["quality"]["part_lost_region_share"])
    base_parts: Dict[str, Any] = {}
    for arm in ARM_NAMES:  # time by part, measured frames after the warm-up repeats
        mine = [r for r in trows if r["arm"] == arm and int(r["repeat"]) >= warm]
        tot = sum(float(r["total_ns"]) for r in mine)
        base_parts[arm] = {"ms_per_frame": (tot / len(mine) / 1e6) if mine else float("nan"),
                           "part_shares": {p: (sum(float(r[p]) for r in mine) / tot if tot > 0 else float("nan"))
                                           for p in SC.PARTS}}
    arms: Dict[str, Any] = {}
    for arm in ARM_NAMES:
        if arm == FULL:
            continue
        rs = ratios.get(arm, [])
        med = SC.median(rs)
        lo, hi = split_bootstrap_range(rs)
        psn = [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == arm]
        counts = {f"at_{int(db)}": sum(1 for p in psn if p >= db) for db in DB_LEVELS}
        arms[arm] = {"median_ratio": med, "ci_lo": lo, "ci_hi": hi, "saving_pct": (1.0 - med) * 100.0,
                     "views": len(psn), "counts": counts, "worst_db": min(psn) if psn else float("nan"),
                     "lost": STOP.lost_part_summary([float(r["largest_lost_region_share"]) for r in qrows
                                                     if r["arm"] == arm], thr),
                     **base_parts[arm]}
    gated_psn = [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == GATED]
    twin_med = SC.median(ratios.get(TWIN, []))
    row = STOP.gate_row(name, arms[GATED]["median_ratio"], arms[GATED]["ci_hi"], gated_psn, LEVEL_DB)
    if len(gated_psn) != judged_n:
        row["all_views_at_level"] = 0.0  # a missing judged view never passes
    return {"scene": name, "judged_views": judged_n, "timed_views": timed_n, "arms": arms,
            "full_parts": base_parts[FULL], "twin_median_ratio": twin_med,
            "twin_ok": STOP.check_twin(twin_med, float(CFG["twin_tolerance"])),
            "gate_row": row, "screenshots": q["screenshots"], "review_sheet": q["review_sheet"],
            "power_before": t["power_before"], "power_after": t["power_after"]}


def _md_table(header: List[str], rows: List[List[str]]) -> List[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return out


def body_summary(ctx: Context) -> Dict[str, Any]:
    scs = _scenes(ctx.mode)
    warm = int(CFG["timing"]["warm_repeats"])
    source = ctx.out.get("source_check", {})
    numbers = [_scene_numbers(ctx, sc, warm) for sc in scs]
    # Validity lines: a broken line is INCOMPLETE, never a FAIL of the idea.
    views_ok = all(ctx.out["view_sets"][sc["name"]]["smallest_angle_deg"] >= float(CFG["views"]["min_angle_deg"])
                   for sc in scs)
    twin_ok = all(n["twin_ok"] for n in numbers)
    power_ok = all(n["power_before"]["ok"] and n["power_after"]["ok"] for n in numbers)
    validity: Dict[str, Optional[bool]] = {
        "pins and decode hashes equal idea 219's": bool(source.get("pins_match")) and bool(source.get("decode_equal_219")),
        "new views at least 2 degrees from idea 219's": views_ok,
        "full_twin within 1.5 % of full (time)": twin_ok,
        "Turbo before and after each timed stage": power_ok,
        "every stage ran (renders, parity, counts)": all(n["judged_views"] > 0 for n in numbers),
    }
    broken = [k for k, v in validity.items() if v is False]

    # The arms table, time by part, lost parts, screenshots: for the report.
    lines: List[str] = [f"# Idea 220: opacity stop on real scenes ({ctx.mode} run)", ""]
    rows_gate = [n["gate_row"] for n in numbers]
    result = GATE_SPEC.evaluate(rows_gate)
    decided_word = result.verdict
    lines.append("## Deciding numbers (gated arm stop_t03, gate A in every scene)")
    lines.append("")
    for n in numbers:
        g = n["arms"][GATED]
        lines.append(f"- **{n['scene']}**: stop_t03 is {_pct(g['saving_pct'])} faster than the full sort "
                     f"(median per-view ratio {g['median_ratio']:.4f}, 95 % range {g['ci_lo']:.4f} to {g['ci_hi']:.4f}); "
                     f"{g['counts']['at_35']} of {g['views']} judged views at 35 dB or more (worst {g['worst_db']:.2f} dB)")
    lines.append("")
    lines.append(f"Validity: " + ", ".join(f"{k} {'yes' if v else ('NO' if v is False else 'not run')}"
                                          for k, v in validity.items()) + ".")
    lines.append("")
    lines.append("## Arms (per scene)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm, a in n["arms"].items():
            body.append([arm, CFG_ARM_SPEC[arm], f"{a['median_ratio']:.4f}", f"{a['ci_lo']:.4f} to {a['ci_hi']:.4f}",
                         _pct(a["saving_pct"]), f"{a['counts']['at_40']}/{a['views']}",
                         f"{a['counts']['at_35']}/{a['views']}", f"{a['counts']['at_30']}/{a['views']}",
                         f"{a['worst_db']:.2f}"])
        lines += _md_table(["arm", "spec", "time ratio", "95 % range", "saving", "at 40 dB", "at 35 dB", "at 30 dB",
                            "worst view dB"], body)
        lines.append("")
        lines.append(f"Full twin time ratio {n['twin_median_ratio']:.4f} (tolerance 1.5 %).")
    lines.append("")
    lines.append("## Time by part (share of the frame, measured, reported)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm in ARM_NAMES:
            a = n["full_parts"] if arm == FULL else n["arms"][arm]
            sh = a["part_shares"] if arm != FULL else n["full_parts"]["part_shares"]
            ms = n["full_parts"]["ms_per_frame"] if arm == FULL else a["ms_per_frame"]
            body.append([arm, f"{ms:.2f}", _pct(100 * sh["frustum_ns"]), _pct(100 * sh["emit_ns"]),
                         _pct(100 * sh["sort_ns"]), _pct(100 * sh["blend_ns"])])
        lines += _md_table(["arm", "ms per frame", "frustum", "projection and emit", "sort", "blend"], body)
    lines.append("")
    lines.append("## Lost parts (reported only, never a criterion)")
    for n in numbers:
        lines.append("")
        lines.append(f"### {n['scene']}")
        body = []
        for arm, a in n["arms"].items():
            lo_ = a["lost"]
            body.append([arm, f"{lo_['over_threshold']} of {lo_['views']}",
                         _pct(100 * lo_["median_share"] if lo_["median_share"] is not None else float("nan")),
                         _pct(100 * lo_["max_share"] if lo_["max_share"] is not None else float("nan"))])
        lines += _md_table(["arm", "views with a lost region", "median lost share", "largest lost share"], body)
    lines.append("")
    lines.append("## Pictures to read before any result is accepted")
    for n in numbers:
        lines.append(f"- {n['scene']}: review sheet `{n['review_sheet'] or 'none'}`; {len(n['screenshots'])} screenshots "
                     "(full | arm | difference, one row per worst, median, typical-band view)")
    lines.append("")
    lines.append("## Limits")
    lines += [
        "- A GPU renderer is not covered; the renderer is the CPU tile renderer, one thread, one scene at a time.",
        "- No tuned or multi-thread CPU renderer; no flicker between frames; no views from inside the scene.",
        "- Scenes with higher-order colour are not covered (degree 0 files only).",
        "- One stop level for all four scenes; the gated level is fixed at 0.03 (owner's pick), not tuned.",
        "- Lost parts are reported, never a criterion.",
        "- No network, no training, no inference on any device.",
    ]
    lines.append("")
    if ctx.mode == "quick":
        lines.append("Gate: not judged (quick run: wiring only).")
    elif broken:
        lines.append(f"Gate: not judged (validity line(s) broken: {', '.join(broken)}).")
    else:
        lines.append(f"Gate, deciding: {decided_word} ({result.passed} of {result.total} scenes hold all three legs).")

    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path = report_dir / "summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    js_path = report_dir / "summary.json"
    js_path.write_text(json.dumps({"validity": validity, "broken": broken, "gate_rows": rows_gate,
                                   "scenes": numbers, "verdict": decided_word}, indent=2, default=str),
                       encoding="utf-8")
    for n in numbers:
        ctx.metrics[f"median_ratio_{n['scene']}"] = float(n["arms"][GATED]["median_ratio"])
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only; the gate is not judged (one scene, few views). Report: " + str(md_path))
    if broken:
        raise Incomplete("INCOMPLETE: validity line(s) broken: " + ", ".join(broken) + f" (see {md_path})")
    return {**Context.decide_gate(result, report=str(md_path), note="gated arm stop_t03; see summary.md"),
            "summary_json": str(js_path), "summary_md": str(md_path)}


# arm specs by name, for the report table (from the config, read once)
CFG_ARM_SPEC: Dict[str, str] = {a["name"]: a["spec"] for a in ARMS}


STAGES = [
    _stage("source", body_source, "the tool and the scene files pinned (equal to idea 219's), decode hashes equal, "
                                  "header checks, arm rules, power plan recorded"),
    _stage("views", body_views, "per scene: decode, two new view lists (timed, quality-only) clear of idea 219's "
                                "lists by 2 degrees, a contact sheet"),
    *[_stage(f"quality_{slot_name}", _quality_body(i), f"{slot_name}: every judged view and arm, untimed: PSNR, "
                                                       "parity, controls, stop guards, lost parts, screenshots")
      for i, slot_name in enumerate(SLOTS)],
    *[_stage(f"time_{slot_name}", _time_body(i), f"timed frames of {slot_name}: seeded shuffled arm order, every frame "
                                                 "ok, tile keys equal to the quality pass, power plan before and after")
      for i, slot_name in enumerate(SLOTS)],
    _stage("summary", body_summary, "deciding numbers, validity lines, arms, time by part, lost parts, screenshots, "
                                    "the gate (GateSpec); reports/summary.md and summary.json"),
]

# The confirmed decode hashes are left out of the parameters on purpose (as idea 219): filling them in must not re-run
# the finished stages.
_CONFIG_FOR_RESUME = {k: v for k, v in CFG.items() if k not in ("decode_confirmed", "stages") and not k.startswith("_")}  # time limits too: a raised limit keeps finished stages

PARAMS = Params(
    common=dict(config=_CONFIG_FOR_RESUME),
    full=dict(res=int(CFG["res"]), timed=int(CFG["views"]["timed"]["count"]),
              quality_only=int(CFG["views"]["quality_only"]["count"]), repeats=int(CFG["timing"]["repeats"]),
              guard=dict(CFG["views"]["guard"])),
    quick=dict(res=int(CFG["quick"]["res"]), timed=int(CFG["quick"]["timed"]),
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
        print(f"FULL RUN: the tool times the CPU renderer, one thread, Turbo plan required, {int(CFG['res'])} x "
              f"{int(CFG['res'])}. Stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
