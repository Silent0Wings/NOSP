"""
Idea 197, step 1: THE COUNT. Untimed, CPU only, no network is trained, no timing claim. Plan:
.ignore/implementation/plan_197_curved_surface_traversal_cutoff.md (section "Step 1: the count").

Question: on winner 183's statues and views, how many box tests and triangle tests per ray does a per-tile depth limit
(from 183's curved occlusion surface: the cells the field keeps) remove, against an unlimited closest-hit walk?

Arms per ray (one tool pass per mesh and view set, after the unlimited pass that gives the oracle its hit depths):
    none     no limit
    cutoff   the tile limits from the kept cells (declared pair: 16 pixel tiles, margin 1 cell radius; seeds 1337, 2024, 7)
    oracle   the farthest true hit depth of each tile (the most any per-tile limit can save)
    sweep    tiles 8, 16, 32 pixels x margins 0.5, 1, 2 radii, seed 1337 only, reported only
Two view sets, never averaged: 183's held views as they are, and "wide" (the same positions, field of view doubled).

The limit of the cutoff arm (fixed before any run): per tile, the largest of |centroid - eye| + r x (1 + margin) over the
kept cells that touch the tile; a tile touched by no kept cell gets 0.

Gate (a count rule, decided through GateSpec and ctx.decide_gate): the oracle must save at least 5 % of weighted tests
(weighted = 1.0 x box + 1.2 x triangle) on at least 4 of the 5 meshes in one view set, else NO GO (GateFailed). Then, in
the view set with the most passing meshes, the cutoff at the declared pair must save at least 5 % on at least 4 of the 5
meshes, each mesh at the lowest of its three seeds. Hits lost, hits changed and visible cells wrongly skipped are reported,
never criteria. Stages: source (pins), tool (existence, self-check), limits, count, summary.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np  # noqa: E402

import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import cutoff_core as C  # noqa: E402

FIELD_PY = "playground/179_curved_occlusion_large_meshes/scripts/field_core.py"
sys.path.insert(0, str(_playground / "179_curved_occlusion_large_meshes" / "scripts"))
import field_core as FC  # type: ignore # noqa: E402  (idea 179's field reader, read only)

CONFIG_NAME = "count.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
SRC183 = CFG["source_183"]
SHARE183 = CFG["share_183"]
SHARE_TOL = float(CFG["share_check"]["tolerance"])
VIEWSETS: Dict[str, Dict[str, float]] = CFG["viewsets"]
MESH_PATH: Dict[str, str] = CFG["mesh_paths"]
DECL_T, DECL_M = int(CFG["declared"]["tiles"]), float(CFG["declared"]["margin"])
SWEEP_SEED = int(CFG["sweep"]["seed"])
SWEEP_EXTRA: List[Tuple[int, float]] = [(int(t), float(m)) for t in CFG["sweep"]["tiles"] for m in CFG["sweep"]["margins"]
                                        if (int(t), float(m)) != (DECL_T, DECL_M)]

# The control arm (added 2026-11-27, reported beside the rule, never part of it): the same tile limit with every cell kept.
CONTROL_LABEL = CFG["control_arm"]["label"]

# Shadow rays (added 2026-11-27 on the owner's word; the count rule is unchanged). They run inside the existing limited
# tool pass, so the primary rows are the same as before; they go to their own CSV per mesh and view set.
SHADOW = CFG["shadow"]
SHADOW_ON = bool(SHADOW["enabled"])
SHADOW_LIGHTS = ";".join(",".join(str(float(x)) for x in light) for light in SHADOW["lights"])
SHADOW_TILES = int(SHADOW["light_tiles"])
SHADOW_MARGIN = float(SHADOW["margin"])
SHADOW_EPS = float(SHADOW["epsilon_rel"])

# The gate: a count rule over one row per mesh (the cutoff saving at the declared pair, the lowest of the seeds).
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=4, unit="meshes",
    criteria=(Criterion("cutoff_saving_pct", ">=", 5.0),),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=5,
    baseline="unlimited closest-hit walk, bucket 4", min_views_full=108,
    notes="the oracle first (5 % on at least 4 of 5 meshes in one view set, else NO GO); then the view set with the most "
          "passing meshes, each mesh at the lowest of its three seeds of the median over views.")


def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


_CHILD: Dict[str, Any] = {"proc": None}


def _kill_tool() -> None:
    """Kills the tool process this stage started (its pid only; taskkill /T /F on that pid on Windows)."""
    proc = _CHILD.get("proc")
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Runs one stage body in a worker thread; past its limit the tool process is killed and the stage is a step failure."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # re-raised in the caller's thread
            box["exc"] = exc

    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        _kill_tool()
        raise fc.StepFailed(f"timeout: a stage passed its {timeout_s:.0f} s limit (the tool process was killed)")
    if "exc" in box:
        raise box["exc"]
    return box["out"]


def guarded(fn: Callable[[Context], Dict[str, Any]], name: str) -> Callable[[Context], Dict[str, Any]]:
    """A ValueError from a pure rule ends the stage as StepFailed; the wall time goes to the summary (seconds_<stage>)."""
    def run(ctx: Context) -> Dict[str, Any]:
        def body() -> Dict[str, Any]:
            t0 = time.perf_counter()
            try:
                out = fn(ctx)
            except ValueError as exc:
                raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
            out[f"seconds_{name}"] = round(time.perf_counter() - t0, 3)
            return out
        return with_timeout(name, body, limit(name))
    return run


# -- names of the inputs (idea 183's records, read only) ----------------------------------------------------------------

def view_csv(mesh: str) -> str:
    return f"{SRC183}/03_tool/views/{mesh}_held.csv"


def units_file(mesh: str) -> str:
    return f"{SRC183}/04_labels/{mesh}/held_units.bin"


def model_file(mesh: str, seed: int) -> str:
    return f"{SRC183}/06_train/{mesh}/seed{seed}/atlas.x179f.bin"


def share_file(mesh: str, seed: int) -> str:
    return f"{SHARE183}/{mesh}_seed{seed}/skip_share.json"


def source_pin_names() -> List[str]:
    """Every input this flow reads: meshes, held views, held units, field models, 183's share records, idea 179's reader."""
    names = [MESH_PATH[m] for m in CFG["meshes"]]
    names += [view_csv(m) for m in CFG["meshes"]] + [units_file(m) for m in CFG["meshes"]]
    names += [model_file(m, s) for m in CFG["meshes"] for s in CFG["seeds"]]
    names += [share_file(m, s) for m in CFG["meshes"] for s in CFG["seeds"]]
    return names + [FIELD_PY]


_PIN_FILE = IDEA / "configs" / "source_pins.json"
_PIN_VALUES: Dict[str, str] = json.loads(_PIN_FILE.read_text(encoding="utf-8")) if _PIN_FILE.exists() else {}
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


def _write_view_subset(src: Path, dst: Path, count: int) -> Path:
    lines = [ln for ln in src.read_text(encoding="utf-8").splitlines() if ln]
    head, body = lines[0], [ln for ln in lines[1:] if ln[0] not in "#i"]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join([head] + body[:count]) + "\n", encoding="utf-8")
    return dst


def _run_tool(args: List[Any], log: Path) -> str:
    """Runs the tool with its output in `log`; a nonzero exit is a step failure. The process is kept for _kill_tool."""
    cmd = [str(TOOL), *[str(a) for a in args]]
    with open(log, "w", encoding="utf-8") as fh:
        fh.write("$ " + " ".join(cmd) + "\n")
        fh.flush()
        proc = subprocess.Popen(cmd, cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT)
        _CHILD["proc"] = proc
        try:
            rc = proc.wait()
        finally:
            _CHILD["proc"] = None
    text = log.read_text(encoding="utf-8", errors="replace")
    if rc != 0:
        raise fc.StepFailed(f"the tool exited {rc} (see {log.name})")
    return text


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _pairs(seed: int, sweep: bool) -> List[Tuple[int, float]]:
    """The (tiles, margin) pairs of one seed: the declared pair, and the sweep for the sweep seed only."""
    return [(DECL_T, DECL_M)] + (SWEEP_EXTRA if sweep and seed == SWEEP_SEED else [])


def _tmax_sets(kept: np.ndarray, eyes: np.ndarray, targets: np.ndarray, ups: np.ndarray, fovy: np.ndarray, scale: float,
               lim: Dict[str, Any], pairs: List[Tuple[int, float]], res: int) -> Dict[Tuple[int, float], np.ndarray]:
    """The cutoff limits of every view for each (tiles, margin) pair: {pair: (V, T, T) float32}. The per-view touch mask is
    computed once per tile count and reused for every margin of that count."""
    V = len(eyes)
    out = {p: np.zeros((V, p[0], p[0]), np.float32) for p in pairs}
    tile_counts = sorted({t for t, _m in pairs})
    for v in range(V):
        proj = C.project_cells(eyes[v], targets[v], ups[v], float(fovy[v]), scale, lim["centroids"], lim["radii"])
        for t in tile_counts:
            touch = C.touch_mask(proj, kept[v], t, res)
            for (tt, mg) in pairs:
                if tt == t:
                    out[(tt, mg)][v] = C.tile_limits_from(touch, proj, mg, t)
    return out


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage():
    def fn(ctx: Context) -> Dict[str, Any]:
        bad = _unpinned()
        if bad:
            raise Incomplete(f"INCOMPLETE: the run is not set up: {len(bad)} pin(s) empty, for example " + "; ".join(bad[:5]))
        for rel, want in SRC_PINS.items():
            if not (fc.REPO / rel).is_file():
                raise fc.StepFailed(f"pinned input is missing: {rel}")
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"pinned input changed: {rel}")
        if fc.sha256_file(fc.REPO / CFG["tool_source"]) != CFG["tool_source_sha256"]:
            raise fc.StepFailed(f"{CFG['tool_source']} changed from its pin")
        for mesh in ctx.p["meshes"]:
            if not (fc.REPO / MESH_PATH[mesh]).is_file():
                raise fc.StepFailed(f"mesh {mesh} is missing: {MESH_PATH[mesh]}")
        return {"source": {"meshes": ctx.p["meshes"], "seeds": ctx.p["seeds"], "viewsets": ctx.p["viewsets"],
                           "pins_checked": len(SRC_PINS)}}
    return Stage("source", guarded(fn, "source"),
                 "the pins: meshes, idea 183's held views, held units, field models and share records (read only)")


def tool_stage():
    def fn(ctx: Context) -> Dict[str, Any]:
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/{CONFIG_NAME} tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        text = _run_tool(["--self-check"], log)
        if "self-check OK (failures=0)" not in text:
            raise fc.StepFailed(f"the tool's self-check did not pass (see {_rel(ctx, log)})")
        return {"tool": {"self_check_log": _rel(ctx, log)}}
    return Stage("tool", guarded(fn, "tool"), "the tool at its pin, and its self-check (failures=0, 2 x 2 tile case included)")


def limits_stage():
    def fn(ctx: Context) -> Dict[str, Any]:
        out_dir = ctx.stage_dir
        res = int(ctx.p["res"])
        items: Dict[str, Any] = {}
        for mesh in ctx.p["meshes"]:
            full_views = fc.REPO / view_csv(mesh)
            eyes_full, targets_full, ups_full, fovy_full = read_views_csv(full_views)
            units = np.fromfile(fc.REPO / units_file(mesh), FC.UNIT_DTYPE)
            centroids = units["centroid"].astype(np.float64)
            radii = units["radius"].astype(np.float64)
            lim = {"centroids": centroids, "radii": radii}
            tri_count = units["tri_count"].astype(np.float64)
            kept_full: Dict[int, np.ndarray] = {}
            for seed in ctx.p["seeds"]:
                model = FC.read_field(fc.REPO / model_file(mesh, seed))
                if model.units != len(units) or FC.units_hash(centroids) != model.units_crc:
                    raise fc.StepFailed(f"{mesh} seed {seed}: the field was not trained on these units")
                xn = FC.normalized_points(centroids, model.centre, model.radius)
                cos_a, sin_a = FC.unit_table(xn, model.rff)
                f = model.scores_for(eyes_full, xn, cos_a, sin_a)
                _omega, rho = FC.view_terms(eyes_full, model.centre, model.radius)
                outside = np.asarray([not FC.inside_shells(float(rho[v]), model.rho_min, model.rho_max)
                                      for v in range(len(eyes_full))])
                kept = C.kept_mask(f, model.tau, outside)
                kept_full[seed] = kept
                # The check against idea 183's record: the same views (all held views), the same definition of the share.
                ours = float(np.median(C.hidden_tri_share(kept, tri_count)))
                rec = json.loads((fc.REPO / share_file(mesh, seed)).read_text(encoding="utf-8"))
                theirs = float(rec["methods"]["field"]["tri_share"]["median"])
                msg = (f"{mesh} seed {seed}: hidden triangle share (median over {len(kept)} held views) "
                       f"this run {ours:.4f}, idea 183's record {theirs:.4f}")
                print(msg, flush=True)
                if abs(ours - theirs) > SHARE_TOL:
                    raise fc.StepFailed(f"the kept cells do not match idea 183: {msg}; the limit is "
                                        f"{SHARE_TOL * 100:g} percentage points")
            views_path = full_views
            if ctx.p["views"] is not None:
                views_path = _write_view_subset(full_views, out_dir / f"{mesh}_views.csv", int(ctx.p["views"]))
            V = int(ctx.p["views"]) if ctx.p["views"] is not None else len(eyes_full)
            eyes, targets, ups, fovy = eyes_full[:V], targets_full[:V], ups_full[:V], fovy_full[:V]
            # The learned masks for the point lights: views x cells, uint8, 1 = kept from that view's eye (the same rows
            # and cell order as the kept masks used for the tile limits above).
            kept_files: Dict[str, str] = {}
            for seed in ctx.p["seeds"]:
                kp = out_dir / f"{mesh}_seed{seed}_kept.u8"
                np.ascontiguousarray(kept_full[seed][:V], dtype=np.uint8).tofile(kp)
                kept_files[str(seed)] = kp.as_posix()
            for vs in ctx.p["viewsets"]:
                scale = float(VIEWSETS[vs]["fov_scale"])
                key = f"{mesh}|{vs}"
                none_csv = out_dir / f"{mesh}_{vs}_none.csv"
                hits = out_dir / f"{mesh}_{vs}_hits.f32"
                hitcell = out_dir / f"{mesh}_{vs}_hitcell.i32"
                text = _run_tool(["--mesh", fc.REPO / MESH_PATH[mesh], "--views", views_path, "--fov-scale", scale,
                                  "--res", res, "--bucket", CFG["bucket"], "--threads", CFG["threads"],
                                  "--out", none_csv, "--hits-out", hits, "--hitcell-out", hitcell],
                                 out_dir / f"{mesh}_{vs}_unlimited.log")
                m = re.search(r"clusters=(\d+)", text)
                if m is None or int(m.group(1)) != len(units):
                    raise fc.StepFailed(f"{mesh}: the tool's clusters ({m.group(1) if m else 'none'}) differ from the "
                                        f"held units ({len(units)})")
                # The cell ids of the tool (ClusterOfTriangle order) must be the field's unit order: the kept masks are
                # indexed by unit. The tool prints the crc32 of its cluster centroids (the same value as units_hash).
                crc = re.search(r"centroid_crc=([0-9a-f]{8})", text)
                field_crc = FC.units_hash(centroids)
                if crc is None or int(crc.group(1), 16) != field_crc:
                    raise fc.StepFailed(f"{mesh}: the tool's cluster order does not match the field's units (centroid crc "
                                        f"{crc.group(1) if crc else 'none'}, field {field_crc:08x}); the cell ids would not "
                                        "index the kept masks")
                depth = np.fromfile(hits, "<f4").reshape(V, res, res)
                oracle = np.stack([C.oracle_limits(depth[v], DECL_T) for v in range(V)]).astype("<f4")
                oracle_file = out_dir / f"{mesh}_{vs}_oracle_T{DECL_T}.f32"
                oracle.tofile(oracle_file)
                cutoff: Dict[str, Dict[str, str]] = {}
                sweep_files: Dict[str, str] = {}
                for seed in ctx.p["seeds"]:
                    pairs = _pairs(seed, bool(ctx.p["sweep"]))
                    sets = _tmax_sets(kept_full[seed][:V], eyes, targets, ups, fovy, scale, lim, pairs, res)
                    for (t, mg), arr in sets.items():
                        path = out_dir / f"{mesh}_seed{seed}_{vs}_T{t}_m{mg:g}_tmax.f32"
                        arr.astype("<f4").tofile(path)
                        if (t, mg) == (DECL_T, DECL_M):
                            cutoff[str(seed)] = {"tmax": path.as_posix()}
                        else:
                            sweep_files[f"T{t}_m{mg:g}"] = path.as_posix()
                # The control arm: the same declared-pair tile limit with every cell kept (no learned surface), one per view set.
                control_file = out_dir / f"{mesh}_{vs}_{CONTROL_LABEL}_T{DECL_T}_m{DECL_M:g}_tmax.f32"
                ctrl = _tmax_sets(C.control_kept(V, len(centroids)), eyes, targets, ups, fovy, scale, lim,
                                  [(DECL_T, DECL_M)], res)[(DECL_T, DECL_M)]
                ctrl.astype("<f4").tofile(control_file)
                items[key] = {"control": control_file.as_posix(), "none_csv": none_csv.as_posix(), "hits": hits.as_posix(), "hitcell": hitcell.as_posix(),
                              "oracle": oracle_file.as_posix(), "cutoff": {s: v["tmax"] for s, v in cutoff.items()},
                              "sweep": sweep_files, "views": V, "views_csv": views_path.as_posix(), "fov_scale": scale,
                                 "kept": kept_files}
        return {"limits": {"dir": _rel(ctx, out_dir), "items": items}}
    return Stage("limits", guarded(fn, "limits"),
                 "the unlimited pass (clusters checked), the oracle and cutoff limits, the 183 share check per seed")


def count_stage():
    def fn(ctx: Context) -> Dict[str, Any]:
        lim_items = ctx.out["limits"]["items"]
        limits_dir = Path(ctx.root) / ctx.out["limits"]["dir"]
        out_dir = ctx.stage_dir
        res = int(ctx.p["res"])
        shadow_res = int(ctx.p["shadow_res"])
        results: Dict[str, Any] = {}
        for key, it in lim_items.items():
            mesh, vs = key.split("|")
            V = int(it["views"])
            scale = float(it["fov_scale"])
            specs: List[str] = [f"{it['oracle']}:oracle:{DECL_T}", f"{it['control']}:{CONTROL_LABEL}:{DECL_T}"]
            for seed_s, tmax_file in it["cutoff"].items():
                specs.append(f"{tmax_file}:cutoff_seed{seed_s}:{DECL_T}")
            for tag, path in it["sweep"].items():
                t = int(tag.split("_")[0][1:])
                mg = float(tag.split("_m")[1])
                specs.append(f"{path}:sweep_{tag}:{t}")
            rays_csv = out_dir / f"{mesh}_{vs}_rays.csv"
            args: List[Any] = ["--mesh", fc.REPO / MESH_PATH[mesh], "--views", it["views_csv"], "--fov-scale", scale,
                               "--res", res, "--bucket", CFG["bucket"], "--threads", CFG["threads"]]
            for spec in specs:
                args += ["--tmax", spec]
            shadow_csv = out_dir / f"{mesh}_{vs}_shadow.csv"
            if SHADOW_ON:
                args += ["--shadow-lights", SHADOW_LIGHTS, "--shadow-res", shadow_res, "--shadow-tiles", SHADOW_TILES,
                         "--shadow-margin", SHADOW_MARGIN, "--shadow-eps", SHADOW_EPS, "--shadow-out", shadow_csv]
                # Point lights at the recorded eyes: one --point-kept per model seed (its learned mask, FILE:LABEL).
                args += ["--point-offsets", ",".join(str(int(o)) for o in ctx.p["point_offsets"])]
                for seed_s, kept_path in it["kept"].items():
                    args += ["--point-kept", f"{kept_path}:seed{seed_s}"]
            args += ["--out", rays_csv]
            _run_tool(args, out_dir / f"{mesh}_{vs}_limited.log")
            if SHADOW_ON and not shadow_csv.is_file():
                raise fc.StepFailed(f"{mesh} {vs}: the tool wrote no shadow rows ({shadow_csv.name})")
            base = C.per_view(C.read_count_csv(it["none_csv"]), "none", V)
            same = C.per_view(C.read_count_csv(rays_csv.as_posix()), "none", V)
            if not (np.array_equal(same["box"], base["box"]) and np.array_equal(same["tri"], base["tri"])):
                raise fc.StepFailed(f"{mesh} {vs}: the unlimited pass differs between the two runs")
            depth = np.fromfile(it["hits"], "<f4").reshape(V, res, res)
            hitcell = np.fromfile(it["hitcell"], "<i4").reshape(V, res, res)
            cells_files: Dict[str, str] = {}
            for seed_s, tmax_file in it["cutoff"].items():
                limit_arr = np.fromfile(tmax_file, "<f4").reshape(V, DECL_T, DECL_T)
                cells = out_dir / f"{mesh}_{vs}_seed{seed_s}_cells.csv"
                with cells.open("w", encoding="utf-8") as fh:
                    fh.write("view,visible_cells,visible_cells_lost\n")
                    for v in range(V):
                        vis, lost = C.visible_cells(hitcell[v], depth[v], limit_arr[v])
                        fh.write(f"{v},{vis},{lost}\n")
                cells_files[seed_s] = cells.as_posix()
            results[key] = {"rays_csv": rays_csv.as_posix(), "cells": cells_files, "views": V, "fov_scale": scale,
                            "sweep_tags": list(it["sweep"].keys()), "limits_dir": limits_dir.as_posix(),
                            "shadow_csv": shadow_csv.as_posix() if SHADOW_ON else None}
        return {"count": {"dir": _rel(ctx, out_dir), "items": results}}
    return Stage("count", guarded(fn, "count"),
                 "one tool pass per mesh and view set: the unlimited arm, the oracle, the cutoff per seed, the sweep")


def _clean(x: Any) -> Any:
    """JSON-safe copy: NaN and infinite numbers become null, numpy scalars become Python numbers."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    return x


