"""
Idea 213 (idea 211's batched shared hide-mask cache, judged on MEAN frame time and the worst path; the gate is fixed before
the run). Plan: .ignore/implementation/plan_213_batched_cache_mixed_scenes.md.

Arms (the tool is cpp/src/nosp_x213_many_copies.cpp, built to build-variants/x213):
    shared          idea 209's cache: the frame's misses answered one dispatch each (the baseline of this idea)
    shared_batch    GATED. The frame's ranked misses (at most 16) evaluated in one batched dispatch per mesh, used by the same
                    frame; no read-back on the timed path
    obj_frustum, obj_frustum_b, obj_frustum_pyr   live culling (live_frustum on the CPU, live_hiz with the depth pyramid on the
                    GPU, and the A/A twin of live_frustum); the faster of the two per scene size is the gated `live` baseline
    tables_168      winner 168's stored tables (its holes are measured in the untimed holes pass)
    per_copy, draw_all, draw_all_b (the A/A twin of draw_all)

MIXED SCENES (idea 213, decision 324): the scenes hold several meshes (9 of the pool). Source: idea 209's S160_mixed (read
only, pinned: scene file and matrices) and, for the larger mixed scene, S640_mixed built in this run's scenes stage from idea
166's layout functions with a NEW layout seed (the same pool, so the same nine meshes). Networks: one per mesh and model seed:
T100k_1 takes idea 209's retrained network (pinned), the other eight take idea 149's originals (pinned, as idea 209's mixed
scene did). The camera paths are NEW: 27 per scene (the nine kinds of idea 166 at three path seeds no earlier idea used), built
by idea 209's own path functions, loaded by path (read only). Nothing is trained here; the inference runs on the GPU only.

Stages (the pipeline engine of playground/_shared):
    source     the pins (an empty pin is INCOMPLETE); idea 209's scenes and networks, read only
    scenes     the 27 new camera paths per scene, in this run's folder; the path seeds are checked against idea 209's seeds
    tool       the tool at its pin; batch_selfcheck and shared_selfcheck must both print failures=0
    parity     per scene, one path: the tool's plans for shared against timed_core's replay (every frame), and the batch rule
               (batch_core.parity_verdict): shared_batch is the same sequence as shared
    timing     per run (scene, path, model seed): the tool's scene mode, all arms in shuffled rounds; power guard before/after
    score      mean frame-time ratios per path, bootstrap over paths, worst of the seeds, the worst path, the A/A control, wins
    summary    summary.md and summary.json; the GATE_MEAN decision (full run only: a quick run is never a result)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Networks: used as they are (no training here); no CPU inference arm is timed (owner rule).
"""
from __future__ import annotations

import csv
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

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
from cpu_network_rule import refuse_cpu_training_env  # noqa: E402

import batch_core as B  # noqa: E402
import timed_core as TC  # noqa: E402
import scenes_core as S  # noqa: E402

CONFIG_NAME = "many_copies_timed.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
GATED = CFG["gated_arm"]                                    # "shared_batch"
SIZES: List[str] = list(CFG["sizes"])                       # S160, S640 (mixed scenes of nine meshes)
SCENE_KEY = {"S160": "S160_mixed", "S640": "S640_mixed"}
# Only the S160 mixed scene is read from idea 209's run; S640_mixed is built in this run (scenes stage).
SCENE_KEYS_209 = [SCENE_KEY[s] for s in SIZES if s in CFG["read_from_209"]]
# The tool's arm names to the names of the reports. obj_frustum and obj_frustum_pyr are the live baselines.
ARM_OF_TOOL = {"draw_all": "whole", "draw_all_b": "whole_b", "obj_frustum": "live_frustum", "obj_frustum_b": "live_frustum_b",
               "obj_frustum_pyr": "live_hiz", "shared": "shared", "per_copy": "per_copy", "tables_168": "tables_168",
               "shared_batch": "shared_batch"}
LIVE_ARMS = ("live_frustum", "live_hiz")                    # the two live baselines; the gated `live` is the faster per size
WALK: List[str] = list(CFG["sets"][CFG["walk_set"]])
MIN_PATHS = int(CFG["min_paths_per_size"])
PATH_OFFSETS: List[int] = [int(o) for o in CFG["path_seeds_213"]]          # new in this idea (checked below)
USED_OFFSETS_209: List[int] = [int(o) for o in CFG["path_seed_offsets_209_used"]]
USED_OFFSETS_ALL: List[int] = USED_OFFSETS_209 + [int(o) for o in CFG["path_seed_offsets_211_212_used"]]  # the guard
RIG = S.RIG_MESH
PARITY_FRAMES = int(CFG.get("parity_frames", 60))
# The tool's holes pass runs over the same --arms list as the parity rows, so tables_168 is listed here for its holes; the
# parity rule (batch_core.parity_verdict) reads shared and shared_batch only, and the plans replay below checks those two too.
PARITY_ARMS_TOOL = "shared,shared_batch"
HOLE_ARMS_TOOL = "shared,shared_batch,tables_168"  # the holes pass (warm caches, its own invocation)
REPLAY_ARMS = ("shared", "shared_batch")
TIMED_ARMS = ",".join(CFG["timed_arms_built"])
TABLES168_DIR = "playground/_output/168_scene_stored_tables/full/01_source/tables"
SRC_SCENES = S.SRC_SCENES_209
SRC_NETS = S.SRC_NETS_209


# =====================================================================================================================
# PROPOSED - the owner confirms by multiple choice before the full run. Not yet a gate: it may still change on the owner's
# answer, and it is fixed before any timed run once confirmed.
#
# GATE (idea 213, mixed scenes). Statistic: the MEAN frame time over all timed samples (phase "timed") of a camera path, for
# each of the 3 model seeds (the warm-up rows are not in the timed rows). Scene sizes: S160_mixed and S640_mixed (nine meshes).
#
# (1) mean frame time against each baseline B in GATE_MEAN["baselines"]: the per-path ratio mean(shared_batch) / mean(B),
#     the median over the 27 paths and its 95 % bootstrap upper end (over paths), worst of the 3 model seeds, both below the
#     baseline's limit in GATE_MEAN["limits"]. B = shared (the FIXED shared arm, idea 213's fix A): "faster or equal", limit
#     1.015 (the owner's standing rule for a variant, decision 322; equal = within the 1.5 % stopwatch tolerance). B = live (the
#     faster of live_frustum and live_hiz at that size, on pooled mean frame time) and B = tables_168 (winner 168's stored
#     tables): limit 1.
# (2) worst path: for every camera path and every seed, mean(shared_batch) / mean(live); the largest of those ratios per
#     seed; the worst seed's largest must be below GATE_MEAN["limit"] (1).
#
# PASS = every line above holds at both sizes. The A/A control (draw_all_b against draw_all, on the mean statistic and on the
# median statistic, the median over paths) must lie within GATE_MEAN["aa_max_dev"] of 1, else the run is INCOMPLETE.
# INCOMPLETE too unless: batch parity passes on every scene with 0 hash differences; the tool's plans equal the corrected
# replay on 0 frames differing; exactly 27 paths and all seeds per scene; no empty pin.
# Reported, never gated: the median-frame ratios, the 99th percentile of host time per frame, the per-path win counts,
# the time by part, the batches per frame (one dispatch per mesh among the misses), the wrongly hidden pixels of
# shared_batch, shared and tables_168 (warm caches), and the cold pass.
# Inference runs on the GPU only (one batched call per mesh per frame with misses); no CPU inference arm is timed.
# =====================================================================================================================
GATE_MEAN: Dict[str, Any] = {
    "status": "PROPOSED - the owner confirms by multiple choice before the full run",
    "statistic": "mean",
    "gated_arm": "shared_batch",
    "baselines": ["shared", "live", "tables_168"],
    "limit": 1.0,
    "limits": {"shared": 1.015, "live": 1.0, "tables_168": 1.0},
    "worst_path_base": "live",
    "aa_arm": "whole_b",
    "aa_base": "whole",
    "aa_max_dev": 0.015,
}
GATE_BASES: List[str] = list(GATE_MEAN["baselines"])
GATE_METRICS: List[str] = B.gate_metric_names(GATE_BASES) + ["worst_path_vs_live"]


