"""
Idea 216 (shadow rays with winner 183's learned surface seen from the light's side, TIMED). No full run yet.

Gate option A, chosen by the owner (decision 345, 2026-11-27): the surface arm is faster than plain any-hit shadow rays
on at least 4 of 5 statues (configs/gate.yaml). Wrongly shadowed lit points are reported only.
Decision 347 (owner, after quick numbers were seen): the frame is filled (new views, lights and seeds), the timed unit
is one frame of 3 lights with ONE scoring pass, and the old far camera is a second, reported-only load.
Plan: .ignore/implementation/plan_216_shadow_ray_surface_timed.md.

Stages (the pipeline engine of playground/_shared):
    source    the pins (configs/source_pins.json), the fresh seeds (gated and quick) against the seed lists of ideas
              179, 183, 190, 197 and 204 and the retired seeds, and the power plan (Turbo)
    tool      the tool at its pin, and its self-check (CPU parts)
    views     fresh seeded cameras and lights per statue (a quick run draws from its own seeds); the filled-frame and
              the far-camera views; idea 197's own views and lights for check 2; the angle from each gated light to
              idea 183's training and held eyes
    truth     untimed, CPU: exact any-hit answers of every facing point, per light; the frame must be filled
    verify    untimed, the three checks: (3) GPU masks against the CPU reference scorer; (1) GPU answers of every arm,
              read back per ray, against the CPU walk; (2) the counting build against idea 197's recorded shares
    timing    TIMED: every arm per frame, a fresh arm order every round, GPU queries, a host clock and a finish-to-finish
              wall time; the power plan is read before and after
    profile   TIMED: time by part for one statue, and the scoring on the CPU beside the GPU
    shots     screenshots: every arm on a few views per statue, with a difference picture against the exact answers
    quality   wrong answers of every arm against the exact walk, from the verify stage's read-back counts
    summary   summary.md, summary.json and the gate through ctx.decide_gate

Quick run: two statues, one seed, a few views from the quick seeds; it writes its summary and projection, judges
nothing, and ends INCOMPLETE.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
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
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import shadow_core as S  # noqa: E402

CONFIG_NAME = "timed.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
GATE_TEXT: str = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
GATE_LINE: str = CFG["gate_line"]
TOOL = fc.REPO / CFG["tool"]
TOOL_SRC = fc.REPO / CFG["tool_source"]
SRC183 = CFG["source_183"]
MESHES: List[str] = list(CFG["meshes"])
SEEDS: List[int] = [int(s) for s in CFG["seeds"]]
GN: Dict[str, Any] = CFG["gate_numbers"]
SETS: Dict[str, Dict[str, Any]] = CFG["light_sets"]
LOADS: Dict[str, Dict[str, Any]] = CFG["loads"]
SET_ORDER = ["on_range", "between", "outside"]
GATED_SET = "on_range"
GATED_LOAD = "fill"
FAR_LOAD = "far"
ARMS_TIMED = ["any_hit", "any_hit_b", "surface", "surface_per_light", "surface_static", "best_possible", "stored_mask",
              "shadow_map_1024", "shadow_map_2048", "shadow_map_4096"]
CHECK197: Dict[str, Any] = CFG["check_197"]
NOT_JUDGED = "not judged (quick)"

# The gate: a per-statue count rule (at least 4 of 5 statues), read from configs/timed.json and checked against the
# gate file text. The statue passes when the largest median ratio and the largest upper end over its 3 model seeds are
# both below 1 (surface over any_hit, per frame).
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=int(GN["statues_needed"]), unit="statue",
    criteria=(Criterion("surface_median_ratio_worst_seed", "<", float(GN["median_ratio_max"])),
              Criterion("surface_upper_ratio_worst_seed", "<", float(GN["upper_ratio_max"]))),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=int(GN["statues_total"]),
    baseline="plain any-hit walk through the triangle tree (any_hit), stop at the first hit",
    min_views_full=int(CFG["views_limit"]["full"]["views"]),
    notes="option A (owner, decision 345; unit and load by decision 347): per statue, the median over the frames (3 "
          "lights of the on_range set of one view, filled frame) of time(surface) / time(any_hit), one scoring pass per "
          "frame counted, and the upper end of the 95 % bootstrap range over whole views; the largest of each over the "
          "3 model seeds, both below 1. Wrong shadows are reported only.")


def _gate_text_matches_config() -> None:
    """The gate file, the gate line and the config hold the same numbers and phrase (the gate is fixed before the run)."""
    checks = {
        "at_least": int(GN["statues_needed"]),
        "min_units": int(GN["statues_total"]),
    }
    for key, want in checks.items():
        m = re.search(rf"^{key}:\s*(\d+)\s*$", GATE_TEXT, re.MULTILINE)
        if not m or int(m.group(1)) != want:
            raise SystemExit(f"configs/gate.yaml {key} does not match configs/{CONFIG_NAME} gate_numbers")
    if CFG["gate_quantifier_phrase"] not in GATE_TEXT:
        raise SystemExit("the gate phrase of the config is not in configs/gate.yaml")
    if CFG["gate_quantifier_phrase"] not in GATE_LINE:
        raise SystemExit("the gate phrase of the config is not in its gate line")


_gate_text_matches_config()


def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


# -- commands: every tool command runs with a timeout and a stall check ------------------------------------------------

_CHILD: Dict[str, Any] = {"proc": None}


def _kill_tool() -> None:
    proc = _CHILD.get("proc")
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()


def run_tool(args: List[Any], log: Path, timeout_s: float, stall_s: float, ok_codes: Tuple[int, ...] = (0,)) -> str:
    """Runs the tool with its output in `log`. Exit 3 (battery) and 5 (the GL context cannot run the passes) end
    INCOMPLETE; any other code outside ok_codes is a step failure. A run past its timeout, or whose log stops growing
    for stall_s seconds, is killed (the tool process only)."""
    cmd = [str(TOOL), *[str(a) for a in args]]
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w", encoding="utf-8") as fh:
        fh.write("$ " + " ".join(cmd) + "\n")
        fh.flush()
        proc = subprocess.Popen(cmd, cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT)
    _CHILD["proc"] = proc
    t0 = time.time()
    last_size, last_change = -1, t0
    try:
        while proc.poll() is None:
            now = time.time()
            size = log.stat().st_size
            if size != last_size:
                last_size, last_change = size, now
            if now - t0 > timeout_s:
                _kill_tool()
                raise fc.StepFailed(f"timeout: {log.name} passed its {timeout_s:.0f} s limit (the tool was killed)")
            if now - last_change > stall_s:
                _kill_tool()
                raise fc.StepFailed(f"stall: {log.name} wrote nothing for {stall_s:.0f} s (the tool was killed)")
            time.sleep(0.5)
    finally:
        _CHILD["proc"] = None
    rc = proc.returncode
    text = log.read_text(encoding="utf-8", errors="replace")
    if rc == 3:
        raise Incomplete("the tool reports no AC power; plug in and re-run")
    if rc == 5:
        raise Incomplete("the GL context cannot run the passes (BLOCKED)")
    if rc not in ok_codes:
        raise fc.StepFailed(f"the tool exited {rc} (see {log.name})")
    return text


def guarded(fn: Callable[[Context], Dict[str, Any]], name: str) -> Callable[[Context], Dict[str, Any]]:
    """A ValueError from a pure rule ends the stage as StepFailed; the wall time goes to the summary."""
    def run(ctx: Context) -> Dict[str, Any]:
        t0 = time.perf_counter()
        try:
            out = fn(ctx)
        except ValueError as exc:
            raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
        out[f"seconds_{name}"] = round(time.perf_counter() - t0, 3)
        return out
    return run


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _abs(ctx: Context, rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else ctx.root / rel


def _rows(path: Path) -> List[Dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _stall(ctx: Context) -> float:
    return float(CFG["stall_seconds"][ctx.mode])


def _power(mode: str) -> Dict[str, Any]:
    """The power plan reading, as a record: a timed stage needs Turbo, read before and after (never trusted alone)."""
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _load_module(name: str, rel: str) -> Any:
    """A module of another idea, loaded from its file (read only; its functions are called, nothing is copied)."""
    path = fc.REPO / rel
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise fc.StepFailed(f"cannot load {rel}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_MODULES: Dict[str, Any] = {}


def field_core() -> Any:
    """Idea 179's CPU reference of the field (scripts/field_core.py)."""
    if "fc179" not in _MODULES:
        _MODULES["fc179"] = _load_module("x179_field_core", CFG["field_py"])
    return _MODULES["fc179"]


def cutoff_core() -> Any:
    """Idea 197's count rules (scripts/cutoff_core.py): its shadow CSV reader, per-view sums and saving."""
    if "c197" not in _MODULES:
        _MODULES["c197"] = _load_module("x197_cutoff_core", CHECK197["core_py"])
    return _MODULES["c197"]