def summary_stage():
    def fn(ctx: Context) -> Dict[str, Any]:
        items = ctx.out["count"]["items"]
        meshes = list(ctx.p["meshes"])
        viewsets = list(ctx.p["viewsets"])
        if any(f"{m}|{v}" not in items for m in meshes for v in viewsets):
            raise Incomplete("INCOMPLETE: the count is missing a mesh or a view set")
        table: Dict[str, Any] = {}
        oracle_tbl: Dict[str, Dict[str, float]] = {v: {} for v in viewsets}
        cutoff_tbl: Dict[str, Dict[str, float]] = {v: {} for v in viewsets}
        for vs in viewsets:
            for m in meshes:
                it = items[f"{m}|{vs}"]
                V = int(it["views"])
                rows = C.read_count_csv(it["rays_csv"])
                base = C.per_view(rows, "none", V)
                oracle_pct = C.median_pct(C.saving_percent(base, C.per_view(rows, "oracle", V)))
                oracle_tbl[vs][m] = oracle_pct
                seeds_out: Dict[str, Any] = {}
                seed_medians: List[float] = []
                for seed_s, cells_path in it["cells"].items():
                    cut = C.per_view(rows, f"cutoff_seed{seed_s}", V)
                    med = C.median_pct(C.saving_percent(base, cut))
                    seed_medians.append(med)
                    cells = np.loadtxt(cells_path, delimiter=",", skiprows=1, ndmin=2)
                    vis, lost = cells[:, 1], cells[:, 2]
                    with np.errstate(divide="ignore", invalid="ignore"):
                        share = np.where(vis > 0, lost / vis, np.nan)
                    with np.errstate(divide="ignore", invalid="ignore"):
                        per_ray = {
                            "none_hit_box": C.median_pct(base["hit_box"] / base["hit_rays"]),
                            "none_hit_tri": C.median_pct(base["hit_tri"] / base["hit_rays"]),
                            "cut_hit_box": C.median_pct(cut["hit_box"] / cut["hit_rays"]),
                            "cut_hit_tri": C.median_pct(cut["hit_tri"] / cut["hit_rays"]),
                            "none_miss_box": C.median_pct(base["miss_box"] / base["miss_rays"]),
                            "none_miss_tri": C.median_pct(base["miss_tri"] / base["miss_rays"]),
                            "cut_miss_box": C.median_pct(cut["miss_box"] / cut["miss_rays"]),
                            "cut_miss_tri": C.median_pct(cut["miss_tri"] / cut["miss_rays"]),
                        }
                    seeds_out[seed_s] = {
                        "cutoff_saving_pct": med,
                        "hits_lost_share": float(np.sum(cut["lost"]) / max(np.sum(base["hit_rays"]), 1.0)),
                        "hits_changed": float(np.sum(cut["changed"])),
                        "visible_cells": float(np.sum(vis)), "visible_cells_lost": float(np.sum(lost)),
                        "visible_cells_lost_share_median": C.median_pct(share),
                        "per_ray_hit_miss": per_ray,
                    }
                cutoff_tbl[vs][m] = C.mesh_cutoff_saving(seed_medians)
                with np.errstate(divide="ignore", invalid="ignore"):
                    none_all = {"box": C.median_pct(base["box"] / base["rays"]), "tri": C.median_pct(base["tri"] / base["rays"]),
                                "miss_share": C.median_pct(base["miss_rays"] / base["rays"])}
                sweep = {}
                for tag in it["sweep_tags"]:
                    sw = C.per_view(rows, f"sweep_{tag}", V)
                    sweep[tag] = C.median_pct(C.saving_percent(base, sw))
                table[f"{vs}|{m}"] = {"oracle_saving_pct": oracle_pct, "cutoff_saving_pct_min_over_seeds": cutoff_tbl[vs][m],
                                      "seeds": seeds_out, "none": none_all, "sweep_saving_pct": sweep,
                                      "views": V, "fov_scale": it["fov_scale"]}
        ok, oracle_text = C.oracle_reason(oracle_tbl)
        best = C.best_view_set(cutoff_tbl) if all(cutoff_tbl[v] for v in viewsets) else viewsets[0]
        passing = {v: C.count_passing(cutoff_tbl[v]) for v in viewsets}
        if ok:
            verdict = "GO" if passing[best] >= GATE_SPEC.at_least else "NO GO"
            reason = (f"{oracle_text}; the cutoff at the declared pair saves at least 5 % on {passing[best]} of "
                      f"{len(meshes)} meshes in {best} (needs {GATE_SPEC.at_least})")
        else:
            verdict, reason = "NO GO", oracle_text
        control, split, readout = _control_and_split(items, meshes, viewsets, cutoff_tbl)
        shadow = _shadow_block(items, meshes, viewsets) if SHADOW_ON else None
        md = _summary_md(ctx, table, meshes, viewsets, oracle_tbl, cutoff_tbl, verdict, reason, best,
                         _split_lines(split), _control_md(control, readout))
        if shadow is not None:
            md += "\n" + "\n".join(_shadow_md(shadow)) + "\n"
        (ctx.stage_dir / "summary.md").write_text(md, encoding="utf-8")
        (ctx.stage_dir / "summary.json").write_text(json.dumps(_clean({
            "verdict": verdict, "reason": reason, "view_set_for_gate": best, "table": table,
            "control": control, "control_readout": readout, "split": split, "shadow": shadow,
            "oracle": oracle_tbl, "cutoff": cutoff_tbl,
            "seconds": {k: v for k, v in ctx.out.items() if str(k).startswith("seconds_")}}),
            indent=2, allow_nan=False), encoding="utf-8")
        if ctx.mode == "quick":
            raise Incomplete("quick run: wiring only (one mesh, one seed, a few views, a small grid): never a verdict")
        if not ok:
            raise GateFailed(oracle_text)
        rows = [{"unit": m, "cutoff_saving_pct": cutoff_tbl[best][m]} for m in meshes]
        result = GATE_SPEC.evaluate(rows, expected=len(meshes))
        report = _rel(ctx, ctx.stage_dir / "summary.md")
        return ctx.decide_gate(result, report=report,
                               note=f"view set {best}: the cutoff saving at the declared pair per mesh, the lowest of its seeds; "
                                    "the oracle passed first")
    return Stage("summary", guarded(fn, "summary"), "summary.md and summary.json; the count rule through GateSpec")