def base_limit(base: str) -> float:
    """The limit of one baseline (the 'faster or equal' leg against the fixed shared arm is 1.015)."""
    return float(GATE_MEAN["limits"].get(base, GATE_MEAN["limit"]))


def metric_limit(metric: str) -> float:
    """The limit of one gate column: vs_<base>_med / vs_<base>_hi take the baseline's limit; worst_path_vs_live takes 'limit'."""
    for base in GATE_BASES:
        if metric in (f"vs_{base}_med", f"vs_{base}_hi"):
            return base_limit(base)
    return float(GATE_MEAN["limit"])


GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=tuple(Criterion(m, "<", metric_limit(m)) for m in GATE_METRICS),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SIZES), model_scored=True,
    baseline="shared (idea 209's cache with one dispatch per answer), live (the scene's live culling: the faster of the "
             "per-object frustum test and the frustum test plus the depth pyramid, per scene size) and winner 168's stored "
             "tables; the same run and the same camera paths",
    min_views_full=len(WALK), min_seeds_full=3,
    notes="PROPOSED, not yet confirmed by the owner. A size passes when shared_batch's MEAN frame time over each baseline has a "
          "median over paths and a 95 % bootstrap upper end below the baseline's limit (shared: 1.015, faster or equal; live and "
          "tables_168: 1), worst of the 3 model seeds; and the worst path against live (per seed, the largest of the paths) is "
          "below 1. The A/A control (draw_all_b against draw_all, mean and median) gates the run (INCOMPLETE). Holes, wins, the "
          "median-frame ratios and the 99th percentile are reported, never a criterion.")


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


def source_pin_names() -> List[str]:
    """Every file of idea 209's run 2 that this flow reads (scenes_core.py of idea 209 included). See scenes_core.py."""
    return S.source_pin_names(SCENE_KEYS_209, CFG["seeds"])


# PINS of idea 209's run-2 inputs (sha256). EMPTY on purpose: the owner fills them after the run is confirmed; until then the
# flow stops INCOMPLETE. The file configs/source_pins.json has one line per name in source_pin_names().
_SRC_PIN_FILE = IDEA / "configs" / "source_pins.json"
_SRC_PIN_VALUES: Dict[str, str] = (json.loads(_SRC_PIN_FILE.read_text(encoding="utf-8")) if _SRC_PIN_FILE.exists() else {})
SRC_PINS: Dict[str, str] = {name: str(_SRC_PIN_VALUES.get(name, "")) for name in source_pin_names()}


def _unpinned() -> List[str]:
    out = (B.unpinned(CFG["pins"]) + B.unpinned(CFG["tool_shader_pins"]) + B.unpinned(CFG["tool_header_pins"])
           + B.unpinned(SRC_PINS))
    for key in ("tool_sha256", "tool_source_sha256"):
        if not CFG[key]:
            out.append(key)
    return out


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
    bytes, delay of the batch arm). Text parsing only: a token without '=' or a non-number is skipped."""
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


def _table168(name: str, seed: int) -> str:
    """Winner 168's stored table of this mesh and model seed (the mesh table's 11th token), or "-" when the file is not there
    (the tool then draws that mesh's copies whole under tables_168)."""
    rel = f"{TABLES168_DIR}/{name}_seed{seed}.tbl"
    return rel if (fc.REPO / rel).is_file() else "-"


def _mesh_table(seed: int, names: List[str], retrained: str) -> str:
    """The tool's mesh table: one line per mesh (index, OBJ path, max group, rig centre, unit radius, network, original
    network, winner 168's stored table or "-"). T100k_1 takes the retrained network (idea 209's export); the other meshes
    take idea 149's originals."""
    pool = S.pool()
    lines = []
    for k, name in enumerate(names):
        pm = pool[name]
        rig = pm["rig_centre"]
        net, orig = _net_of(name, seed, retrained)
        table = _table168(name, seed)
        lines.append(f"{k} {pm['path']} 64 {rig[0]:.9g} {rig[1]:.9g} {rig[2]:.9g} {pm['unit_radius']:.9g} {net} {orig} {table}")
    return "\n".join(lines) + "\n"


def _net_of(name: str, seed: int, retrained: str) -> Tuple[str, str]:
    """(network, original network) of one mesh and model seed, as the mesh table writes them: T100k_1 takes the retrained
    network (idea 209's export), the other meshes idea 149's originals (repo-relative paths; the original is always named)."""
    orig = f"playground/_output/149_gpu_resident_visibility/full/05_export/{name}/seed{seed}_all.x149net"
    return (retrained if name == RIG else orig), orig


def _worst_of(values: List[float]) -> float:
    """The largest of the per-seed values (the worst seed); NaN when any value is NaN or none is given (batch_core.worst_of)."""
    return B.worst_of(values)


def _n(v: Optional[float]) -> str:
    return "-" if v is None or v != v else f"{v:.2f}"


def _pct(v: Optional[float], nd: int = 3) -> str:
    return "-" if v is None or v != v else f"{100.0 * v:.{nd}f} %"


def _saved(ratio: float) -> str:
    """Frame time saved as a percentage (1 - ratio); a ratio above one reads as a negative saving."""
    return "-" if ratio is None or ratio != ratio else f"{100.0 * (1.0 - ratio):.1f} %"


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage():
    def fn(ctx: Context):
        if ctx.mode != "quick" and CFG["gate_status"] == "PROPOSED":
            raise Incomplete("INCOMPLETE: the owner has not confirmed the gate (configs gate_status is PROPOSED); "
                             "a full run waits for the owner's answer")
        bad = _unpinned()
        if bad:
            raise Incomplete(f"INCOMPLETE: the run is not set up: {len(bad)} pin(s) empty, for example " + "; ".join(bad[:5]))
        for rel, want in list(CFG["pins"].items()) + list(SRC_PINS.items()):
            if not (fc.REPO / rel).is_file():
                raise fc.StepFailed(f"pinned input is missing: {rel}")
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"pinned input changed: {rel}")
        # The tool's source and shaders, and the OBJ meshes the tool loads (each against the pool's sha256 in idea 166's JSON).
        if fc.sha256_file(fc.REPO / CFG["tool_source"]) != CFG["tool_source_sha256"]:
            raise fc.StepFailed(f"{CFG['tool_source']} changed from its pin")
        for rel, want in CFG["tool_shader_pins"].items():
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"shader changed from its pin: {rel}")
        for rel, want in CFG["tool_header_pins"].items():  # the batch and shared headers the tool includes
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"header changed from its pin: {rel}")
        pl = S.pool()
        for name, pm in pl.items():
            if fc.sha256_file(fc.REPO / pm["path"]) != pm["sha256"]:
                raise fc.StepFailed(f"mesh {name} ({pm['path']}) differs from the pool's sha256")
        by_path = {pm["path"]: name for name, pm in pl.items()}
        scenes: Dict[str, Dict[str, Any]] = {}
        for size in SIZES:
            key = SCENE_KEY[size]
            if size not in CFG["read_from_209"]:
                continue  # built in this run (scenes stage), not read from idea 209
            folder = fc.REPO / SRC_SCENES / key
            text = (folder / f"{key}.scene.txt").read_text(encoding="utf-8").splitlines()
            names = [by_path[ln.split("#", 1)[0].split()[2]] for ln in text if ln.startswith("mesh ")]
            copies = sum(1 for ln in text if ln.startswith("obj "))
            if copies != int(CFG["objects"][size]):
                raise fc.StepFailed(f"{key}: {copies} objects, expected {CFG['objects'][size]}")
            scenes[key] = {"size": size, "scene": str(folder / f"{key}.scene.txt"), "M": str(folder / f"{key}.M.npy"),
                           "mesh_of": str(folder / f"{key}.mesh_of.npy"), "names": names, "copies": copies}
        nets = {str(s): str(fc.REPO / SRC_NETS / f"seed{s}_all.x149net") for s in CFG["seeds"]}
        # Provenance of every network the timed arms evaluate: 9 meshes x 3 seeds, the paths _mesh_table writes.
        mesh_names = scenes[SCENE_KEY["S160"]]["names"]
        nets27: List[Dict[str, Any]] = []
        for s in CFG["seeds"]:
            for name in mesh_names:
                net_rel = _net_of(name, int(s), str(nets[str(s)]))[0]
                nets27.append({"mesh": name, "seed": int(s), "network": net_rel,
                               "model_sha256": fc.sha256_file(fc.REPO / net_rel)})
        if len(nets27) != 27:
            raise fc.StepFailed(f"expected 27 networks (9 meshes x 3 seeds), found {len(nets27)}")
        net_sha = {f"{e['seed']}:{e['mesh']}": e["model_sha256"] for e in nets27}
        return {"source": {"scenes": scenes, "networks": nets, "network_sha256": net_sha, "networks_27": nets27,
                           "pins_checked": len(SRC_PINS) + len(CFG["pins"]), "meshes_checked": len(pl)}}
    return Stage("source", guarded(fn, "source"),
                 "the pins: every input of another idea is read by path and checked by sha256 (idea 209's run 2, read only)")


