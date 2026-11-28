"""Idea 215 -- the splat pass TIMED with a plain constant depth cutoff (CPU tile renderer only, one thread).

Reads idea 185's shell medians (copied into configs/flow.json before the run) and idea 202's cut amounts; builds the
fresh views with the tool (300 directions per shell, seed 21501); checks the timed copy against the engine's own renderer
on every view and arm; measures quality (PSNR against the full sort) untimed; times the frames; decides by gate (B)
of decision 345 (the owner's picks, written in configs/flow.json).

  run_all.bat --quick     wiring only: 16 directions per shell, 128 x 128, 5 000 splats; ends INCOMPLETE by design
  run_all.bat --full      the full run (--full is required on purpose)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_source ... 06_summary):
  source    the tool built and pinned, the mesh pinned, the shell medians present and (full) equal to idea 185's
            recomputed ones, the power plan (Turbo)
  views     fresh poses from the tool; the angle from each fresh direction to the nearest of idea 33's directions
            (a floor in the config; read in quick too when the dataset is there)
  anchor    the 309 old test views of idea 185, untimed: key sums and the const_d05 quality against idea 202's
            record (full only)
  quality   every fresh view and arm, untimed: PSNR against the full sort, counters, engine parity, every render
            ok, screenshots
  time      the timed pass: frames of every arm, arms in a seeded shuffled order, every frame ok, sort keys equal
            to the quality pass, the power plan read before and after
  summary   the deciding number, validity lines, ratios with 95 % ranges, per-shell figures, time by part,
            quality tables, summary.md, the gate (GateSpec)

The verdict is decided only by ctx.decide_gate; a broken validity line is INCOMPLETE or ERROR, never a FAIL.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np  # reads idea 185's arrays only (np.load and asarray); no random numbers in this flow

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import const_core as CC  # noqa: E402  (this idea's pure helpers)
import shell_median_185 as SM  # noqa: E402  (idea 185's shell_median, loaded by path)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
MESH = fc.REPO / CFG["mesh"]
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
GATE_ARM: str = CFG["gate_arm"]
TWIN_ARM: str = CFG["twin_arm"]
LEAN_ARM: str = CFG["lean_arm"]
LEVEL: Dict[str, Any] = CFG["gate_level"]
DECLARED = CFG["declared"]
GATE = CFG["gate_text"]
DB_LEVELS = (40.0, 35.0, 30.0, 25.0)
SCREEN_ARMS: List[str] = list(CFG["screenshot_arms"])
ROW_FIELDS_DATASET = ["view_id", "shell", "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z", "up_x", "up_y", "up_z"]

GATE_SPEC = GateSpec(
    quantifier="every", unit="timed arm",
    criteria=(Criterion("faster_ci_upper_below_1", "==", 1), Criterion("quality_level_holds", "==", 1)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=1, model_scored=False,
    baseline=CFG["gate_baseline"], notes=CFG["gate_notes"],
)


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
        out = with_timeout(name, lambda: body(ctx), limit(name))
        out[f"elapsed_{name}_s"] = round(time.time() - t0, 2)
        return out
    return Stage(name, fn, doc)


# -- pins, tool, power ----------------------------------------------------------------------------------------------

def _targets(mode: str) -> Dict[str, Path]:
    out: Dict[str, Path] = {"tool": TOOL, "mesh": MESH}
    if mode == "full":
        src = fc.REPO / CFG["source_dirs"]["full"]
        out["arrays"] = src / CFG["source_files"]["arrays"]
        out["split"] = src / CFG["source_files"]["split"]
        out["dataset"] = fc.REPO / CFG["dataset"]["full"]
    return out


def _pins(mode: str) -> Dict[str, str]:
    return {**CFG["pins"], "tool": CFG["tool_sha256"], "mesh": CFG["mesh_sha256"]}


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
    """The power plan reading, as a record: the timed stage needs Turbo, read before and after (never trusted alone)."""
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _shell_medians() -> List[float]:
    meds = [float(v) for v in CFG["shell_median"]]
    if len(meds) != len(CFG["shell_scales"]):
        raise Incomplete("shell_median is empty: copy idea 185's three shell medians into configs/flow.json "
                         "(see _shell_median_todo)")
    return meds


def _tool_args(ctx: Context, *extra: str) -> List[str]:
    """The tool's common arguments: the mesh, the splat count, the resolution and the shell medians."""
    meds = ",".join(f"{v:.17g}" for v in _shell_medians())
    return [str(TOOL), "--mesh", str(MESH), "--splats", str(ctx.p["splats"]), "--res", str(ctx.p["res"]),
            "--shell-median", meds, *extra]


def _arm_args(names: Optional[List[str]] = None) -> List[str]:
    pairs = [(a["name"], a["spec"]) for a in ARMS if names is None or a["name"] in names]
    return CC.arm_args(pairs, _shell_medians())