def _control_and_split(items: Dict[str, Any], meshes: List[str], viewsets: List[str], cutoff_tbl: Dict[str, Dict[str, float]]):
    """The control arm per mesh and view set (median saving over views, its difference to the cutoff in points), the pooled
    miss/hit split of the cutoff (seed 1337 when present) and of the oracle, and the read-out line."""
    control: Dict[str, Dict[str, Any]] = {vs: {} for vs in viewsets}
    split: Dict[str, Any] = {}
    for vs in viewsets:
        bases, cut_arms, orc_arms = [], [], []
        seed0 = ""
        for m in meshes:
            it = items[f"{m}|{vs}"]
            V = int(it["views"])
            rows = C.read_count_csv(it["rays_csv"])
            base = C.per_view(rows, "none", V)
            seed0 = "1337" if "1337" in it["cells"] else next(iter(it["cells"]))
            cut = C.per_view(rows, f"cutoff_seed{seed0}", V)
            orc = C.per_view(rows, "oracle", V)
            ctl = C.per_view(rows, CONTROL_LABEL, V)
            ctl_pct = C.median_pct(C.saving_percent(base, ctl))
            cut_pct = cutoff_tbl[vs][m]
            control[vs][m] = {"cutoff_saving_pct_min_over_seeds": cut_pct, "control_saving_pct": ctl_pct,
                              "difference_points": cut_pct - ctl_pct,
                              "control_hit_miss": C.pooled_split([base], [ctl])}
            bases.append(base)
            cut_arms.append(cut)
            orc_arms.append(orc)
        split[vs] = {"seed": seed0, "cutoff": C.pooled_split(bases, cut_arms), "oracle": C.pooled_split(bases, orc_arms),
                     "meshes": len(meshes)}
    diffs = {vs: {m: control[vs][m]["difference_points"] for m in meshes} for vs in viewsets}
    return control, split, C.control_readout(diffs)


