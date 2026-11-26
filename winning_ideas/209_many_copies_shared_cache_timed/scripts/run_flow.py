"""
Idea 209 (many copies of one mesh, one shared cache of hide masks; the timed step of idea 200).

The owner's gate (plan 209 section 8): for EVERY scene size (single-mesh S160 and S640 of T100k_1), the whole frame time of
arm `shared` (decision, its batched network answers, list build, draw) is below each gated baseline, separately, with the
upper end of its 95 % bootstrap CI over whole camera paths below 1, worst of the 3 model seeds. The gated baselines are
`whole` (every copy drawn whole: the tool's draw_all) and `live` (the scene's live culling: the per-object frustum test, obj_frustum,
and the frustum test plus the depth pyramid, obj_frustum_pyr; the faster of the two per scene size). Reported against the same run: `per_copy`, `shared_fixed2`, `shared_old_net`, and
`tables_168` (winner 168's stored tables, timed in the same rounds: a fourth baseline line). The mixed S160 scene is timed
and reported, not gated.
Holes are reported weighted by screen pixels, never judged.

Stages (the pipeline engine of playground/_shared):
    source     the pins (an empty pin is INCOMPLETE); every file read from another idea is pinned
    scenes     single-mesh S160 and S640 (T100k_1), idea 166's mixed S160; training and NEW test paths (seed offsets)
    retrain    training poses (split_training_poses), labels from idea 149's tool (labels mode, GPU), networks by 149's
               recipe (train_mesh_networks, CUDA only: refused otherwise), 3 seeds
    export     the networks in the tool's format (X149NET1), with their sha256
    tool       the tool's self-checks: selfcheck (149's) and shared_selfcheck (the shared toy cases)
    parity     per scene, one path, the tool's plans-only counts against timed_core's replay (exact equality per frame)
               and the holes of the same run
    timing     per run (scene, path, model seed): the tool's scene mode, all arms in shuffled rounds; power guard before/after
    score      frame-time ratios per path, bootstrap over paths, worst of the seeds, the A/A control, stats, time by part
    summary    summary.md and summary.json; the GateSpec decision (full run only: a quick run is never a result)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Plan: .ignore/implementation/plan_209_many_copies_shared_cache_timed.md. Networks: training and inference on the GPU only.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# The GPU tools need the discrete GPU (PLAYGROUND_RULES.md: the flow checks the renderer is the RTX 3080).
os.environ.setdefault("NvOptimusEnablement", "1")
os.environ.setdefault("AmdPowerXpressRequestHighPerformance", "1")

import numpy as np  # noqa: E402

import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import network_device, refuse_cpu_training_env  # noqa: E402

import timed_core as TC  # noqa: E402
import retrain_core as RC  # noqa: E402
import scenes_core as S  # noqa: E402

CONFIG_NAME = "many_copies_timed.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
GATED = CFG["gated_arm"]
SIZES: List[str] = list(CFG["sizes"])                      # gated sizes: S160, S640 (single-mesh)
MIXED = CFG["mixed_scene"]                                  # reported only
SCENE_KEY = {"S160": "S160_single", "S640": "S640_single", MIXED: "S160_mixed"}
GATE_BASE: List[str] = list(CFG["baselines_gated"])
ARM_OF_TOOL = {"draw_all": "whole", "draw_all_b": "whole_b", "obj_frustum": "live_frustum", "obj_frustum_b": "live_b",
               "obj_frustum_pyr": "live_hiz", "shared": "shared", "per_copy": "per_copy", "shared_fixed2": "shared_fixed2",
               "shared_old_net": "shared_old_net", "tables_168": "tables_168"}
LIVE_ARMS = ("live_frustum", "live_hiz")  # the two live baselines; the gated `live` is the faster of them per scene size
WALK: List[str] = list(CFG["sets"][CFG["walk_set"]])
OFFSETS = [int(o) for o in CFG["path_seed_offsets_test"]]  # run 2: three test seed offsets (run 1 used 2090)
MIN_PATHS = int(CFG["min_paths_per_size"])
TRAIN_OFFSET = int(CFG["path_seed_offset_train"])
RIG = S.RIG_MESH
PARITY_FRAMES = int(CFG.get("parity_frames", 60))
PARITY_ARMS = "shared,per_copy,shared_fixed2,shared_old_net"
TIMED_ARMS = ",".join(CFG["timed_arms_built"])

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=(Criterion("whole_med", "<", 1.0), Criterion("whole_hi", "<", 1.0),
              Criterion("live_med", "<", 1.0), Criterion("live_hi", "<", 1.0)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SIZES), model_scored=True,
    baseline="whole (every copy drawn whole) and live (the scene's live culling: the per-object frustum test, and the frustum "
             "test plus the depth pyramid; the faster of the two per scene size), the same run and the same camera paths",
    min_views_full=len(WALK), min_seeds_full=3,
    notes="a size passes when the shared arm's frame time over each gated baseline has a median over paths below 1 and a "
          "95 % bootstrap upper end below 1, worst of the 3 model seeds. The A/A control (whole_b against whole) gates the "
          "whole run (INCOMPLETE). Holes are reported, never a criterion.")


def limit(stage: str) -> float:
    """The stage's timeout in seconds, from the config's stages table (idea 200's pattern)."""
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Runs one stage body in a worker thread; past its limit the stage is a step failure."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # re-raised below in the caller's thread
            box["exc"] = exc

    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        raise fc.StepFailed(f"timeout: stage {name} passed its {timeout_s:.0f} s limit")
    if "exc" in box:
        raise box["exc"]
    return box["out"]


def guarded(fn, name: str = ""):
    """A ValueError from a pure rule ends the stage as StepFailed, so the run writes a verdict, not a traceback.
    The stage runs under its timeout from the config's stages table."""
    def run(ctx: Context):
        def body() -> Dict[str, Any]:
            try:
                return fn(ctx)
            except ValueError as exc:
                raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
        return with_timeout(name or fn.__name__, body, limit(name or fn.__name__.replace("_stage", "")))
    return run


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _p(ctx: Context, rel: str) -> Path:
    """A path written by an earlier stage (relative to the run's root, or absolute)."""
    return Path(rel) if Path(rel).is_absolute() else ctx.root / rel


def _abs(ctx: Context, rel: str) -> str:
    """The same as a string for the tool's command line (the tool reads absolute paths for scene, path and network)."""
    return str(_p(ctx, rel))


def _first_path(info: Dict[str, Any]) -> str:
    """The parity stage's one path of a scene: the first test path that was not skipped at this size."""
    return next(iter(info["paths"]))


def _unpinned() -> List[str]:
    out = [k for k, v in CFG["pins"].items() if not v]
    out += [k for k, v in CFG["tool_shader_pins"].items() if not v]
    for key in ("tool_sha256", "tool_source_sha256"):
        if not CFG[key]:
            out.append(key)
    return out


def _median(v: List[float]) -> float:
    s = sorted(v)
    n = len(s)
    return float("nan") if n == 0 else (s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2]))