def _write_paths(ctx: Context, key: str, s9: Any, lay: Dict[str, Any]) -> Dict[str, Any]:
    """The new test paths of one scene (27: the nine kinds of idea 166 at each new seed offset), written in the tool's format,
    with their world eyes saved for the replay. Idea 166's own path checks decide: a path they reject is skipped and listed."""
    sl, cp = S.modules166()
    folder = ctx.stage_dir / key
    folder.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, str] = {}
    eyes: Dict[str, str] = {}
    skipped: Dict[str, List[str]] = {}
    for off in PATH_OFFSETS:
        test = s9.split_new_paths(lay, off)       # idea 209's path function (idea 166's build_paths with this seed offset)
        eyes_by = s9.path_eyes(test)
        for p in test["paths"]:
            name = f"{p['name']}_o{off}"
            if name not in WALK:
                continue
            one = {**test, "paths": [p]}
            problems = cp.check_paths(one, lay)
            if problems:
                skipped[name] = [str(x) for x in problems][:4]
                continue
            # Idea 166 tuned its view-share limits for its own sets; a path outside them is still a valid timing path, so it is
            # kept and the fact is noted (as idea 200 and idea 209 did).
            shares = cp.check_view_shares(cp.path_view_shares(lay, one))
            if shares:
                print(f"  note, {key} {name}: outside idea 166's view-share limits: {[str(x) for x in shares][:2]}", flush=True)
            f = folder / f"{key}.{name}.path.txt"
            s9.write_path(f, p["frames"])
            e = folder / f"{key}.{name}.eyes.npy"
            np.save(e, eyes_by[p["name"]])
            paths[name] = _rel(ctx, f)
            eyes[name] = _rel(ctx, e)
    return {"paths": paths, "eyes": eyes, "skipped": skipped}


def _build_mixed_scene(ctx: Context, key: str, lay: Dict[str, Any], mesh_names: List[str]) -> Dict[str, Any]:
    """The larger mixed scene (S640_mixed) of this run: idea 166's layout (a new layout seed), every object keeps its mesh.
    Writes the scene file, the matrices and the mesh index of each copy into this run's stage folder."""
    pl = S.pool()
    folder = ctx.stage_dir / key
    folder.mkdir(parents=True, exist_ok=True)
    M, mesh_of, lo, hi = S.mixed_objects(lay, mesh_names)
    meshes = [(pl[n]["path"], pl[n]["sha256"]) for n in mesh_names]
    scene = folder / f"{key}.scene.txt"
    S.write_scene(scene, f"idea 213 mixed scene {key}: idea 166's layout, seed {CFG['layout_seed_640_mixed']}, "
                         f"{len(mesh_names)} meshes, {len(M)} objects", meshes,
                  [(int(mesh_of[i]), M[i], lo[i], hi[i]) for i in range(len(M))])
    m_path, idx_path = folder / f"{key}.M.npy", folder / f"{key}.mesh_of.npy"
    np.save(m_path, M)
    np.save(idx_path, mesh_of)
    return {"scene": _rel(ctx, scene), "M": _rel(ctx, m_path), "mesh_of": _rel(ctx, idx_path), "names": list(mesh_names),
            "copies": int(len(M))}