def _shadow_kind(rows_by_mesh: Dict[str, Any], meshes: List[str], vs: str, kind: str) -> Dict[str, Any]:
    """One light kind of one view set. Per mesh: the saving of the best possible arm, of each learned arm (the mesh value is
    the LOWEST of its seeds, the same rule as the primary read-out) and of the control, all against any_hit_no_limit
    (median over views, lights of this kind pooled), with the false shadows beside each saving: as a share of the exact
    shadow rays and of the lit rays. The directional kind has no learned arm (BLOCKED)."""
    best_tbl: Dict[str, float] = {}
    ctrl_tbl: Dict[str, float] = {}
    learned_tbl: Dict[str, float] = {}
    per_mesh: Dict[str, Any] = {}
    for m in meshes:
        rows, V = rows_by_mesh[m]
        base = C.shadow_per_view(rows, C.SHADOW_BASE, V, kind=kind)
        best = C.shadow_per_view(rows, C.SHADOW_BEST, V, kind=kind)
        ctrl = C.shadow_per_view(rows, C.SHADOW_CONTROL, V, kind=kind)
        best_tbl[m] = C.median_pct(C.saving_percent(base, best))
        ctrl_tbl[m] = C.median_pct(C.saving_percent(base, ctrl))
        learned_arms: Dict[str, Any] = {}
        for arm in C.shadow_arm_names(rows, kind):
            if not arm.startswith(C.SHADOW_LEARNED_PREFIX):
                continue
            d = C.shadow_per_view(rows, arm, V, kind=kind)
            learned_arms[arm] = {"saving_pct": C.median_pct(C.saving_percent(base, d)),
                                 "wrong": C.shadow_wrong_answers(d)}
        entry: Dict[str, Any] = {
            "best_saving_pct": best_tbl[m], "control_saving_pct": ctrl_tbl[m],
            "best_wrong": C.shadow_wrong_answers(best), "control_wrong": C.shadow_wrong_answers(ctrl),
            "backfacing_share_pct": C.shadow_backfacing_share_pct(base),
            "learned_arms": learned_arms, "learned_saving_pct": None, "learned_wrong": None,
        }
        if kind == C.LIGHT_KIND_POINT and not learned_arms:
            raise fc.StepFailed(f"{m} {vs}: point_at_eye rows carry no surface_from_light_* arm (no learned masks); "
                                "refusing to report a silent BLOCKED")
        if learned_arms:
            # the lowest of the seeds; its false shares go beside it
            worst = min(learned_arms, key=lambda a: (np.nan_to_num(learned_arms[a]["saving_pct"], nan=-1e9), a))
            learned_tbl[m] = C.mesh_cutoff_saving([v["saving_pct"] for v in learned_arms.values()])
            entry["learned_saving_pct"] = learned_tbl[m]
            entry["learned_wrong"] = learned_arms[worst]["wrong"]
        per_mesh[m] = entry
    has_learned = kind == "point_at_eye"
    learned_arg = learned_tbl if has_learned and len(learned_tbl) == len(meshes) else None
    verdict, text = C.shadow_verdict(best_tbl, learned_arg)
    lmc = C.shadow_learned_minus_control(learned_arg, ctrl_tbl)
    if learned_arg is not None:
        lmc_diffs = {m: learned_tbl[m] - ctrl_tbl[m] for m in meshes}
    else:
        lmc_diffs = None
    return {"verdict": verdict, "reason": text, "best_saving_pct": best_tbl, "control_saving_pct": ctrl_tbl,
            "learned_saving_pct": learned_arg, "learned_minus_control": lmc,
            "learned_minus_control_points": lmc_diffs, "best_minus_control": C.shadow_savings_line(best_tbl, ctrl_tbl),
            "meshes": per_mesh}