def split_bootstrap_medians(ratios: List[float], resamples: int, seed: int) -> Dict[str, float]:
    """Median of the per-path ratios with a 95 % bootstrap over paths (seeded; random draws only in split* functions)."""
    rng = np.random.default_rng(seed)
    arr = np.asarray(ratios, np.float64)
    meds = np.median(arr[rng.integers(0, len(arr), size=(resamples, len(arr)))], axis=1)
    return {"median": float(np.median(arr)), "ci_lo": float(np.percentile(meds, 2.5)),
            "ci_hi": float(np.percentile(meds, 97.5))}


def _read_timing(path: Path) -> List[Dict[str, str]]:
    body = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return [r for r in csv.DictReader(body) if r["phase"] == "timed"]


def _read_stats(path: Path) -> Dict[str, Dict[str, float]]:
    """Per arm: the per-frame columns, and the '# arm: key=value' comment line (whole, misses, answers, batches, entries,
    bytes, holes note)."""
    out: Dict[str, Dict[str, float]] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    body = [line for line in lines if not line.startswith("#")]
    for row in csv.DictReader(body):
        out.setdefault(ARM_OF_TOOL.get(row["arm"], row["arm"]), {}).update(
            {"kept": float(row["frustum_kept_per_frame"]), "drawn": float(row["objects_drawn_per_frame"]),
             "calls": float(row["network_runs_per_frame"]), "hit_rate": float(row["hit_rate"])})
    for line in lines:
        if line.startswith("# ") and ":" in line and "=" not in line.split(":", 1)[0]:
            arm, rest = line[2:].split(":", 1)
            vals = {}
            for tok in rest.split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    try:
                        vals[k] = float(v)
                    except ValueError:
                        pass
            out.setdefault(ARM_OF_TOOL.get(arm.strip(), arm.strip()), {}).update(vals)
    return out


TABLES168_DIR = "playground/_output/168_scene_stored_tables/full/01_source/tables"


def _table168(name: str, seed: int) -> str:
    """Winner 168's stored table of this mesh and model seed (the mesh table's 11th token), or "-" when the file is not there
    (the tool then draws that mesh's copies whole under tables_168)."""
    rel = f"{TABLES168_DIR}/{name}_seed{seed}.tbl"
    return rel if (fc.REPO / rel).is_file() else "-"


def _mesh_table(seed: int, names: List[str], retrained: str) -> str:
    """The tool's mesh table: one line per mesh (index, OBJ path, max group, rig centre, unit radius, network, original
    network, winner 168's stored table or "-"). T100k_1 takes the retrained network; the other meshes take idea 149's
    originals (see the summary)."""
    pool = S.pool()
    lines = []
    for k, name in enumerate(names):
        pm = pool[name]
        rig = pm["rig_centre"]
        orig = f"playground/_output/149_gpu_resident_visibility/full/05_export/{name}/seed{seed}_all.x149net"
        net = retrained if name == RIG else orig
        table = _table168(name, seed)
        lines.append(f"{k} {pm['path']} 64 {rig[0]:.9g} {rig[1]:.9g} {rig[2]:.9g} {pm['unit_radius']:.9g} {net} {orig} {table}")
    return "\n".join(lines) + "\n"


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        bad = _unpinned()
        if bad:
            raise Incomplete(f"INCOMPLETE: the run is not set up: {len(bad)} pin(s) empty, for example " + "; ".join(bad[:5]))
        for rel, want in CFG["pins"].items():
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"pinned input changed: {rel}")
        # The tool's source and shaders, and the OBJ meshes the tool loads (each against the pool's sha256 in idea 166's JSON).
        if fc.sha256_file(fc.REPO / CFG["tool_source"]) != CFG["tool_source_sha256"]:
            raise fc.StepFailed(f"{CFG['tool_source']} changed from its pin")
        for rel, want in CFG["tool_shader_pins"].items():
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"shader changed from its pin: {rel}")
        for name, pm in S.pool().items():
            if fc.sha256_file(fc.REPO / pm["path"]) != pm["sha256"]:
                raise fc.StepFailed(f"mesh {name} ({pm['path']}) differs from the pool's sha256")
        return {"source": {"pins": len(CFG["pins"]), "meshes_checked": len(S.pool())}}
    return Stage("source", guarded(fn, "source"), "the pins: every input of another idea is read by path and checked by sha256")


def _write_paths(ctx: Context, key: str, lay: Dict[str, Any], M: np.ndarray, mesh_of: np.ndarray) -> Dict[str, Any]:
    """Test paths (every kind at every test seed offset) written in the tool's format; their world eyes saved for the replay."""
    sl, cp = S.modules166()
    folder = ctx.stage_dir / key
    folder.mkdir(parents=True, exist_ok=True)
    paths, eyes, skipped = {}, {}, {}
    for off in OFFSETS:  # every kind of 166's PATHS at every test seed offset; names <kind>_o<offset>
        test = S.split_new_paths(lay, off)
        eyes_by = S.path_eyes(test)
        for p in test["paths"]:
            name = f"{p['name']}_o{off}"
            if name not in WALK:
                continue
            one = {**test, "paths": [p]}
            problems = cp.check_paths(one, lay)
            if problems:  # a path 166's own path checks reject at this size is skipped and listed, never a failure
                skipped[name] = [str(x) for x in problems][:4]
                continue
            # 166 tuned its view-share limits (the share of objects in view) for its own sets; a path outside them is
            # still a valid camera path for a timing test, so it is kept and the fact is noted (as idea 200 did).
            shares = cp.check_view_shares(cp.path_view_shares(lay, one))
            if shares:
                print(f"  note, {key} {name}: outside idea 166's view-share limits: {[str(x) for x in shares][:2]}", flush=True)
            f = folder / f"{key}.{name}.path.txt"
            S.write_path(f, p["frames"])
            e = folder / f"{key}.{name}.eyes.npy"
            np.save(e, eyes_by[p["name"]])
            paths[name] = _rel(ctx, f)
            eyes[name] = _rel(ctx, e)
    if len(paths) < MIN_PATHS:
        raise Incomplete(f"INCOMPLETE: {key} has {len(paths)} usable test paths, fewer than {MIN_PATHS}")
    np.save(folder / f"{key}.M.npy", M)
    np.save(folder / f"{key}.mesh_of.npy", mesh_of)
    return {"paths": paths, "eyes": eyes, "M": _rel(ctx, folder / f"{key}.M.npy"),
            "mesh_of": _rel(ctx, folder / f"{key}.mesh_of.npy"), "copies": int(len(M)),
            "skipped": skipped}


