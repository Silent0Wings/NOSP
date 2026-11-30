"""Idea 238 -- winner 232's rule with a 28 dB floor (CPU reference renderer, one thread). A copy of winner 232's flow.

Plan: winner 232's plan (.ignore/implementation/plan_232_splat_frustum_cells_view_stop.md); the floor and the four
fixed arms are decision 407.
Variant of idea 230: keeps exact 3D cell frustum culling and the per-view stop level (zone cache + level tree model
fall-back), while dropping idea 230's risky in-frustum cell-mask cache and mask models. Reuses nosp_x230_splat_cells.exe
read-only with verified all-1s cell masks.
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
for _p in (_playground / "_shared", _scripts, _playground / "230_splat_cells_view_stop" / "scripts",
           _playground / "220_opacity_stop_real_scenes" / "scripts",
           _playground / "219_constant_splat_cutoff_real_scenes" / "scripts", _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402
import scene_core as SC  # noqa: E402
import ksplat_header as KH  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import cells_core as CC  # noqa: E402
import frustum_level_core as FLC  # noqa: E402
import reported_arms as RA  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "frustum_view_stop.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
TABULAR = fc.REPO / CFG["tabular_python"]
REF220 = fc.REPO / "playground" / "220_opacity_stop_real_scenes" / "configs" / "opacity_stop.json"
REF219 = fc.REPO / "playground" / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json"
LADDER: List[float] = [float(v) for v in CFG["ladder"]]
RUNGS = len(LADDER)
CACHE_ENTRY_BYTES = 4 + 4  # logical level-cache footprint (key + rung; tool stores fixed-width masks on disk)
LEVEL_DB = float(CFG["quality"]["level_db"])
REF30: Dict[str, str] = dict(CFG.get("ref30_arm", {}))
LEVEL_KEY = f"at_{int(LEVEL_DB)}"
SLACK_DB = float(CFG["quality"]["truth_slack_db"])
CALIB_DB = float(CFG["quality"]["calib_level_db"])
BAD_LEVEL = float(CFG["quality"]["bad_level"])
DB_LEVELS: Tuple[float, ...] = tuple(float(v) for v in CFG["quality"]["db_levels"])
ARMS: List[Dict[str, str]] = list(CFG["arms"])
ARM_NAMES: List[str] = [a["name"] for a in ARMS]
SPEC_OF: Dict[str, str] = {a["name"]: a["spec"] for a in ARMS}
FULL: str = CFG["full_arm"]
CONST: str = CFG["gate_baseline_arm"]
CONST_TWIN: str = CFG["const_twin_arm"]
BASE: str = CFG["reported_baseline_arm"]
TWIN: str = CFG["twin_arm"]
GATE_RATIO_MAX: float = float(CFG["gate_ratio_max"])
JUDGED: List[str] = list(CFG["judged_arms"])
DECIDING: str = CFG["deciding_arm"]
SCENE_NAMES: List[str] = [s["name"] for s in CFG["scenes"]]
SETS: Tuple[str, ...] = ("train", "calib", "timed", "quality_only")
GATE = CFG["gate_text"]
KEY = CFG["key"]

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene",
    criteria=(Criterion("median_ratio_vs_const_ok", "==", 1), Criterion("ci_upper_vs_const_ok", "==", 1),
              Criterion("all_views_at_level", "==", 1)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SCENE_NAMES), model_scored=False,
    baseline=CFG["gate_baseline"], notes=CFG["gate_notes"],
)

_STAGE: Dict[str, float] = {"deadline": float("inf")}
_SPEC_RE = re.compile(r"^(none|const|level|both|both_model|oracle_both|(stop|frustum):[0-9.]+)$")


def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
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
    def fn(ctx: Context) -> Dict[str, Any]:
        t0 = time.time()
        _STAGE["deadline"] = t0 + limit(name)
        out = with_timeout(name, lambda: body(ctx), limit(name))
        out[f"elapsed_{name}_s"] = round(time.time() - t0, 2)
        return out
    return Stage(name, fn, doc)


def _scenes(mode: str) -> List[Dict[str, Any]]:
    return [CFG["quick_scene"]] if mode == "quick" else list(CFG["scenes"])


def _scene_or_none(mode: str, slot: int) -> Optional[Dict[str, Any]]:
    scs = _scenes(mode)
    return scs[slot] if slot < len(scs) else None


def _spec_level(spec: str) -> Optional[float]:
    kind, _, rest = str(spec).partition(":")
    if kind not in ("stop", "frustum"):
        return None
    return float(rest)


def _arm_problems(arms: List[Dict[str, str]]) -> List[str]:
    probs: List[str] = []
    seen = set()
    for a in arms:
        nm, sp = str(a.get("name", "")), str(a.get("spec", ""))
        if not nm or nm in seen:
            probs.append(f"duplicate or empty arm {nm!r}")
        seen.add(nm)
        if not _SPEC_RE.match(sp):
            probs.append(f"arm {nm} has unknown spec {sp!r}")
        lvl = _spec_level(sp)
        if lvl is not None and not (0.0 < lvl < 1.0):
            probs.append(f"arm {nm} stop level {lvl} is not in (0, 1)")
    return probs


def _specs(const_level: Optional[float] = None) -> Dict[str, str]:
    out = dict(SPEC_OF)
    if const_level is not None:
        spec = f"stop:{float(const_level):.9g}"
        out[CONST] = spec
        out[CONST_TWIN] = spec
    return out


def _pairs(const_level: float) -> List[Tuple[str, str]]:
    specs = _specs(const_level)
    return [(a["name"], specs[a["name"]]) for a in ARMS]


def _arm_args(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    args: List[str] = []
    for name, spec in pairs:
        args += ["--arm", f"{name}={spec}"]
    return args


def _floor_db(spec: str, rung: int) -> Optional[float]:
    """Every non-reference arm keeps all in-frustum cells, so every arm obeys -20 log10(stop_level)."""
    level = _spec_level(spec)
    if level is None:
        if rung < 0:
            return None
        level = LADDER[rung]
    return math.floor(-20.0 * math.log10(level) * 100.0 + 1e-9) / 100.0


def pin_problems(pins: Dict[str, str], targets: Dict[str, Path]) -> Tuple[List[str], List[str]]:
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
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _vec(xs: Any) -> str:
    return ",".join(f"{float(x):.9g}" for x in xs)


def _scene_args(ctx: Context, sc: Dict[str, Any], *, radius: Optional[float] = None) -> List[str]:
    args = [str(TOOL), "--scene", str(fc.REPO / sc["file"]), "--res", str(int(ctx.p["res"])),
            "--look-at", _vec(sc["look_at"]), "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]),
            "--rot-order", "wxyz", "--colour", "display", "--max-keys", str(int(CFG["max_tile_keys"]))]
    if radius is not None:
        args += ["--robust-radius", f"{float(radius):.9g}"]
    return args


def _cells_args(ctx: Context) -> List[str]:
    return ["--cells-depth", str(int(ctx.p["cells_depth"]))]


def _run_tool(args: List[str], log: Path) -> None:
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
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log}")


def _run_fit(args: List[str], log: Path) -> None:
    if not TABULAR.is_file():
        raise Incomplete(f"the tabular venv is missing ({CFG['tabular_python']}); the trees cannot be fitted")
    timeout_s = max(5.0, _STAGE["deadline"] - time.time() - 5.0)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        try:
            proc = subprocess.run([str(TABULAR), "-B", str(_scripts / "fit_level_trees.py")] + [str(a) for a in args],
                                  cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT, timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise fc.StepFailed(f"timeout: fit_level_trees.py passed its {timeout_s:.0f} s limit (see {log.name})") from exc
    if proc.returncode == 4:
        raise Incomplete(f"INCOMPLETE: the tabular library check failed (fit_level_trees.py exit 4; see {log.name})")
    if proc.returncode != 0:
        raise fc.StepFailed(f"fit_level_trees.py exit {proc.returncode}; see {log}")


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
    if len(rows) != expected:
        raise fc.StepFailed(f"{name}: {len(rows)} rows, expected {expected} (every view and arm)")
    bad_ok = [r for r in rows if str(r.get("ok", "")).strip() != "1"]
    if bad_ok:
        raise fc.StepFailed(f"{name}: {len(bad_ok)} rows have ok != 1")
    bad_par = [r for r in rows if str(r.get("parity", "")).strip() != ("1" if r["arm"] == FULL else "-1")]
    if bad_par:
        f = bad_par[0]
        raise fc.StepFailed(f"{name}: {len(bad_par)} rows carry the wrong engine parity, for example view "
                            f"{f.get('view_id')} arm {f.get('arm')}")
    for r in rows:
        floor = _floor_db(specs[r["arm"]], int(float(r.get("rung", -1) or -1)))
        if floor is not None and not (float(r["psnr_vs_full"]) >= floor):
            raise fc.StepFailed(f"{name}: view {r['view_id']} arm {r['arm']} is under its guaranteed "
                                f"{floor:g} dB ({r['psnr_vs_full']} dB)")


def _check_arm_pair_equal(rows: List[Dict[str, str]], arm_a: str, arm_b: str, name: str, where: str) -> None:
    by_b = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == arm_b}
    bad = [r["view_id"] for r in rows if r["arm"] == arm_a and not _same_psnr(float(r["psnr_vs_full"]), by_b[r["view_id"]])]
    if bad:
        raise fc.StepFailed(f"{name}: {arm_a} differs from {arm_b} on {where} views (e.g. view {bad[0]})")


# -- 01 source --------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    mode = ctx.mode
    scs = _scenes(mode)
    targets: Dict[str, Path] = {"tool": TOOL}
    pins: Dict[str, str] = {"tool": CFG["tool_sha256"]}
    for rel, sha in CFG["parent_pins"].items():
        targets[f"parent {rel}"] = fc.REPO / rel
        pins[f"parent {rel}"] = sha
    for sc in scs:
        targets[f"scene {sc['name']}"] = fc.REPO / sc["file"]
        pins[f"scene {sc['name']}"] = sc["sha256"]
    for ref_key, ref_path in (("ref220", REF220), ("ref219", REF219)):
        if not ref_path.is_file():
            raise Incomplete(f"{ref_key} config missing: {ref_path}")
    unpinned, bad = pin_problems(pins, targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned) + " (configs/frustum_view_stop.json)")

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
    if JUDGED != ["level", "frustum_level"] or DECIDING != "frustum_level" or CONST != "const_best" or BASE != "base_t03":
        raise fc.StepFailed("the judged arms, deciding arm or baselines differ from decision 407")
    if GATE_RATIO_MAX != 1.015:
        raise fc.StepFailed("the gate ratio must be 1.015 (decision 407)")

    headers: Dict[str, Any] = {}
    for sc in scs:
        hd = KH.read_header(fc.REPO / sc["file"])
        probs = list(hd["problems"])
        if not probs and int(hd["splat_count"]) != int(sc["splats"]):
            probs.append(f"the header holds {hd['splat_count']} splats, config says {sc['splats']}")
        if not probs and any(int(s["bytes_per_splat"]) != 24 for s in hd["sections"]):
            probs.append("a section does not use 24 bytes per splat")
        if probs:
            raise fc.StepFailed(f"{sc['name']}: the file header fails checks: " + "; ".join(probs))
        headers[sc["name"]] = {"splats": hd["splat_count"], "sections": hd["section_count"],
                               "level": hd["compression_level"], "file_bytes": hd["file_bytes"]}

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
        raise Incomplete("BLOCKED: power plan: " + power["message"] + " (checked before the stages)")
    frozen = {"arms": ARMS, "scenes": scs, "ladder": LADDER, "views": CFG["views"], "quality": CFG["quality"],
              "key": KEY, "calibration": CFG["calibration"], "sizes": CFG["sizes"], "timing": CFG["timing"],
              "gate_text": GATE, "res": int(ctx.p["res"]), "cells_depth": int(ctx.p["cells_depth"]),
              "stop_floor_db": {a["name"]: _floor_db(a["spec"], -1) for a in ARMS if _floor_db(a["spec"], -1) is not None}}
    (ctx.stage_dir / "frozen.json").write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    return {"tool": str(TOOL), "source_check": {"pins_match": True, "decode_equal_219_220": True},
            "headers": headers, "tabular_versions": got, "power_source": power,
            "res_used": int(ctx.p["res"]), "cells_depth_used": int(ctx.p["cells_depth"])}


# -- 02 views ---------------------------------------------------------------------------------------------------------

def _ref_files(ref_scene: str) -> List[Path]:
    out: List[Path] = []
    r219 = CFG["reference_views"]["idea_219"]
    r220 = CFG["reference_views"]["idea_220"]
    for s in r219["view_sets"]:
        out.append(fc.REPO / r219["views_root"] / ref_scene / f"{s}.csv")
    for s in r220["view_sets"]:
        out.append(fc.REPO / r220["views_root"] / ref_scene / f"{s}.csv")
    return out


def _merge_csv(sources: List[Path], dest: Path) -> None:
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
            raise fc.StepFailed(f"{name}: the decoded values fail checks: " + "; ".join(problems))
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
                raise fc.StepFailed(f"{name}: tool wrote {len(rows[s])} {s} views, expected {counts[s]}")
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
              f"smallest angle to reference {rec_out['smallest_angle_deg']['judged_to_reference']:.2f} deg", flush=True)
    return {"views": views_out}


def _require_views(ctx: Context, name: str) -> Dict[str, Any]:
    rec = ctx.out["views"][name]
    changed = []
    for key in (*SETS, "judged"):
        item = rec[key]
        if not Path(item["path"]).is_file() or fc.sha256_file(Path(item["path"])) != item["sha256"]:
            changed.append(f"{name} {key}")
    if changed:
        raise fc.StepFailed("view lists changed since views stage: " + ", ".join(changed))
    return rec


# -- truth (untimed): cells, reorder check, ladder pass on train and calib (no cellfeat) ----------------------------

def _load_truth(d: Path) -> Dict[str, Any]:
    rows = _read_rows(d / "truth.csv")
    if any(str(r.get("ok", "")).strip() != "1" for r in rows):
        raise fc.StepFailed(f"{d.name}: a truth row has ok != 1")
    return {
        "view_id": np.array([int(r["view_id"]) for r in rows], dtype=np.int64),
        "key": np.array([int(r["key"]) for r in rows], dtype=np.uint32),
        "feat": np.array([[float(r[f"f{i}"]) for i in range(8)] for r in rows], dtype=np.float64),
        "psnr": np.array([[min(200.0, float(r[f"psnr_{i}"])) for i in range(RUNGS)] for r in rows], dtype=np.float64),
        "rows": rows,
    }


def body_truth_slot(ctx: Context, slot: int) -> Dict[str, Any]:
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
        raise fc.StepFailed(f"{name}: reorder check fails (views {rk.get('views')}, psnr_min {rk.get('psnr_min')})")
    cj = json.loads(cells_json.read_text(encoding="utf-8"))
    cells = int(cj["cells"])
    if cells != 2 ** int(ctx.p["cells_depth"]):
        raise fc.StepFailed(f"{name}: cell build gives {cells} cells, expected {2 ** int(ctx.p['cells_depth'])}")

    ladder_arg = ",".join(f"{v:.9g}" for v in LADDER)
    truth_dirs: Dict[str, str] = {}
    frustum_shares: List[float] = []
    hist: List[int] = [0] * RUNGS
    for split in ("train", "calib"):
        d = work / f"truth_{split}"
        d.mkdir(parents=True, exist_ok=True)
        _run_tool(base + _cells_args(ctx) + ["--views", views[split]["path"], "--ladder", ladder_arg,
                                             "--truth-out", str(d), "--truth-cellfeat", "0"],
                  work / f"truth_{split}.log")
        rows = _read_rows(d / "truth.csv")
        if len(rows) != int(views[split]["count"]):
            raise fc.StepFailed(f"{name}: {len(rows)} {split} truth rows, expected {views[split]['count']}")
        if any(str(r.get("ok", "")).strip() != "1" for r in rows):
            raise fc.StepFailed(f"{name}: a {split} truth row has ok != 1")
        truth_dirs[split] = str(d)
        if split == "train":
            for r in rows:
                frustum_shares.append(float(r["splats_in_frustum_cells"]) / float(sc["splats"]))
            psnr = np.array([[min(200.0, float(r[f"psnr_{i}"])) for i in range(RUNGS)] for r in rows])
            for rung in CC.loosest_rung(psnr, LEVEL_DB, SLACK_DB):
                if int(rung) >= 0:
                    hist[int(rung)] += 1

    rec = {"scene": name, "cells_json": str(cells_json), "cells": cells, "reorder": rk,
           "truth": truth_dirs,
           "frustum_kept_share_median": SC.median(frustum_shares) if frustum_shares else float("nan"),
           "train_rung_histogram": hist}
    print(f"  truth: {name}: {cells} cells; reorder psnr_min {rk.get('psnr_min')} dB; frustum kept splat share "
          f"(median) {rec['frustum_kept_share_median']:.3f}", flush=True)
    return {f"truth_slot_{slot}": rec}


# -- policy (fit level trees, calibrate level margin and level cache, verify all-1s mask policy) ----------------------

def _leaves(arr: Dict[str, np.ndarray], x: np.ndarray) -> np.ndarray:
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
    vals = np.asarray(arr["value"], dtype=np.float64)[_leaves(arr, x)]
    return vals.mean(axis=0) if mode == 0 else vals.sum(axis=0)


def _policy_dict(cells: int, *, margin: float, cache: Dict[str, Any], lvl: Dict[str, np.ndarray],
                 lvl_mode: int) -> Dict[str, Any]:
    key = CFG["key"]
    return {"cells": cells, "ladder": LADDER,
            "az_step_deg": float(key["az_step_deg"]), "el_step_deg": float(key["el_step_deg"]),
            "dist_log_step": float(key["dist_log_step"]), "off_axis_deg": float(key["off_axis_deg"]),
            "level_margin": float(margin), "gbt_tau": 0.0, "mask_model": 0,
            "both_extra_rungs": 0, "lvl_mode": int(lvl_mode),
            "cache_key": cache["keys"], "cache_rung": cache["rungs"], "cache_mask": cache["masks"],
            "rf": FLC.identity_rf(cells), "gbt": FLC.dummy_gbt(cells), "lvl": lvl}


def _calib_render(ctx: Context, sc: Dict[str, Any], views_csv: str, pairs: List[Tuple[str, str]], out: Path,
                  *, policy: Optional[Path] = None, oracle: Optional[Path] = None) -> List[Dict[str, str]]:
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
    C = int(truth["cells"])
    cal = CFG["calibration"]
    tree_cap = int(ctx.p["tree_cap"])

    tr = _load_truth(Path(truth["truth"]["train"]))
    ca = _load_truth(Path(truth["truth"]["calib"]))
    L_tr = CC.loosest_rung(tr["psnr"], LEVEL_DB, SLACK_DB)
    L_ca = CC.loosest_rung(ca["psnr"], LEVEL_DB, SLACK_DB)
    try:
        const_rung = int(CC.pick_const_best(ca["psnr"], CALIB_DB))
    except ValueError as exc:
        raise Incomplete(f"INCOMPLETE: {name}: no fair constant baseline ({exc})") from exc
    const_level = LADDER[const_rung]

    sizes = {k: (min(int(v), tree_cap) if "trees" in k else v) for k, v in CFG["sizes"].items()
             if not k.startswith("_")}
    job = {"truth_dir_train": truth["truth"]["train"], "truth_dir_calib": truth["truth"]["calib"],
           "ladder": LADDER, "level_db": LEVEL_DB, "slack_db": SLACK_DB,
           "seed": int(CFG["fit_seed"]), "sizes": sizes, "require_versions": CFG["tabular_versions"],
           "out_dir": str(models), "result": str(models / "result.json")}
    models.mkdir(parents=True, exist_ok=True)
    (work / "fit_job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")
    _run_fit(["--job", str(work / "fit_job.json")], work / "fit.log")
    fit = json.loads((models / "result.json").read_text(encoding="utf-8"))
    if float(fit.get("worst_parity", float("inf"))) > 1e-4:
        raise fc.StepFailed(f"{name}: flat level trees differ from library by {fit.get('worst_parity')} (limit 1e-4)")

    def npz(path: Path) -> Dict[str, np.ndarray]:
        with np.load(path) as f:
            return {k: np.asarray(f[k]) for k in f.files}

    lvl_rf = npz(models / "level_rf.npz")
    lvl_gbt = npz(models / "level_gbt.npz")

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

    picked_cache = FLC.pick_level_cache(
        tr["key"], L_tr, ca["key"], L_ca, cells=C,
        zone_rings=cal["zone_ring"], az_bins=int(KEY["az_bins"]),
        min_views=int(KEY["min_views"]), extra_choices=cal["cache_extra_choices"],
    )
    cache = picked_cache["cache"]

    policy_path = work / "policy.bin"
    pol = _policy_dict(C, margin=margin, cache=cache, lvl=lvl_arrays, lvl_mode=lvl_mode)
    sha = CC.write_policy(str(policy_path), pol)
    if fc.sha256_file(policy_path) != sha:
        raise fc.StepFailed(f"{name}: policy file changed after write")
    mask_check = FLC.verify_all_ones_policy(policy_path, C)

    infer_txt = work / "infer.txt"
    infer_csv = work / "infer.csv"
    infer_calls = int(ctx.p["infer_calls"])
    _run_tool(_scene_args(ctx, sc) + _cells_args(ctx) + ["--views", views["calib"]["path"],
                                                         "--policy", str(policy_path),
                                                         "--infer-out", str(infer_txt),
                                                         "--infer-dump", str(infer_csv),
                                                         "--infer-calls", str(infer_calls)], work / "infer.log")
    ik = _kv(infer_txt)
    ns = {p: float(ik.get(f"{p}_ns_median", "nan")) for p in ("key_lookup", "frustum_cells", "mask_rf", "level")}
    dump = _read_rows(infer_csv)
    if len(dump) != int(views["calib"]["count"]):
        raise fc.StepFailed(f"{name}: inference dump holds {len(dump)} rows, expected {views['calib']['count']}")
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
        bits_bad += int(int(r["rf_bits"]) != C)
    parity = {"keys_equal": key_bad == 0, "level_max_abs_diff": level_diff,
              "rung_rule_equal": rung_bad == 0, "rf_all_ones": bits_bad == 0}
    if key_bad or level_diff > 1e-4 or rung_bad or bits_bad:
        raise fc.StepFailed(f"{name}: C++ scorer disagrees with reference: keys {key_bad}, level {level_diff:.3g}, "
                            f"rung {rung_bad}, rf_bits {bits_bad}")

    oracle0 = work / "oracle_rung0_calib.bin"
    order = np.argsort(ca["view_id"])
    ones_table = np.repeat(FLC.all_ones_mask(C), len(order), axis=0)
    CC.write_oracle(str(oracle0), ca["view_id"][order], np.zeros(len(order), dtype=np.int32), ones_table)
    calib_rows = _calib_render(ctx, sc, views["calib"]["path"], _pairs(const_level), work / "calib_all.csv",
                               policy=policy_path, oracle=oracle0)
    _check_arm_pair_equal(calib_rows, DECIDING, "level", name, "calib")
    _check_arm_pair_equal(calib_rows, "oracle_frustum_level", "frustum_t03", name, "calib (oracle rung 0)")

    calib_psnr: Dict[str, Any] = {}
    for arm in ARM_NAMES:
        psn = [float(r["psnr_vs_full"]) for r in calib_rows if r["arm"] == arm]
        calib_psnr[arm] = {"median": SC.median(psn), "worst": min(psn),
                           "at_calib_db": sum(p >= CALIB_DB for p in psn), "views": len(psn)}

    picks = {"const_rung": const_rung, "const_level": const_level,
             "zone_ring": int(picked_cache["zone_ring"]), "cache_extra_rungs": int(picked_cache["extra_rungs"]),
             "cache_clean": bool(picked_cache["calib_clean"]), "cache_entries": int(np.asarray(cache["keys"]).size),
             "level_family": lvl_family, "level_margin": float(margin)}
    rec = {"scene": name, "policy": str(policy_path), "policy_sha256": sha, "oracle_calib": str(oracle0),
           "calibration": picks, "const_rung": const_rung, "const_level": const_level,
           "calibration_clean": bool(picked_cache["calib_clean"]), "calib_psnr": calib_psnr,
           "all_ones_verified": mask_check["all_ones_ok"],
           "frustum_level_equal_level_calib": True, "parity": parity, "fit": fit,
           "infer_ns_median": ns, "calib_hit_rate": float(picked_cache["calib_hit_rate"]),
           "models": str(models), "cells": C}
    print(f"  policy: {name}: best constant rung {const_rung} (stop {const_level:g}); level {lvl_family} "
          f"(margin {margin:.2f}), zone_ring {picks['zone_ring']}, cache entries {picks['cache_entries']}, "
          f"all-1s ok, parity ok", flush=True)
    return {f"policy_slot_{slot}": rec}


# -- quality (untimed): judged truth, all-1s oracle, 10 arms, exact frustum_level == level check ---------------------

def _screenshot_ids(rows: List[Dict[str, str]], arms: List[str]) -> Dict[str, Dict[str, int]]:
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
    out: List[str] = []
    for control, reference in pairs_:
        ref = {r["view_id"]: float(r["psnr_vs_full"]) for r in rows if r["arm"] == reference}
        for r in rows:
            if r["arm"] == control and not _same_psnr(float(r["psnr_vs_full"]), ref[r["view_id"]]):
                out.append(f"{control} differs from {reference} on view {r['view_id']}")
    return out


def body_quality_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"quality_slot_{slot}": None}
    name = sc["name"]
    views = _require_views(ctx, name)
    pol = _slot_out(ctx, "policy", name)
    policy_path = Path(pol["policy"])
    if fc.sha256_file(policy_path) != pol["policy_sha256"]:
        raise fc.StepFailed(f"{name}: policy file changed since policy stage")
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    res = int(ctx.p["res"])
    C = int(pol["cells"])
    judged = views["judged"]
    pairs = _pairs(pol["const_level"])
    base = _scene_args(ctx, sc) + _cells_args(ctx)

    jt_dir = work / "truth_judged"
    jt_dir.mkdir(parents=True, exist_ok=True)
    ladder_arg = ",".join(f"{v:.9g}" for v in LADDER)
    _run_tool(base + ["--views", judged["path"], "--ladder", ladder_arg, "--truth-out", str(jt_dir),
                      "--truth-cellfeat", "0"], work / "truth_judged.log")
    jt = _load_truth(jt_dir)
    if len(jt["view_id"]) != int(judged["count"]):
        raise fc.StepFailed(f"{name}: {len(jt['view_id'])} judged truth rows, expected {judged['count']}")
    order = np.argsort(jt["view_id"])
    rungs = np.maximum(CC.loosest_rung(jt["psnr"], LEVEL_DB, SLACK_DB), 0).astype(np.int32)
    oracle = work / "oracle_judged.bin"
    ones_table = np.repeat(FLC.all_ones_mask(C), len(order), axis=0)
    CC.write_oracle(str(oracle), jt["view_id"][order], rungs[order], ones_table)

    quality = work / "quality.csv"
    _run_tool(base + ["--views", judged["path"], "--policy", str(policy_path), "--oracle", str(oracle),
                      *_arm_args(pairs), "--quality-out", str(quality), "--bad-level", f"{BAD_LEVEL:.9g}"],
              work / "quality.log")
    rows = _read_rows(quality)
    _check_render_rows(rows, name, int(judged["count"]) * len(pairs), _specs(pol["const_level"]))
    twin_bad = _twin_problems(rows, [(TWIN, BASE), (CONST_TWIN, CONST)])
    if twin_bad:
        raise fc.StepFailed(f"{name}: control pictures differ from baseline: " + "; ".join(twin_bad[:4]))
    _check_arm_pair_equal(rows, DECIDING, "level", name, "judged")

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
             "screenshot_ids": picks, "review_sheet": review_path, "oracle": str(oracle),
             "policy_sha256": pol["policy_sha256"], "frustum_level_equal_level": True}
    print(f"  quality: {name}: {len(rows)} rows; review sheet {review_path or 'none'}", flush=True)
    ctx.metrics[f"quality_rows_{name}"] = float(len(rows))
    return {f"quality_slot_{slot}": out_q}


# -- time -------------------------------------------------------------------------------------------------------------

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
        raise fc.StepFailed(f"{name}: policy file changed since policy stage")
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
        raise Incomplete("INCOMPLETE: power plan changed during timing: " + after["message"])
    return {f"time_slot_{slot}": {"scene": name, "timing_csv": str(timing), "overhead_file": str(overhead),
                                  "frames": len(rows), "order_seed": order_seed, "power_before": before,
                                  "power_after": after}}


# -- summary ----------------------------------------------------------------------------------------------------------

def _pct(x: Any, nd: int = 2) -> str:
    return "n/a" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{float(x):.{nd}f} %"


PART_KEYS = ("decide_ns", "frustum_ns", "emit_ns", "sort_ns", "blend_ns")


def _ratio_stats(rs: Sequence[float]) -> Tuple[float, float, float]:
    if not rs:
        return float("nan"), float("nan"), float("nan")
    lo, hi = STOP.split_bootstrap_ci(list(rs), resamples=int(CFG["timing"]["bootstrap_resamples"]),
                                     seed=int(CFG["timing"]["bootstrap_seed"]),
                                     alpha=float(CFG["timing"]["bootstrap_alpha"]))
    return SC.median(rs), lo, hi


def _gate_row(name: str, median: float, ci_hi: float, psnrs: Sequence[float]) -> Dict[str, Any]:
    m_ok = math.isfinite(median) and median <= GATE_RATIO_MAX
    h_ok = math.isfinite(ci_hi) and ci_hi <= GATE_RATIO_MAX
    return {"unit": name, "median_ratio_vs_const_ok": 1.0 if m_ok else 0.0,
            "ci_upper_vs_const_ok": 1.0 if h_ok else 0.0,
            "all_views_at_level": 1.0 if STOP.all_at_level(psnrs, LEVEL_DB) else 0.0}


def _rung_of_row(r: Dict[str, str], specs: Dict[str, str]) -> int:
    rung = int(float(r.get("rung", -1) or -1))
    if rung >= 0:
        return rung
    level = _spec_level(specs[r["arm"]])
    return LADDER.index(level) if level is not None and level in LADDER else -1


def _scene_numbers(ctx: Context, sc: Dict[str, Any], warm: int) -> Dict[str, Any]:
    name = sc["name"]
    q = _slot_out(ctx, "quality", name)
    t = _slot_out(ctx, "time", name)
    pol = _slot_out(ctx, "policy", name)
    qrows = _read_rows(Path(q["quality_csv"]))
    trows = _read_rows(Path(t["timing_csv"]))
    judged_n = int(ctx.out["views"][name]["judged"]["count"])
    per_view = SC.view_medians(trows, warm_repeats=warm)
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
            gate_rows[arm]["all_views_at_level"] = 0.0
        mine_lost = [float(r["largest_lost_region_share"]) for r in qrows if r["arm"] == arm]
        arms[arm]["lost_median_share"] = SC.median(mine_lost) if mine_lost else float("nan")
        arms[arm]["lost_max_share"] = max(mine_lost) if mine_lost else float("nan")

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
    offline = sum(float(v) for k, v in ctx.out.items() if k.startswith(("elapsed_truth_", "elapsed_policy_")))

    views_ok = all(min(ctx.out["views"][sc["name"]]["smallest_angle_deg"].values()) >= float(CFG["views"]["min_angle_deg"])
                   for sc in scs)
    reorder_ok = all(float(_slot_out(ctx, "truth", sc["name"])["reorder"]["psnr_min"]) >= 60.0 for sc in scs)
    twin_ok = all(n["twin_ok"] for n in numbers)
    power_ok = all(n["power_before"]["ok"] and n["power_after"]["ok"] for n in numbers)
    parity_ok = all(_slot_out(ctx, "policy", sc["name"])["all_ones_verified"]
                    and _slot_out(ctx, "policy", sc["name"])["frustum_level_equal_level_calib"]
                    and _slot_out(ctx, "quality", sc["name"])["frustum_level_equal_level"] for sc in scs)
    validity: Dict[str, Optional[bool]] = {
        "pins and decode hashes equal winner 220's and idea 219's": bool(source.get("pins_match")) and bool(source.get("decode_equal_219_220")),
        "new views at least 2 degrees from every reference view and between sets": views_ok,
        "reorder check (cell order against file order) at 60 dB or more": reorder_ok,
        "base_twin and const_twin: picture equal and time within 1.5 % of their baselines": twin_ok,
        f"const_best at {LEVEL_DB:g} dB or more on every judged view": all(not n["const_under_floor_views"] for n in numbers),
        "all-1s mask policy verified and frustum_level equals level on every calib and judged view": parity_ok,
        "Turbo before and after each timed stage": power_ok,
        "every stage ran (renders, parity, counts, C++ against the flat reference)": all(n["judged_views"] > 0 for n in numbers),
    }
    broken = [k for k, v in validity.items() if v is False]
    deciding_rows = [n["gate_rows"][DECIDING] for n in numbers]
    result = GATE_SPEC.evaluate(deciding_rows)

    report_arms: List[Dict[str, Any]] = []
    notes = {
        "full": "reference picture (stop 0.0001); time reported",
        "base_t03": "reported: winner 220's arm (stop 0.03, no cells); not a criterion",
        "base_twin": "reported control: winner 220's arm again",
        "const_best": "GATED baseline: best constant stop level of the scene (chosen on calib views)",
        "const_twin": "control: best constant again",
        "frustum_t03": "reported: exact 3D cell frustum culling at stop 0.03",
        "level": "judged (reported verdict): per-view stop level from zone cache (model on miss)",
        "frustum_level": "judged, DECIDES: exact 3D cell frustum culling + per-view stop level",
        "frustum_level_model": "reported: as frustum_level with cache switched off",
        "oracle_frustum_level": "reported ceiling: exact cell frustum culling + loosest passing rung",
        "fixed_t05": "reported: fixed stop 0.05 (30 dB best constant of truck)",
        "fixed_t065": "reported: fixed stop 0.065 (30 dB best constant of bonsai)",
        "fixed_t08": "reported: fixed stop 0.08 (30 dB best constant of garden)",
        "fixed_t10": "reported: fixed stop 0.10 (30 dB best constant of stump)",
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
        report_arms.append({"name": arm, "ratio_vs_gated": per, "real_method": arm not in (FULL, "oracle_frustum_level"),
                            "winner": None, "note": notes.get(arm, "")})
    RA.write_reported_arms(ctx.root, gated=CONST, arms=report_arms, written_by="flow",
                           evidence="every arm timed on the same timed views in one run; ratio against const_best")

    lines: List[str] = [f"# Idea 238: winner 232's rule with a {LEVEL_DB:g} dB floor ({ctx.mode} run)", ""]
    lines.append("## Deciding numbers (arm frustum_level, the idea)")
    lines.append("")
    for n in numbers:
        g = n["arms"][DECIDING]
        lines.append(f"- **{n['scene']}**: best constant stop {n['const_level']:g} (rung {n['const_rung']}); "
                     f"frustum_level is {_pct(g['saving_pct'])} faster than it (median per-view ratio "
                     f"{g['median_ratio']:.4f}, 95 % range {g['ci_lo']:.4f} to {g['ci_hi']:.4f}; gate at or below "
                     f"{GATE_RATIO_MAX:g}); {g['counts'][LEVEL_KEY]} of {g['views']} judged views at {LEVEL_DB:g} dB "
                     f"or more (worst {g['worst_db']:.2f} dB)")
    lines.append("")
    lines.append("Validity: " + ", ".join(f"{k} {'yes' if v else ('NO' if v is False else 'not run')}"
                                          for k, v in validity.items()) + ".")
    lines.append("")
    lines.append("## Against the best constant of the 30 dB floor (winner 232's baseline; reported, not a criterion)")
    lines.append("")
    for n in numbers:
        ref = REF30.get(n["scene"], "")
        pv = n["per_view"]
        vals = []
        for k in [k for k in pv if k.endswith("|" + ref)]:
            a_key = k.split("|")[0] + "|" + DECIDING
            if ref and a_key in pv and pv[k] > 0:
                vals.append(pv[a_key] / pv[k])
        if not vals:
            lines.append(f"- {n['scene']}: no 30 dB reference arm timed")
            continue
        med = SC.median(vals)
        n["ratio_vs_ref30"] = med
        r = n["arms"][ref]
        g = n["arms"][DECIDING]
        lines.append(f"- **{n['scene']}**: frustum_level at the {LEVEL_DB:g} dB floor is {_pct((1.0 - med) * 100.0)} faster than "
                     f"{ref} (median per-view ratio {med:.4f}, {len(vals)} views; faster on "
                     f"{sum(1 for v in vals if v < 1.0)}); worst judged view {g['worst_db']:.2f} dB against "
                     f"{r['worst_db']:.2f} dB, median {g['median_db']:.2f} dB against {r['median_db']:.2f} dB")
    lines.append("")
    lines.append("## Judged arms (own verdict each, same function)")
    for arm in JUDGED:
        verdict = GATE_SPEC.evaluate([n["gate_rows"][arm] for n in numbers]).verdict
        lines.append(f"- {arm}: reported verdict {verdict.lower()} (" +
                     "; ".join(f"{n['scene']} {n['arms'][arm]['saving_pct']:.2f} % faster, worst {n['arms'][arm]['worst_db']:.2f} dB"
                               for n in numbers) + ")")
    lines.append("")
    lines.append(f"## Quality given up and memory used (stated, not a criterion beyond the {LEVEL_DB:g} dB floor)")
    lines.append("")
    for n in numbers:
        b = n["arms"][BASE]
        for arm in JUDGED:
            a = n["arms"][arm]
            lines.append(f"- {n['scene']} {arm}: worst view {a['worst_db']:.2f} dB (base_t03 {b['worst_db']:.2f} dB), "
                         f"median view {a['median_db']:.2f} dB (base_t03 {b['median_db']:.2f} dB); policy file "
                         f"{n['policy_bytes'] / 1e6:.2f} MB, cells file {n['cells_bytes'] / 1e6:.2f} MB, level cache "
                         f"{n['cache_entries']} entries = {n['cache_bytes'] / 1e3:.2f} KB")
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
                         f"{LEVEL_DB:g} dB and the arm is at {LEVEL_DB:g} dB or more")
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
        lines += _md_table(["arm", "spec", "time ratio vs const_best", "95 % range", "time ratio vs base_t03",
                            "saving", f"at {LEVEL_DB:g} dB", "worst view dB"], body)
    lines.append("")
    lines.append("## Time by part (ms per frame and share, decide included)")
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
    lines.append("## Offline cost")
    lines.append(f"- truth and policy stages together: {offline / 60.0:.1f} minutes (not in any frame)")
    lines.append("")
    lines.append("## Pictures to read before any result is accepted")
    for n in numbers:
        lines.append(f"- {n['scene']}: review sheet `{n['review_sheet'] or 'none'}`; {len(n['screenshots'])} screenshots")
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
        ctx.metrics[f"median_ratio_frustum_level_{n['scene']}"] = float(n["arms"][DECIDING]["median_ratio"])
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only; the gate is not judged (one scene, few views). Report: " + str(md_path))
    if broken:
        raise Incomplete("INCOMPLETE: validity line(s) broken: " + ", ".join(broken) + f" (see {md_path})")
    return {**Context.decide_gate(result, report=str(md_path), note="arm frustum_level decides; see summary.md"),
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
    _stage("source", body_source, "tool, parent scripts and scene files pinned, decode hashes equal, header checks, "
                                  "arm list, tabular versions, power plan recorded"),
    _stage("views", body_views, "per scene: decode; judged view lists, then calib, then train, clear of reference "
                                "lists and of each other by 2 degrees; contact sheet"),
    *[_stage(f"truth_{nm}", _truth_body(i), f"{nm}: cells file, reorder check, ladder pass on train and calib")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"policy_{nm}", _policy_body(i), f"{nm}: level tree fits, calibration, all-1s policy, parity, calib renders")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"quality_{nm}", _quality_body(i), f"{nm}: judged truth, all-1s oracle, 10 arms untimed, screenshots")
      for i, nm in enumerate(SCENE_NAMES)],
    *[_stage(f"time_{nm}", _time_body(i), f"timed frames of {nm}: seeded shuffled arm order, Turbo before and after")
      for i, nm in enumerate(SCENE_NAMES)],
    _stage("summary", body_summary, "deciding numbers, validity lines, judged verdicts, time by part, memory, "
                                    "reported_arms.json; the GateSpec decision"),
]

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