def _shadow_block(items: Dict[str, Any], meshes: List[str], viewsets: List[str]) -> Dict[str, Any]:
    """Shadow rays, per view set and per light kind (directional, point_at_eye). Each kind has its own shadow count rule
    line; the primary verdict is not touched. The point kind uses the learned masks at the recorded eyes; the directional
    kind keeps its learned arm BLOCKED."""
    out: Dict[str, Any] = {}
    for vs in viewsets:
        rows_by_mesh: Dict[str, Any] = {}
        for m in meshes:
            it = items[f"{m}|{vs}"]
            rows_by_mesh[m] = (C.read_shadow_csv(it["shadow_csv"]), int(it["views"]))
        out[vs] = {kind: _shadow_kind(rows_by_mesh, meshes, vs, kind)
                   for kind in (C.LIGHT_KIND_DIRECTIONAL, C.LIGHT_KIND_POINT)}
    return out


def _shadow_md(shadow: Dict[str, Any]) -> List[str]:
    lines = ["## Shadow rays (added 2026-11-27 on the owner's word; the count rule is unchanged; separate verdicts per light "
             "kind; the primary verdict above stays as it is)", "",
             "Weighted tests = 1.0 x box + 1.2 x triangle tests per shadow ray; saving against any_hit_no_limit (median over "
             "views, lights of the kind pooled; a learned mesh value is the lowest of its seeds). False shadows are shown as "
             "a share of the lit rays and of the declared rays: a saving with false shadows is not free. Back-facing hit points "
             "are not counted in any arm.", ""]
    for vs, kinds in shadow.items():
        for kind, s in kinds.items():
            lines += [f"**Shadow verdict, view set {vs}, {kind} lights: {s['verdict']}.** {s['reason']}", "",
                      s["learned_minus_control"], "", s["best_minus_control"], "",
                      "| mesh | best possible saving | best: false shadows (% of lit / % of declared) | learned saving | "
                      "learned: false shadows (% of lit / % of declared) | control saving | learned minus control (points) | "
                      "back-facing share |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|"]
            for m, r in s["meshes"].items():
                bw = r["best_wrong"]
                lw = r["learned_wrong"]
                if lw is None:
                    learned_cell = "BLOCKED | n/a"
                else:
                    learned_cell = (f"{_pct(r['learned_saving_pct'])} | {_pct(lw['false_of_lit_pct'])} / "
                                    f"{_pct(lw['false_of_declared_pct'])}")
                diff = "BLOCKED" if s["learned_minus_control_points"] is None else _pts(s["learned_minus_control_points"][m])
                lines.append(f"| {m} | {_pct(r['best_saving_pct'])} | {_pct(bw['false_of_lit_pct'])} / "
                             f"{_pct(bw['false_of_declared_pct'])} | {learned_cell} | {_pct(r['control_saving_pct'])} | "
                             f"{diff} | {_pct(r['backfacing_share_pct'])} |")
            lines.append("")
    return lines