def _run_tool(args: List[str], log: Path, timeout_s: float) -> None:
    """The tool with a hard limit: past it the process is killed and the step fails. Exit 0 only; anything else
    fails the step and the log names it. The binary goes into the ledger."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/215_constant_splat_cutoff_timed/cpp/build_tool.bat")
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run([str(a) for a in args], cwd=str(fc.REPO), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=float(timeout_s))
    except subprocess.TimeoutExpired as exc:
        log.write_text(f"killed after {float(timeout_s):.0f} s\n", encoding="utf-8")
        raise fc.StepFailed(f"timeout: {TOOL.name} passed its {timeout_s:.0f} s limit and was killed") from exc
    log.write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log.name}")


def _read_rows(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _fresh_views(ctx: Context) -> List[Dict[str, str]]:
    return _read_rows(Path(ctx.out["fresh_views"]))


def _view_count(ctx: Context) -> int:
    return int(ctx.out["fresh_count"])


# -- 01 source -----------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    mode = ctx.mode
    targets = _targets(mode)
    missing = [f"{k} ({p})" for k, p in targets.items() if not p.is_file()]
    if missing:
        hint = ("quick needs the tool and the mesh only" if mode == "quick"
                else "full needs the tool, the mesh, idea 185's full output and idea 33's full dataset")
        raise Incomplete(f"not set up: {len(missing)} input(s) missing, for example {missing[0]}; {hint}")
    _shell_medians()
    unpinned, bad = pin_problems(_pins(mode), targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned) + " (configs/flow.json, see the _todo keys)")
    _arm_args()  # the argument rules, checked before any run
    for name in (GATE_ARM, TWIN_ARM, LEAN_ARM, "full"):
        if name not in ARM_NAMES:
            raise fc.StepFailed(f"configs/flow.json names the arm {name}, but the arm list does not hold it")
    # Full mode: the three shell medians are recomputed from the pinned arrays with idea 185's own function.
    medians_match: Optional[bool] = None
    recomputed: Dict[int, float] = {}
    if mode == "full":
        recomputed = SM.recompute(targets["arrays"])
        problems = CC.median_problems(recomputed, CFG["shell_median"], float(CFG["shell_median_tolerance"]))
        if problems:
            exact = ", ".join(f"{recomputed[k]:.17g}" for k in sorted(recomputed))
            raise fc.StepFailed("the shell medians in configs/flow.json are not idea 185's: " + "; ".join(problems)
                                + f" (recomputed, in shell order: {exact})")
        medians_match = True
    power = _power(mode)
    if not power["ok"]:
        raise Incomplete("BLOCKED: power plan: " + power["message"] + " (the timed stage needs Turbo)")
    frozen = {"arms": ARMS, "shell_median": CFG["shell_median"], "shell_scales": CFG["shell_scales"],
              "gate_arm": GATE_ARM, "gate_level": LEVEL, "twin_tolerance": CFG["twin_tolerance"],
              "lean_arm": LEAN_ARM, "fresh_views": CFG["fresh_views"], "timing": CFG["timing"],
              "record_202": CFG["record_202"]}
    (ctx.stage_dir / "frozen.json").write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    return {"tool": str(TOOL), "pins_match": True, "medians_match": medians_match,
            "medians_recomputed": {str(k): v for k, v in recomputed.items()}, "power_source": power,
            "frozen": frozen}


# -- 02 views (fresh poses, untimed) ---------------------------------------------------------------------------

def _dataset_directions(path: Path) -> List[List[float]]:
    out: List[List[float]] = []
    for r in _read_rows(path):
        out.append([float(r["pos_x"]) - float(r["tgt_x"]), float(r["pos_y"]) - float(r["tgt_y"]),
                    float(r["pos_z"]) - float(r["tgt_z"])])
    return out


def body_views(ctx: Context) -> Dict[str, Any]:
    fresh = ctx.stage_dir / "fresh_views.csv"
    per_shell = int(ctx.p["directions"])
    seed = int(CFG["fresh_views"]["seed"])
    scales = ",".join(f"{float(s):.17g}" for s in CFG["shell_scales"])
    args = [str(TOOL), "--mesh", str(MESH), "--splats", str(ctx.p["splats"]), "--res", str(ctx.p["res"]),
            "--emit-views", str(fresh), "--count", str(per_shell), "--seed", str(seed), "--scales", scales]
    _run_tool(args, ctx.stage_dir / "emit.log", limit("views") - 10.0)
    rows = _read_rows(fresh)
    n_expected = per_shell * len(CFG["shell_scales"])
    if len(rows) != n_expected:
        raise fc.StepFailed(f"the tool wrote {len(rows)} fresh views, expected {n_expected}")
    fresh_dirs = [[float(r["pos_x"]) - float(r["tgt_x"]), float(r["pos_y"]) - float(r["tgt_y"]),
                   float(r["pos_z"]) - float(r["tgt_z"])] for r in rows]
    # The angle to idea 33's directions: read in quick too when the dataset is there (it is pinned in full only).
    floor = float(CFG["fresh_views"]["min_angle_deg"])
    nearest: Dict[str, Any] = {"smallest_deg": None, "median_deg": None, "floor_deg": floor, "floor_ok": None,
                               "note": "not read: idea 33's dataset is not there (quick)"}
    dataset = fc.REPO / CFG["dataset"]["full"]
    if dataset.is_file():
        old = _dataset_directions(dataset)
        # Guard of the main session (2026-11-27, before any view was rendered): a fresh view whose direction is closer
        # than the floor to one of idea 33's directions is DROPPED here (all its shells go, since they share the
        # direction), the file is rewritten with new ids, and the count is reported. The floor itself is unchanged.
        fd = np.asarray(fresh_dirs, np.float64); fd /= np.linalg.norm(fd, axis=1, keepdims=True)
        od = np.asarray(old, np.float64); od /= np.linalg.norm(od, axis=1, keepdims=True)
        near_deg = np.degrees(np.arccos(np.clip((fd @ od.T).max(axis=1), -1.0, 1.0)))
        keep = near_deg >= floor
        dropped = int((~keep).sum())
        if dropped:
            header = fresh.read_text(encoding="utf-8").splitlines()[0]
            cols = header.split(",")
            kept_rows = [r for r, k in zip(rows, keep) if k]
            (ctx.stage_dir / "fresh_views_before_drop.csv").write_text(fresh.read_text(encoding="utf-8"), encoding="utf-8")
            lines = [header]
            for new_id, r in enumerate(kept_rows):
                lines.append(",".join(str(new_id) if c == "view_id" else r[c] for c in cols))
            fresh.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
            rows = _read_rows(fresh)
            fresh_dirs = [d for d, k in zip(fresh_dirs, keep) if k]
            print(f"  views: {dropped} fresh views closer than {floor} degrees to an old direction were dropped; "
                  f"{len(rows)} remain", flush=True)
        smallest, med = CC.nearest_angles(fresh_dirs, old)  # every kept fresh view against every old view's direction
        nearest = {"smallest_deg": smallest, "median_deg": med, "old_directions": len(old), "floor_deg": floor,
                   "floor_ok": CC.angle_floor_ok(smallest, floor),
                   "dropped_under_floor": dropped, "emitted": n_expected,
                   "note": "dataset pinned" if ctx.mode == "full" else "dataset read, not pinned in quick"}
        if ctx.mode == "full" and not nearest["floor_ok"]:
            raise fc.StepFailed(f"a fresh direction is {smallest:.4f} degrees from one of idea 33's directions; "
                                f"the floor is {floor} degrees (validity, not a FAIL of the idea)")
    elif ctx.mode == "full":
        raise fc.StepFailed(f"idea 33's dataset is missing: {dataset}")
    ctx.metrics["fresh_views"] = float(len(rows))
    return {"fresh_views": str(fresh), "fresh_count": len(rows), "nearest_to_33": nearest}


# -- 03 anchor (the old test views, untimed; full only) ------------------------------------------------------

def body_anchor(ctx: Context) -> Dict[str, Any]:
    if ctx.mode == "quick":
        return {"anchor_ok": None, "anchor_note": "not run in quick (the record is for idea 185's full views)"}
    src = fc.REPO / CFG["source_dirs"]["full"] / CFG["source_files"]["arrays"]
    with np.load(src) as z:
        test = np.asarray(z["idx_test"], dtype=np.int64)
        view = np.asarray(z["view_id"], dtype=np.int64)
    test_ids = [int(view[i]) for i in test]
    dataset = {int(r["view_id"]): r for r in _read_rows(fc.REPO / CFG["dataset"]["full"])}
    missing = [v for v in test_ids if v not in dataset]
    if missing:
        raise fc.StepFailed(f"{len(missing)} old test views are not in idea 33's dataset, for example {missing[0]}")
    anchor_csv = ctx.stage_dir / "anchor_views.csv"
    with anchor_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["view_id", "shell"] + ROW_FIELDS_DATASET[2:])
        for v in test_ids:
            r = dataset[v]
            w.writerow([v, r["shell"]] + [r[k] for k in ROW_FIELDS_DATASET[2:]])
    quality = ctx.stage_dir / "anchor_quality.csv"
    names = CFG["anchor_views"]["arms"]
    args = _tool_args(ctx, "--views", str(anchor_csv), *_arm_args(names), "--quality-out", str(quality))
    _run_tool(args, ctx.stage_dir / "anchor.log", limit("anchor") - 10.0)
    rows = _read_rows(quality)
    if len(rows) != len(test_ids) * len(names):
        raise fc.StepFailed(f"anchor: {len(rows)} rows, expected {len(test_ids) * len(names)}")
    failed = CC.render_problems(rows)
    if failed:
        raise fc.StepFailed("anchor: " + "; ".join(failed))
    sums: Dict[str, float] = {}
    for r in rows:
        sums[r["arm"]] = sums.get(r["arm"], 0.0) + float(r["tile_keys"])
    parity = all(r["parity_ok"] == "1" for r in rows)
    problems = CC.anchor_problems(sums, CFG["record_202"])
    # The quality of the gate arm on the old views, against 202's record (share at the level, worst view).
    rec_q = CFG["record_202"]["quality_const_d05"]
    old_psnr = [float(r["psnr_vs_full"]) for r in rows if r["arm"] == rec_q["arm"]]
    if len(old_psnr) != len(test_ids):
        problems.append(f"{rec_q['arm']}: {len(old_psnr)} old views with a PSNR, expected {len(test_ids)}")
    problems += CC.anchor_quality_problems(old_psnr, rec_q)
    if not parity:
        raise fc.StepFailed("anchor: the timed copy differs from the engine on the old views")
    if problems:
        raise fc.StepFailed("the old views do not match idea 202's record: " + "; ".join(problems))
    hits, n_old = CC.count_at_db(old_psnr, float(rec_q["psnr_db"]))
    return {"anchor_ok": True, "anchor_sums": sums, "anchor_views": len(test_ids),
            "anchor_quality": {"arm": rec_q["arm"], "views_at_level": hits, "views": n_old,
                               "share": hits / n_old if n_old else float("nan"), "worst_db": min(old_psnr)}}


# -- 04 quality (untimed) -------------------------------------------------------------------------------------

def _screenshot_ids(rows: List[Dict[str, str]]) -> Dict[str, List[int]]:
    """Per screenshot arm: the worst view, the median view and one median view per shell (ids, in order)."""
    out: Dict[str, List[int]] = {}
    for arm in SCREEN_ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        if not mine:
            continue
        psnr = [(float(r["psnr_vs_full"]), int(r["view_id"]), r["shell"]) for r in mine]
        finite = [p for p in psnr if not math.isnan(p[0])]
        if not finite:
            continue
        worst = min(finite)[1]
        med_val = CC.median([p[0] for p in finite])
        median_view = min(finite, key=lambda p: abs(p[0] - med_val))[1]
        ids = [worst, median_view]
        for shell in sorted({p[2] for p in finite}):
            in_shell = [p for p in finite if p[2] == shell]
            sm = CC.median([p[0] for p in in_shell])
            ids.append(min(in_shell, key=lambda p: abs(p[0] - sm))[1])
        out[arm] = list(dict.fromkeys(ids))
    return out


def body_quality(ctx: Context) -> Dict[str, Any]:
    quality = ctx.stage_dir / "quality.csv"
    views = ctx.out["fresh_views"]
    _run_tool(_tool_args(ctx, "--views", views, *_arm_args(), "--quality-out", str(quality)),
              ctx.stage_dir / "quality.log", limit("quality") - 30.0)
    rows = _read_rows(quality)
    n_expected = _view_count(ctx) * len(ARMS)
    if len(rows) != n_expected:
        raise fc.StepFailed(f"quality: {len(rows)} rows, expected {n_expected} (every fresh view and arm)")
    failed = CC.render_problems(rows)
    if failed:
        raise fc.StepFailed("quality: " + "; ".join(failed) + " (a failed render is never compared)")
    bad =[r for r in rows if r["parity_ok"] != "1"]
    if bad:
        raise fc.StepFailed(f"quality: {len(bad)} rows differ from the engine's own Render, for example view "
                            f"{bad[0]['view_id']} arm {bad[0]['arm']}")
    ids_by_arm = _screenshot_ids(rows)
    ids = sorted({i for lst in ids_by_arm.values() for i in lst})
    shots: List[str] = []
    if ids:
        dumps = ctx.stage_dir / "dumps"
        dumps.mkdir(parents=True, exist_ok=True)
        _run_tool(_tool_args(ctx, "--views", views, *_arm_args(), "--dump-views", ",".join(str(i) for i in ids),
                             "--dump-dir", str(dumps)),
                  ctx.stage_dir / "dump.log", limit("quality") - 30.0)
        res = int(ctx.p["res"])
        shot_dir = ctx.stage_dir / "screenshots"
        shot_dir.mkdir(parents=True, exist_ok=True)
        for arm, arm_ids in ids_by_arm.items():
            for vid in arm_ids:
                full = np.fromfile(dumps / f"view{vid}_full.f32", dtype=np.float32).reshape(res, res, 3)
                cut = np.fromfile(dumps / f"view{vid}_{arm}.f32", dtype=np.float32).reshape(res, res, 3)
                side = np.concatenate([full, cut], axis=1)  # left: full sort, right: the arm
                path = shot_dir / f"view{vid}_{arm}_full_left.png"
                path.write_bytes(CC.png_bytes(side.reshape(-1).tolist(), 2 * res, res))
                shots.append(str(path))
    ctx.metrics["quality_rows"] = float(len(rows))
    return {"quality_csv": str(quality), "parity_rows": len(rows), "screenshots": shots,
            "screenshot_ids": ids_by_arm}


# -- 05 time ---------------------------------------------------------------------------------------------------

def body_time(ctx: Context) -> Dict[str, Any]:
    before = _power(ctx.mode)
    if not before["ok"]:
        raise Incomplete("BLOCKED: power plan: " + before["message"] + " (the timed stage needs Turbo)")
    timing = ctx.stage_dir / "timing.csv"
    overhead = ctx.stage_dir / "overhead.txt"
    repeats = int(ctx.p["repeats"])
    order_seed = int(CFG["timing"]["order_seed"])
    _run_tool(_tool_args(ctx, "--views", ctx.out["fresh_views"], *_arm_args(), "--timing-out", str(timing),
                         "--repeats", str(repeats), "--order-seed", str(order_seed),
                         "--overhead-out", str(overhead)),
              ctx.stage_dir / "time.log", limit("time") - 60.0)
    rows = _read_rows(timing)
    n_expected = _view_count(ctx) * repeats * len(ARMS)
    if len(rows) != n_expected:
        raise fc.StepFailed(f"time: {len(rows)} frames, expected {n_expected}")
    # Every frame ok, every arm once per (view, repeat), and the sort keys of every timed frame equal to the
    # parity-checked quality pass: the proof that the timed frames did the checked work.
    problems = CC.timing_problems(rows, _read_rows(Path(ctx.out["quality_csv"])), ARM_NAMES)
    if problems:
        raise fc.StepFailed("time: " + "; ".join(problems))
    after = _power(ctx.mode)
    if not after["ok"]:
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + after["message"])
    return {"timing_csv": str(timing), "overhead_file": str(overhead), "frames": len(rows),
            "power_before": before, "power_after": after}


# -- 06 summary (the deciding stage) ---------------------------------------------------------------------------

def _mean(vals: List[float]) -> float:
    return sum(vals) / len(vals) if vals else float("nan")


def _fmt(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{v:.{nd}f}"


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
    return "n/a" if not math.isfinite(v) else f"{v / 1e6:.3f}"


def _num(n: Any) -> str:
    return f"{int(n):,}".replace(",", " ")


def _metric(ctx: Context, key: str, value: Any) -> None:
    """A metric is stored only when it is a finite number."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return
    if math.isfinite(v):
        ctx.metrics[key] = v