# -- inputs (read only) -------------------------------------------------------------------------------------------------

def held_views_csv(mesh: str) -> str:
    return f"{SRC183}/03_tool/views/{mesh}_held.csv"


def train_views_csv(mesh: str) -> str:
    return f"{SRC183}/03_tool/views/{mesh}_train.csv"


def units_file(mesh: str) -> str:
    return f"{SRC183}/04_labels/{mesh}/held_units.bin"


def model_file(mesh: str, seed: int) -> str:
    return f"{SRC183}/06_train/{mesh}/seed{seed}/atlas.x179f.bin"


def stored_file(mesh: str, seed: int) -> str:
    return f"{SRC183}/06_train/{mesh}/seed{seed}/mask.x179m.bin"


def source_pin_names() -> List[str]:
    names = [CFG["mesh_paths"][m] for m in MESHES]
    names += [held_views_csv(m) for m in MESHES] + [train_views_csv(m) for m in MESHES] + [units_file(m) for m in MESHES]
    names += [model_file(m, s) for m in MESHES for s in SEEDS]
    names += [stored_file(m, s) for m in MESHES for s in SEEDS]
    return names + [CFG["field_py"],
                    "playground/179_curved_occlusion_large_meshes/cpp/src/x179_field.hpp",
                    "playground/182_gpu_tracer_remeasure/cpp/src/x149_gl.hpp",
                    "playground/182_gpu_tracer_remeasure/cpp/src/x149_gl.cpp",
                    "playground/182_gpu_tracer_remeasure/cpp/src/x182_layout.hpp",
                    "playground/182_gpu_tracer_remeasure/cpp/src/x182_rebuild.hpp",
                    CHECK197["record"], CHECK197["core_py"]]


_PIN_FILE = IDEA / "configs" / "source_pins.json"
_PIN_VALUES: Dict[str, str] = json.loads(_PIN_FILE.read_text(encoding="utf-8"))
SRC_PINS: Dict[str, str] = {name: str(_PIN_VALUES.get(name, "")) for name in source_pin_names()}


def _unpinned() -> List[str]:
    out = [name for name, sha in SRC_PINS.items() if not sha]
    for key in ("tool_sha256", "tool_source_sha256"):
        if not CFG[key]:
            out.append(key)
    return out


def read_views_csv(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """eyes, targets, ups (V, 3) and fovy (V,) of a views file (index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy)."""
    rows = [ln.split(",") for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln and ln[0] not in "#i"]
    a = np.asarray([[float(x) for x in r[:11]] for r in rows], np.float64)
    return a[:, 1:4], a[:, 4:7], a[:, 7:10], a[:, 10]


def _view_data_lines(path: Path) -> List[str]:
    return [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip() and ln[0] not in "#i"]


def _seed_check() -> Dict[str, Any]:
    """The fresh view and light seeds, the gated ones and the quick run's own, against the seed lists of the ideas
    named in the config and against the retired seeds (the first version's, which a quick run has read)."""
    used: set = {int(x) for x in CFG["retired_seeds"]["values"]}
    read: List[str] = []
    for rel in CFG["seed_check"]["files"]:
        path = fc.REPO / rel
        if not path.is_file():
            raise fc.StepFailed(f"seed check: {rel} is missing, so the fresh seeds cannot be checked against it")
        used |= S.seeds_in_text(path.read_text(encoding="utf-8", errors="replace"))
        read.append(rel)
    ours = S.run_seed_table(int(CFG["fresh_views"]["seed"]), int(CFG["light_directions_seed"]), len(MESHES), len(SET_ORDER),
                            int(CFG["fresh_views"]["quick_seed_offset"]))
    problems = S.fresh_seed_problems(ours, used)
    if problems:
        raise fc.StepFailed("the fresh seeds are not fresh: " + "; ".join(problems[:6]))
    return {"files_read": read, "numbers_seen": len(used), "fresh_seeds": ours}


def _seed_offset(ctx: Context) -> int:
    """A quick run draws its views and lights from its own seeds, never from the gated ones."""
    return 0 if ctx.mode == "full" else int(CFG["fresh_views"]["quick_seed_offset"])


# -- tool arguments -------------------------------------------------------------------------------------------------------

def _tree(ctx: Context, mesh: str) -> str:
    """The tree cache of a statue in this run's folder: the tool builds the tree (the engine's bucket-4 builder through
    idea 182's code) on its first call and reads it back on the later ones."""
    d = ctx.root / "trees"
    d.mkdir(parents=True, exist_ok=True)
    return (d / f"{mesh}.x182tree").as_posix()


def _scene_args(ctx: Context, mesh: str, tree: bool = True) -> List[Any]:
    args: List[Any] = ["--mesh", fc.REPO / CFG["mesh_paths"][mesh], "--threads", int(CFG["threads"]),
                       "--eps", CFG["shadow"]["epsilon_rel"]]
    if tree:
        args += ["--tree-cache", _tree(ctx, mesh)]
    return args


def _model_args(ctx: Context, mesh: str, stored: bool, seeds: Optional[List[int]] = None) -> List[Any]:
    seeds = list(ctx.p["seeds"]) if seeds is None else seeds
    args: List[Any] = ["--fields", ",".join(str(fc.REPO / model_file(mesh, s)) for s in seeds),
                       "--labels", ",".join(str(s) for s in seeds)]
    if stored:
        args += ["--stored", ",".join(str(fc.REPO / stored_file(mesh, s)) for s in seeds)]
    return args


def _size() -> str:
    return f"{CFG['timed']['size'][0]}x{CFG['timed']['size'][1]}"


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        bad = _unpinned()
        if bad:
            raise Incomplete(f"INCOMPLETE: the run is not set up: {len(bad)} pin(s) empty, for example " + "; ".join(bad[:5]))
        for rel, want in SRC_PINS.items():
            if not (fc.REPO / rel).is_file():
                raise fc.StepFailed(f"pinned input is missing: {rel}")
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"pinned input changed: {rel}")
        for mesh in ctx.p["meshes"]:
            if not (fc.REPO / CFG["mesh_paths"][mesh]).is_file():
                raise fc.StepFailed(f"mesh {mesh} is missing: {CFG['mesh_paths'][mesh]}")
        seeds = _seed_check()
        power = _power(ctx.mode)
        if not power["ok"]:
            raise Incomplete("BLOCKED: power plan: " + power["message"] + " (the timed stages need Turbo)")
        return {"source": {"meshes": ctx.p["meshes"], "seeds": ctx.p["seeds"], "pins_checked": len(SRC_PINS),
                           "seed_check": seeds, "power": power}}
    return Stage("source", guarded(fn, "source"),
                 "the pins (meshes, idea 183's views, units, fields and stored masks, idea 179, 182 and 197 sources), "
                 "the fresh seeds against earlier ideas' seed lists and the retired seeds, the power plan")


def tool_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/{CONFIG_NAME} tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        if fc.sha256_file(TOOL_SRC) != CFG["tool_source_sha256"]:
            raise fc.StepFailed(f"{CFG['tool_source']} changed from its pin")
        log = ctx.stage_dir / "self_check.log"
        text = run_tool(["--mode", "self-check"], log, limit("tool"), _stall(ctx))
        if "self-check OK (failures=0)" not in text:
            raise fc.StepFailed(f"the tool's self-check did not pass (see {_rel(ctx, log)})")
        return {"tool": {"self_check_log": _rel(ctx, log)}}
    return Stage("tool", guarded(fn, "tool"), "the tool at its pin, and its self-check (failures=0)")


def _angle_line(angles: np.ndarray) -> Dict[str, Any]:
    ok = angles[np.isfinite(angles)]
    return {"lights": int(angles.size), "lights_with_an_eye_on_their_shell": int(ok.size),
            "smallest_deg": float(ok.min()) if ok.size else None, "median_deg": float(np.median(ok)) if ok.size else None}


