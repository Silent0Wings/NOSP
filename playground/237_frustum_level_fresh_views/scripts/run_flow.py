"""Idea 237 -- fresh centre-looking views for winner 232's 30 dB floor (quality only, no stopwatch).

Plan: .ignore/implementation/plan_237_frustum_level_fresh_views.md (sections 2 and 3.3).
A check of winner 232 (decision 404). It reads winner 232's stored outputs and calls its tool, idea 230's
nosp_x230_splat_cells.exe, read only. It writes only under playground/_output/237_frustum_level_fresh_views/.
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
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground / "230_splat_cells_view_stop" / "scripts",
           _playground / "220_opacity_stop_real_scenes" / "scripts",
           _playground / "219_constant_splat_cutoff_real_scenes" / "scripts", _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402
import scene_core as SC  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import fresh_core as FCO  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "fresh_views.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
PARENT_CFG = fc.REPO / "playground" / "232_splat_frustum_cells_view_stop" / "configs" / "frustum_view_stop.json"
LADDER: List[float] = [float(v) for v in CFG["ladder"]]
LEVEL_DB = float(CFG["quality"]["level_db"])
BAD_LEVEL = float(CFG["quality"]["bad_level"])
MAX_FAILED = int(CFG["quality"]["max_failed_pictures"])
TOL_DB = float(CFG["replay"]["tolerance_db"])
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
FULL: str = CFG["full_arm"]
CONST: str = CFG["const_arm"]
JUDGED: str = CFG["judged_arm"]
SCENE_NAMES: List[str] = [s["name"] for s in CFG["scenes"]]
GATE = CFG["gate_text"]
GATE_MIN_SHARE = float(CFG["gate_min_share"])

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene",
    criteria=(Criterion("all_views_at_level", "==", 1),),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SCENE_NAMES), model_scored=False,
    baseline=CFG["gate_baseline"], notes=CFG["gate_notes"],
)

_STAGE: Dict[str, float] = {"deadline": float("inf")}


def limit(stage: str) -> float:
    """The time limit of a stage, from the config."""
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run a stage body in a thread and stop waiting after its limit."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:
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
    """Wrap a stage body with its time limit and its elapsed time."""
    def fn(ctx: Context) -> Dict[str, Any]:
        t0 = time.time()
        _STAGE["deadline"] = t0 + limit(name)
        out = with_timeout(name, lambda: body(ctx), limit(name))
        out[f"elapsed_{name}_s"] = round(time.time() - t0, 2)
        return out
    return Stage(name, fn, doc)


def _scenes(mode: str) -> List[Dict[str, Any]]:
    """The scenes of a run: the four real scenes, or the quick scene."""
    return [CFG["quick_scene"]] if mode == "quick" else list(CFG["scenes"])


def _scene_or_none(mode: str, slot: int) -> Optional[Dict[str, Any]]:
    """The scene of a stage slot, or None when the run has no scene in that slot."""
    scs = _scenes(mode)
    return scs[slot] if slot < len(scs) else None


def _floor_db(spec: str, rung: int) -> Optional[float]:
    """The guaranteed PSNR floor of an arm: -20 log10(stop level) rounded down to 0.01 dB (232's stop_guard_rule)."""
    level = None
    kind, _, rest = str(spec).partition(":")
    if kind == "stop":
        level = float(rest)
    if level is None:
        if rung < 0:
            return None
        level = LADDER[rung]
    return math.floor(-20.0 * math.log10(level) * 100.0 + 1e-9) / 100.0


def pin_problems(pins: Dict[str, str], targets: Dict[str, Path]) -> Tuple[List[str], List[str]]:
    """Unpinned targets and targets whose sha256 differs from the pin (or that are missing)."""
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
    """The power plan, recorded only (this idea measures no time)."""
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _vec(xs: Any) -> str:
    """A vector as a comma-separated argument."""
    return ",".join(f"{float(x):.9g}" for x in xs)


def _scene_args(ctx: Context, sc: Dict[str, Any], *, radius: Optional[float] = None) -> List[str]:
    """The tool arguments that name one scene and its camera."""
    args = [str(TOOL), "--scene", str(fc.REPO / sc["file"]), "--res", str(int(ctx.p["res"])),
            "--look-at", _vec(sc["look_at"]), "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]),
            "--rot-order", "wxyz", "--colour", "display", "--max-keys", str(int(CFG["max_tile_keys"]))]
    if radius is not None:
        args += ["--robust-radius", f"{float(radius):.9g}"]
    return args


def _arm_pairs(const_level: float) -> List[Tuple[str, str]]:
    """The arms of a run with the constant arm's spec set to its stop level of this scene."""
    out: List[Tuple[str, str]] = []
    for a in ARMS:
        spec = a["spec"]
        if a["name"] == CONST:
            spec = f"stop:{float(const_level):.9g}"
        out.append((a["name"], spec))
    return out


def _specs(const_level: float) -> Dict[str, str]:
    """Arm name to spec, as the tool receives it."""
    return dict(_arm_pairs(const_level))


def _arm_args(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    """The --arm arguments of the tool."""
    args: List[str] = []
    for name, spec in pairs:
        args += ["--arm", f"{name}={spec}"]
    return args


def _tool_exit(args: List[str], log: Path) -> int:
    """Run the tool once with its output in log and return the exit code. A timeout ends the stage."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built (idea 230 cpp/build_tool.bat builds it)")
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
    return int(proc.returncode)


def _run_tool(args: List[str], log: Path) -> None:
    """Run the tool; a non-zero exit code fails the stage."""
    code = _tool_exit(args, log)
    if code != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {code}; see {log}")


def _read_rows(path: Path) -> List[Dict[str, str]]:
    """The rows of a CSV file as dictionaries."""
    with Path(path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _merge_csv(sources: List[Path], dest: Path) -> None:
    """Join several view lists into one file with a single header."""
    lines: List[str] = []
    for k, src in enumerate(sources):
        text = [ln for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip()]
        lines += text if k == 0 else text[1:]
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _slot_out(ctx: Context, prefix: str, name: str) -> Dict[str, Any]:
    """The output of the stage slot that holds this scene."""
    for i in range(len(SCENE_NAMES)):
        rec = ctx.out.get(f"{prefix}_slot_{i}")
        if rec and rec.get("scene") == name:
            return rec
    raise fc.StepFailed(f"{name}: no {prefix} stage output for it")


def _require_views(ctx: Context, name: str) -> Dict[str, Any]:
    """The views record of a scene, after checking that its fresh view list did not change."""
    rec = ctx.out["views"][name]
    p = Path(rec["fresh"]["path"])
    if not p.is_file() or fc.sha256_file(p) != rec["fresh"]["sha256"]:
        raise fc.StepFailed(f"{name}: the fresh view list changed since the views stage")
    return rec


def _load_f32(path: Path, res: int) -> np.ndarray:
    """A picture written by the tool as raw float32 RGB."""
    data = np.fromfile(path, dtype=np.float32)
    if data.size != res * res * 3:
        raise fc.StepFailed(f"{Path(path).name} holds {data.size} values, expected {res * res * 3}")
    return data.reshape(res, res, 3)


def _save_png(path: Path, image: np.ndarray) -> None:
    """Save a float RGB picture as PNG."""
    arr = np.clip(np.asarray(image, dtype=np.float32), 0.0, 1.0)
    raw = (arr * 255.0 + 0.5).astype(np.uint8).tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(SC.png_bytes_raw(raw, int(arr.shape[1]), int(arr.shape[0])))


def _grid(images: List[np.ndarray], cols: int, pad: int = 4) -> np.ndarray:
    """A contact sheet of equal pictures, cols per row."""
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
    """Full sort, arm, and the difference x 4 with the largest bad region outlined in red."""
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


def _nearer_count(new_dirs: Sequence[Sequence[float]], ref_dirs: Sequence[Sequence[float]], min_deg: float) -> int:
    """How many new view directions lie nearer than min_deg degrees to some reference direction."""
    a = np.asarray(new_dirs, dtype=np.float64)
    b = np.asarray(ref_dirs, dtype=np.float64)
    if a.size == 0 or b.size == 0:
        return 0
    a = a / np.linalg.norm(a, axis=1, keepdims=True)
    b = b / np.linalg.norm(b, axis=1, keepdims=True)
    best = np.degrees(np.arccos(np.clip((a @ b.T).max(axis=1), -1.0, 1.0)))
    return int(np.count_nonzero(best < float(min_deg)))


def _render_problems(rows: List[Dict[str, str]], name: str, expected: int, specs: Dict[str, str]) -> List[str]:
    """Problems of a render: row count, ok flags, engine parity, and the guaranteed floors (validity line 7)."""
    probs: List[str] = []
    if len(rows) != expected:
        probs.append(f"{name}: {len(rows)} rows, expected {expected} (every view and arm)")
    bad_ok = sum(1 for r in rows if str(r.get("ok", "")).strip() != "1")
    if bad_ok:
        probs.append(f"{name}: {bad_ok} rows have ok != 1")
    bad_par = [r for r in rows if str(r.get("parity", "")).strip() != ("1" if r["arm"] == FULL else "-1")]
    if bad_par:
        f = bad_par[0]
        probs.append(f"{name}: {len(bad_par)} rows carry the wrong engine parity (for example view "
                     f"{f.get('view_id')} arm {f.get('arm')})")
    under_floor = 0
    for r in rows:
        floor = _floor_db(specs[r["arm"]], int(float(r.get("rung", -1) or -1)))
        if floor is not None and not (float(r["psnr_vs_full"]) >= floor):
            under_floor += 1
    if under_floor:
        probs.append(f"{name}: {under_floor} rows are under their guaranteed stop-level floor")
    return probs


def _state(parent_root: Path) -> Dict[str, Any]:
    """Winner 232's state.json of one mode."""
    path = parent_root / "state.json"
    if not path.is_file():
        raise Incomplete(f"winner 232's state.json is missing ({path})")
    return json.loads(path.read_text(encoding="utf-8"))


def _find_rec(stages: Dict[str, Any], prefix: str, scene: str) -> Tuple[str, Dict[str, Any]]:
    """The stage name and the record of winner 232's stage of this kind (policy, truth, quality) for a scene."""
    for stage_name, stage in stages.items():
        if not str(stage_name).startswith(prefix + "_") or not isinstance(stage, dict):
            continue
        for key, rec in (stage.get("outputs") or {}).items():
            if str(key).startswith(f"{prefix}_slot_") and isinstance(rec, dict) and rec.get("scene") == scene:
                return str(stage_name), rec
    raise Incomplete(f"winner 232's state.json has no {prefix} record for {scene}")


def _one(root: Path, pattern: str) -> Path:
    """The single file of winner 232's outputs that matches the pattern."""
    hits = sorted(root.glob(pattern))
    if len(hits) != 1:
        raise Incomplete(f"winner 232's outputs: {len(hits)} files match {pattern} under {root} (expected 1)")
    return hits[0]


def _avoid_paths(mode: str, name: str) -> List[Path]:
    """The view lists fresh views must stay away from. Quick mode uses 219 and 220 for bonsai and 232's quick sets."""
    if mode != "quick":
        return FCO.avoid_files(fc.REPO, list(CFG["views"]["avoid"]), name)
    ref = CFG["quick"]["reference_scene"]
    old = [e for e in CFG["views"]["avoid"] if str(e["idea"]) in ("219", "220")]
    mine = [dict(e, views_root=CFG["parent_output"]["quick"] + "/02_views")
            for e in CFG["views"]["avoid"] if str(e["idea"]) == "232"]
    return FCO.avoid_files(fc.REPO, old, ref) + FCO.avoid_files(fc.REPO, mine, name)


# -- 01 source --------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins of the tool, the parent scripts and the scene files; winner 232's outputs found and checked."""
    mode = ctx.mode
    scs = _scenes(mode)
    parent_root = fc.REPO / CFG["parent_output"][mode]
    state = _state(parent_root)
    stages = state.get("stages", state)
    parent_tool_pin = str(json.loads(PARENT_CFG.read_text(encoding="utf-8"))["tool_sha256"])
    if parent_tool_pin != str(CFG["tool_sha256"]):
        raise Incomplete("INCOMPLETE: tool_sha256 of configs/fresh_views.json differs from winner 232's pin")

    parent: Dict[str, Dict[str, Any]] = {}
    for sc in scs:
        name = sc["name"]
        stage_pol, pol = _find_rec(stages, "policy", name)
        stage_tru, _tru = _find_rec(stages, "truth", name)
        stage_qua, _qua = _find_rec(stages, "quality", name)
        parent[name] = {
            "policy": str(_one(parent_root, f"*_{stage_pol}/{name}/policy.bin")),
            "policy_sha256": str(pol["policy_sha256"]),
            "const_level": float(pol["const_level"]),
            "const_rung": int(pol["const_rung"]),
            "cells": int(pol.get("cells", 0)),
            "cells_json": str(_one(parent_root, f"*_{stage_tru}/{name}/cells.json")),
            "quality_csv": str(_one(parent_root, f"*_{stage_qua}/{name}/quality.csv")),
            "judged_csv": str(_one(parent_root, f"*_views/{name}/judged.csv")),
            "timed_csv": str(_one(parent_root, f"*_views/{name}/timed.csv")),
            "decode_report": str(_one(parent_root, f"*_views/{name}/decode_report.json")),
        }

    targets: Dict[str, Path] = {"tool": TOOL}
    pins: Dict[str, str] = {"tool": CFG["tool_sha256"]}
    for rel, sha in CFG["parent_pins"].items():
        targets[f"parent {rel}"] = fc.REPO / rel
        pins[f"parent {rel}"] = sha
    for sc in scs:
        targets[f"scene {sc['name']}"] = fc.REPO / sc["file"]
        pins[f"scene {sc['name']}"] = sc["sha256"]
    if mode != "quick":
        for sc in scs:
            name = sc["name"]
            for key, sha in CFG["parent_output_pins"].get(name, {}).items():
                targets[f"232 {name} {key}"] = Path(parent[name][key])
                pins[f"232 {name} {key}"] = sha
    unpinned, bad = pin_problems(pins, targets)
    if bad:
        raise Incomplete("INCOMPLETE: pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("INCOMPLETE: the run is not set up: " + "; ".join(unpinned) + " (configs/fresh_views.json)")

    for sc in scs:
        name = sc["name"]
        pol_sha = fc.sha256_file(Path(parent[name]["policy"]))
        if pol_sha != parent[name]["policy_sha256"]:
            raise Incomplete(f"INCOMPLETE: {name}: winner 232's policy.bin differs from its recorded sha256")
        rec = CFG["parent_record"].get(name)
        if mode != "quick" and rec:
            if abs(parent[name]["const_level"] - float(rec["const_level"])) > 1e-12 or \
                    parent[name]["const_rung"] != int(rec["const_rung"]):
                raise Incomplete(f"INCOMPLETE: {name}: winner 232's constant differs from the recorded one")

    power = _power(mode)
    print(f"  source: {len(scs)} scene(s); winner 232 outputs found and pinned; power plan {power['plan']}",
          flush=True)
    return {"tool": str(TOOL), "pins_match": True, "parent_state": str(parent_root / "state.json"),
            "power_source": power, "parent": parent}


# -- 02 views ---------------------------------------------------------------------------------------------------------

def body_views(ctx: Context) -> Dict[str, Any]:
    """Per scene: decode check, avoid list, fresh views with the seed rule, separation and measure-only angles."""
    vcfg = CFG["views"]
    fresh_cfg = vcfg["fresh"]
    guard = ctx.p["guard"]
    bands = ",".join(f"{float(b):.9g}" for b in vcfg["bands"])
    band_vals = [float(b) for b in vcfg["bands"]]
    min_deg = float(vcfg["min_angle_deg"])
    count = int(ctx.p["fresh"])
    views_out: Dict[str, Any] = {}
    for sc in _scenes(ctx.mode):
        name = sc["name"]
        par = ctx.out["parent"][name]
        work = ctx.stage_dir / name
        dumps = work / "dumps" / "fresh"
        dumps.mkdir(parents=True, exist_ok=True)

        report_path = work / "decode_report.json"
        _run_tool(_scene_args(ctx, sc) + ["--decode-report", str(report_path)], work / "decode.log")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        problems_decode = SC.sanity_problems(report, CFG["sanity"])
        if problems_decode:
            raise fc.StepFailed(f"{name}: the decoded values fail checks: " + "; ".join(problems_decode))
        radius = float(report["robust_radius"])
        parent_radius = float(json.loads(Path(par["decode_report"]).read_text(encoding="utf-8"))["robust_radius"])
        decode_equal = math.isclose(radius, parent_radius, rel_tol=0.0, abs_tol=1e-9)

        avoid_paths = _avoid_paths(ctx.mode, name)
        missing = [str(p) for p in avoid_paths if not p.is_file()]
        if missing:
            raise Incomplete(f"INCOMPLETE: a view list to avoid is missing: {missing[0]}")
        avoid_csv = work / "avoid_fresh.csv"
        _merge_csv(avoid_paths, avoid_csv)
        avoid_rows = _read_rows(avoid_csv)
        avoid_dirs = STOP.directions(avoid_rows)

        fresh_csv = work / "fresh.csv"
        seeds = [int(s) for s in fresh_cfg["seeds"]]
        seed_used: Optional[int] = None
        seeds_failed: List[int] = []
        for seed in seeds:
            for old in dumps.glob("*.f32"):
                old.unlink()
            args = _scene_args(ctx, sc, radius=radius) + [
                "--emit-views", str(fresh_csv), "--count", str(count), "--seed", str(seed),
                "--id-base", str(int(fresh_cfg["id_base"])), "--set", str(fresh_cfg["set"]),
                "--bands", bands, "--elev-band", f"{float(vcfg['elev_band_deg']):.9g}",
                "--elev-min", f"{float(vcfg['elev_min_deg']):.9g}",
                "--guard-res", str(int(guard["res"])), "--guard-fog-share", f"{float(guard['fog_share']):.9g}",
                "--guard-fog-depth", f"{float(guard['fog_depth_frac']):.9g}",
                "--guard-filled", f"{float(guard['min_filled_share']):.9g}",
                "--guard-boxes", str(int(guard["max_boxes"])),
                "--emit-log", str(work / "fresh_candidates.csv"), "--emit-dump-dir", str(dumps),
                "--avoid", str(avoid_csv), "--min-angle", f"{min_deg:.9g}"]
            if _tool_exit(args, work / f"emit_seed{seed}.log") == 0:
                seed_used = seed
                break
            seeds_failed.append(seed)
        if seed_used is None:
            raise Incomplete(f"INCOMPLETE: {name}: no seed of {seeds} filled the three bands (see {work})")

        rows = _read_rows(fresh_csv)
        problems: List[str] = []
        if len(rows) != count:
            problems.append(f"{name}: tool wrote {len(rows)} fresh views, expected {count}")
        ids = [int(r["view_id"]) for r in rows]
        if len(set(ids)) != len(ids):
            problems.append(f"{name}: a fresh view id appears twice")
        if ids and min(ids) < int(fresh_cfg["id_base"]):
            problems.append(f"{name}: a fresh view id is below the id base {fresh_cfg['id_base']}")
        per_band = count // len(band_vals) if count % len(band_vals) == 0 else -1
        # the tool writes the band as its index (0, 1, 2), not as the distance factor
        got = {int(float(k)): int(v) for k, v in FCO.band_counts(rows).items()}
        for i, b in enumerate(band_vals):
            if per_band < 0 or got.get(i, 0) != per_band:
                problems.append(f"{name}: band {b:g} (index {i}) holds {got.get(i, 0)} views, expected {per_band}")
        fresh_dirs = STOP.directions(rows)
        problems += STOP.separation_problems(fresh_dirs, avoid_dirs, min_deg)

        smallest_avoided = SC.smallest_angle(fresh_dirs, avoid_dirs)
        measure_smallest: Dict[str, float] = {}
        nearer: Dict[str, int] = {"avoided": _nearer_count(fresh_dirs, avoid_dirs, min_deg)}
        if ctx.mode != "quick":
            for entry in vcfg["measure_only"]:
                for vset in entry["view_sets"]:
                    label = f"{entry['idea']}_{vset}"
                    path = fc.REPO / entry["views_root"] / name / f"{vset}.csv"
                    if not path.is_file():
                        raise Incomplete(f"INCOMPLETE: measure-only view list is missing: {path}")
                    ref_dirs = STOP.directions(_read_rows(path))
                    measure_smallest[label] = SC.smallest_angle(fresh_dirs, ref_dirs)
                    nearer[label] = _nearer_count(fresh_dirs, ref_dirs, min_deg)

        gres = int(guard["res"])
        images = [_load_f32(dumps / f"view{int(r['view_id'])}.f32", gres) for r in rows]
        sheet = ctx.stage_dir / f"views_{name}.png"
        _save_png(sheet, _grid(images, 16, pad=2))

        views_out[name] = {
            "fresh": {"path": str(fresh_csv), "sha256": fc.sha256_file(fresh_csv), "count": len(rows)},
            "seed_used": seed_used, "seeds_failed": seeds_failed,
            "avoid_csv": str(avoid_csv), "avoid_sha256": fc.sha256_file(avoid_csv), "avoid_count": len(avoid_rows),
            "decode_radius": radius, "decode_equal": bool(decode_equal),
            "smallest_angle_deg": {"avoided": smallest_avoided, "measure_only": measure_smallest},
            "nearer_than_min": nearer, "min_angle_deg": min_deg,
            "problems": problems, "fresh_ok": not problems, "sheet": str(sheet),
        }
        print(f"  views: {name}: seed {seed_used} (failed {seeds_failed or 'none'}); {len(rows)} fresh views; "
              f"smallest angle to avoided lists {smallest_avoided:.2f} deg", flush=True)
    return {"views": views_out}


# -- 03 quality (untimed): replay, fresh render, pictures -------------------------------------------------------------

def body_quality_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Per scene: replay on winner 232's own views, the fresh render with three arms, pictures."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"quality_slot_{slot}": None}
    name = sc["name"]
    views = _require_views(ctx, name)
    par = ctx.out["parent"][name]
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    res = int(ctx.p["res"])
    pairs = _arm_pairs(float(par["const_level"]))
    specs = dict(pairs)
    policy = par["policy"]
    base = _scene_args(ctx, sc) + ["--cells-depth", str(int(ctx.p["cells_depth"]))]

    parent_q = _read_rows(Path(par["quality_csv"]))
    parent_t = _read_rows(Path(par["timed_csv"]))
    rep_ids = FCO.replay_ids(parent_q, parent_t, JUDGED, int(ctx.p["replay_worst"]), int(ctx.p["replay_first"]))
    judged_lines = [ln for ln in Path(par["judged_csv"]).read_text(encoding="utf-8").splitlines() if ln.strip()]
    line_of: Dict[int, str] = {}
    for ln in judged_lines[1:]:
        line_of[int(ln.split(",")[0])] = ln
    missing = [i for i in rep_ids if i not in line_of]
    if missing:
        raise fc.StepFailed(f"{name}: replay views {missing} are not in winner 232's judged.csv")
    replay_csv = work / "replay.csv"
    replay_csv.write_text("\n".join([judged_lines[0]] + [line_of[i] for i in rep_ids]) + "\n", encoding="utf-8")

    replay_q = work / "replay_quality.csv"
    cells_out = work / "cells.json"
    _run_tool(base + ["--cells-out", str(cells_out), "--views", str(replay_csv), "--policy", policy]
              + _arm_args(pairs) + ["--quality-out", str(replay_q), "--bad-level", f"{BAD_LEVEL:.9g}"],
              work / "replay.log")
    cells_equal = fc.sha256_file(cells_out) == fc.sha256_file(Path(par["cells_json"]))
    replay_arms = [CONST, JUDGED]
    rep_set = set(rep_ids)
    replay_old = [r for r in parent_q if int(r["view_id"]) in rep_set and r["arm"] in replay_arms]
    replay_probs = FCO.replay_problems(_read_rows(replay_q), replay_old, replay_arms, TOL_DB)

    fresh_csv = Path(views["fresh"]["path"])
    fresh_q = work / "quality.csv"
    _run_tool(base + ["--views", str(fresh_csv), "--policy", policy] + _arm_args(pairs)
              + ["--quality-out", str(fresh_q), "--bad-level", f"{BAD_LEVEL:.9g}"], work / "quality.log")
    rows = _read_rows(fresh_q)
    render_probs = _render_problems(rows, name, int(views["fresh"]["count"]) * len(pairs), specs)

    picks = FCO.picture_ids(rows, JUDGED, CONST, LEVEL_DB, MAX_FAILED)
    under = [int(v) for v in picks["under"]]
    worst = int(picks["worst"])
    median = int(picks["median"])
    const_worst = int(picks["const_worst"])
    ids = sorted(set(under + [worst, median, const_worst]))
    dumps = work / "dumps"
    dumps.mkdir(parents=True, exist_ok=True)
    _run_tool(base + ["--views", str(fresh_csv), "--policy", policy] + _arm_args(pairs)
              + ["--dump-views", ",".join(str(i) for i in ids), "--dump-dir", str(dumps)], work / "dump.log")
    shot_dir = work / "screenshots"
    shots: List[str] = []

    def panel(arm: str, label: str, vid: int) -> Tuple[np.ndarray, str]:
        """The three-panel picture of one view and one arm, saved as PNG."""
        full = _load_f32(dumps / f"view{vid}_{FULL}.f32", res)
        pic = _load_f32(dumps / f"view{vid}_{arm}.f32", res)
        panels = _three_panels(full, pic, BAD_LEVEL)
        path = shot_dir / f"{name}_{arm}_{label}_view{vid}_full_arm_difference.png"
        _save_png(path, panels)
        shots.append(str(path))
        return panels, str(path)

    under_pics: Dict[str, str] = {}
    review: List[np.ndarray] = []
    for vid in under:
        panels, path = panel(JUDGED, "under", vid)
        under_pics[str(vid)] = path
        review.append(panels)
    if worst not in under:
        review.append(panel(JUDGED, "worst", worst)[0])
    panel(JUDGED, "median", median)
    panel(CONST, "const_worst", const_worst)
    review_path = ""
    if review:
        review_file = ctx.stage_dir / f"review_{name}.png"
        _save_png(review_file, np.concatenate(review, axis=0))
        review_path = str(review_file)

    out_q = {"scene": name, "quality_csv": str(fresh_q), "rows": len(rows), "render_ok": not render_probs,
             "render_problems": render_probs, "replay_csv": str(replay_csv), "replay_quality_csv": str(replay_q),
             "replay_equal": not replay_probs, "replay_problems": replay_probs,
             "cells_equal": bool(cells_equal), "cells_json": str(cells_out),
             "screenshots": shots, "picture_ids": {"under": under, "worst": worst, "median": median,
                                                   "const_worst": const_worst},
             "under_pictures": under_pics, "review_sheet": review_path}
    print(f"  quality: {name}: {len(rows)} rows; replay equal {not replay_probs}; "
          f"cells equal {bool(cells_equal)}; {len(under)} views under {LEVEL_DB:g} dB", flush=True)
    ctx.metrics[f"quality_rows_{name}"] = float(len(rows))
    return {f"quality_slot_{slot}": out_q}


# -- summary ----------------------------------------------------------------------------------------------------------

def _f(x: Any, nd: int = 2) -> str:
    """A number for the report, or 'not recorded'."""
    return "not recorded" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{float(x):.{nd}f}"


def _pct(x: Any) -> str:
    """A share as a simple percentage, or 'not recorded'."""
    return "not recorded" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{100.0 * float(x):.0f} %"


def _scene_numbers(ctx: Context, sc: Dict[str, Any]) -> Dict[str, Any]:
    """All numbers of one scene for the summary (plan section 2.3)."""
    name = sc["name"]
    par = ctx.out["parent"][name]
    vrec = ctx.out["views"][name]
    q = _slot_out(ctx, "quality", name)
    rows = _read_rows(Path(q["quality_csv"]))
    meta = {int(r["view_id"]): r for r in _read_rows(Path(vrec["fresh"]["path"]))}
    judged = FCO.floor_numbers(rows, JUDGED, LEVEL_DB)
    const = FCO.floor_numbers(rows, CONST, LEVEL_DB)
    const_db = {int(r["view_id"]): float(r["psnr_vs_full"]) for r in rows if r["arm"] == CONST}
    hits = FCO.split_by_hit(rows, JUDGED)
    rungs = FCO.rung_numbers(rows, JUDGED, int(par["const_rung"]), LADDER)
    holds = FCO.const_under_arm_holds(rows, JUDGED, CONST, LEVEL_DB)
    under: List[Dict[str, Any]] = []
    for u in sorted(judged["under"], key=lambda item: float(item["psnr"])):
        vid = int(u["view_id"])
        m = meta.get(vid, {})
        under.append({"view_id": vid, "psnr": float(u["psnr"]), "band": m.get("band", ""),
                      "azimuth_deg": m.get("azimuth_deg", ""), "elevation_deg": m.get("elevation_deg", ""),
                      "hit_or_miss": "hit" if int(float(u["hit"])) == 1 else "miss",
                      "rung": int(float(u["rung"])), "const_db": const_db.get(vid, float("nan")),
                      "picture": q["under_pictures"].get(str(vid), "")})
    arm_floor = {arm: {k: v for k, v in FCO.floor_numbers(rows, arm, LEVEL_DB).items() if k != "under"}
                 for arm in ARM_NAMES}
    return {"scene": name, "judged": judged, "const": const, "holds": holds, "hits": hits, "rungs": rungs,
            "under": under, "gate_row": FCO.gate_row(name, judged, GATE_MIN_SHARE), "arm_floor": arm_floor,
            "const_level": float(par["const_level"]), "const_rung": int(par["const_rung"]),
            "record": dict(CFG["parent_record"].get(name, {})), "seed_used": vrec["seed_used"],
            "seeds_failed": vrec["seeds_failed"], "smallest": vrec["smallest_angle_deg"],
            "nearer": vrec["nearer_than_min"], "min_angle_deg": vrec["min_angle_deg"],
            "sheet": vrec["sheet"], "review_sheet": q["review_sheet"], "screenshots": q["screenshots"],
            "cells_equal": q["cells_equal"], "replay_equal": q["replay_equal"], "render_ok": q["render_ok"],
            "decode_equal": vrec["decode_equal"], "fresh_ok": vrec["fresh_ok"], "total": int(judged["views"])}


def body_summary(ctx: Context) -> Dict[str, Any]:
    """The floor numbers, validity lines, gate rows, the GateSpec decision and the reports."""
    scs = _scenes(ctx.mode)
    numbers = [_scene_numbers(ctx, sc) for sc in scs]
    gate_rows = [n["gate_row"] for n in numbers]
    result = GATE_SPEC.evaluate(gate_rows)
    validity: Dict[str, Optional[bool]] = {
        "pins of the tool, the parent scripts, the scene files and winner 232's outputs equal their pins": True,
        "winner 232's policy file equals its recorded sha256": True,
        "rebuilt cells file equals winner 232's cells file (sha256)": all(n["cells_equal"] for n in numbers),
        "decode radius equals winner 232's decode report": all(n["decode_equal"] for n in numbers),
        "replay on winner 232's own judged views equals its rows (PSNR, hit, rung)": all(n["replay_equal"] for n in numbers),
        "fresh views: full count, unique ids, equal per band, 2 degrees from every avoided list": all(n["fresh_ok"] for n in numbers),
        "every quality row ok, full equals the engine, const_best and frustum_level at their floors": all(n["render_ok"] for n in numbers),
        "review pictures written (the main session reads them before the result is accepted)": all(bool(n["review_sheet"]) for n in numbers),
    }
    broken = [k for k, v in validity.items() if v is False]

    lines: List[str] = [f"# Idea 237: fresh views for winner 232's {LEVEL_DB:g} dB floor ({ctx.mode} run)", "",
                        "Quality only. No time is measured and none is claimed. Winner 232 is not changed.", "",
                        f"## Deciding numbers (arm {JUDGED}, winner 232's deciding arm)", ""]
    for n in numbers:
        j = n["judged"]
        rec = n["record"]
        lines.append(f"- **{n['scene']}**: {j['at_level']} of {n['total']} fresh views at {LEVEL_DB:g} dB or more; "
                     f"worst {_f(j['worst_db'])} dB, median {_f(j['median_db'])} dB, room above the floor "
                     f"{_f(j['room_db'])} dB. Winner 232 on its 96 judged views: worst {_f(rec.get('worst_db'))} dB, "
                     f"median {_f(rec.get('median_db'))} dB, cache hit share {_pct(rec.get('hit_share'))}.")
    lines += ["", f"Gate ({result.verdict}): {result.detail}.", ""]
    lines.append("Validity: " + ", ".join(f"{k}: {'yes' if v else ('NO' if v is False else 'not run')}"
                                          for k, v in validity.items()) + ".")
    lines += ["", "## Constant baseline (const_best, reported, not the gate)", ""]
    for n in numbers:
        c = n["const"]
        lines.append(f"- {n['scene']}: stop {n['const_level']:g} (rung {n['const_rung']}); {c['at_level']} of "
                     f"{n['total']} fresh views at {LEVEL_DB:g} dB or more; worst {_f(c['worst_db'])} dB, median "
                     f"{_f(c['median_db'])} dB. The constant is under {LEVEL_DB:g} dB on {len(c['under'])} views "
                     f"where {JUDGED} holds {LEVEL_DB:g} dB ({n['holds']}).")
    lines += ["", f"## Levels used by {JUDGED}", ""]
    for n in numbers:
        r = n["rungs"]
        t = n["total"]
        lines.append(f"- {n['scene']}: rung histogram {r['histogram']} ({r['distinct']} distinct); looser than the "
                     f"constant on {r['looser']} of {t} views ({100.0 * r['looser'] / t:.0f} %), equal on {r['equal']} "
                     f"({100.0 * r['equal'] / t:.0f} %), tighter on {r['tighter']} ({100.0 * r['tighter'] / t:.0f} %).")
    lines += ["", "## Cache hits and misses", ""]
    for n in numbers:
        h = n["hits"]
        lines.append(f"- {n['scene']}: hit share {_pct(h['hit_share'])}; hit views worst {_f(h['hit']['worst_db'])} dB, "
                     f"median {_f(h['hit']['median_db'])} dB; miss views worst {_f(h['miss']['worst_db'])} dB, "
                     f"median {_f(h['miss']['median_db'])} dB.")
    lines += ["", f"## Views under {LEVEL_DB:g} dB", ""]
    for n in numbers:
        lines += ["", f"### {n['scene']}", ""]
        if not n["under"]:
            lines.append(f"No fresh view under {LEVEL_DB:g} dB.")
            continue
        body = [[str(u["view_id"]), f"{u['psnr']:.2f}", str(u["band"]), str(u["azimuth_deg"]),
                 str(u["elevation_deg"]), u["hit_or_miss"], str(u["rung"]), _f(u["const_db"]), u["picture"] or "none"]
                for u in n["under"]]
        lines += ["| view | dB | band | azimuth | elevation | hit or miss | rung | constant dB | picture |",
                  "|---|---|---|---|---|---|---|---|---|"]
        lines += ["| " + " | ".join(r) + " |" for r in body]
    lines += ["", "## Smallest angles and seeds", ""]
    for n in numbers:
        sm = n["smallest"]
        lines.append(f"- {n['scene']}: smallest angle to the avoided lists {_f(sm['avoided'], 4)} degrees (floor "
                     f"{n['min_angle_deg']:g}). To winner 230 and 231 views (measured, not avoided): "
                     + "; ".join(f"{k} {_f(v, 4)} deg, {n['nearer'].get(k, 0)} fresh views nearer than "
                                 f"{n['min_angle_deg']:g} deg" for k, v in sm["measure_only"].items())
                     + ("" if sm["measure_only"] else "not measured in this run")
                     + f". Seed used {n['seed_used']}; seeds that did not fill the bands: "
                     + (", ".join(str(s) for s in n["seeds_failed"]) or "none") + ".")
    lines += ["", "## Pictures", ""]
    for n in numbers:
        lines.append(f"- {n['scene']}: review sheet `{n['review_sheet'] or 'none'}`; contact sheet `{n['sheet']}`; "
                     f"{len(n['screenshots'])} pictures.")
    lines += ["", "## Not claimed", "",
              "No speed (winner 232's timing stands as recorded). Not a free camera: orbit views in three distance "
              "bands, looking at the centre. Not a GPU renderer. The app's own numbers are not part of this check.", ""]

    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path = report_dir / "summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    js_path = report_dir / "summary.json"
    js_path.write_text(json.dumps({"validity": validity, "broken": broken, "gate_rows": gate_rows,
                                   "scenes": numbers, "verdict": result.verdict}, indent=2, default=str),
                       encoding="utf-8")
    arms_path = ctx.root / "reported_arms.json"
    arms_path.write_text(json.dumps({
        "gated": CONST, "judged": JUDGED, "quality_only": True, "time_measured": False,
        "arms": [{"name": a["name"], "spec": a["spec"], "role": a["role"],
                  "per_scene": {n["scene"]: n["arm_floor"][a["name"]] for n in numbers}} for a in ARMS],
    }, indent=2, default=str), encoding="utf-8")
    for n in numbers:
        ctx.metrics[f"fresh_views_at_level_{n['scene']}"] = float(n["judged"]["at_level"])

    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only; the floor is not judged (one scene, few views). Report: "
                         + str(md_path))
    if broken:
        raise Incomplete("INCOMPLETE: validity line(s) broken: " + ", ".join(broken) + f" (see {md_path})")
    return {**Context.decide_gate(result, report=str(md_path),
                                  note="every fresh view at 30 dB or more on all four scenes; see summary.md"),
            "summary_json": str(js_path), "summary_md": str(md_path), "reported_arms": str(arms_path)}


# -- stages -----------------------------------------------------------------------------------------------------------

def _quality_body(slot: int) -> Callable[[Context], Dict[str, Any]]:
    """The quality stage body of one slot."""
    return lambda ctx: body_quality_slot(ctx, slot)


STAGES = [
    _stage("source", body_source, "pins of the tool, the parent scripts, the scene files and winner 232's outputs; "
                                  "parent constants; power plan recorded only"),
    _stage("views", body_views, "per scene: decode check, avoid list, fresh views with the seed rule, separation "
                                "and measure-only angles, contact sheet"),
    *[_stage(f"quality_{nm}", _quality_body(i), f"{nm}: replay on winner 232's judged views, fresh render with "
                                                 f"three arms, picture dumps, review sheet")
      for i, nm in enumerate(SCENE_NAMES)],
    _stage("summary", body_summary, "floor numbers per scene, validity lines, gate rows, summary.md and summary.json, "
                                    "the GateSpec decision"),
]

_CONFIG_FOR_RESUME = {k: v for k, v in CFG.items() if not k.startswith("_") and k != "stages"}

PARAMS = Params(
    common=dict(config=_CONFIG_FOR_RESUME),
    full=dict(res=int(CFG["res"]), cells_depth=int(CFG["cells_depth"]), fresh=int(CFG["views"]["fresh"]["count"]),
              replay_worst=int(CFG["replay"]["worst_views"]), replay_first=int(CFG["replay"]["first_timed_views"]),
              guard=dict(CFG["views"]["guard"])),
    quick=dict(res=int(CFG["quick"]["res"]), cells_depth=int(CFG["quick"]["cells_depth"]),
               fresh=int(CFG["quick"]["fresh"]), replay_worst=int(CFG["quick"]["replay_worst"]),
               replay_first=int(CFG["quick"]["replay_first"]), guard=dict(CFG["quick"]["guard"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=[])


def _main(argv: List[str]) -> int:
    """Command line: --quick, --full, --list or --describe-gate."""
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
        print(f"FULL RUN: CPU renderer, one thread, untimed (no stopwatch), {int(CFG['res'])} x {int(CFG['res'])}.",
              flush=True)
        for name, rec in CFG["stages"].items():
            if isinstance(rec, dict):
                print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                      f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