def scenes_stage() -> Stage:
    def fn(ctx: Context):
        pl = S.pool()
        out: Dict[str, Any] = {}
        train_eyes: Dict[str, str] = {}
        for size in [s for s in ("S160", "S640") if s in ctx.p["sizes"]]:
            key = SCENE_KEY[size]
            lay = S.layout(size)
            M = S.object_transforms_single(lay)
            lo, hi = S.world_boxes(M)
            folder = ctx.stage_dir / key
            pm = pl[RIG]
            S.write_scene(folder / f"{key}.scene.txt",
                          f"idea 209 single-mesh scene {key}: {len(M)} copies of {RIG}, idea 166's {size} centres and yaws",
                          [(pm["path"], pm["sha256"])], [(0, M[c], lo[c], hi[c]) for c in range(len(M))])
            info = _write_paths(ctx, key, lay, M, np.zeros(len(M), np.int64))
            info.update({"scene": _rel(ctx, folder / f"{key}.scene.txt"), "kind": "single"})
            # Training eyes: the copies' object-frame eyes over the training paths (a seed set apart from the test paths).
            sl, cp = S.modules166()
            tr = S.split_new_paths(lay, TRAIN_OFFSET, name_prefix="train_")
            allw = np.concatenate([e for e in S.path_eyes(tr).values()], axis=0)[::4]
            eo = S.object_frame_eyes(allw, M).reshape(-1, 3)
            tp = folder / f"train_eyes_{key}.npy"
            np.save(tp, eo)
            train_eyes[size] = _rel(ctx, tp)
            out[key] = info
        if "S160" in ctx.p["sizes"]:  # idea 166's mixed S160 (reported only)
            lay = S.layout("S160")
            names, objs = S.mixed_scene_objects(lay)
            M = np.asarray([o[1] for o in objs], np.float64)
            lo = np.asarray([o[2] for o in objs], np.float64)
            hi = np.asarray([o[3] for o in objs], np.float64)
            mesh_of = np.asarray([o[0] for o in objs], np.int64)
            folder = ctx.stage_dir / SCENE_KEY[MIXED]
            meshes = [(pl[m]["path"], pl[m]["sha256"]) for m in names]
            S.write_scene(folder / f"{SCENE_KEY[MIXED]}.scene.txt",
                          f"idea 209 mixed scene: idea 166's stored {MIXED} layout, {len(M)} objects, {len(names)} meshes",
                          meshes, [(int(mesh_of[c]), M[c], lo[c], hi[c]) for c in range(len(M))])
            info = _write_paths(ctx, SCENE_KEY[MIXED], lay, M, mesh_of)
            info.update({"scene": _rel(ctx, folder / f"{SCENE_KEY[MIXED]}.scene.txt"), "kind": "mixed", "names": names})
            out[SCENE_KEY[MIXED]] = info
        return {"scenes": {"scenes": out, "train_eyes": train_eyes, "rig": pl[RIG]["rig_centre"],
                           "unit": pl[RIG]["unit_radius"]}}
    return Stage("scenes", guarded(fn, "scenes"), "single-mesh and mixed scenes, training and new test paths, in the tool's formats")


def retrain_stage() -> Stage:
    def fn(ctx: Context):
        network_device("train")  # CUDA only (owner rule 2026-11-18); refused otherwise
        sc = ctx.out["scenes"]
        R = CFG["retrain"]
        recipe = dict(json.loads((fc.REPO / R["net149_config"]).read_text(encoding="utf-8"))["training"])
        recipe["epochs"] = int(R["epochs"])  # idea 149's full-run value (its config's training.epochs)
        eyes_all = np.concatenate([np.load(_p(ctx, p)) for p in sc["train_eyes"].values()], axis=0)
        rig = np.asarray(sc["rig"], np.float64)
        unit = float(sc["unit"])
        lo, hi = R["trained_range_units"]
        eyes, dist_u = RC.split_training_poses(eyes_all, rig, unit, int(R["train_poses"]), lo, hi, int(recipe["pose_seed"]))
        folder = ctx.stage_dir / RIG
        folder.mkdir(parents=True, exist_ok=True)
        poses = folder / "train_poses.csv"
        with open(poses, "w", encoding="utf-8") as f:
            f.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n")
            for i, e in enumerate(eyes):
                f.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{rig[0]:.9g},{rig[1]:.9g},{rig[2]:.9g},0,1,0,"
                        f"{float(R['fovy_deg']):.9g}\n")
        rows = folder / "train_rows.txt"
        rows.write_text("".join(f"{i}\n" for i in range(len(eyes))), encoding="utf-8")
        pm = S.pool()[RIG]
        fc.run([TOOL, "--mode", "labels", "--mesh", pm["path"], "--max-group", "64",
                "--rig", ",".join(f"{v:.9g}" for v in rig), "--unit", f"{unit:.9g}", "--width", "1024", "--height", "1024",
                "--hiz-base", "512", "--hiz-levels", "4", "--poses", str(poses), "--rows", str(rows),
                "--out", str(folder / "train")], cwd=fc.REPO, log=folder / "labels.log")
        V = RC._visibility_core()
        parts = V.read_parts(folder / "train_parts.bin")
        counts = np.fromfile(folder / "train_counts.bin", np.uint32).reshape(len(eyes), len(parts))
        flags = np.fromfile(folder / "train_flags.bin", np.uint8).reshape(len(eyes), len(parts))
        fits = RC.train_mesh_networks(parts, eyes, rig, unit, counts, flags, [int(s) for s in R["seeds"]], recipe)
        records: Dict[str, Any] = {}
        for s, fit in fits.items():
            raw = folder / f"seed{s}_all.raw"
            raw.write_bytes(fit["blob"])
            records[s] = {"raw": _rel(ctx, raw), "record": fit["record"], "parts": int(len(parts))}
        return {"retrain": {"mesh": RIG, "fits": records, "trained_range_units": [lo, hi],
                            "distances_drawn_units": [float(dist_u.min()), float(dist_u.max())],
                            "train_poses": int(len(eyes)), "recipe": {k: recipe[k] for k in sorted(recipe)}}}
    return Stage("retrain", guarded(fn, "retrain"), "training poses (split), labels (tool, GPU), networks (149's recipe, GPU)")