def views_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        FC = field_core()
        out_dir = ctx.stage_dir
        fv = CFG["fresh_views"]
        n_views = int(ctx.p["views"])
        up = np.asarray(fv["up"], np.float64)
        off = _seed_offset(ctx)
        cam_dist = float(fv["camera_distance_radii"])
        gl_ = LOADS[GATED_LOAD]
        items: Dict[str, Any] = {}
        for mesh in ctx.p["meshes"]:
            mi = MESHES.index(mesh)  # the seed of a statue does not depend on which statues a run holds
            model = FC.read_field(fc.REPO / model_file(mesh, SEEDS[0]))
            centre = np.asarray(model.centre, np.float64)
            radius = float(model.radius)
            held_eyes, _, _, _ = read_views_csv(fc.REPO / held_views_csv(mesh))
            train_eyes, _, _, _ = read_views_csv(fc.REPO / train_views_csv(mesh))
            held_dirs = S.unit(held_eyes - centre[None, :])
            cam_dirs = S.split_fresh_views(n_views, int(fv["seed"]) + off + mi, held_dirs, float(fv["min_angle_deg"]))
            eyes = centre[None, :] + radius * cam_dist * cam_dirs
            targets = np.repeat(centre[None, :], n_views, axis=0)
            view_files: Dict[str, str] = {}
            fovy: Dict[str, float] = {FAR_LOAD: float(LOADS[FAR_LOAD]["fovy_deg"])}
            far_csv = out_dir / f"views_{FAR_LOAD}_{mesh}.csv"
            far_csv.write_text(S.view_csv_text(eyes, targets, up, fovy[FAR_LOAD]), encoding="utf-8")
            view_files[FAR_LOAD] = _rel(ctx, far_csv)
            # Lights: every light has its own direction; one light per distance of the set and view (view-major rows).
            light_rows: List[Tuple[int, str, int, np.ndarray, float, str]] = []
            for si, set_name in enumerate(SET_ORDER):
                dists = [float(x) for x in SETS[set_name]["distances_radii"]]
                ldirs = S.split_fresh_directions(n_views * len(dists), int(CFG["light_directions_seed"]) + off + 100 * si + mi)
                pos = S.light_positions(centre, radius, dists, ldirs)
                for k, p in enumerate(pos):
                    view = k // len(dists)
                    dist_r = dists[k % len(dists)]
                    cls = S.range_class(dist_r, float(CFG["trained_range_radii"][0]), float(CFG["trained_range_radii"][1]),
                                        [float(x) for x in SETS["on_range"]["distances_radii"]])
                    if cls != set_name:
                        raise ValueError(f"a light of set {set_name} at {dist_r} radii reads as {cls}")
                    light_rows.append((view, set_name, k % len(dists), p, dist_r, cls))
            # Put the rows in view-major order: view, then set (SET_ORDER), then light. One set of one view is one frame.
            light_rows.sort(key=lambda r: (r[0], SET_ORDER.index(r[1]), r[2]))
            lights_csv = out_dir / f"lights_{mesh}.csv"
            with lights_csv.open("w", encoding="utf-8", newline="") as fh:
                fh.write("view,set,light,px,py,pz,distance_radii,range_class\n")
                for view, set_name, li, p, dist_r, cls in light_rows:
                    fh.write(f"{view},{set_name},{li},{p[0]:.9g},{p[1]:.9g},{p[2]:.9g},{dist_r:g},{cls}\n")
            # The gated load's zoom, fitted per statue from a pilot count (untimed, CPU, ray counts only): the sphere
            # fitted to the frame first, then the zoom that brings the median rays per gated light to the target.
            # A zoom above 1 crops the picture, so the count is taken again at the fitted zoom and the zoom is fitted
            # once more from it (fit_passes counts at most).
            def count_at(fill_value: float, tag: str) -> Tuple[float, float]:
                csv_path = out_dir / f"views_{tag}_{mesh}.csv"
                csv_path.write_text(S.view_csv_text(eyes, targets, up, S.fitted_fovy_deg(cam_dist, fill_value)), encoding="utf-8")
                count_dir = out_dir / f"{tag}_{mesh}"
                run_tool(["--mode", "truth", *_scene_args(ctx, mesh), "--views", csv_path, "--lights", lights_csv,
                          "--sets", GATED_SET, "--size", _size(), "--out", count_dir],
                         count_dir / "truth.log", limit("truth"), _stall(ctx))
                rows = _rows(count_dir / "truth.csv")
                if not rows:
                    raise fc.StepFailed(f"{mesh}: the ray count at zoom {fill_value:.3f} wrote no row")
                rays = float(np.median([float(r["rays"]) for r in rows]))
                pixels = float(np.median([float(h) for h in {r["view"]: r["hit_pixels"] for r in rows}.values()]))
                return rays, pixels

            pilot_fill = float(gl_["pilot_fill"])
            target = float(gl_["target_median_rays_per_light"])
            pilot_rays, pilot_hits = count_at(pilot_fill, "pilot")
            if not pilot_rays > 0.0:
                raise fc.StepFailed(f"{mesh}: the pilot count found no facing ray (see pilot_{mesh}/truth.log)")
            fill, fill_rays = pilot_fill, pilot_rays
            fits: List[Dict[str, float]] = [{"fill": fill, "median_rays_per_gated_light": fill_rays}]
            for n_fit in range(1, int(gl_["fit_passes"])):
                if fill_rays >= target or fill >= float(gl_["max_fill"]):
                    break
                nxt = S.fitted_fill(fill_rays, fill, target, max(fill, float(gl_["min_fill"])), float(gl_["max_fill"]))
                if nxt <= fill * 1.005:
                    break
                fill = nxt
                fill_rays, _pixels = count_at(fill, f"fit{n_fit}")
                fits.append({"fill": fill, "median_rays_per_gated_light": fill_rays})
            fill = max(fill, float(gl_["min_fill"]))
            fovy[GATED_LOAD] = S.fitted_fovy_deg(cam_dist, fill)
            fill_csv = out_dir / f"views_{GATED_LOAD}_{mesh}.csv"
            fill_csv.write_text(S.view_csv_text(eyes, targets, up, fovy[GATED_LOAD]), encoding="utf-8")
            view_files[GATED_LOAD] = _rel(ctx, fill_csv)
            zoom = {"fill": fill, "pilot_fill": pilot_fill, "pilot_median_rays_per_gated_light": pilot_rays,
                    "pilot_median_hit_pixels": pilot_hits, "counted_median_rays_per_gated_light": fill_rays, "fits": fits,
                    "frame_height_share_of_sphere_pct": 100.0 / fill, "at_max_fill": bool(fill >= float(gl_["max_fill"]))}
            # Reported: how near each gated light is to an eye idea 183 trained or held on the same distance shell.
            gated = np.asarray([r[3] for r in light_rows if r[1] == GATED_SET], np.float64)
            tol = float(CFG["shell_angles"]["relative_distance_tolerance"])
            angles = {"training_eyes": _angle_line(S.shell_angles(gated, train_eyes, centre, radius, tol)),
                      "held_eyes": _angle_line(S.shell_angles(gated, held_eyes, centre, radius, tol))}
            # Check 2 runs on idea 197's own views and lights: idea 183's held views, lights at the eyes of other views.
            held_lines = _view_data_lines(fc.REPO / held_views_csv(mesh))
            n197 = int(ctx.p["views_197"]) if ctx.p["views_197"] is not None else len(held_lines)
            views197 = out_dir / f"views197_{mesh}.csv"
            views197.write_text("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n" + "\n".join(held_lines[:n197]) + "\n", encoding="utf-8")
            lights197 = out_dir / f"lights197_{mesh}.csv"
            at_eye = S.at_eye_light_lines(held_lines, [int(o) for o in ctx.p["offsets_197"]], n197)
            lights197.write_text("view,set,light,px,py,pz,distance_radii,range_class\n" + "\n".join(at_eye) + "\n", encoding="utf-8")
            counts = {s: sum(1 for r in light_rows if r[1] == s) for s in SET_ORDER}
            items[mesh] = {"views_csv": view_files[GATED_LOAD], "views_far_csv": view_files[FAR_LOAD],
                           "fovy_deg": fovy, "zoom": zoom, "lights_csv": _rel(ctx, lights_csv), "views": n_views,
                           "lights_per_view": len(light_rows) // n_views, "frames_per_view": len(SET_ORDER),
                           "lights_by_set": counts, "seed_offset": off,
                           "views197_csv": _rel(ctx, views197), "lights197_csv": _rel(ctx, lights197), "views197": n197,
                           "centre": centre.tolist(), "radius": radius, "gated_light_angles": angles,
                           "closest_held_angle_deg": float(np.min(S.min_angle_deg(cam_dirs, held_dirs)))}
            print(f"  {mesh}: {n_views} fresh views (fill load: zoom {fill:.3f}, counted median {fill_rays:.0f} rays per gated "
                  f"light after {len(fits)} count(s), pilot {pilot_rays:.0f}; "
                  f"{fovy[GATED_LOAD]:.2f} deg; far load {fovy[FAR_LOAD]:.0f} deg), "
                  f"{len(light_rows)} lights; nearest training eye on a gated light's shell "
                  f"{angles['training_eyes']['smallest_deg']} deg; check 2 on {n197} held views", flush=True)
        return {"views": {"items": items}}
    return Stage("views", guarded(fn, "views"),
                 "fresh seeded cameras and lights per statue (two camera loads; on_range, between, outside); idea 197's views and lights")


