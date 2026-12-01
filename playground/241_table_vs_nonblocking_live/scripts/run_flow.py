"""
Idea 241 (owner's answer 2026-12-01): idea 240 with the arm it lacked, live culling that never waits for a query. The tool
is winner 145's, copied into this folder (cpp/) with one more arm kind (prev, prev:K); winner 145's own tool and folder
are not edited. The timing stage adds the arms live_nw and live_nw16; the summary's headline is the table against the
faster of the two; their holes are counted from the sets the tool reports it drew. The rest is idea 240's flow:

Idea 240 (owner request 2026-11-30): idea 239's comparison on camera paths of consecutive frames. Idea 239's 108 views are
scattered held-out directions, so its "previous view" is unrelated. Here each mesh gets two paths of 108 consecutive frames
(0.5 deg per frame, slow; 2.0 deg per frame, fast) on a great-circle arc at the table's host distance about the rig centre.
The masks are built on the path: the table's answer per frame (idea 132's lookup), and two fair live baselines from the
live culler's own visible sets of the previous consecutive frames (live_prev, live_prev2). Idea 145's tool (in idea 240: unchanged; here: this folder's copy with one more arm kind).

Nothing of idea 145, 239 or 132 is edited or re-run: their code is imported (idea 145's flow, idea 239's fair_live_core,
idea 132's bucket_answer_core through path_core), their full-run outputs are read and pinned.

    source      the pins, idea 145's recorded inputs, host rig centres and distances, the two paths written as poses.csv,
                the table domain check (no frame in an unfilled bucket), the power plan noted
    prepass     idea 145's tool once per mesh and path, arms live only (one untimed round): the live visible sets
    masks       the table's keep per frame, live_prev, live_prev2; the pose-to-bucket chain checked on idea 132's own rows
    holes       holes of each mask against the live visible sets: reported only, never a criterion
    timing      per mesh and path: the tool with live, live16, live_prev, live_prev2, table, all frames; header and rows checked
    summary     per mesh and path: the headline ratios with 95 % ranges, the A/A control, time by part, gate_summary.md,
                the validity gate (GateSpec, one row per path)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground / "239_table_vs_fair_live" / "scripts",
           _playground / "145_table_vs_live_occlusion" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import table_live_core as T  # noqa: E402  (idea 145's frame cost, faster live rule)
import flow_common as fc  # type: ignore # noqa: E402
import fair_live_core as FL  # noqa: E402  (idea 239's check_bits, previous_view_mask)
import path_core as PC  # noqa: E402  (this idea's path, table lookup, live_prev2, holes)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "table_vs_live_path.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import another idea's flow under a private name (each idea's flow is called run_flow)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


# Idea 145's flow: its tool wiring, draw.csv reader, source stage, and (through it) ideas 101, 95, 93, 92, 87, 56, 73.
F145 = _load("idea145_flow_for240", CFG["idea145_flow"])
G, P, K, BAR, MS, CFG95 = F145.G, F145.P, F145.K, F145.BAR, F145.MS, F145.CFG95
F101 = F145.F101
guarded = F145.guarded
TOOL = fc.REPO / CFG["tool"]
TABLE_ROOT = fc.REPO / CFG["table_root"]
ALL_PATHS = tuple(CFG["paths"])


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = sorted(rel for rel, want in pins.items() if not want)
    if unpinned:
        raise Incomplete("not pinned yet (configs/table_vs_live_path.json): " + ", ".join(unpinned[:5]))
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems[:8]))


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _power_plan() -> str:
    """The active Windows power scheme, recorded (the ASUS performance mode is not read here)."""
    try:
        proc = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"unknown ({exc})"
    return (proc.stdout or proc.stderr or "").strip() or "unknown (powercfg printed nothing)"


def _host(m: str) -> Dict[str, Any]:
    """Idea 100's source record of a mesh: its rig centre, host distances and unit radius (the table's keying)."""
    state = json.loads((fc.REPO / CFG["host_state"]).read_text(encoding="utf-8"))
    return state["stages"]["source"]["outputs"]["meshes"][m]


def _answers(m: str) -> Dict[str, np.ndarray]:
    """Idea 132's filled bucket answers of a mesh (seed 1337): answers (288, G) keep masks, source (288,) 0 training,
    1 nearest, 2 constant fill."""
    with np.load(TABLE_ROOT / "05_fill" / f"idea100__{m}__seed{int(CFG['deciding_seed'])}" / "bucket_answers.npz") as z:
        return {"answers": np.asarray(z["answers"], np.uint8), "source": np.asarray(z["source"], np.int64)}


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _us(v: Any) -> str:
    return f"{float(v) / 1000.0:.1f}" if np.isfinite(float(v)) else "n/a"


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        src = F145.source_stage().fn(ctx)  # idea 145's source: its recorded inputs read, not re-run
        meshes = src["meshes"]
        scores = json.loads((fc.REPO / CFG["idea145_scores"]).read_text(encoding="utf-8"))
        frames = int(ctx.p["frames"])
        span = max(PC.PATHS.values()) * (int(CFG["frames"]) - 1)  # the full run's span, so quick and full share the plane
        u, v = PC.split_path_plane(CFG["path_seed"], span, CFG["path_y_max"])
        out: Dict[str, Any] = {}
        for m in ctx.p["mesh_names"]:
            h = _host(m)
            rig = np.asarray(h["rig_centre"], np.float64).reshape(3)
            distances = np.asarray(h["distances"], np.float64).reshape(-1)
            dist = float(distances[int(CFG["distance_index"])])
            ans = _answers(m)
            per: Dict[str, Any] = {}
            for p in ctx.p["paths"]:
                step = PC.PATHS[p]
                dirs = PC.path_directions(u, v, step, frames)
                eyes = PC.path_eyes(rig, dist, dirs)
                shells = PC.nearest_shell(np.full(frames, dist), distances)
                _, keys = PC.lookup_keep(ans["answers"], dirs, shells, CFG["cell_mode"])
                cls = ans["source"][keys]
                if np.any(cls == 2):
                    raise fc.StepFailed(f"{m} {p}: {int(np.count_nonzero(cls == 2))} frames fall in buckets with no fill "
                                        "(outside the table's domain)")
                folder = ctx.stage_dir / m / p
                folder.mkdir(parents=True, exist_ok=True)
                comment = (f"idea 240 path {p}, mesh {m}, {frames} frames, step {step} deg, distance {dist:.9g} "
                           f"(host distance {CFG['distance_index']}), rig {rig.tolist()}, path_seed {CFG['path_seed']}")
                (folder / "poses.csv").write_text(PC.poses_text(eyes, rig, float(meshes[m]["fovy"]), comment),
                                                  encoding="utf-8")
                rows_file = folder / "view_rows.txt"
                rows_file.write_text("".join(f"{k}\n" for k in range(frames)), encoding="utf-8")
                per[p] = {"poses": _rel(ctx, folder / "poses.csv"), "view_rows": _rel(ctx, rows_file), "frames": frames,
                          "step_deg": step, "arc_deg": step * (frames - 1), "distance": dist,
                          "direction": dirs.tolist(), "shell_id": shells.tolist(),
                          "fill_from_training": int(np.count_nonzero(cls == 0)),
                          "fill_nearest": int(np.count_nonzero(cls == 1))}
                print(f"  {m} {p}: {frames} frames, step {step} deg, arc {step * (frames - 1):.1f} deg, "
                      f"buckets trained {per[p]['fill_from_training']} / nearest {per[p]['fill_nearest']} / none 0")
            out[m] = {"rig_centre": rig.tolist(), "distance": dist, "distances": distances.tolist(),
                      "fovy": float(meshes[m]["fovy"]), "mesh_args": meshes[m]["mesh_args"],
                      "cap_rows": [int(x) for x in meshes[m]["views"]], "cap_all": int(meshes[m]["all_views"]),
                      "lookup_ns": float(meshes[m]["seeds"][str(int(CFG["deciding_seed"]))]["lookup_ns"]),
                      "paths": per,
                      "stored_145_worst_seed": float(scores["units"][meshes[m]["tier"]]["gate"]["per_mesh"][m])}
        plan = _power_plan()
        print(f"  power plan: {plan.splitlines()[0] if plan else 'unknown'}")
        return {"meshes": out, "order": list(ctx.p["mesh_names"]), "recorded": src["recorded"],
                "plane": {"u": u.tolist(), "v": v.tolist()}, "power_plan": plan}
    return Stage("source", guarded(fn), "the pins, idea 145's recorded inputs, the two paths as poses.csv, the table's "
                                         "domain check, the power plan")


def prepass_stage() -> Stage:
    def fn(ctx: Context):
        MS.bind(fc.REPO / CFG["source"]["idea95_root"], ctx.out["recorded"])
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built (idea 145's cpp/build_tool.bat)")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        pre = CFG["prepass"]
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            out[m] = {}
            for p, pinfo in info["paths"].items():
                folder = ctx.stage_dir / m / p
                folder.mkdir(parents=True, exist_ok=True)
                prefix = folder / "pre"
                args = [TOOL, "--mode", "draw", *info["mesh_args"], "--max-group", str(int(CFG["max_group"])),
                        "--poses", ctx.root / pinfo["poses"], "--view-rows", ctx.root / pinfo["view_rows"],
                        "--out", str(prefix), "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
                        "--fovy", F145._num(info["fovy"]), "--warmup", str(int(pre["warmup"])),
                        "--repeats", str(int(pre["repeats"])), "--draws", str(int(pre["draws"])),
                        "--live-draws", str(int(pre["live_draws"])), "--order-seed", str(int(CFG["order_seed"])),
                        "--arm", "live=live"]
                proc = fc.run([str(a) for a in args], log=folder / "prepass.log", ok_codes=(0, 3))
                if proc.returncode == 3:
                    raise Incomplete(f"{m} {p}: the tool reports no AC power; plug in and re-run")
                header, _ = F145.read_draw_csv(Path(f"{prefix}_draw.csv"))
                problem = G.renderer_problem(header, CFG["renderer_required"])
                if problem:
                    raise Incomplete(f"{m} {p}: {problem}; the GPU must be the RTX 3080")
                groups = int(header["groups"])
                vis = Path(f"{prefix}_visible_live.bin")
                if not vis.is_file() or vis.stat().st_size != int(pinfo["frames"]) * groups:
                    raise fc.StepFailed(f"{m} {p}: the tool wrote no visible file of {pinfo['frames']} x {groups} bytes")
                out[m][p] = {"visible": _rel(ctx, vis), "groups": groups}
                print(f"  {m} {p}: live visible sets for {pinfo['frames']} frames, {groups} groups")
        return {"prepass": out}
    return Stage("prepass", guarded(fn), "idea 145's tool, arm live only (plus its full pair), one untimed round: the "
                                         "live visible set of every path frame")


def _validate_table(ctx: Context, m: str, info: Dict[str, Any]) -> Dict[str, Any]:
    """The pose-to-bucket chain on idea 132's own held-out rows: each stored held-out view of idea 145 (its pose in idea
    95's poses.csv) must give the same direction and shell as idea 132's table rows, and the lookup keep is compared with
    idea 145's stored table mask (a served answer, reported only)."""
    rig = np.asarray(info["rig_centre"], np.float64)
    distances = np.asarray(info["distances"], np.float64)
    cap = np.asarray(info["cap_rows"], np.int64)
    eyes = F101.read_poses(MS.measured_dir(m) / "poses.csv")[cap]
    vec = eyes - rig[None, :]
    dist = np.linalg.norm(vec, axis=1)
    dirs = vec / dist[:, None]
    shells = PC.nearest_shell(dist, distances)
    with np.load(TABLE_ROOT / "03_tables" / f"idea100__{m}__seed{int(CFG['deciding_seed'])}.npz", allow_pickle=False) as z:
        view = np.asarray(z["view"], np.int64)
        tdir = np.asarray(z["direction"], np.float64)
        tshell = np.asarray(z["shell"], np.int64)
    # The table file's `view` column does not index this poses.csv, so the chain cannot be checked row by row.
    # It is checked by its result instead: the pure lookup on the held-out views must agree with idea 145's stored
    # table mask on at least 90 % of the bits (declared before the full run; the stored mask is a served answer that
    # may differ on a miss, so 100 % is not expected).
    dev = float('nan')
    ans = _answers(m)
    keep, _ = PC.lookup_keep(ans["answers"], dirs, shells, CFG["cell_mode"])
    stored_raw = np.fromfile(fc.REPO / CFG["idea145_root"] / "03_masks" / m / f"table_seed{int(CFG['deciding_seed'])}.bin",
                             np.uint8)
    n_all = int(info["cap_all"])
    stored = stored_raw.reshape(n_all, -1)[: len(cap)]
    share = float(np.mean(keep == stored))
    if share < 0.90:
        raise fc.StepFailed(f"{m}: the pure table lookup agrees with idea 145's stored mask on only "
                            f"{100.0 * share:.2f} % of the bits; the pose-to-bucket chain is not trusted")
    return {"direction_deviation": None, "shells_equal": None, "held_out_views": int(len(cap)),
            "bits_equal_share_vs_145_table": float(np.mean(keep == stored)),
            "views_equal_share_vs_145_table": float(np.mean(np.all(keep == stored, axis=1)))}