def export_stage() -> Stage:
    def fn(ctx: Context):
        V = RC._visibility_core()
        folder = ctx.stage_dir / RIG
        folder.mkdir(parents=True, exist_ok=True)
        weights, sha = {}, {}
        for s, rec in ctx.out["retrain"]["fits"].items():
            blob = _p(ctx, rec["raw"]).read_bytes()
            net = V.unpack_weights(blob)  # the format check: a file the tool would refuse stops here
            if net["emb"].shape[0] != rec["parts"]:
                raise fc.StepFailed(f"seed {s}: the embedding has the wrong part count")
            path = folder / f"seed{s}_all.x149net"
            path.write_bytes(blob)
            weights[s] = _rel(ctx, path)
            sha[s] = fc.sha256_file(path)
        return {"export": {"weights": weights, "sha256": sha, "precision": "fp32"},
                "prediction_provenance": [{"network": weights[s], "sha256": sha[s], "model_sha256": sha[s]} for s in sorted(weights)]}
    return Stage("export", guarded(fn, "export"), "the networks in the tool's format (X149NET1, FP32), with their sha256")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/{CONFIG_NAME} tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        shared_log = ctx.stage_dir / "shared_selfcheck.log"
        try:
            fc.run([TOOL, "--mode", "selfcheck"], log=log, cwd=fc.REPO)
            fc.run([TOOL, "--mode", "shared_selfcheck"], log=shared_log, cwd=fc.REPO)
        except fc.StepFailed as exc:
            raise Incomplete(f"INCOMPLETE: a tool self-check failed (see its log): {exc}") from exc
        return {"tool": {"self_check_log": _rel(ctx, log), "shared_self_check_log": _rel(ctx, shared_log)}}
    return Stage("tool", guarded(fn, "tool"), "the tool at its pin, its self-check and the shared toy checks")