def truth_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        items: Dict[str, Any] = {}
        need = float(LOADS[GATED_LOAD]["min_median_rays_per_light"])
        for mesh in ctx.p["meshes"]:
            v = ctx.out["views"]["items"][mesh]
            d = ctx.stage_dir / mesh
            d.mkdir(parents=True, exist_ok=True)
            text = run_tool(["--mode", "truth", *_scene_args(ctx, mesh), "--views", _abs(ctx, v["views_csv"]),
                             "--lights", _abs(ctx, v["lights_csv"]), "--size", _size(), "--out", d],
                            d / "truth.log", limit("truth"), _stall(ctx))
            m = re.search(r"truth: points=(\d+) facing=(\d+) lights=(\d+) cells=(\d+)", text)
            if m is None or int(m.group(2)) == 0:
                raise fc.StepFailed(f"{mesh}: the truth pass found no facing point (see truth.log)")
            truth_rows = _rows(d / "truth.csv")
            gated_rays = [float(r["rays"]) for r in truth_rows if r["set"] == GATED_SET]
            median_rays = float(np.median(gated_rays)) if gated_rays else 0.0
            hits = [float(h) for h in {r["view"]: r["hit_pixels"] for r in truth_rows}.values()]
            zoom = v["zoom"]
            # How much of the statue's picture the zoom cut off (median view), from the pilot's uncropped picture.
            crop = S.crop_share_pct(float(zoom["pilot_median_hit_pixels"]), float(zoom["pilot_fill"]),
                                    float(np.median(hits)) if hits else 0.0, float(zoom["fill"]))
            items[mesh] = {"truth_csv": _rel(ctx, d / "truth.csv"), "truth_counts": _rel(ctx, d / "truth_counts.i32"),
                           "points": int(m.group(1)), "facing": int(m.group(2)), "cells": int(m.group(4)),
                           "median_rays_per_gated_light": median_rays, "frame_filled": median_rays >= need,
                           "zoom": float(zoom["fill"]), "picture_cut_off_pct": crop}
            print(f"  {mesh}: {m.group(1)} visible points, {m.group(2)} facing rays over {m.group(3)} lights; zoom "
                  f"{float(zoom['fill']):.3f}, median {median_rays:.0f} rays per gated light (the floor is {need:.0f}), "
                  f"{'n/a' if crop is None else format(crop, '.1f')} % of the statue's picture cut off", flush=True)
            # Decision 347 A: the frame must be filled. Checked here, untimed, before anything is timed.
            if ctx.mode == "full" and median_rays < need:
                raise Incomplete(f"INCOMPLETE: {mesh}: the frame is not filled: a gated light has a median of {median_rays:.0f} "
                                 f"shadow rays at zoom {float(zoom['fill']):.3f}, the floor is {need:.0f}; raise "
                                 f"loads.fill.target_median_rays_per_light or max_fill in configs/{CONFIG_NAME} (nothing was timed)")
        return {"truth": {"items": items}}
    return Stage("truth", guarded(fn, "truth"),
                 "exact any-hit answers of every facing point and light (untimed, CPU walk); the frame must be filled")


def _read_lights(path: Path) -> Tuple[np.ndarray, List[str]]:
    rows = _rows(path)
    pos = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    return pos, [r["set"] for r in rows]


def _mask_reference(mesh: str, seed: int, lights_csv: Path, masks_file: Path) -> Dict[str, Any]:
    """Check 3 against idea 179's Python formulas (FieldModel.scores_for, tau, the shell rule), in batches.

    The reference scores the table the RUN TIME reads: the normalised centroids in float32 and the cosines and sines
    rounded to half floats, as the tool's table and its scalar CPU mirror (idea 179's own model check compares the GPU
    with that mirror, and applies its 0.001 band to that score). The band is applied to this score, on both sides the
    same quantity. The exact table (float64 cosines) is scored beside it and only reported: how far the two scores
    lie apart at most, and how many cells they decide differently. The offenders of a failed check are named."""
    FC = field_core()
    model = FC.read_field(fc.REPO / model_file(mesh, seed))
    units = np.fromfile(fc.REPO / units_file(mesh), FC.UNIT_DTYPE)
    centroids = units["centroid"].astype(np.float64)
    if model.units != len(units) or FC.units_hash(centroids) != model.units_crc:
        raise fc.StepFailed(f"{mesh} seed {seed}: the field was not trained on idea 183's held units")
    # x~ as the tool makes it: float32 centroids, centre and radius, float32 arithmetic.
    xn = ((units["centroid"].astype(np.float32) - np.asarray(model.centre, np.float32)[None, :])
          / np.float32(model.radius)).astype(np.float64)
    cos_a, sin_a = FC.unit_table(xn, model.rff)
    cos_h, sin_h = S.half_table(cos_a, sin_a)
    pos, _sets = _read_lights(lights_csv)
    cells = len(units)
    words = (cells + S.WORD_BITS - 1) // S.WORD_BITS
    gpu = np.fromfile(masks_file, "<u4")
    if gpu.size != len(pos) * words:
        raise fc.StepFailed(f"{mesh} seed {seed}: masks.u32 holds {gpu.size} words, expected {len(pos) * words}")
    gpu = gpu.reshape(len(pos), words)
    total: Dict[str, Any] = {"differ": 0, "hard": 0, "in_band": 0, "half_vs_exact_max": 0.0,
                             "cells_the_exact_table_decides_otherwise": 0, "offenders": []}
    tol = float(CFG["mask_check"]["score_tolerance"])
    tau = float(model.tau)
    for lo in range(0, len(pos), 32):
        batch = pos[lo:lo + 32]
        f = np.asarray(model.scores_for(batch, xn, cos_h, sin_h), np.float64)        # the run time's table
        f_exact = np.asarray(model.scores_for(batch, xn, cos_a, sin_a), np.float64)  # reported only
        _omega, rho = FC.view_terms(batch, model.centre, model.radius)
        outside = np.asarray([not FC.inside_shells(float(r), model.rho_min, model.rho_max) for r in rho])
        kept = np.stack([S.unpack_mask_bits(gpu[lo + i], cells) for i in range(len(batch))])
        part = S.mask_reference_check(f, tau, kept, outside, tol)
        for key in ("differ", "hard", "in_band"):
            total[key] += part[key]
        inside = ~outside
        if np.any(inside):
            total["half_vs_exact_max"] = max(total["half_vs_exact_max"], float(np.max(np.abs(f[inside] - f_exact[inside]))))
            total["cells_the_exact_table_decides_otherwise"] += int(np.count_nonzero((f[inside] >= tau) != (f_exact[inside] >= tau)))
        for o in S.mask_offenders(f, tau, kept, outside, tol):
            li = lo + o["light"]
            o.update({"light": li, "threshold": tau, "score_exact_table": float(f_exact[li - lo, o["cell"]]),
                      "light_rho": float(rho[li - lo]), "light_distance_radii": float(np.exp(rho[li - lo])),
                      "shell_rho_min": float(model.rho_min), "shell_rho_max": float(model.rho_max)})
            total["offenders"].append(o)
    total["offenders"] = total["offenders"][:8]
    return total


def _check_197(ctx: Context, mesh: str, count_dir: Path, views_n: int) -> Dict[str, Any]:
    """Check 2: this tool's skipped-test share on idea 197's views and lights (the lowest of the model seeds of the
    median over views, by idea 197's own functions) against idea 197's record."""
    C = cutoff_core()
    per_seed: Dict[str, float] = {}
    for seed in ctx.p["seeds"]:
        rows = C.read_shadow_csv(str(count_dir / f"seed{seed}" / "count.csv"))
        base = C.shadow_per_view(rows, C.SHADOW_BASE, views_n, kind=C.LIGHT_KIND_POINT)
        arm = C.shadow_per_view(rows, f"{C.SHADOW_LEARNED_PREFIX}seed{seed}", views_n, kind=C.LIGHT_KIND_POINT)
        per_seed[str(seed)] = float(C.median_pct(C.saving_percent(base, arm)))
    ours = float(C.mesh_cutoff_saving(list(per_seed.values())))
    out: Dict[str, Any] = {"per_seed_saving_pct": per_seed, "saving_pct_lowest_seed": ours, "views": views_n}
    if ctx.mode != "full":
        out["compared"] = False
        out["note"] = "quick run: fewer views and seeds than idea 197's record; reported, not compared"
        return out
    rec: Any = json.loads((fc.REPO / CHECK197["record"]).read_text(encoding="utf-8"))
    for key in CHECK197["record_keys"]:
        rec = rec[key]
    out.update(S.share_difference(ours, float(rec[mesh]), float(CHECK197["tolerance_points"])))
    out["compared"] = True
    return out