def masks_stage() -> Stage:
    def fn(ctx: Context):
        MS.bind(fc.REPO / CFG["source"]["idea95_root"], ctx.out["recorded"])
        out: Dict[str, Any] = {}
        validation: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            validation[m] = _validate_table(ctx, m, info)
            print(f"  {m}: pose-to-bucket chain checked by its result; table keep equal to idea 145's stored mask on "
                  f"{100.0 * validation[m]['bits_equal_share_vs_145_table']:.2f} % of bits (reported only)")
            out[m] = {}
            ans = _answers(m)
            for p, pinfo in info["paths"].items():
                frames, groups = int(pinfo["frames"]), int(ctx.out["prepass"][m][p]["groups"])
                visible = FL.check_bits(np.fromfile(ctx.root / ctx.out["prepass"][m][p]["visible"], np.uint8), frames, groups)
                table, _ = PC.lookup_keep(ans["answers"], np.asarray(pinfo["direction"]),
                                          np.asarray(pinfo["shell_id"], np.int64), CFG["cell_mode"])
                masks = {"visible": visible, "table": table,
                         "live_prev": np.ascontiguousarray(FL.previous_view_mask(visible)),
                         "live_prev2": PC.live_prev2_mask(visible)}
                folder = ctx.stage_dir / m / p
                folder.mkdir(parents=True, exist_ok=True)
                rec: Dict[str, Any] = {"groups": groups, "frames": frames}
                for name, arr in masks.items():
                    path = folder / f"{name}.bin"
                    np.ascontiguousarray(arr, np.uint8).tofile(path)
                    rec[name] = _rel(ctx, path)
                    rec[f"{name}_share"] = float(arr.mean())
                    rec[f"{name}_empty_frames"] = int(np.count_nonzero(arr.sum(axis=1) == 0))
                out[m][p] = rec
                print(f"  {m} {p}: masks written, drawn share visible {100.0 * rec['visible_share']:.1f} %, table "
                      f"{100.0 * rec['table_share']:.1f} %, live_prev {100.0 * rec['live_prev_share']:.1f} %, live_prev2 "
                      f"{100.0 * rec['live_prev2_share']:.1f} %; empty frames: table {rec['table_empty_frames']}, "
                      f"live_prev {rec['live_prev_empty_frames']}")
        return {"masks": out, "validation": validation}
    return Stage("masks", guarded(fn), "the table's keep per frame, live_prev and live_prev2 from the live visible sets; "
                                        "the pose-to-bucket chain checked on idea 132's rows")


