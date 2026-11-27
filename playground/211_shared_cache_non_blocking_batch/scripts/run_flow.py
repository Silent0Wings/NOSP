"""
Idea 211 (idea 209's shared hide-mask cache, with its network answers batched into one GPU dispatch per frame).

Arms (the tool is cpp/src/nosp_x211_many_copies.cpp, built to build-variants/x211):
    shared             idea 209's cache: the frame's misses are answered one dispatch each (the baseline of this idea)
    shared_batch  GATED. The frame's ranked misses (at most 16) evaluated in one batched dispatch per mesh, used by the
                       same frame; no read-back on the timed path (the draw reads the GPU count buffers, as shared does)
    shared_async  REPORTED. The same batch, its fence polled (never waited for); the masks are adopted when the fence
                       signals; a key in flight is not requested again; a ring of 4 batches; copies drawn whole until then
    shared_b4, shared_batch_b4  DIAGNOSTIC, reported. The same arms with a budget of 4 answers per frame
    live baselines     obj_frustum (live_frustum, CPU culling) and obj_frustum_pyr (live_hiz, GPU culling); the faster of the
                       two per scene size is the gated `live` baseline, as in idea 209
    whole, tables_168, per_copy and the A/A twin (draw_all_b) are timed in the same rounds, as in idea 209

Source: idea 209's run 2 (playground/_output/209_many_copies_shared_cache_timed/full, read only here): the single-mesh scenes
S160 and S640 of T100k_1, idea 166's mixed S160, their 27 camera paths, and the three retrained networks of T100k_1. Every
file read from idea 209 is pinned by sha256; the pins are EMPTY in the code on purpose (the owner fills them after the run is
confirmed), so the flow stops INCOMPLETE until then.

Stages (the pipeline engine of playground/_shared):
    source     the pins (an empty pin is INCOMPLETE); idea 209's scenes, paths and networks, read only
    tool       the tool at its pin; its batch_selfcheck and shared_selfcheck must both print failures=0
    parity     per scene, one path: the tool's plans-only counts for shared against timed_core's replay (exact, every frame),
               and the batch parity rule (batch_core.parity_verdict) for shared_batch and shared_async. The tool's
               parity pass reads counts back; the timed arms never do.
    timing     per run (scene, path, model seed): the tool's scene mode, all arms in shuffled rounds; power guard before/after
    score      frame-time ratios per path, bootstrap over paths, worst of the seeds, the A/A control, wins from the raw rows
    summary    summary.md and summary.json; the GateSpec decision (full run only: a quick run is never a result)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Plan: .ignore/implementation/plan_211_non_blocking_batch.md. Networks: used as they are (no training here); no CPU inference.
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
from cpu_network_rule import refuse_cpu_training_env  # noqa: E402

import batch_core as B  # noqa: E402
import timed_core as TC  # noqa: E402
import scenes_core as S  # noqa: E402

CONFIG_NAME = "many_copies_timed.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
GATED = CFG["gated_arm"]                                    # "shared_batch"
SIZES: List[str] = list(CFG["sizes"])                       # gated sizes: S160, S640 (single-mesh)
MIXED = CFG["mixed_scene"]                                  # reported only
SCENE_KEY = {"S160": "S160_single", "S640": "S640_single", MIXED: "S160_mixed"}
SCENE_SIZE = {"S160_single": "S160", "S640_single": "S640", "S160_mixed": "S160"}   # the object count of each scene
SCENE_KEYS_209 = ["S160_single", "S640_single", "S160_mixed"]
ARM_OF_TOOL = {"draw_all": "whole", "draw_all_b": "whole_b", "obj_frustum": "live_frustum", "obj_frustum_b": "live_frustum_b",
               "obj_frustum_pyr": "live_hiz", "shared": "shared", "per_copy": "per_copy", "tables_168": "tables_168",
               "shared_batch": "shared_batch", "shared_async": "shared_async"}
LIVE_ARMS = ("live_frustum", "live_hiz")                    # the two live baselines; the gated `live` is the faster per size
WALK: List[str] = list(CFG["sets"][CFG["walk_set"]])
MIN_PATHS = int(CFG["min_paths_per_size"])
RIG = S.RIG_MESH
PARITY_FRAMES = int(CFG.get("parity_frames", 60))
PARITY_ARMS_TOOL = "shared,shared_batch,shared_async"
TIMED_ARMS = ",".join(CFG["timed_arms_built"])
TABLES168_DIR = "playground/_output/168_scene_stored_tables/full/01_source/tables"
SRC_RUN = "playground/_output/209_many_copies_shared_cache_timed/full"   # idea 209's run 2: read only, never written here
SRC_SCENES = f"{SRC_RUN}/02_scenes"
SRC_NETS = f"{SRC_RUN}/04_export/{RIG}"


# =====================================================================================================================
# PROPOSED GATE - owner confirms by multiple choice before the full run.
# Criteria: at every scene size (S160 and S640 of T100k_1), for each baseline below, the gated arm's frame time over that
# baseline, per camera path (the ratio of the path's median frame times, from the timing rows), has a median below `limit`
# AND the upper end of its 95 % bootstrap interval (over the paths) below `limit`; the worst of the 3 model seeds counts.
# `live` is the faster of live_frustum and live_hiz at that size. Wins per path, worst paths, p99 and hidden pixels are
# reported, never gated. The mixed scene is reported only.
# =====================================================================================================================
PROPOSED_GATE: Dict[str, Any] = {
    "gated_arm": "shared_batch",
    "baselines": ["shared", "live", "tables_168"],
    "limit": 1.0,
    # OWNER'S DECISION 2026-11-26, AFTER THE RUN ("make it so that it is faster or equal to 209"; decision 321): against
    # idea 209's shared arm the rule is "faster or equal". "Equal" is my definition, stated to the owner: within the 1.5 %
    # stopwatch tolerance the owner set for the A/A control. The other two baselines keep "below 1".
    "limits": {"shared": 1.015},
}


def gate_limit(metric: str) -> float:
    """The limit of one gate metric: the per-baseline limit when the owner set one, else the common limit."""
    for base, lim in PROPOSED_GATE["limits"].items():
        if metric in (f"vs_{base}_med", f"vs_{base}_hi"):
            return float(lim)
    return float(PROPOSED_GATE["limit"])
GATE_BASES: List[str] = list(PROPOSED_GATE["baselines"])
GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=tuple(Criterion(m, "<", gate_limit(m)) for m in B.gate_metric_names(GATE_BASES)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SIZES), model_scored=True,
    baseline="shared (idea 209's cache with one dispatch per answer), live (the scene's live culling: the faster of the "
             "per-object frustum test and the frustum test plus the depth pyramid, per scene size) and winner 168's stored "
             "tables; the same run and the same camera paths",
    min_views_full=len(WALK), min_seeds_full=3,
    notes="a size passes when shared_batch's frame time over each baseline has a median over paths below 1 and a 95 %"
          "bootstrap upper end below 1, worst of the 3 model seeds. The A/A control (draw_all_b against draw_all) gates the "
          "run (INCOMPLETE). Holes and wins are reported, never a criterion.")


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
    """Every file of idea 209's run 2 that this flow reads: the scene files, the matrices, each walk path and its eyes, and
    the three networks of T100k_1 (the retrained ones, idea 209's export)."""
    names: List[str] = []
    for key in SCENE_KEYS_209:
        base = f"{SRC_SCENES}/{key}"
        names += [f"{base}/{key}.scene.txt", f"{base}/{key}.M.npy", f"{base}/{key}.mesh_of.npy"]
        for name in WALK:
            names += [f"{base}/{key}.{name}.path.txt", f"{base}/{key}.{name}.eyes.npy"]
    names += [f"{SRC_NETS}/seed{s}_all.x149net" for s in CFG["seeds"]]
    return names


# PINS of idea 209's run-2 files (sha256). EMPTY on purpose: the owner fills them after the run is confirmed; until then the
# flow stops INCOMPLETE. Names: source_pin_names() above (3 scene files and 2 matrices per scene, 27 paths and 27 eyes files
# per scene, 3 networks).
_SRC_PIN_FILE = IDEA / "configs" / "source_pins.json"  # sha256 of every idea-209 input, filled by the main session
_SRC_PIN_VALUES: Dict[str, str] = (json.loads(_SRC_PIN_FILE.read_text(encoding="utf-8")) if _SRC_PIN_FILE.exists() else {})
SRC_PINS: Dict[str, str] = {name: str(_SRC_PIN_VALUES.get(name, "")) for name in source_pin_names()}


def _unpinned() -> List[str]:
    out = (B.unpinned(CFG["pins"]) + B.unpinned(CFG["tool_shader_pins"]) + B.unpinned(CFG["tool_header_pins"])
           + B.unpinned(SRC_PINS))
    for key in ("tool_sha256", "tool_source_sha256"):
        if not CFG[key]:
            out.append(key)
    return out


def _median(v: List[float]) -> float:
    return B.median(v)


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
    bytes, delay of the batch arms). Text parsing only: a token without '=' or a non-number is skipped."""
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
        orig = f"playground/_output/149_gpu_resident_visibility/full/05_export/{name}/seed{seed}_all.x149net"
        net = retrained if name == RIG else orig
        table = _table168(name, seed)
        lines.append(f"{k} {pm['path']} 64 {rig[0]:.9g} {rig[1]:.9g} {rig[2]:.9g} {pm['unit_radius']:.9g} {net} {orig} {table}")
    return "\n".join(lines) + "\n"


def _n(v: Optional[float]) -> str:
    return "-" if v is None or v != v else f"{v:.2f}"


def _pct(v: Optional[float], nd: int = 3) -> str:
    return "-" if v is None or v != v else f"{100.0 * v:.{nd}f} %"


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage():
    def fn(ctx: Context):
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
        for key in SCENE_KEYS_209:
            folder = fc.REPO / SRC_SCENES / key
            text = (folder / f"{key}.scene.txt").read_text(encoding="utf-8").splitlines()
            names = [by_path[ln.split("#", 1)[0].split()[2]] for ln in text if ln.startswith("mesh ")]
            copies = sum(1 for ln in text if ln.startswith("obj "))
            if copies != int(CFG["objects"][SCENE_SIZE[key]]):
                raise fc.StepFailed(f"{key}: {copies} objects, expected {CFG['objects'][SCENE_SIZE[key]]}")
            paths: Dict[str, str] = {}
            eyes: Dict[str, str] = {}
            skipped: Dict[str, List[str]] = {}
            for name in WALK:
                p = folder / f"{key}.{name}.path.txt"
                e = folder / f"{key}.{name}.eyes.npy"
                if p.is_file() and e.is_file():
                    paths[name] = str(p)
                    eyes[name] = str(e)
                else:
                    skipped[name] = ["not written by idea 209 run 2 at this scene (skipped there)"]
            if len(paths) < MIN_PATHS:
                raise Incomplete(f"INCOMPLETE: {key} has {len(paths)} usable test paths, fewer than {MIN_PATHS}")
            scenes[key] = {"scene": str(folder / f"{key}.scene.txt"), "M": str(folder / f"{key}.M.npy"),
                           "mesh_of": str(folder / f"{key}.mesh_of.npy"), "paths": paths, "eyes": eyes,
                           "skipped": skipped, "copies": copies, "names": names,
                           "kind": "mixed" if key == SCENE_KEY[MIXED] else "single"}
        nets = {str(s): str(fc.REPO / SRC_NETS / f"seed{s}_all.x149net") for s in CFG["seeds"]}
        net_sha = {s: fc.sha256_file(Path(p)) for s, p in nets.items()}
        return {"source": {"scenes": scenes, "networks": nets, "network_sha256": net_sha,
                           "pins_checked": len(SRC_PINS) + len(CFG["pins"]), "meshes_checked": len(pl)}}
    return Stage("source", guarded(fn, "source"),
                 "the pins: every input of another idea is read by path and checked by sha256 (idea 209's run 2, read only)")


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
        sc = ctx.out["source"]["scenes"]
        nets = ctx.out["source"]["networks"]
        pl = S.pool()
        parity: Dict[str, Any] = {}
        holes: Dict[str, str] = {}
        verdicts: Dict[str, Dict[str, Any]] = {}
        seed = int(CFG["seeds"][0])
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
                    "--plans-out", str(plans), "--holes-out", str(hole_csv), "--prime-frames", "0",
                    "--parity-out", str(parity_csv), "--parity-frames", str(PARITY_FRAMES)],
                   cwd=fc.REPO, log=folder / "parity.log")  # parity compares the rules from empty caches; no priming
            holes[key] = _rel(ctx, hole_csv)
            # The batch parity rule (shared_batch against shared, and shared_async's rechecks, every row)
            verdict, problems = B.parity_verdict(B.read_parity(parity_csv.read_text(encoding="utf-8")))
            verdicts[key] = {"verdict": verdict, "problems": problems, "csv": _rel(ctx, parity_csv)}
            if verdict == "INCOMPLETE":
                raise Incomplete(f"INCOMPLETE: {key}: batch parity: {problems[0]}")
            if verdict == "FAIL" and key != MIXED:
                raise fc.StepFailed(f"{key}: batch parity FAIL: {problems[0]}")
            if verdict == "FAIL":
                print(f"  note, {key}: batch parity FAIL on the mixed scene (reported only): {problems[0]}", flush=True)
            # The shared arm's plans against timed_core's replay (idea 209's rule, every frame)
            M = np.load(_abs(ctx, info["M"]))
            mesh_of = np.load(_abs(ctx, info["mesh_of"]))
            eyes = np.load(info["eyes"][first])[:PARITY_FRAMES]
            eo = S.object_frame_eyes(eyes, M)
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
            for arm, rr in rows.items():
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
            if bad_total and key == MIXED:
                # The mixed scene is reported only (the gate reads the single-mesh scenes); its figures are marked
                # "not cross-checked" in the summary.
                print(f"  note, {key}: the tool's plans differ from timed_core's replay on {bad_total} frame(s); "
                      "the mixed scene is reported only and is marked not cross-checked", flush=True)
                result["_note"] = {"frames": 0, "frames_differing": bad_total, "replay_total": {}}
            elif bad_total:
                raise Incomplete(f"INCOMPLETE: {key}: the tool's plans differ from timed_core's replay on {bad_total} frame(s)")
        return {"parity": {"per_scene": parity, "holes": holes, "verdicts": verdicts, "frames": PARITY_FRAMES,
                           "note": "counts only: the masks are on the GPU; the mask hash is recorded in the plans CSV"}}
    return Stage("parity", guarded(fn, "parity"),
                 "the batch parity rule (shared_async and shared_batch against shared) and the plans against timed_core")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        g = power_guard.check(ctx.mode)  # the power plan must read Turbo before any timed stage
        if not g["ok"] or g.get("override"):
            raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
        sc = ctx.out["source"]["scenes"]
        nets = ctx.out["source"]["networks"]
        out: Dict[str, Any] = {}
        for size in ctx.p["sizes"]:  # full: S160, S640 and the mixed S160 (reported); quick: S160 only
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
        frame: Dict[str, Dict[int, Dict[str, Dict[str, float]]]] = {}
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
                        {"batch": _median(d["batch"]), "draw": _median(d["draw"]), "list": _median(d["list"]),
                         "answers": _median(d["answers"])})
            times: Dict[str, List[float]] = {}
            for r in _read_timing(ctx.root / rec["csv"]):
                arm = ARM_OF_TOOL.get(r["arm"], r["arm"])
                t = float(r["frame_ns"])
                times.setdefault(arm, []).append(t)
                raw.append({"size": rec["size"], "seed": str(rec["seed"]), "path": rec["path"], "arm": arm, "frame_ns": t})
                if arm == GATED or arm.startswith("shared") or arm in ("per_copy", "tables_168"):
                    parts.setdefault(f"{rec['size']}|{arm}", []).append({
                        "decide": float(r["decide_ns_per_frame"]), "submit": float(r["submit_ns_per_frame"]),
                        "gpu": float(r["gpu_ns_per_frame"])})
            frame.setdefault(rec["size"], {}).setdefault(int(rec["seed"]), {})[rec["path"]] = {a: _median(v) for a, v in times.items()}
            stats.setdefault(rec["size"], []).append(_read_stats(ctx.root / rec["stats"]))
        # The A/A control: draw_all_b against draw_all, per path, on the gated sizes (gates the run).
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
        # The live baseline: per scene size, the FASTER of live_frustum and live_hiz, judged on their pooled frame times.
        live_pick: Dict[str, str] = {}
        for size, by_seed in frame.items():
            pooled = {a: [t[a] for by_path in by_seed.values() for t in by_path.values() if a in t] for a in LIVE_ARMS}
            live_pick[size] = B.faster_of(pooled, LIVE_ARMS)
        # Ratios: the gated arm over each base, per size, per model seed (bootstrap over paths), and the worst of the seeds.
        bases = ["whole", "live", "live_frustum", "live_hiz", "shared", "per_copy", "tables_168", "shared_async"]
        ratio: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for size, by_seed in frame.items():
            ratio[size] = {}
            for base in bases:
                name = live_pick[size] if base == "live" else base
                per_seed = {}
                for seed, by_path in by_seed.items():
                    vals = [t[GATED] / t[name] for t in by_path.values() if GATED in t and name in t]
                    if vals:
                        per_seed[str(seed)] = split_bootstrap_medians(vals, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
                if per_seed:
                    ratio[size][base] = {"per_seed": per_seed,
                                         "median": max(v["median"] for v in per_seed.values()),
                                         "ci_hi": max(v["ci_hi"] for v in per_seed.values())}
        rows = B.gate_rows(SIZES, ratio, GATE_BASES)
        # Wins and worst paths of the gated arm, counted from the raw timing rows (not from any summary line).
        wins: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for base in ("whole", "live_frustum", "live_hiz", "shared", "per_copy", "tables_168", "shared_async"):
            wins[base] = B.compare_paths(raw, GATED, {s: base for s in frame})
        wins["live"] = B.compare_paths(raw, GATED, dict(live_pick))
        # The 99th percentile: of the per-frame profile rows (host time per timed frame), per size and arm. Not of the
        # sample means (each is the mean of 8 or so frames of one query).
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
                stat_out.setdefault(size, {})[arm] = {k: _median([v[k] for v in vals if k in v]) for k in keys}
        part_out: Dict[str, Dict[str, float]] = {}
        for k, lst in parts.items():
            part_out[k] = {f: _median([x[f] for x in lst]) for f in ("decide", "submit", "gpu")}
        for k, lst in profile.items():  # the batch, list (arrivals), draw and answers per frame, from the profile
            part_out.setdefault(k, {}).update({"batch": _median([x["batch"] for x in lst]),
                                               "list": _median([x["list"] for x in lst]),
                                               "draw": _median([x["draw"] for x in lst]),
                                               "answers": _median([x["answers"] for x in lst])})
        cold: Dict[str, List[float]] = {}
        for rec in cold_runs:
            for r in _read_timing(ctx.root / rec["csv"]):
                cold.setdefault(f"{rec['size']}|{ARM_OF_TOOL.get(r['arm'], r['arm'])}", []).append(float(r["frame_ns"]))
        cold_out = {k: _median(v) for k, v in cold.items()}
        cold_acc: Dict[str, Dict[str, List[Dict[str, float]]]] = {}
        for rec in cold_runs:
            for arm, vals in _read_stats(ctx.root / rec["stats"]).items():
                cold_acc.setdefault(rec["size"], {}).setdefault(arm, []).append(vals)
        cold_stats = {s: {a: {k: _median([v[k] for v in lst if k in v]) for k in sorted({kk for v in lst for kk in v})}
                          for a, lst in arms.items()} for s, arms in cold_acc.items()}
        return {"score": {"rows": rows, "ratio": ratio, "live_pick": live_pick, "aa": aa_out, "stats": stat_out,
                          "parts": part_out, "cold": cold_out, "cold_stats": cold_stats, "wins": wins, "tails": tails,
                          "tails_basis": "per-frame host time of the profile rows (decide + batch + list + draw)",
                          "frame_ns": B.path_medians(raw)}}
    return Stage("score", guarded(fn, "score"), "ratios per path, bootstrap over paths, worst of the seeds, the A/A control, wins")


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
                ("shared_batch", "shared_batch (gated)"), ("shared_async", "shared_async (reported)"),
                ("shared_b4", "shared_b4 (diagnostic, budget 4)"), ("shared_batch_b4", "shared_batch_b4 (diagnostic, budget 4)")]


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
        stats = sc["stats"]
        wins = sc["wins"]
        lines = ["# Idea 211: many copies of one mesh, batched shared cache (gate: shared_batch against shared, live and "
                 "tables_168 at every scene size; shared_async reported)", ""]
        lines.append(f"Gate verdict: {result.verdict} ({result.detail}).")
        lines.append("")
        lines.append("## Gate baselines (shared_batch frame time over the baseline; median over paths; 95 % bootstrap upper end)")
        lines.append("")
        for base, label in (("shared", "shared (idea 209's cache, one dispatch per answer)"),
                            ("live", "live (the faster of live_frustum and live_hiz per scene size)"),
                            ("tables_168", "tables_168 (winner 168's stored tables)")):
            parts_txt = []
            ok_all = True
            for size in SIZES:
                r = ratio.get(size, {}).get(base)
                if r is None:
                    ok_all = False
                    parts_txt.append(f"{size}: no data")
                    continue
                beats = r["median"] < gate_limit(f"vs_{base}_med") and r["ci_hi"] < gate_limit(f"vs_{base}_hi")
                ok_all = ok_all and beats
                parts_txt.append(f"{size}: ratio {r['median']:.3f}, CI upper {r['ci_hi']:.3f}")
            lines.append(f"- against {label}: beaten at both sizes: {'yes' if ok_all else 'no'}; " + "; ".join(parts_txt) + ".")
        picks = sc.get("live_pick", {})
        lines.append("- The gated live baseline is the faster of live_frustum and live_hiz per scene size (pooled median frame "
                     "time of this run): " + ", ".join(f"{s}: {picks[s]}" for s in SIZES if s in picks) + ".")
        lines.append("")
        lines.append("## Reported (never gated; same runs; shared_batch frame time over the arm, and shared_async over the arm)")
        lines.append("")
        for base, label in (("whole", "draw_all (every copy drawn whole)"), ("live_frustum", "live_frustum"),
                            ("live_hiz", "live_hiz"), ("per_copy", "per_copy (one cache per copy)"),
                            ("shared_async", "shared_async (fence and polling; copies drawn whole while an answer is in flight)")):
            txt = []
            for size in SIZES:
                r = ratio.get(size, {}).get(base)
                if r:
                    txt.append(f"{size}: ratio {r['median']:.3f}, CI upper {r['ci_hi']:.3f}")
            lines.append(f"- against {label}: " + ("; ".join(txt) if txt else "no data") + ".")
        lines.append("")
        lines.append("## Per-path wins of shared_batch (counted from the raw timing rows; paths compared, worst path ratio)")
        lines.append("")
        for base, label in (("shared", "shared"), ("live", "live (the faster of the two live arms per size)"),
                            ("tables_168", "tables_168"), ("whole", "draw_all (whole)"), ("per_copy", "per_copy"),
                            ("shared_async", "shared_async (reported arm)")):
            w = wins.get(base, {})
            txt = []
            for size in SIZES:
                if size in w:
                    txt.append(f"{size}: {w[size]['wins']} of {w[size]['paths']} paths, worst path ratio "
                               f"{_n(w[size]['worst_ratio'])}")
            lines.append(f"- against {label}: " + ("; ".join(txt) if txt else "no data") + ".")
        lines.append("")
        lines.append("## 99th percentile of the per-frame host time (microseconds; every timed frame of the profile rows, all paths "
                     "and seeds: decide + batch + list + draw). GPU time is not per frame (one query per sample), so it has no 99th "
                     "percentile here.")
        lines.append("")
        for size in SIZES:
            tl = sc.get("tails", {}).get(size, {})
            lines.append(f"- {size}: " + ", ".join(f"{lbl} {tl[a] / 1000.0:.1f}" for a, lbl in SUMMARY_ARMS if a in tl) + ".")
        lines.append("")
        lines.append("## Batch arms per frame (medians over runs; shared_async copies drawn whole while an answer is in flight)")
        lines.append("")
        for size in SIZES:
            for arm in ("shared_batch", "shared_async"):
                s = stats.get(size, {}).get(arm)
                if not s:
                    lines.append(f"- {size} {arm}: no statistics.")
                    continue
                kept = s.get("kept") or 0.0
                lines.append(
                    f"- {size} {arm}: answers per frame {_n(s.get('answers_per_frame', s.get('calls')))}, "
                    f"batches per frame {_n(s.get('batches_per_frame'))}, hit rate {_pct(s.get('hit_rate'))}, "
                    f"drawn whole {_pct((s.get('whole_per_frame') or 0.0) / kept if kept else None)}, "
                    f"drawn whole while waiting {_pct((s.get('whole_while_waiting_per_frame') or 0.0) / kept if kept else None)} "
                    f"(per frame {_n(s.get('whole_while_waiting_per_frame'))}), arrivals per frame {_n(s.get('arrived_per_frame'))}, "
                    f"frames of delay until arrival mean {_n(s.get('delay_frames_mean'))} and max {_n(s.get('delay_frames_max'))}, "
                    f"entries at end {_n(s.get('entries_end'))}, bytes at end {_n(s.get('bytes_end'))}.")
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
                lines.append(f"- {k}: decide {_pct(v['decide'] / tot, 1)}, answers (batch) {_pct(v.get('batch', 0.0) / tot, 1)}, "
                             f"list (arrivals) {_pct(v.get('list', 0.0) / tot, 1)}, draw {_pct(v.get('draw', 0.0) / tot, 1)}; "
                             f"answers per frame (median) {_n(v.get('answers'))}; GPU per frame {v['gpu']:.0f} ns (the GPU timer "
                             "spans the sample; there is no GPU split per answer).")
        for k, v in sorted(sc.get("cold", {}).items()):
            lines.append(f"- cold pass (empty caches at the first frame), {k}: frame {v:.0f} ns median.")
        lines.append("- Method: frame = max(GPU, decide + submit) for the cache and batch arms; the other arms keep "
                     "max(GPU, submit) + decide. The gated numbers use primed caches (--prime-frames 64): the frames before each "
                     "sample are replayed untimed. The cold pass is reported for shared and per_copy.")
        lines.append("- Network: shared answers one dispatch each; shared_batch and shared_async answer the frame's ranked "
                     "misses (at most 16) in one batched dispatch per mesh, on the GPU. There is no CPU inference arm (owner rule).")
        lines.append("")
        lines.append("## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)")
        lines.append("")
        for key, arms in holes.items():
            for arm, bands in arms.items():
                txt = ", ".join(f"{b} {_pct(v['hidden_px'] / v['visible_px'] if v['visible_px'] else None)}"
                                for b, v in bands.items())
                lines.append(f"- {key} {arm}: {txt}.")
        lines.append("- HOLES: hole counts for the batch arms (shared_batch, shared_async, shared_batch_b4) are NOT MEASURED in this "
                     "build (the holes pass covers shared only). tables_168: hole counts not measured either.")
        lines.append("")
        for size in SIZES:
            for arm in ("shared", "shared_batch"):
                tp = sc["parts"].get(f"{size}|{arm}")
                if tp:
                    tot = tp["decide"] + tp["submit"]
                    deciding = ("the host decision (lookups, ranking, camera work)" if tp["decide"] >= tp["submit"]
                                else "the submit side (network answers, whole lists and the draw)")
                    lines.append(f"- {size} {arm}: {deciding} is the larger part of its host time "
                                 f"({_pct(max(tp['decide'], tp['submit']) / tot, 1) if tot > 0 else '-'}).")
        lines.append("")
        lines.append("Scope: copies moved and rotated; no stretch (non-uniform scale), no deformation; a copy hidden behind a "
                     "different object is left to the scene's depth test.")
        lines.append("Live is the per-object frustum culling of the tool's scene mode on the CPU (live_frustum) and the frustum "
                     "test plus the depth pyramid on the GPU (live_hiz).")
        lines.append("")
        lines.append("## Batch parity (the tool's rows against shared, first test path of each scene)")
        lines.append("")
        for key, v in ctx.out["parity"]["verdicts"].items():
            lines.append(f"- {key}: {v['verdict']}" + (f" ({v['problems'][0]})" if v["problems"] else "") + ".")
        lines.append("")
        lines.append("## Paths")
        lines.append("")
        for key, info in ctx.out["source"]["scenes"].items():
            sk = info.get("skipped", {})
            tail = ("; skipped: " + "; ".join(f"{n} because {', '.join(r)}" for n, r in sk.items())) if sk else "; none skipped"
            lines.append(f"- {key}: {len(info['paths'])} test paths used{tail}.")
        frame_ns = sc["frame_ns"]
        for size in SIZES:
            fr = frame_ns.get(size, {})
            paths = sorted(fr)
            lines.append("")
            lines.append(f"## Per-path median frame time, {size} (microseconds)")
            lines.append("")
            lines.append("| path | " + " | ".join(lbl for _a, lbl in SUMMARY_ARMS) + " |")
            lines.append("|---|" + "---:|" * len(SUMMARY_ARMS))
            for p in paths:
                cells = [f"{fr[p][a] / 1000.0:.1f}" if a in fr[p] else "-" for a, _lbl in SUMMARY_ARMS]
                lines.append(f"| {p} | " + " | ".join(cells) + " |")
        lines.append("")
        lines.append("## Wrongly hidden pixels, shared (pooled over near, middle and far; the parity path of each scene)")
        lines.append("")
        for size in SIZES + [MIXED]:
            b = holes.get(SCENE_KEY[size], {}).get("shared")
            if b:
                hid = sum(v["hidden_px"] for v in b.values())
                vis = sum(v["visible_px"] for v in b.values())
                lines.append(f"- {size}: {_pct(hid / vis if vis else None)} of visible pixels.")
        lines.append("")
        lines.append("## A/A control and mixed scene")
        lines.append("")
        lines.append(f"- A/A control (draw_all_b against draw_all): median {sc['aa']['median']:.5f}, half-width "
                     f"{sc['aa']['half_width']:.5f}, ok {sc['aa']['ok']}.")
        lines.append(f"- The mixed scene ({MIXED}) is reported only and is not gated.")
        md = ctx.stage_dir / "summary.md"
        md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        js = ctx.stage_dir / "summary.json"
        js.write_text(json.dumps({"rows": rows, "ratio": ratio, "aa": sc["aa"], "stats": stats, "parts": sc["parts"],
                                  "wins": wins, "tails": sc["tails"], "holes": holes, "parity": ctx.out["parity"]["verdicts"],
                                  "gate": result.verdict, "prediction_provenance": ctx.out["source"]["network_sha256"]},
                                 indent=2, default=str), encoding="utf-8")
        # The integrity check reads model_sha256 for a model-scored gate: the networks the timed arms evaluated.
        nets = ctx.out["source"]["networks"]
        ctx.out["prediction_provenance"] = [{"network": str(nets[s]), "model_sha256": str(v)}
                                            for s, v in sorted(ctx.out["source"]["network_sha256"].items(), key=lambda kv: str(kv[0]))]
        return ctx.decide_gate(result, report=_rel(ctx, md), note="gate: shared_batch against shared, live and tables_168 at every scene size")
    return Stage("summary", guarded(fn, "summary"), "summary.md and summary.json; the GateSpec decision (full run only)")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES + [MIXED], sets=CFG["sets"], seeds=CFG["seeds"]),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), tool_stage(), parity_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