def verify_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        report: Dict[str, Any] = {}
        for mesh in ctx.p["meshes"]:
            d = ctx.stage_dir / mesh
            d.mkdir(parents=True, exist_ok=True)
            v = ctx.out["views"]["items"][mesh]
            views = _abs(ctx, v["views_csv"])
            lights = _abs(ctx, v["lights_csv"])
            # Check 3: the GPU masks against the CPU reference scorers (the tool's scalar one, then idea 179's Python).
            text = run_tool(["--mode", "mask", *_scene_args(ctx, mesh, tree=False), "--lights", lights,
                             *_model_args(ctx, mesh, stored=False), "--mask-tol", CFG["mask_check"]["score_tolerance"],
                             "--out", d / "mask"], d / "mask.log", limit("verify"), _stall(ctx))
            mask_rows: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                m = re.search(rf"mask\[{seed}\]: lights=(\d+) cells=(\d+) differ=(\d+) hard=(\d+) outside=(\d+) vertex_differ=(\d+)", text)
                if m is None:
                    raise fc.StepFailed(f"{mesh} seed {seed}: the mask pass printed no result line")
                ref = _mask_reference(mesh, seed, lights, d / "mask" / f"seed{seed}" / "masks.u32")
                mask_rows[str(seed)] = {"lights": int(m.group(1)), "cells": int(m.group(2)),
                                        "tool_differ_near_threshold": int(m.group(3)) - int(m.group(4)),
                                        "tool_hard": int(m.group(4)), "outside_lights": int(m.group(5)),
                                        "vertex_pass_differs_from_compute_pass_cells": int(m.group(6)),
                                        "reference_differ_near_threshold": ref["differ"] - ref["hard"],
                                        "reference_hard": ref["hard"],
                                        "cells_inside_the_band": ref["in_band"],
                                        "band": float(CFG["mask_check"]["score_tolerance"]),
                                        "half_vs_exact_max": ref["half_vs_exact_max"],
                                        "cells_the_exact_table_decides_otherwise": ref["cells_the_exact_table_decides_otherwise"]}
                print(f"  {mesh} seed {seed}: mask check on the half-float table: {ref['in_band']} cells inside the band of "
                      f"{CFG['mask_check']['score_tolerance']:g}, {ref['differ'] - ref['hard']} of them decided otherwise by the GPU, "
                      f"{ref['hard']} outside the band (must be 0); the exact table differs by at most "
                      f"{ref['half_vs_exact_max']:.2e} and decides {ref['cells_the_exact_table_decides_otherwise']} cells otherwise "
                      "(reported only)", flush=True)
                if int(m.group(4)) != 0 or ref["hard"] != 0:
                    (d / f"mask_offenders_seed{seed}.json").write_text(json.dumps(ref["offenders"], indent=1), encoding="utf-8")
                    for o in ref["offenders"]:
                        print(f"    offender: light row {o['light']} ({o['light_distance_radii']:.4f} radii, rho {o['light_rho']:.5f}, "
                              f"shells {o['shell_rho_min']:.5f} to {o['shell_rho_max']:.5f}, outside {o['outside_shells']}), cell "
                              f"{o['cell']}: score on the half table {o['score']:.7f}, on the exact table {o['score_exact_table']:.7f}, "
                              f"threshold {o['threshold']:.7f}, tool kept {o['tool_kept']}", flush=True)
                    raise fc.StepFailed(f"{mesh} seed {seed}: the GPU cell mask differs from the CPU reference outside the "
                                        f"band (tool {m.group(4)} cells, Python reference on the half table {ref['hard']} cells; "
                                        f"see mask_offenders_seed{seed}.json)")
            # Check 1: the GPU answers of every arm, read back per ray, against the tool's CPU walk.
            text = run_tool(["--mode", "verify", *_scene_args(ctx, mesh), "--views", views, "--lights", lights,
                             *_model_args(ctx, mesh, stored=True), "--size", _size(), "--score-pass", CFG["timed"]["score_pass"],
                             "--bias", CFG["shadow"]["shadow_map"]["bias"], "--out", d / "verify"],
                            d / "verify.log", limit("verify"), _stall(ctx))
            m = re.search(r"verify: rays=(\d+) mismatches=(\d+)", text)
            if m is None or int(m.group(2)) != 0 or int(m.group(1)) == 0:
                raise fc.StepFailed(f"{mesh}: GPU answers differ from the CPU walk ({m.group(0) if m else 'no result line'})")
            sd = re.search(r"verify: scored_in_step_differs=(\d+)", text)
            truth_rows = _rows(_abs(ctx, ctx.out["truth"]["items"][mesh]["truth_csv"]))
            verify_files: Dict[str, str] = {}
            for seed in ctx.p["seeds"]:
                vf = d / "verify" / f"seed{seed}" / "verify.csv"
                bad = S.truth_disagreements(truth_rows, _rows(vf))
                if bad:
                    raise fc.StepFailed(f"{mesh} seed {seed}: the truth pass and the verify pass disagree: " + "; ".join(bad[:4]))
                verify_files[str(seed)] = _rel(ctx, vf)
            # Check 2: the counting build on idea 197's own views and lights.
            c = CHECK197 if ctx.mode == "full" else {**CHECK197, **CHECK197["quick"]}
            text = run_tool(["--mode", "count", *_scene_args(ctx, mesh), "--views", _abs(ctx, v["views197_csv"]),
                             "--lights", _abs(ctx, v["lights197_csv"]), *_model_args(ctx, mesh, stored=False),
                             "--size", f"{int(c['res'])}x{int(c['res'])}", "--fov-scale", CHECK197["fov_scale"],
                             "--out", d / "count"], d / "count.log", limit("verify"), _stall(ctx))
            cm = re.search(r"count: rays=(\d+) count_diff_rays=(\d+)", text)
            am = re.search(r"count: answer_diff_rays=(\d+)", text)
            if cm is None or am is None:
                raise fc.StepFailed(f"{mesh}: the counting pass printed no result line")
            if int(am.group(1)) != 0:
                raise fc.StepFailed(f"{mesh}: the counting build's answers differ from the CPU walk on {am.group(1)} rays")
            share = _check_197(ctx, mesh, d / "count", int(v["views197"]))
            share["rays"] = int(cm.group(1))
            share["rays_with_other_test_counts_than_the_cpu_walk"] = int(cm.group(2))
            (d / "check_197.json").write_text(json.dumps(share, indent=1), encoding="utf-8")
            if share.get("compared") and not share["within"]:
                raise fc.StepFailed(f"{mesh}: check 2: this tool skips {share['ours_pct']:.2f} % of the weighted tests on idea "
                                    f"197's lights, idea 197 recorded {share['record_pct']:.2f} % (difference "
                                    f"{share['difference_points']:+.2f} points, limit {CHECK197['tolerance_points']:g})")
            report[mesh] = {"any_hit_rays_checked": int(m.group(1)), "mismatches": 0, "masks": mask_rows,
                            "cells_scored_in_a_step_unlike_scored_once": int(sd.group(1)) if sd else None,
                            "verify_csv": verify_files, "check_197": share}
            line = (f"record {share['record_pct']:.2f} %, difference {share['difference_points']:+.2f} points"
                    if share.get("compared") else "not compared (quick)")
            print(f"  {mesh}: GPU answers equal the CPU walk ({m.group(1)} rays); masks equal the CPU reference; idea 197's "
                  f"lights: {share['saving_pct_lowest_seed']:.2f} % of weighted tests skipped, {line}", flush=True)
        return {"verify": report}
    return Stage("verify", guarded(fn, "verify"),
                 "the three checks before any timing: masks, per-ray answers of every arm, idea 197's shares")


def _timed_power(ctx: Context, when: str) -> Dict[str, Any]:
    power = _power(ctx.mode)
    if not power["ok"]:
        if when == "before":
            raise Incomplete("BLOCKED: power plan: " + power["message"] + " (the timed stage needs Turbo)")
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + power["message"])
    return power


def _check_renderer(text: str, where: str) -> str:
    name = S.renderer_of(text)
    if name is None or CFG["renderer_must_contain"] not in name:
        raise Incomplete(f"INCOMPLETE: {where} ran on '{name}', the gate needs a renderer with '{CFG['renderer_must_contain']}'")
    return name


def _score_pass_of(text: str) -> str:
    m = re.search(r"^score_pass:\s*(\w+)", text, re.MULTILINE)
    return m.group(1) if m else "unknown"


def _time_args(ctx: Context, mesh: str, views_rel: str, seeds: List[int], out: Path) -> List[Any]:
    v = ctx.out["views"]["items"][mesh]
    t = CFG["timed"]
    return ["--mode", "time", *_scene_args(ctx, mesh), "--views", _abs(ctx, views_rel),
            "--lights", _abs(ctx, v["lights_csv"]), *_model_args(ctx, mesh, stored=True, seeds=seeds),
            "--sets", ",".join(SET_ORDER), "--size", _size(), "--warmup", ctx.p["warmup"],
            "--repeats", ctx.p["repeats"], "--order-seed", t["order_seed"], "--score-pass", t["score_pass"],
            "--bias", CFG["shadow"]["shadow_map"]["bias"], "--out", out]