def scenes_stage() -> Stage:
    def fn(ctx: Context):
        clashes = S.clashing_path_seeds(PATH_OFFSETS, USED_OFFSETS_ALL)
        if clashes:
            raise fc.StepFailed(f"the new path seeds equal the path seeds of ideas 209, 211 or 212: {clashes[:8]}")
        s9 = S.load_scenes209()                     # idea 209's scenes_core.py, by path (its path functions only)
        src = ctx.out["source"]["scenes"]
        out: Dict[str, Any] = {}
        mesh_names = src[SCENE_KEY["S160"]]["names"]  # the nine meshes, in idea 209's mesh order (the S160 mixed scene)
        for size in ctx.p["sizes"]:                 # full: S160, S640; quick: S160
            key = SCENE_KEY[size]
            if size in CFG["read_from_209"]:
                info = dict(src[key])
                lay = S.layout(size)                # idea 166's layout, the one idea 209 built its scene from
                M_new, mesh_new, _lo, _hi = S.mixed_objects(lay, info["names"])
                M_209 = np.load(_abs(ctx, info["M"]))
                mesh_209 = np.load(_abs(ctx, info["mesh_of"]))
                if M_new.shape != M_209.shape or not np.allclose(M_new, M_209, atol=1e-6) or not np.array_equal(mesh_new, mesh_209):
                    raise fc.StepFailed(f"{key}: the layout does not rebuild idea 209's copies (matrices or meshes differ)")
            else:
                # A NEW layout seed for the larger mixed scene (idea 166's functions, the same pool of nine meshes).
                lay = S.layout(size, seed=int(CFG["layout_seed_640_mixed"]))
                problems = S.check_layout_166(lay)  # idea 166's own layout checks
                if problems:
                    raise fc.StepFailed(f"{key}: idea 166's check_layout rejects the new layout: {problems[:4]}")
                info = _build_mixed_scene(ctx, key, lay, mesh_names)
                info["layout_sha256"] = S.layout_sha256(lay)
                info["layout_seed"] = int(CFG["layout_seed_640_mixed"])
                info["layout_check"] = "check_layout: no problems"
            if info["copies"] != int(CFG["objects"][size]):
                raise fc.StepFailed(f"{key}: {info['copies']} objects, expected {CFG['objects'][size]}")
            found = _write_paths(ctx, key, s9, lay)
            if found["skipped"]:  # exactly 27 are required: a rejected path is named and the run stops (never fewer paths)
                names = "; ".join(f"{n} ({', '.join(r)})" for n, r in sorted(found["skipped"].items()))
                raise Incomplete(f"INCOMPLETE: {key}: idea 166's path checks rejected {len(found['skipped'])} new path(s): {names}")
            if len(found["paths"]) != MIN_PATHS:
                raise Incomplete(f"INCOMPLETE: {key} has {len(found['paths'])} new paths; exactly {MIN_PATHS} are required")
            info.update(found)
            info["kind"] = "mixed"
            out[key] = info
        # The seeds checked against: idea 209's path offsets, and ideas 211 and 212's (8090, 9090, 10090), recorded as checked.
        return {"scenes": {"scenes": out, "path_seeds": S.path_seeds_of(PATH_OFFSETS),
                           "used_209": S.path_seeds_of(USED_OFFSETS_209),
                           "checked_against": {"idea_209_offsets": USED_OFFSETS_209,
                                               "ideas_211_212_offsets": [int(o) for o in CFG["path_seed_offsets_211_212_used"]],
                                               "new_offsets": PATH_OFFSETS, "clashes": []}}}
    return Stage("scenes", guarded(fn, "scenes"),
                 "27 new camera paths per scene, built by idea 209's path functions (loaded by path), checked against the path "
                 "seeds of ideas 209, 211 and 212; the S640 mixed scene is written by this stage")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/{CONFIG_NAME} tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        batch_log = ctx.stage_dir / "batch_selfcheck.log"
        shared_log = ctx.stage_dir / "shared_selfcheck.log"
        for mode, tag, log in (("batch_selfcheck", "BATCH_CHECK", batch_log), ("shared_selfcheck", "SHARED_CHECK", shared_log)):
            try:
                fc.run([TOOL, "--mode", mode], log=log, cwd=fc.REPO)
            except fc.StepFailed as exc:
                raise fc.StepFailed(f"the tool's {mode} failed (see its log): {exc}") from exc
            if not B.selfcheck_passed(log.read_text(encoding="utf-8"), tag):
                raise fc.StepFailed(f"the tool's {mode} did not print '{tag} failures=0' (see {_rel(ctx, log)})")
        return {"tool": {"batch_self_check_log": _rel(ctx, batch_log), "shared_self_check_log": _rel(ctx, shared_log)}}
    return Stage("tool", guarded(fn, "tool"), "the tool at its pin, its batch and shared self-checks (failures=0)")