def _pts(v: Any) -> str:
    return "n/a" if v is None or (isinstance(v, float) and v != v) else f"{v:.1f}"


def _split_lines(split: Dict[str, Any]) -> List[str]:
    """One sentence per view set, computed from the pooled split: where the cutoff's saved weighted tests come from."""
    return [C.split_sentence(vs, s["seed"], s["meshes"], s["cutoff"], s["oracle"]) for vs, s in split.items()]


def _control_md(control: Dict[str, Any], readout: str) -> List[str]:
    lines = ["## Control: the same tile limit without the learned surface (an added arm, decided in the owner's absence 2026-11-27; reported beside the rule, never part of it)", "", readout, ""]
    for vs, rows in control.items():
        lines += [f"View set {vs}:", "", "| mesh | cutoff saving (min of seeds) | control saving | difference (points) |",
                  "|---|---:|---:|---:|"]
        for m, r in rows.items():
            lines.append(f"| {m} | {_pct(r['cutoff_saving_pct_min_over_seeds'])} | {_pct(r['control_saving_pct'])} | "
                         f"{'n/a' if r['difference_points'] != r['difference_points'] else format(r['difference_points'], '.1f')} |")
        lines.append("")
    return lines


def _pct(v: Any) -> str:
    return "n/a" if v is None or (isinstance(v, float) and v != v) else f"{v:.1f} %"