def timing_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        before = _timed_power(ctx, "before")
        out: Dict[str, Any] = {}
        seconds = 0.0
        renderer, score_pass = "", ""
        seeds = [int(s) for s in ctx.p["seeds"]]
        for mesh in ctx.p["meshes"]:
            v = ctx.out["views"]["items"][mesh]
            d = ctx.stage_dir / mesh
            # The gated load (the filled frame), every model seed; then the far camera, reported, the first seed only.
            for load, views_rel, load_seeds in ((GATED_LOAD, v["views_csv"], seeds), (FAR_LOAD, v["views_far_csv"], seeds[:1])):
                ld = d / load
                ld.mkdir(parents=True, exist_ok=True)
                t0 = time.perf_counter()
                text = run_tool(_time_args(ctx, mesh, views_rel, load_seeds, ld), ld / "time.log", limit("timing"), _stall(ctx))
                seconds += time.perf_counter() - t0
                renderer = _check_renderer(text, f"the timing of {mesh} ({load} load)")
                score_pass = _score_pass_of(text)
                for seed in load_seeds:
                    tc = ld / f"seed{seed}" / "time.csv"
                    if not tc.is_file():
                        raise fc.StepFailed(f"{mesh} seed {seed}: the tool wrote no time.csv for the {load} load")
                    out.setdefault(f"{mesh}|{seed}", {})["time_csv" if load == GATED_LOAD else "far_time_csv"] = _rel(ctx, tc)
        after = _timed_power(ctx, "after")
        return {"timing": {"items": out, "seconds": round(seconds, 1), "renderer": renderer, "score_pass": score_pass,
                           "power_before": before, "power_after": after}}
    return Stage("timing", guarded(fn, "timing"),
                 "TIMED: every arm per frame of 3 lights (filled frame; far camera on one seed), a fresh arm order every "
                 "round, GPU queries, host clock and wall time; power plan before and after")


def profile_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        mesh = ctx.p["meshes"][0]
        v = ctx.out["views"]["items"][mesh]
        d = ctx.stage_dir
        before = _timed_power(ctx, "before")
        text = run_tool(["--mode", "profile", *_scene_args(ctx, mesh), "--views", _abs(ctx, v["views_csv"]),
                         "--lights", _abs(ctx, v["lights_csv"]), *_model_args(ctx, mesh, stored=True, seeds=[int(ctx.p["seeds"][0])]),
                         "--sets", GATED_SET, "--size", _size(), "--warmup", ctx.p["warmup"], "--repeats", ctx.p["repeats"],
                         "--order-seed", CFG["timed"]["order_seed"], "--score-pass", CFG["timed"]["score_pass"], "--max-views", 2,
                         "--bias", CFG["shadow"]["shadow_map"]["bias"], "--out", d],
                        d / "profile.log", limit("profile"), _stall(ctx))
        _check_renderer(text, "the profile")
        after = _timed_power(ctx, "after")
        parts: Dict[str, Dict[str, float]] = {}
        for r in _rows(d / "profile.csv"):
            parts.setdefault(r["arm"], {})[r["part"]] = float(r["median_us"])
        shares = {arm: S.time_shares(p) for arm, p in parts.items() if arm in ARMS_TIMED}
        alone = parts.get("scoring_pass_alone", {})
        (d / "profile_shares.json").write_text(json.dumps({
            "parts_us": parts, "shares_pct": shares,
            "scoring_pass_frame_vertex_us": alone.get("vertex_stage_frame_lights"),
            "scoring_pass_frame_compute_us": alone.get("compute_dispatch_frame_lights"),
            "scoring_pass_one_light_compute_us": alone.get("compute_dispatch_one_light"),
            "scoring_one_light_on_cpu_us": parts.get("scoring_on_cpu", {}).get("avx2_score_and_pack_per_light")},
            indent=1), encoding="utf-8")
        return {"profile": {"mesh": mesh, "file": _rel(ctx, d / "profile.csv"), "shares": _rel(ctx, d / "profile_shares.json"),
                            "arms": sorted(parts), "power_before": before, "power_after": after}}
    return Stage("profile", guarded(fn, "profile"),
                 "TIMED: time by part for one statue (host, scoring, shadow, shadow map passes), the scoring pass in its "
                 "builds, scoring on the CPU beside the GPU")


def _read_ppm(path: Path) -> np.ndarray:
    raw = path.read_bytes()
    parts = raw.split(b"\n", 3)
    if len(parts) < 4 or parts[0] != b"P6":
        raise ValueError(f"{path.name} is not a binary PPM")
    w, h = (int(x) for x in parts[1].split())
    return np.frombuffer(parts[3][: w * h * 3], np.uint8).reshape(h, w, 3)


def shots_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        n = int(ctx.p["shot_views"])
        sh = CFG["shots"]
        images: List[Dict[str, Any]] = []
        for mesh in ctx.p["meshes"]:
            v = ctx.out["views"]["items"][mesh]
            d = ctx.stage_dir / mesh
            d.mkdir(parents=True, exist_ok=True)
            run_tool(["--mode", "shots", *_scene_args(ctx, mesh), "--views", _abs(ctx, v["views_csv"]),
                      "--lights", _abs(ctx, v["lights_csv"]),
                      *_model_args(ctx, mesh, stored=True, seeds=[int(ctx.p["seeds"][0])]),
                      "--shot-views", n, "--shot-sets", ",".join(sh["sets"]), "--size", f"{sh['size'][0]}x{sh['size'][1]}",
                      "--score-pass", CFG["timed"]["score_pass"], "--bias", CFG["shadow"]["shadow_map"]["bias"], "--out", d],
                     d / "shots.log", limit("shots"), _stall(ctx))
            wrong = {r["file"]: r["wrong_pixels"] for r in _rows(d / "shots.csv")}
            for ppm in sorted(d.glob("*.ppm")):
                rgb = _read_ppm(ppm)
                png = ppm.with_suffix(".png")
                S.write_png(str(png), rgb)
                if rgb.size == 0 or not np.any(rgb):
                    raise fc.StepFailed(f"screenshot is empty: {png.name}")
                images.append({"mesh": mesh, "file": _rel(ctx, png), "wrong_pixels": wrong.get(ppm.name, "")})
                ppm.unlink()
            for arm in ARMS_TIMED:
                if not any(i["mesh"] == mesh and i["file"].endswith(f"_{arm}.png") for i in images):
                    raise fc.StepFailed(f"{mesh}: no screenshot of arm {arm}")
        (ctx.stage_dir / "screenshots.json").write_text(json.dumps(images, indent=1), encoding="utf-8")
        print(f"  {len(images)} screenshots (arms and difference pictures) under {ctx.stage_dir}; read them before "
              "accepting the run", flush=True)
        return {"shots": {"count": len(images), "index": _rel(ctx, ctx.stage_dir / "screenshots.json")}}
    return Stage("shots", guarded(fn, "shots"), "screenshots: every arm on a few views per statue, with difference pictures")


def quality_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        rows_out: Dict[str, Any] = {}
        for mesh in ctx.p["meshes"]:
            files = ctx.out["verify"][mesh]["verify_csv"]
            for seed in ctx.p["seeds"]:
                rows = _rows(_abs(ctx, files[str(seed)]))
                for set_name in SET_ORDER:
                    for arm in ARMS_TIMED:
                        q = S.quality_from_verify(rows, set_name, arm)
                        if q["pairs"] == 0:
                            raise fc.StepFailed(f"{mesh} seed {seed}: no read-back rows of arm {arm} on set {set_name}")
                        rows_out[f"{mesh}|{seed}|{set_name}|{arm}"] = q
        (ctx.stage_dir / "quality.json").write_text(json.dumps(rows_out, indent=1), encoding="utf-8")
        return {"quality": {"file": _rel(ctx, ctx.stage_dir / "quality.json"), "rows": len(rows_out)}}
    return Stage("quality", guarded(fn, "quality"),
                 "wrong answers of every arm against the exact walk (lit points wrongly shadowed, shadowed points wrongly lit)")


# -- summary --------------------------------------------------------------------------------------------------------------

def _fmt(x: Any, nd: int = 4) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return f"{v:.{nd}f}" if np.isfinite(v) else "n/a"


def _pct(x: Any, nd: int = 2) -> str:
    s = _fmt(x, nd)
    return s if s == "n/a" else s + " %"