def body_summary(ctx: Context) -> Dict[str, Any]:
    timing_rows = _read_rows(Path(ctx.out["timing_csv"]))
    quality_rows = _read_rows(Path(ctx.out["quality_csv"]))
    warm = int(CFG["timing"]["warm_repeats"])
    per_view = CC.view_medians(timing_rows, warm_repeats=warm)
    shell_of = {int(r["view_id"]): int(r["shell"]) for r in quality_rows}
    shell_ids = sorted(set(shell_of.values()))
    n_fresh = _view_count(ctx)
    ratios = CC.ratio_table(per_view, "full")
    resamples = int(CFG["timing"]["bootstrap_resamples"])
    seed = int(CFG["timing"]["bootstrap_seed"])
    alpha = float(CFG["timing"]["bootstrap_alpha"])

    def shell_ratios(arm: str, base: str, s: int) -> List[float]:
        return [per_view[(v, arm)] / per_view[(v, base)] for v in sorted(shell_of)
                if shell_of[v] == s and (v, arm) in per_view and per_view.get((v, base), 0.0) > 0.0]

    time_rows: Dict[str, Dict[str, Any]] = {}
    for arm in ARM_NAMES:
        if arm == "full":
            continue
        vals = ratios.get(arm, [])
        lo, hi = CC.split_bootstrap_ci(vals, resamples=resamples, seed=seed, alpha=alpha)
        shells = {str(s): CC.median(shell_ratios(arm, "full", s)) for s in shell_ids}
        time_rows[arm] = {"ratio_median": CC.median(vals), "ci_lo": lo, "ci_hi": hi, "views": len(vals),
                          "shell_ratio_median": shells}
    g = time_rows[GATE_ARM]

    # The gate arm against the lean full sort (reported; the gate stays against `full`).
    lean_vals = CC.ratio_table(per_view, LEAN_ARM).get(GATE_ARM, [])
    lean_lo, lean_hi = CC.split_bootstrap_ci(lean_vals, resamples=resamples, seed=seed, alpha=alpha)
    vs_lean = {"ratio_median": CC.median(lean_vals), "ci_lo": lean_lo, "ci_hi": lean_hi, "views": len(lean_vals)}

    # Per shell, the gate arm: time ratio with its range, the share at the level with its count and range.
    level_db = float(LEVEL["psnr_db"])
    gate_shell: Dict[str, Dict[str, Any]] = {}
    for s in shell_ids:
        sv = shell_ratios(GATE_ARM, "full", s)
        s_lo, s_hi = CC.split_bootstrap_ci(sv, resamples=resamples, seed=seed, alpha=alpha)
        sp = [float(r["psnr_vs_full"]) for r in quality_rows if r["arm"] == GATE_ARM and int(r["shell"]) == s]
        s_hits, s_n = CC.count_at_db(sp, level_db)
        w_lo, w_hi = CC.wilson_interval(s_hits, s_n)
        s_finite = [p for p in sp if not math.isnan(p)]
        gate_shell[str(s)] = {"ratio_median": CC.median(sv), "ci_lo": s_lo, "ci_hi": s_hi, "views": len(sv),
                              "hits": s_hits, "quality_views": s_n,
                              "share": s_hits / s_n if s_n else float("nan"), "share_lo": w_lo, "share_hi": w_hi,
                              "worst_db": min(s_finite) if s_finite else float("nan")}

    part_cols = ("total_ns",) + CC.PARTS
    parts: Dict[str, Dict[str, Any]] = {}
    for arm in ARM_NAMES:
        kept = [r for r in timing_rows if r["arm"] == arm and int(r["repeat"]) >= warm]
        if not kept:
            continue
        cols = {k: CC.median([float(r[k]) for r in kept]) for k in part_cols}
        mean_total = _mean([float(r["total_ns"]) for r in kept])
        total = cols["total_ns"]
        parts[arm] = {"median_ns": cols, "mean_total_ns": mean_total,
                      "shares_pct": {k: (100.0 * cols[k] / total if total > 0.0 else float("nan"))
                                     for k in CC.PARTS}}
    savings: Optional[Dict[str, Any]] = None
    if "full" in parts and GATE_ARM in parts:
        savings = CC.part_savings(parts["full"]["median_ns"], parts[GATE_ARM]["median_ns"])

    quality: Dict[str, Dict[str, Any]] = {}
    quality_count: Dict[str, int] = {}
    full_keys = sum(float(r["tile_keys"]) for r in quality_rows if r["arm"] == "full")
    for arm in ARM_NAMES:
        mine = [r for r in quality_rows if r["arm"] == arm]
        quality_count[arm] = len(mine)
        psnr = [float(r["psnr_vs_full"]) for r in mine]
        keys = sum(float(r["tile_keys"]) for r in mine)
        finite = [p for p in psnr if not math.isnan(p)]
        hits, n_q = CC.count_at_db(psnr, level_db)
        w_lo, w_hi = CC.wilson_interval(hits, n_q)
        quality[arm] = {"removal_pct": CC.removal_pct(keys, full_keys),
                        **{f"share_{int(db)}db": CC.share_at_db(psnr, db) for db in DB_LEVELS},
                        "level_hits": hits, "level_views": n_q, "level_lo": w_lo, "level_hi": w_hi,
                        "worst_db": min(finite) if finite else float("nan"),
                        "median_db": CC.median(finite), "mean_db": _mean(finite)}

    twin = time_rows[TWIN_ARM]
    twin_ratio = float(twin["ratio_median"])
    twin_ok = twin["views"] > 0 and math.isfinite(twin_ratio) and abs(twin_ratio - 1.0) <= float(CFG["twin_tolerance"])
    faster = math.isfinite(float(g["ci_hi"])) and float(g["ci_hi"]) < 1.0
    gq = quality[GATE_ARM]
    share_level = gq["level_hits"] / gq["level_views"] if gq["level_views"] else float("nan")
    holds = gq["level_views"] > 0 and share_level >= float(LEVEL["share"])
    row = {"unit": GATE_ARM, "faster_ci_upper_below_1": 1.0 if faster else 0.0,
           "quality_level_holds": 1.0 if holds else 0.0}

    # Validity lines first: a broken line is an ERROR (never a FAIL of the idea). None = not run (quick only).
    count_issues = CC.count_problems(n_fresh, {a: len(ratios.get(a, [])) for a in (GATE_ARM, TWIN_ARM)},
                                     quality_count, ARM_NAMES, (GATE_ARM, TWIN_ARM),
                                     (float(g["ci_lo"]), float(g["ci_hi"])))
    link_issues = CC.timing_problems(timing_rows, quality_rows, ARM_NAMES)
    render_issues = CC.render_problems(quality_rows)
    nearest = dict(ctx.out.get("nearest_to_33") or {})
    anchor_ok = ctx.out.get("anchor_ok")
    medians_match = ctx.out.get("medians_match")
    validity: Dict[str, Optional[bool]] = {
        "pins_match": bool(ctx.out.get("pins_match")),
        "shell_medians_equal_185": None if medians_match is None else bool(medians_match),
        "parity_exact": bool(quality_rows) and all(r["parity_ok"] == "1" for r in quality_rows),
        "every_render_ok": bool(quality_rows) and not render_issues,
        "anchor_equal_202": None if anchor_ok is None else bool(anchor_ok),
        "view_counts_complete_and_range_finite": not count_issues,
        "timed_frames_ok_and_keys_equal_quality": bool(timing_rows) and not link_issues,
        "fresh_angle_floor": CC.angle_floor_ok(nearest.get("smallest_deg"), float(CFG["fresh_views"]["min_angle_deg"])),
        "full_twin_within_tolerance": twin_ok,
        "turbo_before_and_after": bool(ctx.out["power_before"]["ok"]) and bool(ctx.out["power_after"]["ok"]),
    }
    broken = CC.validity_broken(validity, ctx.mode)
    issues = count_issues + link_issues + render_issues
    result = GATE_SPEC.evaluate([row], expected=1)  # the only place the rows become a verdict word
    overhead = Path(ctx.out["overhead_file"]).read_text(encoding="utf-8") if Path(ctx.out["overhead_file"]).is_file() else ""

    scales = [float(s) for s in CFG["shell_scales"]]

    def shell_name(s: str) -> str:
        i = int(s)
        return f"shell {i} (distance {scales[i]:g})" if 0 <= i < len(scales) else f"shell {i}"

    # The deciding numbers, first: the gate arm's time ratio with its range, and the count behind the quality share.
    level_share = float(LEVEL["share"])
    detail = (f"{GATE_ARM} frame time over the full sort: {_fmt(g['ratio_median'])} (95 % range {_fmt(g['ci_lo'])} "
              f"to {_fmt(g['ci_hi'])}, {_saving(g['ratio_median'])} saving, {g['views']} views; against "
              f"{LEAN_ARM}: {_fmt(vs_lean['ratio_median'])}, range {_fmt(vs_lean['ci_lo'])} to "
              f"{_fmt(vs_lean['ci_hi'])}). Quality: {gq['level_hits']} of {gq['level_views']} fresh views at "
              f"{level_db:g} dB or more ({_pct(share_level)}, 95 % range {_pct(gq['level_lo'])} to "
              f"{_pct(gq['level_hi'])}; needed {_pct(level_share, 0)}).")
    shell_ratio = {s: rec["ratio_median"] for s, rec in gate_shell.items()}
    shell_share = {s: rec["share"] for s, rec in gate_shell.items()}
    slow_shells = CC.shells_missing(shell_ratio, 1.0, need="below")
    low_shells = CC.shells_missing(shell_share, level_share, need="at_least")
    fail_lines: List[str] = []
    if ctx.mode == "full" and not broken and result.verdict == "FAIL":
        if not faster:
            named = ", ".join(shell_name(s) for s in slow_shells) or "none alone (the range over all views reaches 1)"
            fail_lines.append(f"Time missed. Shells with a median ratio at or above 1: {named}.")
        if not holds:
            named = ", ".join(f"{shell_name(s)} at {_pct(shell_share[s])}" for s in low_shells) or \
                "none alone (all views together miss the level)"
            fail_lines.append(f"Quality missed. Shells below {_pct(level_share, 0)} of views at {level_db:g} dB: "
                              f"{named}.")

    if ctx.mode == "quick":
        scope = (f"**Scope (QUICK run, wiring only).** {_num(ctx.p['splats'])} splats, {ctx.p['res']} x "
                 f"{ctx.p['res']}, {ctx.p['directions']} directions per shell ({n_fresh} views), "
                 f"{ctx.p['repeats']} repeats. The full run uses {_num(CFG['splats'])} splats, {CFG['res']} x "
                 f"{CFG['res']}, {CFG['fresh_views']['directions_per_shell']} directions per shell and "
                 f"{CFG['timing']['repeats']} repeats. No number below is a result.")
    else:
        scope = (f"**Scope.** {_num(ctx.p['splats'])} splats, {ctx.p['res']} x {ctx.p['res']}, "
                 f"{ctx.p['directions']} directions per shell ({n_fresh} views), {ctx.p['repeats']} repeats.")
    scope += (" CPU tile renderer only (the engine's reference renderer, copied with timers), one thread, Bunny "
              "splats. Frame = one view of the splat pass, camera to image.")

    if nearest.get("smallest_deg") is None:
        angle_line = f"Fresh views against idea 33's directions: {nearest.get('note', 'not read')}."
    else:
        angle_line = (f"Fresh views against idea 33's directions ({nearest.get('old_directions')} old views; "
                      f"{nearest.get('note', '')}): smallest angle to the nearest old direction "
                      f"{_fmt(nearest['smallest_deg'], 3)} degrees, median {_fmt(nearest['median_deg'], 3)} degrees "
                      f"(floor {float(CFG['fresh_views']['min_angle_deg']):g} degrees). "
                      f"{nearest.get('dropped_under_floor', 0)} of {nearest.get('emitted', '?')} emitted views were under "
                      f"the floor and were dropped before any rendering (a guard of the main session).")
    aq = ctx.out.get("anchor_quality")
    if aq:
        rec_q = CFG["record_202"]["quality_const_d05"]
        anchor_line = (f"Anchor (the old views, untimed): {aq['arm']} {aq['views_at_level']} of {aq['views']} views "
                       f"at {float(rec_q['psnr_db']):g} dB ({_fmt(aq['share'], 4)}; 202 recorded "
                       f"{float(rec_q['share']):.4f}), worst view {_fmt(aq['worst_db'], 2)} dB (202 recorded "
                       f"{float(rec_q['worst_db']):.2f} dB); key sums equal 202's record.")
    else:
        anchor_line = f"Anchor (the old views): {CC.NOT_RUN_QUICK}."

    lines: List[str] = [
        f"# Idea 215 summary ({ctx.mode} run): the splat pass timed with a constant cutoff", "",
        CC.gate_sentence(ctx.mode, broken, verdict=str(result.verdict), faster=faster, holds=holds, detail=detail), "",
    ]
    lines += [x for f in fail_lines for x in (f, "")]
    lines += [DECLARED, "", f"Gate status: {CFG['gate_status']}.", "", scope, "",
              "**Validity lines:** " + CC.validity_text(validity) + ".", ""]
    if issues:
        lines += ["Validity details: " + "; ".join(issues) + ".", ""]
    lines += [angle_line, "", anchor_line, "",
              "## Time per frame, against the full sort (median per view, 95 % range over views)", "",
              f"Each time saving stands beside its quality cost. The share column is the views at {level_db:g} dB or "
              "more, with the count and a 95 % range (Wilson).", "",
              f"| arm | time ratio | 95 % range | saving | views at {level_db:g} dB | count | range of the share | "
              "worst view (dB) | keys removed (%) |",
              "|---|---:|---|---:|---:|---:|---|---:|---:|"]
    for arm, t in time_rows.items():
        q = quality[arm]
        lines.append(f"| {arm} | {_fmt(t['ratio_median'])} | {_fmt(t['ci_lo'])} to {_fmt(t['ci_hi'])} | "
                     f"{_saving(t['ratio_median'])} | {_pct(q[f'share_{int(level_db)}db'])} | "
                     f"{q['level_hits']} of {q['level_views']} | {_pct(q['level_lo'])} to {_pct(q['level_hi'])} | "
                     f"{_fmt(q['worst_db'], 2)} | {_fmt(q['removal_pct'], 2)} |")
    lines += ["", f"{GATE_ARM} against {LEAN_ARM} (the full sort without the per-splat near-depth call, which only a "
              f"cutoff needs; reported, not gated): ratio {_fmt(vs_lean['ratio_median'])}, 95 % range "
              f"{_fmt(vs_lean['ci_lo'])} to {_fmt(vs_lean['ci_hi'])}, {_saving(vs_lean['ratio_median'])} saving, "
              f"{vs_lean['views']} views.", "",
              f"## Per shell, the gate arm ({GATE_ARM}; reported, the gate reads all views together)", "",
              f"| shell | time ratio | 95 % range | saving | views at {level_db:g} dB | count | range of the share | "
              "worst view (dB) |",
              "|---|---:|---|---:|---:|---:|---|---:|"]
    for s, rec in gate_shell.items():
        lines.append(f"| {shell_name(s)} | {_fmt(rec['ratio_median'])} | {_fmt(rec['ci_lo'])} to "
                     f"{_fmt(rec['ci_hi'])} | {_saving(rec['ratio_median'])} | {_pct(rec['share'])} | "
                     f"{rec['hits']} of {rec['quality_views']} | {_pct(rec['share_lo'])} to {_pct(rec['share_hi'])} | "
                     f"{_fmt(rec['worst_db'], 2)} |")
    lines += ["", "Per shell, every arm (median time ratio against the full sort):", "",
              "| arm | " + " | ".join(shell_name(str(s)) for s in shell_ids) + " |",
              "|---|" + "---:|" * len(shell_ids)]
    for arm, t in time_rows.items():
        lines.append(f"| {arm} | " + " | ".join(_fmt(t["shell_ratio_median"].get(str(s))) for s in shell_ids) + " |")
    lines += ["", "## Time by part (median per frame in ms, with its share of the frame)", "",
              "The frustum part includes clearing the buffers (image, transmittance, per-splat contribution). A share "
              "is the median of the part over the median of the frame, so the four shares need not add up to 100.", "",
              "| arm | frame median (ms) | frame mean (ms) | frustum | cutoff, projection, emit | sort and tile ranges "
              "| blend |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for arm, p in parts.items():
        s, m = p["shares_pct"], p["median_ns"]
        cells = " | ".join(f"{_ms(m[k])} ({_fmt(s[k], 1)} %)" for k in CC.PARTS)
        lines.append(f"| {arm} | {_ms(m['total_ns'])} | {_ms(p['mean_total_ns'])} | {cells} |")
    if savings is None:
        lines += ["", "Where the saving comes from: not computed (no timed rows for the gate arm or the full sort)."]
    elif savings["main_part"] is None:
        lines += ["", f"Where the saving comes from: there is none to explain; the four parts of {GATE_ARM} together "
                  f"take no less time than those of the full sort ({_ms(-savings['total_saved_ns'])} ms more)."]
    else:
        per_part = "; ".join(f"{CC.PART_NAMES[k]} {_fmt(savings['share_pct'][k], 1)} % "
                             f"({_ms(savings['saved_ns'][k])} ms)" for k in CC.PARTS)
        lines += ["", f"Where the saving comes from ({GATE_ARM} against the full sort; median per part, shares of the "
                  f"sum of the four part savings, {_ms(savings['total_saved_ns'])} ms): {per_part}. The largest "
                  f"share is the {CC.PART_NAMES[savings['main_part']]} part."]
    lines += ["", "## Quality at each level (fresh views; the 202 level is shown beside it)", "",
              "| arm | 40 dB | 35 dB | 30 dB | 25 dB | worst (dB) | median (dB) | mean (dB) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for arm, q in quality.items():
        lines.append(f"| {arm} | {_pct(q['share_40db'])} | {_pct(q['share_35db'])} | {_pct(q['share_30db'])} | "
                     f"{_pct(q['share_25db'])} | {_fmt(q['worst_db'], 2)} | {_fmt(q['median_db'], 2)} | "
                     f"{_fmt(q['mean_db'], 2)} |")
    lines += ["", "202's levels (its 309 old views, for comparison): const_d05 90.61 % at 30 dB, worst 25.13 dB; "
              "const_d10 75.40 % at 30 dB, worst 24.22 dB; const_d15 92.23 % at 25 dB, worst 22.71 dB.", "",
              "## Timer and order", "",
              f"Clock read cost (measured by the tool; five reads per frame): {overhead.strip() or 'not written'}", "",
              f"Arm order: a seeded shuffle of the arms per (view, repeat) inside the tool (seed "
              f"{CFG['timing']['order_seed']}). The first {warm} repeat(s) are dropped as warm-up. For a cutoff arm "
              "the view's depth interval and the denormalize run inside the timed frame.", "",
              "## Limits", "",
              "- One mesh (Bunny splats), one thread, the CPU renderer only; no GPU renderer is timed.",
              "- Fresh views only: the 309 old views were read before and are used as the anchor only.",
              "- The 95 % range of a time ratio is a bootstrap over views that treats the views as independent, "
              "although each direction appears in all three shells; the true range may be wider. The range of a "
              "share (Wilson) makes the same assumption.",
              "- No thread is pinned to a core and no priority is set; the system may move the thread between "
              "frames. The twin arm shows the noise this leaves.",
              "- The power check reads the name of the power plan only (Turbo), before and after the timed stage; "
              "it does not read the clock speed or the temperature.",
              f"- {LEAN_ARM} shows how much of the gap to `full` is the near-depth call that the full sort makes "
              "without needing it; the gate still reads `full`, as written before the run.",
              "- Screenshots are written for the worst, median and one view per shell; they must be read before any "
              "result is accepted.", ""]
    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    for arm, t in time_rows.items():
        _metric(ctx, f"ratio_median_{arm}", t["ratio_median"])
    _metric(ctx, f"ratio_median_{GATE_ARM}_vs_{LEAN_ARM}", vs_lean["ratio_median"])
    for arm, q in quality.items():
        _metric(ctx, f"removal_pct_{arm}", q["removal_pct"])
        _metric(ctx, f"share_30db_{arm}", q["share_30db"])

    if broken:
        raise fc.StepFailed("validity line(s) broken: " + ", ".join(broken)
                            + (" (" + "; ".join(issues) + ")" if issues else ""))
    if ctx.mode == "quick":
        raise Incomplete(f"quick run: wiring only, {ctx.p['directions']} directions per shell, "
                         f"{_num(ctx.p['splats'])} splats on {ctx.p['res']} x {ctx.p['res']}, never a verdict")
    return ctx.decide_gate(result, report="reports/summary.md", note=DECLARED)


# -- wiring --------------------------------------------------------------------------------------------------------

STAGES = [
    _stage("source", body_source, "the tool and the mesh pinned, shell medians equal to idea 185's (full), arm rules, "
                                  "power plan"),
    _stage("views", body_views, "fresh poses from the tool; angle to the nearest of idea 33's directions, with a floor"),
    _stage("anchor", body_anchor, "the 309 old test views, untimed: key sums and const_d05 quality against idea 202's "
                                  "record (full only)"),
    _stage("quality", body_quality, "every fresh view and arm, untimed: PSNR, counters, engine parity, every render "
                                    "ok, screenshots"),
    _stage("time", body_time, "the timed frames: arms in a seeded shuffled order, every frame ok, sort keys equal to "
                              "the quality pass, power plan before and after"),
    _stage("summary", body_summary, "the deciding number, validity lines, ratios with 95 % ranges, per shell, parts, "
                                    "quality, gate (GateSpec)"),
]

PARAMS = Params(
    common=dict(config=CFG),
    full=dict(directions=int(CFG["fresh_views"]["directions_per_shell"]), splats=int(CFG["splats"]),
              res=int(CFG["res"]), repeats=int(CFG["timing"]["repeats"])),
    quick=dict(directions=int(CFG["quick"]["directions_per_shell"]), splats=int(CFG["quick"]["splats"]),
               res=int(CFG["quick"]["res"]), repeats=int(CFG["quick"]["repeats"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["time"])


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
        print(f"FULL RUN: the tool times the CPU renderer, one thread, Turbo plan required. About "
              f"{CFG['stages']['time']['estimate_seconds']} s for the timed stage (limit "
              f"{CFG['stages']['time']['timeout_seconds']} s). Stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