def _summary_md(ctx: Context, table: Dict[str, Any], meshes: List[str], viewsets: List[str],
                oracle_tbl: Dict[str, Dict[str, float]], cutoff_tbl: Dict[str, Dict[str, float]],
                verdict: str, reason: str, best: str, split_lines: List[str], control_lines: List[str]) -> str:
    lines = [f"# Idea 197, step 1: the count ({ctx.mode} run)", "",
             "Untimed, CPU only. No network is trained. No timing claim.", "",
             f"**Verdict line: {verdict}.** {reason}", "", *split_lines, "",
             f"Stop rule: weighted tests = 1.0 x box + 1.2 x triangle tests; threshold 5 %; at least 4 of {len(meshes)} "
             f"meshes; the oracle first, then the cutoff at the declared pair ({DECL_T} tiles of {int(ctx.p['res']) // DECL_T} px, "
             f"margin {DECL_M:g} cell radius) in the view set with the most passing meshes ({best}). A mesh's cutoff saving is the "
             "lowest of its model seeds.", "",
             "Limit of the cutoff arm (fixed before any run): per tile, the largest of |centroid - eye| + r x (1 + margin) over the "
             "kept cells touching the tile; a tile touched by no kept cell gets 0.", ""]
    for vs in viewsets:
        lines += [f"## View set {vs} (fov scale {VIEWSETS[vs]['fov_scale']:g})", "",
                  "| mesh | oracle saving | cutoff saving (min of seeds) | none: box, tri per ray | miss share |",
                  "|---|---:|---:|---|---:|"]
        for m in meshes:
            t = table[f"{vs}|{m}"]
            nn = t["none"]
            lines.append(f"| {m} | {_pct(t['oracle_saving_pct'])} | {_pct(t['cutoff_saving_pct_min_over_seeds'])} | "
                         f"{nn['box']:.2f}, {nn['tri']:.2f} | {100 * nn['miss_share']:.1f} % |")
        lines += ["", "Per seed, cutoff at the declared pair (hit and miss split per ray: box and triangle tests, none to cutoff):", "",
                  "| mesh | seed | saving | hits lost (share of hit rays) | hits changed | visible cells lost (median share) | "
                  "hit: box | hit: tri | miss: box | miss: tri |", "|---|---|---:|---:|---:|---:|---|---|---|---|"]
        for m in meshes:
            for s, r in table[f"{vs}|{m}"]["seeds"].items():
                p = r["per_ray_hit_miss"]
                lines.append(f"| {m} | {s} | {_pct(r['cutoff_saving_pct'])} | {100 * r['hits_lost_share']:.3f} % | "
                             f"{int(r['hits_changed'])} | {_pct(None if r['visible_cells_lost_share_median'] is None else 100 * r['visible_cells_lost_share_median'])} | "
                             f"{p['none_hit_box']:.2f} to {p['cut_hit_box']:.2f} | {p['none_hit_tri']:.2f} to {p['cut_hit_tri']:.2f} | "
                             f"{p['none_miss_box']:.2f} to {p['cut_miss_box']:.2f} | {p['none_miss_tri']:.2f} to {p['cut_miss_tri']:.2f} |")
        lines.append("")
    lines += control_lines
    if SWEEP_EXTRA:
        lines += ["## Sweep (seed 1337, reported only, never a verdict)", "",
                  "| view set | mesh | " + " | ".join(f"T{t} m{m:g}" for t, m in [(DECL_T, DECL_M)] + SWEEP_EXTRA) + " |",
                  "|---|---|" + "---:|" * (1 + len(SWEEP_EXTRA))]
        for vs in viewsets:
            for m in meshes:
                t = table[f"{vs}|{m}"]
                cells = [_pct(t["seeds"][str(SWEEP_SEED)]["cutoff_saving_pct"])]
                cells += [_pct(t["sweep_saving_pct"].get(f"T{tt}_m{mg:g}")) for tt, mg in SWEEP_EXTRA]
                lines.append(f"| {vs} | {m} | " + " | ".join(cells) + " |")
        lines.append("")
    lines += ["## Seconds per stage (wall time of the stage, not a timing claim)", ""]
    for k, v in ctx.out.items():
        if str(k).startswith("seconds_"):
            lines.append(f"- {str(k)[len('seconds_'):]}: {v} s")
    lines += ["", "Scope: idea 183's held views (and wide views, fov doubled); the field's kept cells as 183 cuts them (f >= tau, "
              "outside the trained shells everything is kept), scored here in float64 on the CPU; the tree is one bvh-index "
              "build (bucket 4) over every triangle."]
    return "\n".join(lines) + "\n"


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(meshes=list(CFG["meshes"]), seeds=[int(s) for s in CFG["seeds"]], viewsets=list(VIEWSETS),
              res=int(CFG["res"]), views=None, sweep=True, shadow_res=int(SHADOW["light_res"]),
              point_offsets=[int(o) for o in SHADOW["point_light_view_offsets"]]),
    quick=dict(meshes=list(CFG["quick"]["meshes"]), seeds=[int(s) for s in CFG["quick"]["seeds"]],
               viewsets=list(CFG["quick"]["viewsets"]), res=int(CFG["quick"]["res"]), views=int(CFG["quick"]["views"]),
               sweep=False, shadow_res=int(CFG["quick"]["shadow_light_res"]),
               point_offsets=[int(o) for o in CFG["quick"]["shadow_point_offsets"]]),
)

STAGES = [source_stage(), tool_stage(), limits_stage(), count_stage(), summary_stage()]
TIMED_STAGES: List[str] = []  # untimed: no stage is a timing measurement

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    PIPE.main()