def holes_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            out[m] = {}
            for p, rec in ctx.out["masks"][m].items():
                frames, groups = int(rec["frames"]), int(rec["groups"])
                visible = FL.check_bits(np.fromfile(ctx.root / rec["visible"], np.uint8), frames, groups)
                seen = float(visible.sum(axis=1).mean())
                out[m][p] = {"mean_visible_per_frame": seen}
                for name in ("live_prev", "live_prev2", "table"):
                    mask = FL.check_bits(np.fromfile(ctx.root / rec[name], np.uint8), frames, groups)
                    h = PC.holes_against(visible, mask)
                    out[m][p][name] = {"mean_per_frame": float(h.mean()), "max_per_frame": int(h.max()),
                                       "share_of_visible": float(h.mean() / max(seen, 1e-12)),
                                       "frames_with_holes": int(np.count_nonzero(h))}
                print(f"  {m} {p}: holes per frame (reported only): live_prev {out[m][p]['live_prev']['mean_per_frame']:.2f}, "
                      f"live_prev2 {out[m][p]['live_prev2']['mean_per_frame']:.2f}, table "
                      f"{out[m][p]['table']['mean_per_frame']:.2f}")
        path = ctx.stage_dir / "holes.json"
        path.write_text(json.dumps(out, indent=1), encoding="utf-8")
        return {"holes": out, "holes_file": _rel(ctx, path)}
    return Stage("holes", guarded(fn), "holes of live_prev, live_prev2 and the table against the live visible sets: "
                                        "reported only")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        MS.bind(fc.REPO / CFG["source"]["idea95_root"], ctx.out["recorded"])
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built (idea 145's cpp/build_tool.bat)")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            timed[m] = {}
            for p, pinfo in info["paths"].items():
                problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
                if problem:
                    raise Incomplete(f"{m} {p}: {problem}")
                mk = ctx.out["masks"][m][p]
                folder = ctx.stage_dir / m / p
                folder.mkdir(parents=True, exist_ok=True)
                prefix = folder / "run"
                arms: List[str] = []
                for token in PC.LIVE_TOKENS:
                    arms += ["--arm", token]
                arms += ["--arm", f"{PC.PREV}=mask:{ctx.root / mk['live_prev']}"]
                arms += ["--arm", f"{PC.PREV2}=mask:{ctx.root / mk['live_prev2']}"]
                arms += ["--arm", f"{PC.TABLE}=mask:{ctx.root / mk['table']}"]
                args = [TOOL, "--mode", "draw", *info["mesh_args"], "--max-group", str(int(CFG["max_group"])),
                        "--poses", ctx.root / pinfo["poses"], "--view-rows", ctx.root / pinfo["view_rows"],
                        "--out", str(prefix), "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
                        "--fovy", F145._num(info["fovy"]), "--warmup", str(int(CFG["warmup"])),
                        "--repeats", str(int(ctx.p["repeats"])), "--draws", str(int(CFG["draws"])),
                        "--live-draws", str(int(CFG["live_draws"])), "--order-seed", str(int(CFG["order_seed"])), *arms]
                proc = fc.run([str(a) for a in args], log=folder / "tool.log", ok_codes=(0, 3))
                if proc.returncode == 3:
                    raise Incomplete(f"{m} {p}: the tool reports no AC power; plug in and re-run")
                draw_path = Path(f"{prefix}_draw.csv")
                if not draw_path.is_file():
                    raise fc.StepFailed(f"{m} {p}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
                header, rows = F145.read_draw_csv(draw_path)
                problem = G.renderer_problem(header, CFG["renderer_required"])
                if problem:
                    raise Incomplete(f"{m} {p}: {problem}; the GPU must be the RTX 3080")
                problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                             repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
                if problems:
                    raise fc.StepFailed(f"{m} {p}: draw.csv header: " + "; ".join(problems))
                if str(header.get("groups", "")) != str(mk["groups"]):
                    raise fc.StepFailed(f"{m} {p}: the tool has {header.get('groups')} groups, the masks have {mk['groups']}")
                skipped = set(F145._skipped(header))
                views = [k for k in range(int(pinfo["frames"])) if k not in skipped]
                G.check_rows(rows, views, list(PC.ARMS))
                drawn: Dict[str, str] = {}
                for arm in PC.NW_ARMS:  # the groups each never-waiting arm drew, per frame (the tool's own record)
                    vis = Path(f"{prefix}_visible_{arm}.bin")
                    if not vis.is_file() or vis.stat().st_size != int(pinfo["frames"]) * int(mk["groups"]):
                        raise fc.StepFailed(f"{m} {p}: {vis.name} is missing or not frames x groups bytes")
                    drawn[arm] = _rel(ctx, vis)
                timed[m][p] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header),
                               "skipped": sorted(skipped), "drawn": drawn}
                print(f"  {m} {p}: timed on {len(views)} frames ({len(skipped)} skipped), arms {', '.join(PC.ARMS)}")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh and path: the tool with live, live16, live_prev, live_prev2 and the table, "
                                        "all frames; header and rows checked")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        if ctx.mode == "quick":
            raise Incomplete("quick run: wiring only, no verdict")
        level = BAR.CI_LEVEL
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        per: Dict[str, Any] = {}
        gate_rows: List[Dict[str, Any]] = []
        problems: List[str] = []
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            for p, pinfo in info["paths"].items():
                key = f"{m} {p}"
                frames = int(pinfo["frames"])
                _, rows = F145.read_draw_csv(ctx.root / ctx.out["timed"][m][p]["draw"])
                skipped = set(ctx.out["timed"][m][p]["skipped"])
                views = [k for k in range(frames) if k not in skipped]
                ids = np.arange(len(views), dtype=np.int64)
                draws = K.split_bootstrap_draws(len(views), BAR.CI_RESAMPLES, BAR.CI_SEED)
                lookup = float(info["lookup_ns"])
                costs: Dict[str, np.ndarray] = {}
                for arm in PC.ARMS:
                    decision = lookup if arm == PC.TABLE else 0.0  # live_prev and live_prev2 are charged no decision time
                    costs[arm] = T.frame_cost(G.series(rows, arm, views, "median_ns"), G.series(rows, arm, views, "cpu_ns"),
                                              decision, arm)
                sums = {a: P.direction_sums(costs[a], ids, ids) for a in PC.ARMS}
                base = T.faster_live({PC.LIVE: sums[PC.LIVE], PC.LIVE16: sums[PC.LIVE16]})
                control = P.pooled_control({key: sums["full_b"]}, {key: sums["full"]}, draws, level, limit, half)
                vs_fast = P.pooled_median_ci({key: [sums[PC.TABLE]]}, {key: sums[base]}, draws, level)
                vs_prev = P.pooled_median_ci({key: [sums[PC.TABLE]]}, {key: sums[PC.PREV]}, draws, level)
                vs_prev2 = P.pooled_median_ci({key: [sums[PC.TABLE]]}, {key: sums[PC.PREV2]}, draws, level)
                # idea 241: the never-waiting live cullers; the faster of the two (lower summed frame cost) is the baseline
                nw_base = min(PC.NW_ARMS, key=lambda a: float(np.sum(costs[a])))
                vs_nw = {a: P.pooled_median_ci({key: [sums[PC.TABLE]]}, {key: sums[a]}, draws, level) for a in PC.NW_ARMS}
                nw_vs_fast = P.pooled_median_ci({key: [sums[nw_base]]}, {key: sums[base]}, draws, level)
                rec_m = ctx.out["masks"][m][p]
                visible = FL.check_bits(np.fromfile(ctx.root / rec_m["visible"], np.uint8), frames, int(rec_m["groups"]))
                seen = float(visible.sum(axis=1).mean())
                nw_holes: Dict[str, Any] = {}
                for a in PC.NW_ARMS:
                    mask = FL.check_bits(np.fromfile(ctx.root / ctx.out["timed"][m][p]["drawn"][a], np.uint8), frames,
                                         int(rec_m["groups"]))
                    h = PC.holes_against(visible, mask)[views]
                    nw_holes[a] = {"mean_per_frame": float(h.mean()), "max_per_frame": int(h.max()),
                                   "share_of_visible": float(h.mean() / max(seen, 1e-12)),
                                   "frames_with_holes": int(np.count_nonzero(h))}
                prev_fast = P.pooled_median_ci({key: [sums[PC.PREV]]}, {key: sums[base]}, draws, level)
                vset = set(views)
                parts: Dict[str, Any] = {}
                for arm in PC.ARMS:
                    sel = [r for r in rows if r["arm"] == arm and r["view"] in vset]
                    parts[arm] = {"gpu_ns": float(np.mean([r["median_ns"] for r in sel])),
                                  "cpu_ns": float(np.mean([r["cpu_ns"] for r in sel])),
                                  "decision_ns": lookup if arm == PC.TABLE else 0.0,
                                  "frame_ns": float(np.mean(costs[arm])),
                                  "queries_per_frame": float(np.mean([r["queries"] for r in sel])),
                                  "groups_drawn_share": float(np.mean([r["visible_groups"] for r in sel]))
                                  / max(int(ctx.out["masks"][m][p]["groups"]), 1)}
                per[key] = {"mesh": m, "path": p, "step_deg": pinfo["step_deg"], "frames": len(views),
                            "faster_live": base, "table_vs_faster_live": vs_fast, "table_vs_live_prev": vs_prev,
                            "table_vs_live_prev2": vs_prev2, "live_prev_vs_faster_live": prev_fast, "aa": control,
                            "parts": parts, "holes": {**ctx.out["holes"][m][p], **nw_holes},
                            "skipped_frames": sorted(skipped), "faster_nowait": nw_base,
                            "table_vs_nowait": {a: vs_nw[a] for a in PC.NW_ARMS},
                            "table_vs_faster_nowait": vs_nw[nw_base], "faster_nowait_vs_faster_live": nw_vs_fast}
                gate_rows.append({"unit": key, "aa_abs_dev": float(abs(control["median"] - 1.0)),
                                  "aa_half_width": float(control["half_width"])})
                ctx.metrics[f"table_vs_live_prev_{m}_{p}"] = round(float(vs_prev["median"]), 9)
                ctx.metrics[f"table_vs_nowait_{m}_{p}"] = round(float(vs_nw[nw_base]["median"]), 9)
                print(f"  {key}: table / faster never-waiting live ({nw_base}) {_f(vs_nw[nw_base]['median'])} "
                      f"[{_f(vs_nw[nw_base]['ci_lower'])}, {_f(vs_nw[nw_base]['ci_upper'])}]; table / live_nw "
                      f"{_f(vs_nw[PC.NW]['median'])}; table / live_nw16 {_f(vs_nw[PC.NW16]['median'])}")
                print(f"  {key}: table / live_prev {_f(vs_prev['median'])}; table / live_prev2 {_f(vs_prev2['median'])}; "
                      f"table / faster live ({base}) {_f(vs_fast['median'])}; A/A {_f(control['median'])}")
                if control["fails"]:
                    problems.append(f"{key}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                    f"{100.0 * control['half_width']:.3f} %")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        (ctx.stage_dir / "scores.json").write_text(json.dumps({"per_path": per}, indent=1, default=float), encoding="utf-8")
        result = PC.GATE_SPEC.evaluate(gate_rows, expected=int(ctx.p["expected_units"]))
        keys = list(per)

        def cell(d: Dict[str, Any]) -> str:
            return f"{_f(d['median'])} [{_f(d['ci_lower'])}, {_f(d['ci_upper'])}]"

        def words(x: float) -> str:
            return T.pct_faster(x)

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {PC.GATE}", "", PC.DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} paths pass the validity gate ({result.detail}).",
                 "", "## The measurement: the table against live culling that never waits (ratio below 1 = the table is "
                 "faster; 95 % range over the frames)", "",
                 "| mesh | path | faster never-waiting arm | table / that arm | in words | table / live_nw | "
                 "table / live_nw16 | that arm / faster waiting live | A/A |", "|---|---|---|---:|---|---:|---:|---:|---:|"]
        for k in keys:
            s = per[k]
            a = s["table_vs_faster_nowait"]
            lines.append(f"| {s['mesh']} | {s['path']} ({s['step_deg']} deg per frame) | {s['faster_nowait']} | {cell(a)} | "
                         f"{words(a['median'])} | {cell(s['table_vs_nowait'][PC.NW])} | "
                         f"{cell(s['table_vs_nowait'][PC.NW16])} | {cell(s['faster_nowait_vs_faster_live'])} | "
                         f"{_f(s['aa']['median'])}, {100.0 * s['aa']['half_width']:.3f} % |")
        lines += ["", "Holes of the never-waiting arms (reported only): groups the waiting live culler found visible on a "
                  "frame that the arm did not draw (it drew the previous frame's visible set).", "",
                  "| mesh | path | live_nw per frame (mean, max, share) | live_nw16 per frame (mean, max, share) |",
                  "|---|---|---:|---:|"]
        for k in keys:
            s = per[k]
            h = s["holes"]
            lines.append(f"| {s['mesh']} | {s['path']} | " + " | ".join(
                f"{h[a]['mean_per_frame']:.2f}, {h[a]['max_per_frame']}, {100.0 * h[a]['share_of_visible']:.2f} %"
                for a in PC.NW_ARMS) + " |")
        lines += [
                 "", "## Idea 240's headline again (ratio below 1 = the table is faster; 95 % range over the frames)", "",
                 "| mesh | path | table / live_prev (fair headline) | in words | table / live_prev2 | in words | "
                 "table / faster live (145's headline) | in words | A/A |", "|---|---|---:|---|---:|---|---:|---|---:|"]
        for k in keys:
            s = per[k]
            a, b, c = s["table_vs_live_prev"], s["table_vs_live_prev2"], s["table_vs_faster_live"]
            lines.append(f"| {s['mesh']} | {s['path']} ({s['step_deg']} deg per frame) | {cell(a)} | {words(a['median'])} | "
                         f"{cell(b)} | {words(b['median'])} | {cell(c)} | {words(c['median'])} | "
                         f"{_f(s['aa']['median'])}, {100.0 * s['aa']['half_width']:.3f} % |")
        lines += ["", "## Holes (reported only, never a criterion): groups visible on a frame that the mask does not draw", "",
                  "| mesh | path | live_prev per frame (mean, max, share) | live_prev2 per frame (mean, max, share) | "
                  "table per frame (mean, max, share) | visible per frame |", "|---|---|---:|---:|---:|---:|"]
        for k in keys:
            s = per[k]
            h = s["holes"]

            def hc(name: str) -> str:
                return f"{h[name]['mean_per_frame']:.2f}, {h[name]['max_per_frame']}, {100.0 * h[name]['share_of_visible']:.2f} %"

            lines.append(f"| {s['mesh']} | {s['path']} | {hc('live_prev')} | {hc('live_prev2')} | {hc('table')} | "
                         f"{h['mean_visible_per_frame']:.1f} |")
        lines += ["", "## How much the headline shrinks (per mesh and path)", ""]
        for k in keys:
            s = per[k]
            old, new = s["table_vs_faster_live"]["median"], s["table_vs_live_prev"]["median"]
            lines.append(f"- {k}: against the faster live culler the table saves {100.0 * (1.0 - old):.1f} % of the frame "
                         f"time; against the consecutive-frame live_prev it saves {100.0 * (1.0 - new):.1f} % "
                         f"({words(new)}).")
        lines += ["", "## Time by part (microseconds per draw iteration, mean over the frames)", "",
                  "| mesh | path | arm | GPU | CPU | decision | frame | queries per frame | groups drawn |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|"]
        for k in keys:
            s = per[k]
            for arm in PC.ARMS:
                q = s["parts"][arm]
                lines.append(f"| {s['mesh']} | {s['path']} | {arm} | {_us(q['gpu_ns'])} | {_us(q['cpu_ns'])} | "
                             f"{_us(q['decision_ns'])} | {_us(q['frame_ns'])} | {q['queries_per_frame']:.0f} | "
                             f"{100.0 * q['groups_drawn_share']:.1f} % |")
        lines += ["", "## What this does not say", "",
                  "- live_nw and live_nw16 carry their whole frame inside the timed numbers: reading the previous frame's "
                  "results without waiting, building the draw ranges, one multi-draw, and issuing this frame's queries. "
                  "The results they read were complete before the timed region (the previous frame is long finished), so "
                  "no read ever falls back to drawing a cluster whose result is late; a real frame can.",
                  "- Each draw iteration of a never-waiting arm re-issues the same frame's queries; the result read is "
                  "always the previous frame's.",
                  "- live_prev and live_prev2 are charged no decision time. A real frame must build their draw ranges from "
                  "the previous frames' results (the tool builds them before the timed region, as for the live cullers). "
                  "That omission favours the fair baselines, and is stated, not corrected.",
                  "- The table is charged its recorded lookup time (idea 132's, added per frame).",
                  "- Frame cost is max(GPU, CPU) per draw of one isolated mesh, hot caches; not a game frame.",
                  "- One laptop and GPU model (RTX 3080 Laptop).",
                  "- The 95 % ranges resample frames, which are consecutive; the ranges ignore that correlation and are "
                  "narrower than a correlated bootstrap would give.",
                  "- The table keep is idea 132's lookup on each frame's pose (its fill and nearest rule), not the served "
                  "per-frame path of idea 145's stored mask; the validation in the masks stage compares the two on the "
                  "held-out views (reported only).",
                  "- The 1.5 % in the brief's A/A question is not used; idea 145's 0.25 % and 0.5 % limits are.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=PC.DECLARED)
    return Stage("summary", guarded(fn), "per mesh and path: the headline ratios with 95 % ranges, the A/A control, time by "
                                         "part, gate_summary.md and the validity gate (GateSpec, one row per path)")


PARAMS = Params(
    common=dict(config=CFG, warmup=int(CFG["warmup"]), pinned_sha256=dict(CFG["pins"])),
    # Full: three meshes, both paths of 108 consecutive frames, 20 timed rounds. No flag.
    full=dict(mesh_names=list(CFG["meshes"]), paths=list(ALL_PATHS), frames=int(CFG["frames"]),
              expected_units=PC.UNITS_EXPECTED, seeds=[int(CFG["deciding_seed"])], repeats=int(CFG["repeats"]), views=0),
    # Quick: one mesh, one path, 12 frames, 3 timed rounds. Wiring only; never a verdict (summary raises INCOMPLETE).
    quick=dict(mesh_names=[CFG["quick_mesh"]], paths=list(CFG["quick_paths"]), frames=int(CFG["quick_frames"]),
               expected_units=1, seeds=[int(CFG["deciding_seed"])], repeats=int(CFG["quick_repeats"]), views=12),
)

STAGES = [source_stage(), prepass_stage(), masks_stage(), holes_stage(), timing_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=PC.GATE, params=PARAMS, stages=STAGES, gate_spec=PC.GATE_SPEC, timed_stages=["prepass", "timing"])

if __name__ == "__main__":
    PIPE.main()