def _projection(ctx: Context) -> Dict[str, Any]:
    """Full-run minutes of the timed stage from this quick run's measured timing: seconds per view, model seed and
    statue (both loads, set-up included), times the views, seeds and statues of the full run, scaled by the rounds."""
    quick_units = max(1, len(ctx.p["meshes"]) * int(ctx.p["views"]) * len(ctx.p["seeds"]))
    seconds = float(ctx.out["timing"]["seconds"])
    full_units = len(MESHES) * int(CFG["fresh_views"]["per_mesh"]) * len(SEEDS)
    per_unit = seconds / quick_units
    rounds_quick = int(ctx.p["repeats"]) + int(ctx.p["warmup"])
    rounds_full = int(CFG["timed"]["repeats"]) + int(CFG["timed"]["warmup"])
    minutes = per_unit * full_units * (rounds_full / max(1, rounds_quick)) / 60.0
    return {"full_minutes": minutes, "quick_seconds": seconds, "per_view_and_seed_seconds": per_unit, "units_full": full_units,
            "note": "rough, and high: the quick run's seconds per view and seed (set-up and the far load, which a full run "
                    "times on one seed only, included), scaled to the full run's views, seeds, statues and rounds; the "
                    "quick statues are the two small ones"}


def _arm_table(med: Dict[Any, Any], resamples: int, boot_seed: int) -> Dict[str, Any]:
    """Per light set and arm (but any_hit): the frame ratio against any_hit, its 95 % range over whole views, the same
    ratio on wall time, and the frames found and missing."""
    by_set: Dict[str, Any] = {}
    for set_name in SET_ORDER:
        by_set[set_name] = {}
        for arm in ARMS_TIMED:
            if arm == "any_hit":
                continue
            fr = S.frame_ratios(med, set_name, arm, "any_hit")
            lo, hi = S.split_bootstrap_range_by_view(fr["ratios"], fr["views"], resamples, boot_seed)
            wall = S.frame_ratios(med, set_name, arm, "any_hit", column="wall")
            by_set[set_name][arm] = {"median": S.finite_median(fr["ratios"]), "lower": lo, "upper": hi,
                                     "frames": int(len(fr["views"])), "missing": int(fr["missing"]),
                                     "wall_median": S.finite_median(wall["ratios"])}
    return by_set