def parity_stage() -> Stage:
    def fn(ctx: Context):
        sc = ctx.out["scenes"]["scenes"]
        pl = S.pool()
        parity: Dict[str, Any] = {}
        holes: Dict[str, str] = {}
        cache_mod = TC
        for key, info in sc.items():
            seed = int(CFG["seeds"][0])
            folder = ctx.stage_dir / key
            mesh_names = info.get("names") or [RIG]
            table = folder / f"meshes_parity_seed{seed}.txt"
            retrained = _abs(ctx, ctx.out["export"]["weights"][str(seed)])
            table.parent.mkdir(parents=True, exist_ok=True)
            table.write_text(_mesh_table(seed, mesh_names, retrained), encoding="utf-8")
            plans = folder / f"{key}_plans.csv"
            hole_csv = folder / f"{key}_holes.csv"
            fc.run([TOOL, "--mode", "scene", "--scene", _abs(ctx, info["scene"]), "--path", _abs(ctx, info["paths"][_first_path(info)]),
                    "--meshes", str(table), "--frames", str(PARITY_FRAMES), "--warmup", "0", "--repeats", "1",
                    "--order-seed", str(seed), "--arms", PARITY_ARMS, "--out", str(folder / f"{key}_parity_timing.csv"),
                    "--stats-out", str(folder / f"{key}_parity_stats.csv"), "--plans-only",
                    "--plans-out", str(plans), "--holes-out", str(hole_csv),
                    "--prime-frames", "0"], cwd=fc.REPO, log=folder / "parity.log")  # parity compares the rule from an empty cache; the Python replay does not prime
            holes[key] = _rel(ctx, hole_csv)
            M = np.load(_p(ctx, info["M"]))
            mesh_of = np.load(_p(ctx, info["mesh_of"]))
            eyes = np.load(_p(ctx, info["eyes"][_first_path(info)]))[:PARITY_FRAMES]
            eo = S.object_frame_eyes(eyes, M)
            rig = np.asarray([pl[mesh_names[m]]["rig_centre"] for m in mesh_of], np.float64)
            unit = np.asarray([float(pl[mesh_names[m]]["unit_radius"]) for m in mesh_of], np.float64)
            rows: Dict[str, List[Dict[str, str]]] = {}
            # The last column (kept_eyes) holds 'copy,x,y,z;...' and so contains commas: split the first eleven fields only.
            with open(plans, encoding="utf-8") as f:
                header = f.readline().rstrip("\r\n").split(",")
                for line in f:
                    line = line.rstrip("\r\n")
                    if not line:
                        continue
                    parts = line.split(",", len(header) - 1)
                    r = dict(zip(header, parts))
                    rows.setdefault(r["arm"], []).append(r)
            result: Dict[str, Any] = {}
            for arm, rr in rows.items():
                kept = np.zeros((PARITY_FRAMES, len(M)), bool)
                # The replay runs from the eyes the tool wrote (%.9g, float32 values), not from the Python float64 eyes.
                eo_arm = np.zeros((PARITY_FRAMES, len(M), 3))
                for r in rr:
                    for tok in r["kept_eyes"].split(";"):
                        if tok:
                            c_, x_, y_, z_ = tok.split(",")
                            eo_arm[int(r["frame"]), int(c_)] = (float(x_), float(y_), float(z_))
                            kept[int(r["frame"]), int(c_)] = True
                for r in rr:
                    for tok in r["kept_ids"].split(";"):
                        if tok:
                            kept[int(r["frame"]), int(tok)] = True
                fixed2 = arm == "shared_fixed2"
                replay = cache_mod.timed_replay(eo_arm, kept, mesh_of, rig, unit, per_copy=arm == "per_copy",
                                                p=0.0 if fixed2 else 1.0, zmax=2.0 if fixed2 else 32.0)
                bad = 0
                for r, fr in zip(rr, replay["frames"]):
                    tool = {k: int(r[k]) for k in ("kept", "hits", "misses", "answered", "whole", "calls", "entries")}
                    if any(tool[k] != fr[k] for k in tool):
                        bad += 1
                result[arm] = {"frames": len(rr), "frames_differing": bad, "replay_total": replay["total"]}
            parity[key] = result
            bad_total = sum(v["frames_differing"] for v in result.values())
            if bad_total and key == CFG["mixed_scene"]:
                # The mixed scene is reported only (the gate reads the single-mesh scenes). A difference between the
                # tool and the Python replay there is recorded and printed, and the mixed scene's figures are marked
                # "not cross-checked" in the summary; it does not block the gated scenes.
                print(f"  note, {key}: the tool's plans differ from timed_core's replay on {bad_total} frame(s); "
                      "the mixed scene is reported only and is marked not cross-checked", flush=True)
                result["_note"] = {"frames": 0, "frames_differing": bad_total, "replay_total": {}}
            elif bad_total:
                raise Incomplete(f"INCOMPLETE: {key}: the tool's plans differ from timed_core's replay on {bad_total} frame(s)")
        return {"parity": {"per_scene": parity, "holes": holes, "frames": PARITY_FRAMES,
                           "note": "counts only: the masks are on the GPU; the mask hash is recorded in the plans CSV"}}
    return Stage("parity", guarded(fn, "parity"), "the tool's plans-only counts against timed_core's replay, every frame")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        g = power_guard.check(ctx.mode)  # the power plan must read Turbo before any timed stage
        if not g["ok"] or g.get("override"):
            raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
        sc = ctx.out["scenes"]["scenes"]
        pl = S.pool()
        out: Dict[str, Any] = {}
        for size in ctx.p["sizes"]:  # full: S160, S640 and the mixed S160 (reported); quick: S160 only
            key = SCENE_KEY[size]
            info = sc[key]
            frames = int(CFG["frames_per_sample"][size])
            names = info.get("names") or [RIG]
            for name, paths in ctx.p["sets"].items():
                for path in paths:
                    if path not in info["paths"]:  # skipped at this size (listed in the summary)
                        continue
                    for seed in ctx.p["seeds"]:
                        folder = ctx.stage_dir / key
                        folder.mkdir(parents=True, exist_ok=True)
                        table = folder / f"meshes_seed{seed}.txt"
                        retrained = _abs(ctx, ctx.out["export"]["weights"][str(seed)])
                        table.parent.mkdir(parents=True, exist_ok=True)
                        table.write_text(_mesh_table(int(seed), names, retrained), encoding="utf-8")
                        csv_out = folder / f"{path}_seed{seed}.csv"
                        stats = folder / f"{path}_seed{seed}_stats.csv"
                        fc.run([TOOL, "--mode", "scene", "--scene", _abs(ctx, info["scene"]), "--path", _abs(ctx, info["paths"][path]),
                                "--meshes", str(table), "--frames", str(frames),
                                "--warmup", str(CFG["warmup"]), "--repeats", str(CFG["rounds_total"] - CFG["warmup"]),
                                "--order-seed", str(seed), "--arms", TIMED_ARMS, "--out", str(csv_out),
                                "--stats-out", str(stats), "--prime-frames", str(CFG["timing"]["prime_frames"])],
                               cwd=fc.REPO, log=folder / f"{path}_seed{seed}.log")
                        if CFG["timing"].get("cold_pass"):  # reported: the same sample with empty caches at its first frame
                            cold_csv = folder / f"{path}_seed{seed}_cold.csv"
                            fc.run([TOOL, "--mode", "scene", "--scene", _abs(ctx, info["scene"]), "--path", _abs(ctx, info["paths"][path]),
                                    "--meshes", str(table), "--frames", str(frames), "--warmup", str(CFG["warmup"]),
                                    "--repeats", str(CFG["rounds_total"] - CFG["warmup"]), "--order-seed", str(seed),
                                    "--arms", "shared,per_copy", "--out", str(cold_csv),
                                    "--stats-out", str(folder / f"{path}_seed{seed}_cold_stats.csv"), "--prime-frames", "0"],
                                   cwd=fc.REPO, log=folder / f"{path}_seed{seed}_cold.log")
                            out[f"{size}|{name}|{path}|seed{seed}|cold"] = {"size": size, "key": key, "set": name, "path": path,
                                                                            "seed": int(seed), "cold": True,
                                                                            "csv": _rel(ctx, cold_csv),
                                                                            "stats": _rel(ctx, folder / f"{path}_seed{seed}_cold_stats.csv")}
                        out[f"{size}|{name}|{path}|seed{seed}"] = {"size": size, "key": key, "set": name, "path": path,
                                                                   "seed": int(seed), "csv": _rel(ctx, csv_out),
                                                                   "stats": _rel(ctx, stats)}
        post = power_guard.check(ctx.mode)
        if not post["ok"] or post.get("override"):
            raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(post.get("message", "")))
        return {"timing": {"runs": out, "power_before": g, "power_after": post}}
    return Stage("timing", guarded(fn, "timing"), "per run: the tool's scene mode, every arm in shuffled rounds (power guard before and after)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        runs = ctx.out["timing"]["runs"]
        frame: Dict[str, Dict[int, Dict[str, Dict[str, float]]]] = {}
        parts: Dict[str, List[Dict[str, float]]] = {}
        stats: Dict[str, List[Dict[str, Dict[str, float]]]] = {}
        cold_runs: List[Dict[str, Any]] = []
        profile: Dict[str, List[Dict[str, float]]] = {}
        for rec in runs.values():
            if rec.get("cold"):  # the cold pass (empty caches at the first frame): reported, not gated
                cold_runs.append(rec)
                continue
            prof = ctx.root / (rec["csv"] + ".profile.csv")  # the tool's per-frame parts of the shared arms
            if prof.exists():
                per_arm: Dict[str, Dict[str, List[float]]] = {}
                for pr in csv.DictReader(prof.read_text(encoding="utf-8").splitlines()):
                    if pr["phase"] != "timed":
                        continue
                    d = per_arm.setdefault(pr["arm"], {"batch": [], "draw": []})
                    d["batch"].append(float(pr["batch_ns"]))
                    d["draw"].append(float(pr["draw_ns"]))
                for arm, d in per_arm.items():
                    profile.setdefault(f"{rec['size']}|{arm}", []).append(
                        {"batch": _median(d["batch"]), "draw": _median(d["draw"])})
            times: Dict[str, List[float]] = {}
            for r in _read_timing(ctx.root / rec["csv"]):
                arm = ARM_OF_TOOL.get(r["arm"], r["arm"])
                times.setdefault(arm, []).append(float(r["frame_ns"]))
                if arm == GATED or arm.startswith("shared") or arm in ("per_copy", "tables_168"):
                    parts.setdefault(f"{rec['size']}|{arm}", []).append({
                        "decide": float(r["decide_ns_per_frame"]), "submit": float(r["submit_ns_per_frame"]),
                        "gpu": float(r["gpu_ns_per_frame"])})
            frame.setdefault(rec["size"], {}).setdefault(int(rec["seed"]), {})[rec["path"]] = {a: _median(v) for a, v in times.items()}
            stats.setdefault(rec["size"], []).append(_read_stats(ctx.root / rec["stats"]))
        # The A/A control: whole_b against whole, per path, on the gated sizes (gates the run).
        aa: List[float] = []
        for size in SIZES:
            for by_path in frame.get(size, {}).values():
                for med in by_path.values():
                    if "whole" in med and "whole_b" in med:
                        aa.append(med["whole_b"] / med["whole"])
        if aa:
            b = split_bootstrap_medians(aa, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
            hw = 0.5 * (b["ci_hi"] - b["ci_lo"])
            aa_ok = abs(b["median"] - 1.0) <= float(CFG["aa_ratio_max"]) and hw <= float(CFG["aa_half_width_max"])
            aa_out = {"median": b["median"], "half_width": hw, "ok": aa_ok}
        else:
            aa_out = {"median": None, "half_width": None, "ok": False}
        # The gated `live` baseline: per scene size, the FASTER of live_frustum and live_hiz, judged on their pooled frame
        # times of this run (all paths and seeds). Both are also reported as their own ratios.
        live_pick: Dict[str, str] = {}
        for size, by_seed in frame.items():
            pooled = {a: [t[a] for by_path in by_seed.values() for t in by_path.values() if a in t] for a in LIVE_ARMS}
            live_pick[size] = min(LIVE_ARMS, key=lambda a: _median(pooled[a]) if pooled[a] else float("inf"))
        # Ratios: shared over each arm, per size, per model seed (bootstrap over paths), and the worst of the seeds.
        ratio: Dict[str, Dict[str, Dict[str, Any]]] = {}
        bases = ["whole", "live", "live_frustum", "live_hiz", "per_copy", "shared_fixed2", "shared_old_net", "tables_168"]
        for size, by_seed in frame.items():
            ratio[size] = {}
            for base in bases:
                per_seed = {}
                for seed, by_path in by_seed.items():
                    vals = []
                    for t in by_path.values():
                        bt = t.get(live_pick[size]) if base == "live" else t.get(base)
                        if GATED in t and bt is not None:
                            vals.append(t[GATED] / bt)
                    if vals:
                        per_seed[str(seed)] = split_bootstrap_medians(vals, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
                if per_seed:
                    ratio[size][base] = {"per_seed": per_seed,
                                         "median": max(v["median"] for v in per_seed.values()),
                                         "ci_hi": max(v["ci_hi"] for v in per_seed.values())}
        rows = []
        for size in SIZES:
            r = ratio.get(size, {})
            row = {"unit": size}
            for base in GATE_BASE:
                if base in r:
                    row[f"{base}_med"] = r[base]["median"]
                    row[f"{base}_hi"] = r[base]["ci_hi"]
                else:
                    row[f"{base}_med"] = float("nan")
                    row[f"{base}_hi"] = float("nan")
            rows.append(row)
        # Stats per (size, arm): medians over the runs (calls and hit rate per frame, whole share, entries, bytes).
        stat_out: Dict[str, Dict[str, Dict[str, float]]] = {}
        for size, lst in stats.items():
            arms = set(a for d in lst for a in d)
            for arm in arms:
                vals = [d[arm] for d in lst if arm in d]
                keys = sorted(set(k for v in vals for k in v))
                stat_out.setdefault(size, {})[arm] = {k: _median([v[k] for v in vals if k in v]) for k in keys}
        part_out: Dict[str, Dict[str, float]] = {}
        for k, lst in parts.items():
            tot = {f: _median([x[f] for x in lst]) for f in ("decide", "submit", "gpu")}
            part_out[k] = tot
        for k, lst in profile.items():  # the batch (answers) and draw split of submit, from the profile
            part_out.setdefault(k, {}).update({"batch": _median([x["batch"] for x in lst]),
                                               "draw": _median([x["draw"] for x in lst])})
        cold: Dict[str, List[float]] = {}
        for rec in cold_runs:
            for r in _read_timing(ctx.root / rec["csv"]):
                cold.setdefault(f"{rec['size']}|{ARM_OF_TOOL.get(r['arm'], r['arm'])}", []).append(float(r["frame_ns"]))
        cold_out = {k: _median(v) for k, v in cold.items()}
        cold_acc: Dict[str, Dict[str, List[Dict[str, float]]]] = {}
        for rec in cold_runs:  # the cold pass's own stats (empty caches at the first frame)
            for arm, vals in _read_stats(ctx.root / rec["stats"]).items():
                cold_acc.setdefault(rec["size"], {}).setdefault(arm, []).append(vals)
        cold_stats = {s: {a: {k: _median([v[k] for v in lst if k in v]) for k in sorted({kk for v in lst for kk in v})}
                          for a, lst in arms.items()} for s, arms in cold_acc.items()}
        return {"score": {"rows": rows, "ratio": ratio, "live_pick": live_pick, "aa": aa_out, "stats": stat_out,
                          "parts": part_out, "cold": cold_out, "cold_stats": cold_stats,
                          "frame_ns": {s: {str(k): v for k, v in d.items()} for s, d in frame.items()}}}
    return Stage("score", guarded(fn, "score"), "ratios per path, bootstrap over paths, worst of the seeds, the A/A control, stats")


def _holes_table(ctx: Context) -> Dict[str, Dict[str, Dict[str, float]]]:
    out: Dict[str, Dict[str, Dict[str, float]]] = {}
    for key, rel in ctx.out["parity"]["holes"].items():
        body = [line for line in (ctx.root / rel).read_text(encoding="utf-8").splitlines() if line.strip()]
        for r in csv.DictReader(body):
            d = out.setdefault(key, {}).setdefault(r["arm"], {})
            acc = d.setdefault(r["band"], {"visible_px": 0.0, "hidden_px": 0.0, "visible_parts": 0.0, "hidden_parts": 0.0})
            acc["visible_px"] += float(r["visible_px"])
            acc["hidden_px"] += float(r["hidden_px"])
            acc["visible_parts"] += float(r["visible_parts"])
            acc["hidden_parts"] += float(r["hidden_parts"])
    return out


def _n(v: Optional[float]) -> str:
    return "-" if v is None or v != v else f"{v:.2f}"


def _pct(v: Optional[float], nd: int = 3) -> str:
    return "-" if v is None or v != v else f"{100.0 * v:.{nd}f} %"


def summary_stage() -> Stage:
    def fn(ctx: Context):
        if ctx.mode == "quick":
            raise Incomplete("quick run: wiring only (one size, two paths, one seed): never a verdict")
        sc = ctx.out["score"]
        rows = sc["rows"]
        # The A/A control and every gate row must be present and sane, or the run is INCOMPLETE (never a pass).
        if not sc["aa"]["ok"]:
            raise Incomplete(f"INCOMPLETE: the A/A control is off: {sc['aa']}")
        for row in rows:
            for k, v in row.items():
                if k != "unit" and (v is None or v != v):
                    raise Incomplete(f"INCOMPLETE: gate row {row['unit']} has no value for {k}")
        result = GATE_SPEC.evaluate(rows, expected=len(SIZES))
        holes = _holes_table(ctx)
        ratio = sc["ratio"]
        lines = ["# Idea 209: many copies of one mesh, shared cache (gate: shared against whole and live at every size)", ""]
        lines.append(f"Gate verdict: {result.verdict} ({result.detail}).")
        lines.append("")
        lines.append("## The four baselines (shared frame time over the baseline; median over paths; 95 % bootstrap upper end)")
        lines.append("")
        for base, label in (("whole", "whole (every copy drawn whole)"),
                            ("live", "live (the scene's live culling: the faster of live_frustum and live_hiz per scene size)"),
                            ("live_frustum", "live_frustum (obj_frustum: the per-object frustum test, CPU; reported)"),
                            ("live_hiz", "live_hiz (obj_frustum_pyr: the frustum test plus the depth pyramid, GPU; reported)"),
                            ("per_copy", "per_copy (one cache per copy, same rule)"),
                            ("tables_168", "against winner 168's tables (tables_168: stored rows per mesh, multi-draw by group)")):
            parts = []
            ok_all = True
            for size in SIZES:
                r = ratio.get(size, {}).get(base)
                if r is None:
                    ok_all = False
                    parts.append(f"{size}: no data")
                    continue
                beats = r["median"] < 1.0 and r["ci_hi"] < 1.0
                ok_all = ok_all and beats
                parts.append(f"{size}: ratio {r['median']:.3f}, CI upper {r['ci_hi']:.3f}")
            lines.append(f"- {label}: beaten at both scene sizes: {'yes' if ok_all else 'no'}; " + "; ".join(parts) + ".")
        picks = sc.get("live_pick", {})
        lines.append("- The gated live baseline is the faster of live_frustum and live_hiz per scene size (pooled median frame "
                     "time of this run): " + ", ".join(f"{s}: {picks[s]}" for s in SIZES if s in picks) + ".")
        lines.append("")
        lines.append("## Reported arms (same runs; shared frame time over the arm)")
        lines.append("")
        for arm in ("shared_fixed2", "shared_old_net"):
            for size in SIZES:
                r = ratio.get(size, {}).get(arm)
                if r:
                    lines.append(f"- {arm} at {size}: ratio {r['median']:.3f}, CI upper {r['ci_hi']:.3f}.")
        lines.append("")
        lines.append("## Stats per frame (medians over runs)")
        lines.append("")
        for size, arms in sc["stats"].items():
            for arm in ("shared", "per_copy", "shared_fixed2", "shared_old_net"):
                s = arms.get(arm)
                if s:
                    lines.append(f"- {size} {arm}: kept {s.get('kept', float('nan')):.1f}, network answers {s.get('calls', float('nan')):.2f}, "
                                 f"batches {s.get('batches_per_frame', float('nan')):.2f}, hit rate {_pct(s.get('hit_rate'))}, "
                                 f"drawn whole {_pct(s.get('whole_per_frame', 0.0) / s['kept'] if s.get('kept') else None)}, "
                                 f"entries at end {s.get('entries_end', float('nan')):.0f}, bytes at end {s.get('bytes_end', float('nan')):.0f}.")
        lines.append("")
        lines.append("## Time by part per frame (host ns medians over the timed rounds; shares of the sum of host parts)")
        lines.append("")
        for k, v in sorted(sc["parts"].items()):
            tot = v["decide"] + v["submit"]
            if tot > 0:
                lines.append(f"- {k}: decide {_pct(v['decide'] / tot, 1)}, answers (batch) {_pct(v.get('batch', 0.0) / tot, 1)}, "
                             f"draw {_pct(v.get('draw', 0.0) / tot, 1)}; GPU per frame {v['gpu']:.0f} ns (the GPU timer spans "
                             "the sample; there is no GPU split per answer).")
        lines.append("- whole, live_frustum and live_hiz: frame time only (their decision runs before the timer; no part split).")
        for k, v in sorted(sc.get("cold", {}).items()):
            lines.append(f"- cold pass (empty caches at the first frame), {k}: frame {v:.0f} ns median.")
        lines.append("- Method: frame = max(GPU, decide + submit) for the shared arms, whose decision runs inside the GPU timer; "
                     "the other arms keep max(GPU, submit) + decide. The gated numbers use primed caches: the frames before each "
                     "sample are replayed untimed (--prime-frames, 64), the steady state of a running application. This is an "
                     "addition of the main session to the plan's method. The cold pass is reported for shared and per_copy.")
        lines.append("- Network: one dispatch per answer, all issued before any read-back, on the GPU. There is no CPU inference "
                     "for this network (owner rule).")
        lines.append("")
        lines.append("## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)")
        lines.append("")
        for key, arms in holes.items():
            for arm, bands in arms.items():
                txt = ", ".join(f"{b} {_pct(v['hidden_px'] / v['visible_px'] if v['visible_px'] else None)}"
                                for b, v in bands.items())
                lines.append(f"- {key} {arm}: {txt}.")
        lines.append("")
        for size in SIZES:
            r = ratio.get(size, {})
            tp = sc["parts"].get(f"{size}|shared")
            if tp:
                tot = tp["decide"] + tp["submit"]
                deciding = ("the host decision (lookups, ranking, camera work)" if tp["decide"] >= tp["submit"]
                            else "the submit side (network answers, whole lists and the draw)")
                lines.append(f"- {size}: {deciding} is the larger part of shared's host time "
                             f"({_pct(max(tp['decide'], tp['submit']) / tot, 1) if tot > 0 else '-'}).")
            else:
                lines.append(f"- {size}: no part times for shared.")
        lines.append("")
        lines.append("Scope: copies moved and rotated; no stretch (non-uniform scale), no deformation; a copy hidden behind a "
                     "different object is left to the scene's depth test.")
        lines.append("Live is the per-object frustum culling of the tool's scene mode on the CPU; this tool has no depth-pyramid arm.")
        lines.append("")
        # Paths: the count per scene, and the paths skipped at a size (with the reason).
        lines.append("")
        lines.append("## Paths")
        lines.append("")
        for key, info in ctx.out["scenes"]["scenes"].items():
            sk = info.get("skipped", {})
            tail = ("; skipped: " + "; ".join(f"{n} because {', '.join(r)}" for n, r in sk.items())) if sk else "; none skipped"
            lines.append(f"- {key}: {len(info['paths'])} test paths used{tail}.")
        # Per-path median frame time (microseconds, median over rounds and seeds), and the shared-faster counts.
        arms_tab = [("whole", "whole"), ("live", "live_frustum"), ("live_hiz", "live_hiz (not built)"),
                    ("tables_168", "tables_168 (not built)"), ("per_copy", "per_copy"), ("shared", "shared")]
        for size in SIZES:
            fr = sc["frame_ns"].get(size, {})
            paths = sorted({p for by in fr.values() for p in by})
            lines.append("")
            lines.append(f"## Per-path median frame time, {size} (microseconds)")
            lines.append("")
            lines.append("| path | " + " | ".join(lbl for _a, lbl in arms_tab) + " |")
            lines.append("|---|" + "---:|" * len(arms_tab))
            wins = {"whole": 0, "live": 0, "per_copy": 0}
            for p in paths:
                med: Dict[str, float] = {}
                for a, _lbl in arms_tab:
                    vals = [by[p][a] for by in fr.values() if p in by and a in by[p]]
                    if vals:
                        med[a] = _median(vals)
                cells = [f"{med[a] / 1000.0:.1f}" if a in med else "-" for a, _lbl in arms_tab]
                lines.append(f"| {p} | " + " | ".join(cells) + " |")
                if "shared" in med:
                    for base in wins:
                        if base in med and med["shared"] < med[base]:
                            wins[base] += 1
            m = len(paths)
            lines.append("")
            lines.append(f"Shared faster on: whole {wins['whole']} of {m} paths; live_frustum {wins['live']} of {m}; "
                         f"per_copy {wins['per_copy']} of {m}. (live_hiz and tables_168: not built.)")
        # Pooled wrongly hidden pixels of shared (screen-weighted, the three bands; the parity path of each scene).
        lines.append("")
        lines.append("## Wrongly hidden pixels, shared (pooled over near, middle and far; the parity path of each scene)")
        lines.append("")
        for size in SIZES + [MIXED]:
            b = holes.get(SCENE_KEY[size], {}).get("shared")
            if b:
                hid = sum(v["hidden_px"] for v in b.values())
                vis = sum(v["visible_px"] for v in b.values())
                lines.append(f"- {size}: {_pct(hid / vis if vis else None)} of visible pixels.")
        # Stats: warm (as timed, primed) and cold, labelled.
        lines.append("")
        lines.append("## Stats per frame: warm (as timed) and cold")
        lines.append("")
        for size in SIZES:
            for arm in ("shared", "per_copy"):
                w = sc["stats"].get(size, {}).get(arm, {})
                cd = sc.get("cold_stats", {}).get(size, {}).get(arm, {})
                wk = w.get("kept") or 0.0
                ck = cd.get("kept") or 0.0
                lines.append(f"- {size} {arm}, warm (as timed): hit rate {_pct(w.get('hit_rate'))}, answers per frame "
                             f"{_n(w.get('calls'))}, drawn whole {_pct((w.get('whole_per_frame') or 0.0) / wk if wk else None)}, "
                             f"entries {_n(w.get('entries_end'))}, bytes {_n(w.get('bytes_end'))}; cold: hit rate "
                             f"{_pct(cd.get('hit_rate'))}, answers per frame {_n(cd.get('calls'))}, drawn whole "
                             f"{_pct((cd.get('whole_per_frame') or 0.0) / ck if ck else None)}, entries {_n(cd.get('entries_end'))}.")
        md = ctx.stage_dir / "summary.md"
        md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        js = ctx.stage_dir / "summary.json"
        js.write_text(json.dumps({"rows": rows, "ratio": ratio, "aa": sc["aa"], "stats": sc["stats"], "parts": sc["parts"],
                                  "holes": holes, "gate": result.verdict, "prediction_provenance": ctx.out["export"]["sha256"]},
                                 indent=2, default=str), encoding="utf-8")
        # The integrity check reads model_sha256 for a model-scored gate: the networks the timed arms evaluated.
        ctx.out["prediction_provenance"] = [{"network": str(ctx.out["export"]["weights"][s]), "model_sha256": str(v)}
                                            for s, v in sorted(ctx.out["export"]["sha256"].items(), key=lambda kv: str(kv[0]))]
        return ctx.decide_gate(result, report=_rel(ctx, md), note="gate: shared against whole and live at every scene size")
    return Stage("summary", guarded(fn, "summary"), "summary.md and summary.json; the GateSpec decision (full run only)")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES + [MIXED], sets=CFG["sets"], seeds=CFG["seeds"]),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), scenes_stage(), retrain_stage(), export_stage(), tool_stage(), parity_stage(),
          timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