def parity_stage() -> Stage:
    def fn(ctx: Context):
        sc = ctx.out["scenes"]["scenes"]
        nets = ctx.out["source"]["networks"]
        pl = S.pool()
        parity: Dict[str, Any] = {}
        holes: Dict[str, str] = {}
        verdicts: Dict[str, Dict[str, Any]] = {}
        seed = int(CFG["seeds"][0])
        s9 = S.load_scenes209()
        for key, info in sc.items():
            folder = ctx.stage_dir / key
            mesh_names = info["names"]
            table = folder / f"meshes_parity_seed{seed}.txt"
            table.parent.mkdir(parents=True, exist_ok=True)
            table.write_text(_mesh_table(seed, mesh_names, nets[str(seed)]), encoding="utf-8")
            first = next(iter(info["paths"]))
            plans = folder / f"{key}_plans.csv"
            hole_csv = folder / f"{key}_holes.csv"
            parity_csv = folder / f"{key}_parity.csv"
            fc.run([TOOL, "--mode", "scene", "--scene", _abs(ctx, info["scene"]), "--path", _abs(ctx, info["paths"][first]),
                    "--meshes", str(table), "--frames", str(PARITY_FRAMES), "--warmup", "0", "--repeats", "1",
                    "--order-seed", str(seed), "--arms", PARITY_ARMS_TOOL, "--out", str(folder / f"{key}_parity_timing.csv"),
                    "--stats-out", str(folder / f"{key}_parity_stats.csv"), "--plans-only",
                    "--plans-out", str(plans), "--prime-frames", "0",
                    "--parity-out", str(parity_csv), "--parity-frames", str(PARITY_FRAMES)],
                   cwd=fc.REPO, log=folder / "parity.log")  # parity compares the rules from empty caches; no priming
            # The holes are measured on WARM caches: a separate untimed invocation with the timed protocol's priming (64 frames
            # replayed before the path's first frame). The parity rows above keep their meaning (empty caches).
            holes[key] = _rel(ctx, hole_csv)
            fc.run([TOOL, "--mode", "scene", "--scene", _abs(ctx, info["scene"]), "--path", _abs(ctx, info["paths"][first]),
                    "--meshes", str(table), "--frames", str(PARITY_FRAMES), "--warmup", "0", "--repeats", "1",
                    "--order-seed", str(seed), "--arms", HOLE_ARMS_TOOL, "--out", str(folder / f"{key}_holes_timing.csv"),
                    "--stats-out", str(folder / f"{key}_holes_stats.csv"), "--plans-only",
                    "--holes-out", str(hole_csv), "--prime-frames", str(CFG["timing"]["prime_frames"])],
                   cwd=fc.REPO, log=folder / "holes.log")
            # The batch parity rule: shared_batch is the same sequence as shared, one row for one row
            verdict, problems = B.parity_verdict(B.read_parity(parity_csv.read_text(encoding="utf-8")))
            verdicts[key] = {"verdict": verdict, "problems": problems, "csv": _rel(ctx, parity_csv)}
            if verdict == "INCOMPLETE":
                raise Incomplete(f"INCOMPLETE: {key}: batch parity: {problems[0]}")
            if verdict == "FAIL":  # the gate text: a batch parity failure is INCOMPLETE, never a silent pass
                raise Incomplete(f"INCOMPLETE: {key}: batch parity FAIL: {problems[0]}")
            # The plans of shared and shared_batch against timed_core's replay (idea 209's rule, every frame)
            M = np.load(_abs(ctx, info["M"]))
            mesh_of = np.load(_abs(ctx, info["mesh_of"]))
            eyes = np.load(_abs(ctx, info["eyes"][first]))[:PARITY_FRAMES]
            eo = s9.object_frame_eyes(eyes, M)
            rig = np.asarray([pl[mesh_names[m]]["rig_centre"] for m in mesh_of], np.float64)
            unit = np.asarray([float(pl[mesh_names[m]]["unit_radius"]) for m in mesh_of], np.float64)
            rows: Dict[str, List[Dict[str, str]]] = {}
            # The last column (kept_eyes) holds 'copy,x,y,z;...' and so contains commas: split the first twelve fields only.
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
            for arm in REPLAY_ARMS:
                rr = rows.get(arm)
                if not rr and arm != "shared":
                    # the tool writes plans rows for the shared arm only (as in idea 211); the batch arm is covered by the
                    # batch parity rule above (its masks against shared, key by key)
                    continue
                if not rr:
                    raise Incomplete(f"INCOMPLETE: {key}: the plans CSV has no {arm} rows")
                kept = np.zeros((PARITY_FRAMES, len(M)), bool)
                eo_arm = np.zeros((PARITY_FRAMES, len(M), 3))  # the eyes the tool wrote (%.9g), not the Python float64 eyes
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
                replay = TC.timed_replay(eo_arm, kept, mesh_of, rig, unit, per_copy=False)
                bad = 0
                for r, fr in zip(rr, replay["frames"]):
                    tool_counts = {k: int(r[k]) for k in ("kept", "hits", "misses", "answered", "whole", "calls", "entries")}
                    if any(tool_counts[k] != fr[k] for k in tool_counts):
                        bad += 1
                result[arm] = {"frames": len(rr), "frames_differing": bad, "replay_total": replay["total"]}
            parity[key] = result
            bad_total = sum(v["frames_differing"] for v in result.values())
            if bad_total:
                raise Incomplete(f"INCOMPLETE: {key}: the tool's plans differ from timed_core's replay on {bad_total} frame(s)")
        return {"parity": {"per_scene": parity, "holes": holes, "verdicts": verdicts, "frames": PARITY_FRAMES,
                           "holes_arms": PARITY_ARMS_TOOL.split(","),
                           "note": "counts only: the masks are on the GPU; the mask hash is recorded in the plans CSV"}}
    return Stage("parity", guarded(fn, "parity"),
                 "the batch parity rule (shared_batch against shared), the plans against timed_core, and the holes pass")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        g = power_guard.check(ctx.mode)  # the power plan must read Turbo before any timed stage
        if not g["ok"] or g.get("override"):
            raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
        sc = ctx.out["scenes"]["scenes"]
        nets = ctx.out["source"]["networks"]
        out: Dict[str, Any] = {}
        for size in ctx.p["sizes"]:  # full: S160 and S640; quick: S160 only
            key = SCENE_KEY[size]
            info = sc[key]
            frames = int(CFG["frames_per_sample"][size])
            names = info["names"]
            for name, paths in ctx.p["sets"].items():
                for path in paths:
                    if path not in info["paths"]:  # skipped at this size (listed in the summary)
                        continue
                    for seed in ctx.p["seeds"]:
                        folder = ctx.stage_dir / key
                        folder.mkdir(parents=True, exist_ok=True)
                        table = folder / f"meshes_seed{seed}.txt"
                        table.write_text(_mesh_table(int(seed), names, nets[str(seed)]), encoding="utf-8")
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
        raw: List[Dict[str, Any]] = []
        parts: Dict[str, List[Dict[str, float]]] = {}
        stats: Dict[str, List[Dict[str, Dict[str, float]]]] = {}
        cold_runs: List[Dict[str, Any]] = []
        profile: Dict[str, List[Dict[str, float]]] = {}
        frame_host: Dict[str, List[float]] = {}  # "size|arm" -> host ns of every timed frame of the profile rows
        for rec in runs.values():
            if rec.get("cold"):  # the cold pass (empty caches at the first frame): reported, not gated
                cold_runs.append(rec)
                continue
            prof = ctx.root / (rec["csv"] + ".profile.csv")  # the tool's per-frame parts of the batch and cache arms
            if prof.exists():
                per_arm: Dict[str, Dict[str, List[float]]] = {}
                for pr in csv.DictReader(prof.read_text(encoding="utf-8").splitlines()):
                    if pr["phase"] != "timed":
                        continue
                    d = per_arm.setdefault(pr["arm"], {"batch": [], "draw": [], "list": [], "answers": []})
                    d["batch"].append(float(pr["batch_ns"]))
                    d["draw"].append(float(pr["draw_ns"]))
                    d["list"].append(float(pr["list_ns"]))
                    d["answers"].append(float(pr["answers"]))
                    # One value per timed frame: the host time of the frame (decide + batch + list + draw). The GPU time
                    # is not per frame (one query spans the sample), so the 99th percentile below is of host time.
                    frame_host.setdefault(f"{rec['size']}|{pr['arm']}", []).append(
                        float(pr["decide_ns"]) + float(pr["batch_ns"]) + float(pr["list_ns"]) + float(pr["draw_ns"]))
                for arm, d in per_arm.items():
                    profile.setdefault(f"{rec['size']}|{arm}", []).append(
                        {"batch": B.median(d["batch"]), "draw": B.median(d["draw"]), "list": B.median(d["list"]),
                         "answers": B.median(d["answers"])})
            for r in _read_timing(ctx.root / rec["csv"]):
                arm = ARM_OF_TOOL.get(r["arm"], r["arm"])
                t = float(r["frame_ns"])
                raw.append({"size": rec["size"], "seed": str(rec["seed"]), "path": rec["path"], "arm": arm, "frame_ns": t})
                if arm in (GATED, "shared", "per_copy", "tables_168"):
                    parts.setdefault(f"{rec['size']}|{arm}", []).append({
                        "decide": float(r["decide_ns_per_frame"]), "submit": float(r["submit_ns_per_frame"]),
                        "gpu": float(r["gpu_ns_per_frame"])})
            stats.setdefault(rec["size"], []).append(_read_stats(ctx.root / rec["stats"]))
        # The statistics of the timed rows: the MEAN (the gate) and the median (reported), per size, model seed and path.
        by_mean = B.path_stat(raw, "mean")
        by_median = B.path_stat(raw, "median")
        # The A/A control: draw_all_b against draw_all, per path and seed, on the mean and on the median (gates the run).
        # Per scene size (S160 and S640 separately): the median over paths and seeds of the twin ratio, on the mean and on the
        # median statistic; each must lie within aa_max_dev of 1 (else INCOMPLETE).
        aa_max = float(GATE_MEAN["aa_max_dev"])
        aa_out: Dict[str, Any] = {"max_dev": aa_max, "ok": True}
        for size in SIZES:
            per_stat = {}
            for name, by_stat in (("mean", by_mean), ("median", by_median)):
                vals: List[float] = []
                for by_path in by_stat.get(size, {}).values():
                    for arms in by_path.values():
                        if "whole" in arms and "whole_b" in arms:
                            vals.append(arms["whole_b"] / arms["whole"])
                per_stat[f"{name}_ratio"] = B.median(vals) if vals else float("nan")
                per_stat[f"{name}_ok"] = B.aa_within(per_stat[f"{name}_ratio"], aa_max)
            per_stat["ok"] = per_stat["mean_ratio"] == per_stat["mean_ratio"] and per_stat["mean_ok"] and per_stat["median_ok"]
            aa_out[size] = per_stat
            aa_out["ok"] = bool(aa_out["ok"] and per_stat["ok"])
        # The live baseline: per scene size, the FASTER of live_frustum and live_hiz on their pooled mean frame times.
        live_pick: Dict[str, str] = {}
        for size in by_mean:
            pooled = {a: B.pooled_values(raw, size, a) for a in LIVE_ARMS}
            live_pick[size] = B.faster_of_mean(pooled, LIVE_ARMS)

        def ratio_block(by_stat: Dict[str, Dict[str, Dict[str, Dict[str, float]]]], size: str, base: Optional[str]):
            """Per model seed: the per-path ratios of the gated arm over the base, a bootstrap over paths; the worst seed."""
            if base is None:
                return None
            per_seed: Dict[str, Dict[str, float]] = {}
            nan = float("nan")
            for seed, by_path in by_stat.get(size, {}).items():
                vals = B.ratios_per_path(by_path, GATED, base)
                # Exactly MIN_PATHS (27) paths per seed, or the value is NaN (the summary then stops the run: INCOMPLETE).
                if len(vals) != MIN_PATHS:
                    per_seed[str(seed)] = {"median": nan, "ci_lo": nan, "ci_hi": nan}
                else:
                    per_seed[str(seed)] = split_bootstrap_medians(vals, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
            if not per_seed:
                return None
            if len(per_seed) != len(CFG["seeds"]):  # exactly 3 model seeds
                return {"per_seed": per_seed, "median": nan, "ci_hi": nan}
            return {"per_seed": per_seed, "median": _worst_of([v["median"] for v in per_seed.values()]),
                    "ci_hi": _worst_of([v["ci_hi"] for v in per_seed.values()])}

        bases = list(GATE_BASES) + ["whole", "live_frustum", "live_hiz", "per_copy"]

        def ratios_for(by_stat):
            table: Dict[str, Dict[str, Dict[str, Any]]] = {}
            for size in by_stat:
                table[size] = {}
                for base in bases:
                    name = live_pick.get(size) if base == "live" else base
                    r = ratio_block(by_stat, size, name)
                    if r is not None:
                        table[size][base] = r
            return table

        ratio_mean = ratios_for(by_mean)     # the gate's statistic
        ratio_med = ratios_for(by_median)    # reported (211's statistic)
        rows = B.gate_rows(SIZES, ratio_mean, GATE_BASES)
        # The worst path against live: for every path and seed, the ratio; per seed the largest; the worst seed's largest.
        worst: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            size = row["unit"]
            name = live_pick.get(size)
            # Exactly 27 paths per seed and 3 seeds, else NaN.
            per_seed = {str(seed): (B.worst_path_ratio(by_path, GATED, name) if (name and len(by_path) == MIN_PATHS)
                                    else float("nan"))
                        for seed, by_path in by_mean.get(size, {}).items()}
            vals = list(per_seed.values())
            complete = len(vals) == len(CFG["seeds"]) and all(v == v for v in vals)
            worst_val = float(max(vals)) if complete else float("nan")
            worst[size] = {"per_seed": per_seed, "worst": worst_val}
            row["worst_path_vs_live"] = worst_val
        # Wins of the gated arm per size (counted from the raw timing rows, on the path means).
        wins: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for base in ("whole", "live_frustum", "live_hiz", "shared", "per_copy", "tables_168"):
            wins[base] = B.compare_paths(raw, GATED, {s: base for s in SIZES})
        wins["live"] = B.compare_paths(raw, GATED, {s: live_pick[s] for s in SIZES if s in live_pick})
        # Pooled mean and median frame time per size and arm (microseconds in the summary).
        pooled_out: Dict[str, Dict[str, Dict[str, float]]] = {}
        for size in SIZES:
            for arm in ("whole", "live_frustum", "live_hiz", "tables_168", "per_copy", "shared", GATED):
                vals = B.pooled_values(raw, size, arm)
                if vals:
                    pooled_out.setdefault(size, {})[arm] = {"mean": B.mean(vals), "median": B.median(vals)}
        # The 99th percentile: of the per-frame profile rows (host time per timed frame), per size and arm.
        tails: Dict[str, Dict[str, float]] = {}
        for key, vals in frame_host.items():
            size, arm = key.split("|", 1)
            tails.setdefault(size, {})[arm] = B.p99(vals)
        # Stats per (size, arm): medians over the runs (calls and hit rate per frame, whole share, delay, entries, bytes).
        stat_out: Dict[str, Dict[str, Dict[str, float]]] = {}
        for size, lst in stats.items():
            arms = set(a for d in lst for a in d)
            for arm in arms:
                vals = [d[arm] for d in lst if arm in d]
                keys = sorted(set(k for v in vals for k in v))
                stat_out.setdefault(size, {})[arm] = {k: B.median([v[k] for v in vals if k in v]) for k in keys}
        part_out: Dict[str, Dict[str, float]] = {}
        for k, lst in parts.items():
            part_out[k] = {f: B.median([x[f] for x in lst]) for f in ("decide", "submit", "gpu")}
        for k, lst in profile.items():  # the batch, list (arrivals), draw and answers per frame, from the profile
            part_out.setdefault(k, {}).update({"batch": B.median([x["batch"] for x in lst]),
                                               "list": B.median([x["list"] for x in lst]),
                                               "draw": B.median([x["draw"] for x in lst]),
                                               "answers": B.median([x["answers"] for x in lst])})
        cold: Dict[str, List[float]] = {}
        for rec in cold_runs:
            for r in _read_timing(ctx.root / rec["csv"]):
                cold.setdefault(f"{rec['size']}|{ARM_OF_TOOL.get(r['arm'], r['arm'])}", []).append(float(r["frame_ns"]))
        cold_out = {k: B.median(v) for k, v in cold.items()}
        cold_acc: Dict[str, Dict[str, List[Dict[str, float]]]] = {}
        for rec in cold_runs:
            for arm, vals in _read_stats(ctx.root / rec["stats"]).items():
                cold_acc.setdefault(rec["size"], {}).setdefault(arm, []).append(vals)
        cold_stats = {s: {a: {k: B.median([v[k] for v in lst if k in v]) for k in sorted({kk for v in lst for kk in v})}
                          for a, lst in arms.items()} for s, arms in cold_acc.items()}
        return {"score": {"rows": rows, "ratio": ratio_mean, "ratio_median": ratio_med, "live_pick": live_pick, "aa": aa_out,
                          "worst": worst, "stats": stat_out, "parts": part_out, "cold": cold_out, "cold_stats": cold_stats,
                          "wins": wins, "tails": tails, "pooled": pooled_out,
                          "tails_basis": "per-frame host time of the profile rows (decide + batch + list + draw)",
                          "path_means": B.path_pooled_means(raw)}}
    return Stage("score", guarded(fn, "score"), "mean frame-time ratios per path, bootstrap over paths, worst of the seeds, "
                                                 "the worst path, the A/A control, wins")


def _holes_table(ctx: Context) -> Dict[str, Dict[str, Dict[str, Dict[str, float]]]]:
    out: Dict[str, Dict[str, Dict[str, Dict[str, float]]]] = {}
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


SUMMARY_ARMS = [("whole", "draw_all (whole)"), ("live_frustum", "live_frustum"), ("live_hiz", "live_hiz"),
                ("tables_168", "tables_168"), ("per_copy", "per_copy"), ("shared", "shared"),
                ("shared_batch", "shared_batch (gated)")]
HOLE_ARMS = ("shared_batch", "shared", "tables_168")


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
        ratio_med = sc["ratio_median"]
        stats = sc["stats"]
        wins = sc["wins"]
        worst = sc["worst"]
        lines = ["# Idea 213: many copies in MIXED scenes (nine meshes), batched shared cache, judged on mean frame time and the worst path "
                 "(gate: shared_batch against shared, live and tables_168 at every scene size; the worst path against live)", ""]
        lines.append(f"Gate verdict: {result.verdict} ({result.detail}).")
        lines.append("")
        lines.append("Note (decision 324): the mixed-scene figures of ideas 209, 211 and 212 for the old shared arm are invalid "
                     "(a buffer of another mesh's size, and a replay with one table for all meshes); this summary's `shared` arm "
                     "is the fixed one (fix A in the tool, fix B in the replay).")
        lines.append("")
        lines.append("## Gate: frame time saved by shared_batch (mean frame time; saved = 1 - ratio; median over paths; worst of "
                     "the 3 model seeds; the 95 % bootstrap upper end beside it)")
        lines.append("")
        for size in SIZES:
            for base, label in (("shared", "shared (fixed; faster or equal, limit 1.015)"),
                                ("live", f"live (the faster of live_frustum and live_hiz: {sc['live_pick'].get(size, '-')})"),
                                ("tables_168", "tables_168 (winner 168's stored tables)")):
                r = ratio.get(size, {}).get(base)
                if r is None:
                    lines.append(f"- {size} against {label}: no data.")
                    continue
                holds = r["median"] < base_limit(base) and r["ci_hi"] < base_limit(base)
                lines.append(f"- {size} against {label}: {_saved(r['median'])} less frame time (ratio {r['median']:.3f}; "
                             f"upper end {r['ci_hi']:.3f}, saved {_saved(r['ci_hi'])}); line holds: {'yes' if holds else 'no'}.")
            w = worst.get(size)
            if w is not None:
                holds = w["worst"] == w["worst"] and w["worst"] < float(GATE_MEAN["limit"])
                lines.append(f"- {size} worst path against live: the slowest path's ratio over the seeds is "
                             f"{_n(w['worst'])} ({_saved(w['worst'])} less frame time on that path); line holds: "
                             f"{'yes' if holds else 'no'}.")
        lines.append("")
        lines.append("## Reported, never gated: the median-frame ratios (idea 211's statistic: median over rounds per path; the "
                     "median over paths per seed; the worst of the 3 seeds)")
        lines.append("")
        for size in SIZES:
            txt = []
            for base, label in (("shared", "shared"), ("live", "live"), ("tables_168", "tables_168"),
                                ("whole", "draw_all"), ("per_copy", "per_copy")):
                r = ratio_med.get(size, {}).get(base)
                if r:
                    txt.append(f"against {label} {r['median']:.3f} (upper end {r['ci_hi']:.3f})")
            lines.append(f"- {size}: " + ("; ".join(txt) if txt else "no data") + ".")
        lines.append("")
        lines.append("## Reported, never gated: 99th percentile of the per-frame host time (microseconds; every timed frame of the "
                     "profile rows, all paths and seeds: decide + batch + list + draw). GPU time is not per frame (one query per "
                     "sample), so it has no 99th percentile here.")
        lines.append("")
        for size in SIZES:
            tl = sc.get("tails", {}).get(size, {})
            lines.append(f"- {size}: " + ", ".join(f"{lbl} {tl[a] / 1000.0:.1f}" for a, lbl in SUMMARY_ARMS if a in tl) + ".")
        lines.append("")
        lines.append("## Reported, never gated: per-path wins on mean frames (paths where the arm's mean is lower; counted from the "
                     "raw timing rows, on the path means over the seeds)")
        lines.append("")
        for base, label in (("shared", "shared"), ("live", "live (the faster of the two live arms per size)"),
                            ("tables_168", "tables_168"), ("whole", "draw_all (whole)"), ("per_copy", "per_copy")):
            w = wins.get(base, {})
            txt = []
            for size in SIZES:
                if size in w:
                    txt.append(f"{size}: {w[size]['wins']} of {w[size]['paths']} paths, worst path ratio {_n(w[size]['worst_ratio'])}")
            lines.append(f"- against {label}: " + ("; ".join(txt) if txt else "no data") + ".")
        lines.append("")
        lines.append("## Reported: pooled mean and median frame time per arm (microseconds; every timed sample of the size, all "
                     "paths and seeds)")
        lines.append("")
        for size in SIZES:
            pl = sc.get("pooled", {}).get(size, {})
            lines.append(f"- {size}: " + ", ".join(
                f"{lbl} mean {pl[a]['mean'] / 1000.0:.1f}, median {pl[a]['median'] / 1000.0:.1f}" for a, lbl in SUMMARY_ARMS if a in pl)
                + ".")
        lines.append("")
        lines.append("## Batch arm per frame (medians over runs)")
        lines.append("")
        for size in SIZES:
            s = stats.get(size, {}).get(GATED)
            if not s:
                lines.append(f"- {size} {GATED}: no statistics.")
                continue
            kept = s.get("kept") or 0.0
            lines.append(
                f"- {size} {GATED}: answers per frame {_n(s.get('answers_per_frame', s.get('calls')))}, "
                f"batches per frame {_n(s.get('batches_per_frame'))}, hit rate {_pct(s.get('hit_rate'))}, "
                f"drawn whole {_pct((s.get('whole_per_frame') or 0.0) / kept if kept else None)}, "
                f"entries at end {_n(s.get('entries_end'))}, bytes at end {_n(s.get('bytes_end'))}.")
            lines.append(f"- {size} {GATED}: GL buffer allocations inside timed frames (per timed sample, summed over the "
                         f"samples): {_n(s.get('timed_allocs'))} (the reserve after priming is outside the timer).")
            sh = stats.get(size, {}).get("shared") or {}
            lines.append(f"- {size} shared: GL buffer allocations inside timed frames: {_n(sh.get('timed_allocs'))}.")
        lines.append("")
        lines.append("## Stats per frame (medians over runs): shared, for comparison")
        lines.append("")
        for size in SIZES:
            s = stats.get(size, {}).get("shared")
            if s:
                lines.append(f"- {size} shared: kept {s.get('kept', float('nan')):.1f}, network answers {_n(s.get('calls'))}, "
                             f"hit rate {_pct(s.get('hit_rate'))}, entries at end {_n(s.get('entries_end'))}, "
                             f"bytes at end {_n(s.get('bytes_end'))}.")
        lines.append("")
        lines.append("## Time by part per frame (host ns medians over the timed rounds; shares of the sum of host parts)")
        lines.append("")
        for k, v in sorted(sc["parts"].items()):
            tot = v["decide"] + v["submit"]
            if tot > 0:
                split = (f"answers (batch) {_pct(v['batch'] / tot, 1)}, list (arrivals) {_pct(v['list'] / tot, 1)}, "
                         f"draw {_pct(v['draw'] / tot, 1)}; answers per frame (median) {_n(v.get('answers'))}"
                         if all(x in v for x in ("batch", "list", "draw")) else "answers, list and draw not profiled")
                lines.append(f"- {k}: decide {_pct(v['decide'] / tot, 1)}, {split}; GPU per frame {v['gpu']:.0f} ns (the GPU timer "
                             "spans the sample; there is no GPU split per answer).")
        for k, v in sorted(sc.get("cold", {}).items()):
            lines.append(f"- cold pass (empty caches at the first frame), {k}: frame {v:.0f} ns median.")
        lines.append("- Method: frame = max(GPU, decide + submit) for the cache, batch and tables_168 arms (their decide runs inside "
                     "the GPU timer); the other arms keep max(GPU, submit) + decide. My correction, in the baseline's favour: "
                     "ideas 209 and 211 charged tables_168 its decide time twice (about 1 to 2 %). The gated numbers use primed "
                     "caches (--prime-frames 64): the frames before each "
                     "sample are replayed untimed. The cold pass is reported for shared and per_copy.")
        lines.append("- Inference runs on the GPU: one batched call per mesh present among the frame's misses; no CPU inference arm "
                     "is timed.")
        lines.append("")
        lines.append("## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)")
        lines.append(f"- Frames: WARM caches. The holes come from a separate untimed invocation per scene, on the parity path "
                     f"(the first path of the scene's new paths), the {PARITY_FRAMES} frames after 64 frames replayed untimed "
                     "(--prime-frames, as the timed samples). The parity rows are from empty caches and are not used here.")
        lines.append("")
        for key, arms in holes.items():
            for arm in HOLE_ARMS:
                bands = arms.get(arm)
                if not bands:
                    lines.append(f"- {key} {arm}: no holes rows.")
                    continue
                txt = ", ".join(f"{b} {_pct(v['hidden_px'] / v['visible_px'] if v['visible_px'] else None)}"
                                for b, v in sorted(bands.items()))
                lines.append(f"- {key} {arm}: {txt}.")
        lines.append("")
        lines.append("## Wrongly hidden pixels by arm, pooled over the bands (screen-pixel weighted; reported only)")
        lines.append("")
        for size in SIZES:
            for arm in HOLE_ARMS:
                b = holes.get(SCENE_KEY[size], {}).get(arm)
                if b:
                    hid = sum(v["hidden_px"] for v in b.values())
                    vis = sum(v["visible_px"] for v in b.values())
                    lines.append(f"- {size} {arm}: {_pct(hid / vis if vis else None)} of visible pixels.")
        lines.append("")
        for size in SIZES:
            for arm in ("shared", GATED):
                tp = sc["parts"].get(f"{size}|{arm}")
                if tp:
                    tot = tp["decide"] + tp["submit"]
                    deciding = ("the host decision (lookups, ranking, camera work)" if tp["decide"] >= tp["submit"]
                                else "the submit side (network answers, whole lists and the draw)")
                    lines.append(f"- {size} {arm}: {deciding} is the larger part of its host time "
                                 f"({_pct(max(tp['decide'], tp['submit']) / tot, 1) if tot > 0 else '-'}).")
        lines.append("")
        lines.append("## Batch parity (the tool's rows: shared_batch against shared, first new path of each scene)")
        lines.append("")
        for key, v in ctx.out["parity"]["verdicts"].items():
            lines.append(f"- {key}: {v['verdict']}" + (f" ({v['problems'][0]})" if v["problems"] else "") + ".")
        lines.append("")
        lines.append("## A/A control (draw_all_b against draw_all; median over paths and seeds; must lie within "
                     f"{GATE_MEAN['aa_max_dev'] * 100:.1f} % of 1)")
        lines.append("")
        for size in SIZES:
            a_s = sc["aa"].get(size, {})
            lines.append(f"- {size}: mean statistic {a_s.get('mean_ratio', float('nan')):.5f}; median statistic "
                         f"{a_s.get('median_ratio', float('nan')):.5f}; each within {sc['aa']['max_dev'] * 100:.1f} % of 1: {a_s.get('ok')}.")
        lines.append(f"- A/A ok at both sizes: {sc['aa']['ok']}.")
        lines.append("")
        lines.append("## New camera paths")
        lines.append("")
        lines.append(f"- Path seeds used: {', '.join(str(s) for s in ctx.out['scenes']['path_seeds'])}; idea 209's path seeds "
                     f"(checked, none equal): {', '.join(str(s) for s in ctx.out['scenes']['used_209'])}.")
        for key, info in ctx.out["scenes"]["scenes"].items():
            sk = info.get("skipped", {})
            tail = ("; skipped: " + "; ".join(f"{n} because {', '.join(r)}" for n, r in sk.items())) if sk else "; none skipped"
            lines.append(f"- {key}: {len(info['paths'])} new test paths used{tail}.")
        for size in SIZES:
            pm = sc["path_means"].get(size, {})
            lines.append("")
            lines.append(f"## Per-path mean frame time, {size} (microseconds, mean over the seeds)")
            lines.append("")
            lines.append("| path | " + " | ".join(lbl for _a, lbl in SUMMARY_ARMS) + " |")
            lines.append("|---|" + "---:|" * len(SUMMARY_ARMS))
            for p in sorted(pm):
                cells = [f"{pm[p][a] / 1000.0:.1f}" if a in pm[p] else "-" for a, _lbl in SUMMARY_ARMS]
                lines.append(f"| {p} | " + " | ".join(cells) + " |")
        lines.append("")
        lines.append("Scope: copies moved and rotated, uniform scale only.")
        lines.append("A copy hidden behind a different object is left to the scene's depth test.")
        lines.append("Live is the per-object frustum culling of the tool's scene mode on the CPU (live_frustum) and the frustum "
                     "test plus the depth pyramid on the GPU (live_hiz).")
        md = ctx.stage_dir / "summary.md"
        md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        js = ctx.stage_dir / "summary.json"
        js.write_text(json.dumps({"rows": rows, "ratio": ratio, "ratio_median": ratio_med, "aa": sc["aa"], "stats": stats,
                                  "parts": sc["parts"], "wins": wins, "worst": worst, "pooled": sc["pooled"],
                                  "tails": sc["tails"], "holes": holes, "parity": ctx.out["parity"]["verdicts"],
                                  "gate": result.verdict, "prediction_provenance": ctx.out["source"]["networks_27"]},
                                 indent=2, default=str), encoding="utf-8")
        # The integrity check reads model_sha256 for a model-scored gate: all 27 networks the timed arms evaluated
        # (9 meshes x 3 seeds; T100k_1 retrained, the other eight idea 149's originals).
        ctx.out["prediction_provenance"] = [{"network": e["network"], "mesh": e["mesh"], "seed": e["seed"],
                                             "model_sha256": str(e["model_sha256"])}
                                            for e in ctx.out["source"]["networks_27"]]
        return ctx.decide_gate(result, report=_rel(ctx, md),
                               note="gate: shared_batch's mean frame time against shared, live and tables_168 at every scene "
                                    "size, and the worst path against live")
    return Stage("summary", guarded(fn, "summary"), "summary.md and summary.json; the GATE_MEAN decision (full run only)")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES, sets=CFG["sets"], seeds=CFG["seeds"]),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), scenes_stage(), tool_stage(), parity_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