def _summary_md(ctx: Context, worst: Dict[str, Any], table: Dict[str, Any], far: Dict[str, Any], aa: Dict[str, Any],
                quality: Dict[str, Any], parts: Dict[str, Any], rays: Dict[str, Any], gate_reading: str) -> str:
    def q(mesh: str, seed: str, set_name: str, arm: str) -> Dict[str, Any]:
        return quality.get(f"{mesh}|{seed}|{set_name}|{arm}", {})

    views = ctx.out["views"]["items"]
    lines = [f"# Idea 216, shadow rays with the learned surface from the light's side ({ctx.mode} run)", "",
             "Gate option A (owner, decision 345): faster than plain any-hit shadow rays on at least 4 of 5 statues. "
             "Wrongly shadowed lit points are reported only. Decision 347 (changed after quick numbers were seen): the "
             "frame is filled and the timed unit is one frame of 3 lights with one scoring pass.", "",
             f"Gate reading: {gate_reading}", "",
             "Limits, stated first: point lights inside the trained distance range only (3 to 12 bounding radii); one statue "
             "per run, self-shadowing only; a light closer than 3 radii gets no saving.", "",
             f"Scoring pass of the surface arm: {ctx.out['timing'].get('score_pass', 'unknown')}. Renderer: "
             f"{ctx.out['timing'].get('renderer', '')}.", "",
             "## Per statue, the gated set (on_range, filled frame), over the model seeds", "",
             "The largest median and the largest upper end over the seeds, each on its own; the wrong-shadow columns are "
             "of the seed with the largest median.", "",
             "| statue | seeds | surface / any_hit per frame (largest median) | largest upper end of 95 % range | lit points "
             "wrongly shadowed | of the declared points | facing points that skipped the walk | median rays per light |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for m, w in worst.items():
        qq = q(m, str(w["median_seed"]), GATED_SET, "surface")
        lines.append(f"| {m} | {w['seeds']} | {_fmt(w['median'])} (seed {w['median_seed']}) | {_fmt(w['upper'])} (seed "
                     f"{w['upper_seed']}) | {_pct(qq.get('wrong_shadow_of_lit_pct'))} | {_pct(qq.get('wrong_shadow_of_declared_pct'))} | "
                     f"{_pct(qq.get('saved_walk_pct'))} | {_fmt(ctx.out['truth']['items'][m]['median_rays_per_gated_light'], 0)} |")
    lines += ["", "The filled frame, per statue (the zoom is fitted from a ray count, untimed; the frame is 1 / zoom of the "
              "bounding sphere's height):", ""]
    for m in ctx.p["meshes"]:
        t = ctx.out["truth"]["items"][m]
        lines.append(f"- {m}: zoom {_fmt(t['zoom'], 3)}, median {_fmt(t['median_rays_per_gated_light'], 0)} rays per gated light, "
                     f"{_pct(t['picture_cut_off_pct'], 1)} of the statue's picture cut off (median view)")
    lines += ["", "## Every arm against any_hit, per frame (reported; time ratio first, wrong answers beside it)", ""]
    for set_name in SET_ORDER:
        lines += [f"Light set {set_name}:", "",
                  "| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly "
                  "shadowed (of lit) | shadowed wrongly lit (of shadowed) | worst light, wrongly shadowed |",
                  "|---|---:|---|---:|---|---:|---:|---:|---:|"]
        for key, by_set in table.items():
            mesh, seed = key.split("|")
            for arm, r in by_set[set_name].items():
                qq = q(mesh, seed, set_name, arm)
                lines.append(f"| {mesh} | {seed} | {arm} | {_fmt(r['median'])} | {_fmt(r['lower'])} to {_fmt(r['upper'])} | "
                             f"{_fmt(r['wall_median'])} | {_pct(qq.get('wrong_shadow_of_lit_pct'))} | "
                             f"{_pct(qq.get('wrong_lit_of_shadowed_pct'))} | {_pct(qq.get('pair_worst_wrong_shadow_of_lit_pct'))} |")
        lines.append("")
    lines += ["## The far camera (6 radii, 45 degrees), reported only: the first version's load, first model seed", "",
              "| statue | seed | arm | time ratio on_range (median) | 95 % range | ratio on wall time |", "|---|---:|---|---:|---|---:|"]
    for key, by_set in far.items():
        mesh, seed = key.split("|")
        for arm, r in by_set[GATED_SET].items():
            lines.append(f"| {mesh} | {seed} | {arm} | {_fmt(r['median'])} | {_fmt(r['lower'])} to {_fmt(r['upper'])} | {_fmt(r['wall_median'])} |")
    lines += ["", "## Time against the ray count, on_range frames (a flat pass shows as a large fixed share)", "",
              "| statue | seed | arm | microseconds per 1000 rays | fixed microseconds | fixed share of the median frame | r2 |",
              "|---|---:|---|---:|---:|---:|---:|"]
    for key, by_arm in rays.items():
        mesh, seed = key.split("|")
        for arm, r in by_arm.items():
            lines.append(f"| {mesh} | {seed} | {arm} | {_fmt(r['us_per_1000_rays'], 3)} | {_fmt(r['fixed_us'], 1)} | "
                         f"{_pct(r['fixed_share_pct'], 1)} | {_fmt(r['r2'], 3)} |")
    lines += ["", "## Time by part, on_range (median per frame, microseconds; share of the arm's frame)", "",
              "For a ray arm: host step, scoring passes, shadow dispatches. For a shadow map: host step, depth passes, compare passes.", "",
              "| statue | seed | arm | host | prepare passes | answer passes | total | part that costs most against any_hit |",
              "|---|---:|---|---:|---:|---:|---:|---|"]
    for key, p in parts.items():
        mesh, seed = key.split("|")
        for arm, r in p["arms"].items():
            tot = r["total_us"] if r["total_us"] > 0 else float("nan")
            lost = p["losing"].get(arm, {}).get("part") or "none"
            lines.append(f"| {mesh} | {seed} | {arm} | {_fmt(r['cpu_us'], 1)} ({_pct(100 * r['cpu_us'] / tot, 1)}) | "
                         f"{_fmt(r['gpu_score_us'], 1)} ({_pct(100 * r['gpu_score_us'] / tot, 1)}) | "
                         f"{_fmt(r['gpu_shadow_us'], 1)} ({_pct(100 * r['gpu_shadow_us'] / tot, 1)}) | {_fmt(r['total_us'], 1)} | {lost} |")
    lines += ["", "Break-even of the surface arm (its host step and scoring pass, over the shadow-dispatch time it saves; "
              "below 1 the scoring pays for itself):", ""]
    for key, p in parts.items():
        lines.append(f"- {key}: {_fmt(p['break_even'], 3)}")
    lines += ["", "A/A control (any_hit_b / any_hit, on_range frames; per statue and seed):", ""]
    for k, v in aa.items():
        lines.append(f"- {k}: ratio {v['ratio']:.5f}, half-width {v['half_width']:.5f}, {'clean' if v['ok'] else 'NOT clean'}")
    lines += ["", "Gated lights against idea 183's eyes on the same distance shell (smallest and median angle, degrees):", ""]
    for mesh in ctx.p["meshes"]:
        a = views[mesh]["gated_light_angles"]
        lines.append(f"- {mesh}: training eyes {_fmt(a['training_eyes']['smallest_deg'], 2)} / {_fmt(a['training_eyes']['median_deg'], 2)}, "
                     f"held eyes {_fmt(a['held_eyes']['smallest_deg'], 2)} / {_fmt(a['held_eyes']['median_deg'], 2)} "
                     f"({a['training_eyes']['lights']} lights)")
    lines += ["", "Checks before timing (the verify stage):", ""]
    for mesh, r in ctx.out["verify"].items():
        c = r["check_197"]
        cmp_line = (f"idea 197's record {c['record_pct']:.2f} %, difference {c['difference_points']:+.2f} points"
                    if c.get("compared") else "not compared (quick run)")
        lines.append(f"- {mesh}: {r['any_hit_rays_checked']} rays, GPU answers equal the CPU walk; on idea 197's lights "
                     f"{c['saving_pct_lowest_seed']:.2f} % of weighted tests skipped, {cmp_line}; "
                     f"{c['rays_with_other_test_counts_than_the_cpu_walk']} rays with other test counts than the CPU walk; "
                     f"{r['cells_scored_in_a_step_unlike_scored_once']} cells scored in a step unlike scored once")
    lines += ["", "The scoring pass in its builds, the scoring on the CPU beside the GPU, and the host maths in two parts: see "
              "the profile stage (profile_shares.json). Screenshots: the shots stage; read them before accepting a result.", ""]
    return "\n".join(lines) + "\n"


def summary_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        items = ctx.out["timing"]["items"]
        per_statue: Dict[str, Dict[str, Dict[str, Any]]] = {m: {} for m in ctx.p["meshes"]}
        aa: Dict[str, Any] = {}
        table: Dict[str, Any] = {}
        far: Dict[str, Any] = {}
        parts: Dict[str, Any] = {}
        rays: Dict[str, Any] = {}
        resamples, boot_seed = int(CFG["timed"]["bootstrap_resamples"]), int(CFG["timed"]["bootstrap_seed"])
        for key, it in items.items():
            mesh, seed = key.split("|")
            rows = _rows(_abs(ctx, it["time_csv"]))
            med = S.frame_medians(rows)
            by_set = _arm_table(med, resamples, boot_seed)
            table[key] = by_set
            g = by_set[GATED_SET]["surface"]
            per_statue[mesh][seed] = {"median": g["median"], "upper": g["upper"], "frames": g["frames"], "missing": g["missing"]}
            # A/A twin for the same statue and seed: any_hit_b over any_hit, every frame of the on_range set.
            twin = by_set[GATED_SET]["any_hit_b"]
            aa[key] = S.aa_check(twin["median"], (twin["upper"] - twin["lower"]) / 2.0, GN["aa_ratio_max"], GN["aa_half_width_max"])
            pm = S.part_medians(rows, GATED_SET)
            base = pm["any_hit"]
            surf = pm["surface"]
            saved = base["gpu_shadow_us"] - surf["gpu_shadow_us"]
            cost = surf["gpu_score_us"] + (surf["cpu_us"] - base["cpu_us"])
            parts[key] = {"arms": pm, "losing": {a: S.losing_part(pm[a], base) for a in pm if a != "any_hit"},
                          "break_even": S.break_even(cost, saved)}
            rays[key] = {arm: S.time_against_rays([v["rays"] for k, v in med.items() if k[0] == GATED_SET and k[2] == arm],
                                                  [v["total"] for k, v in med.items() if k[0] == GATED_SET and k[2] == arm])
                         for arm in ("any_hit", "surface", "shadow_map_2048")}
            if "far_time_csv" in it:
                far[key] = _arm_table(S.frame_medians(_rows(_abs(ctx, it["far_time_csv"]))), resamples, boot_seed)
        # Nothing is dropped silently: every expected seed, finite, with every gated frame, or the statue is not judged.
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
                worst[m] = S.worst_seed(s, require_all=False)  # for the table of a run that is already INCOMPLETE
        quality = json.loads(_abs(ctx, ctx.out["quality"]["file"]).read_text(encoding="utf-8"))
        res = None
        if problems:
            gate_reading = "INCOMPLETE, not judged: " + "; ".join(f"{m}: {', '.join(b)}" for m, b in problems.items())
        elif ctx.mode != "full":
            gate_reading = NOT_JUDGED
        else:
            res = GATE_SPEC.evaluate(S.gate_rows(worst), expected=len(MESHES))
            gate_reading = res.detail
        md = _summary_md(ctx, worst, table, far, aa, quality, parts, rays, gate_reading)
        (ctx.stage_dir / "summary.md").write_text(md, encoding="utf-8")
        projection = {} if ctx.mode == "full" else _projection(ctx)
        (ctx.stage_dir / "summary.json").write_text(json.dumps({
            "worst_seed": worst, "per_seed": per_statue, "arms": table, "far_load": far, "aa": aa, "quality": quality,
            "parts": parts, "time_against_rays": rays, "incomplete": problems,
            "gated_light_angles": {m: ctx.out["views"]["items"][m]["gated_light_angles"] for m in ctx.p["meshes"]},
            "median_rays_per_gated_light": {m: ctx.out["truth"]["items"][m]["median_rays_per_gated_light"] for m in ctx.p["meshes"]},
            "checks": ctx.out["verify"], "power": {"before": ctx.out["timing"]["power_before"],
                                                   "after": ctx.out["timing"]["power_after"]},
            "renderer": ctx.out["timing"]["renderer"], "score_pass": ctx.out["timing"]["score_pass"],
            "gate_reading": gate_reading, "projection": projection}, indent=1, default=str), encoding="utf-8")
        for m, w in worst.items():
            ctx.metrics[f"surface_ratio_worst_seed_{m}"] = float(w["median"])
        if ctx.mode == "quick":
            (ctx.stage_dir / "projection.json").write_text(json.dumps(projection, indent=1), encoding="utf-8")
            raise Incomplete(f"quick run: wiring only, never a verdict; the gate is {NOT_JUDGED}. Projected timed stage of the "
                             f"full run: about {projection['full_minutes']:.0f} minutes (from this run's timing rates)")
        if problems or res is None:
            raise Incomplete("INCOMPLETE: a statue cannot be judged: " + "; ".join(f"{m}: {', '.join(b)}" for m, b in problems.items()))
        aa_bad = [k for k, v in aa.items() if not v["ok"]]
        if aa_bad:
            raise Incomplete(f"INCOMPLETE: the A/A control does not hold at {aa_bad[:4]}: not a usable timing")
        return ctx.decide_gate(res, report=_rel(ctx, ctx.stage_dir / "summary.md"),
                               note="option A (decision 345, unit and load by decision 347): per statue, the largest median "
                                    "and the largest upper end over 3 model seeds; wrong shadows reported only")
    return Stage("summary", guarded(fn, "summary"), "summary.md and summary.json; the gate through ctx.decide_gate")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(meshes=list(MESHES), seeds=list(SEEDS), views=int(CFG["views_limit"]["full"]["views"]),
              warmup=int(CFG["timed"]["warmup"]), repeats=int(CFG["timed"]["repeats"]),
              shot_views=int(CFG["shots"]["views_full"]), views_197=None,
              offsets_197=[int(o) for o in CHECK197["point_light_view_offsets"]]),
    quick=dict(meshes=list(CFG["views_limit"]["quick"]["meshes"]), seeds=list(CFG["views_limit"]["quick"]["seeds"]),
               views=int(CFG["views_limit"]["quick"]["views"]), warmup=int(CFG["timed"]["warmup"]),
               repeats=int(CFG["timed"]["quick_repeats"]), shot_views=int(CFG["shots"]["views_quick"]),
               views_197=int(CHECK197["quick"]["views"]),
               offsets_197=[int(o) for o in CHECK197["quick"]["point_light_view_offsets"]]),
)

STAGES = [source_stage(), tool_stage(), views_stage(), truth_stage(), verify_stage(), timing_stage(), profile_stage(),
          shots_stage(), quality_stage(), summary_stage()]
TIMED_STAGES = ["timing", "profile"]

PIPE = Pipeline(IDEA, gate=GATE_LINE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    PIPE.main()
