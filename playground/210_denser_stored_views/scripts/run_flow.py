"""
Idea 210 - denser stored views, as a VARIANT of winner 81. No new method: winner 81's picker (idea 75's kNN on the
level-13 store) against the same kNN refit on a store whose views lie about 10 degrees (gap 9) from the test views,
and idea 207's random forest at that gap. Timed with idea 80's tool, counted inside the timed number: the traversal
time plus the pick or lookup time of each arm.

Everything reused is read or called, never copied or edited: idea 208's stored views, picks and state (read only,
pinned by sha256), idea 208's assemble and kNN code (imported by path), idea 77's and idea 80's timing and header rules,
idea 80's built tool, and idea 208's forest fit (run in the tabular environment by scripts/time_forest.py).

Stages: pins, build, inputs, pick_time, forest_time, time, score, summary. Timed: pick_time, forest_time, time.
Plan and gate: README.md and configs/denser.json. Winner 81's gate has 26 meshes; idea 208 stored a denser set for
only three of them, so the gate covers those three.

    run_all.bat --quick   one mesh, 5 timed rounds: wiring only, never a verdict (INCOMPLETE)
    run_all.bat           the full flow (three meshes)
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
PLAYGROUND = IDEA.parent
SHARED = PLAYGROUND / "_shared"
SCRIPTS = Path(__file__).resolve().parent
TIMING_77 = PLAYGROUND / "77_root_bvh_timing" / "scripts"
RETIME_80 = PLAYGROUND / "80_root_bvh_retime" / "scripts"
FLOW_208 = PLAYGROUND / "208_picker_view_density" / "scripts" / "run_flow.py"
for _p in (SHARED, SCRIPTS, TIMING_77, RETIME_80):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402
import arm_core as A  # noqa: E402  (this idea)
import native_lookup as NL  # noqa: E402  (this idea: the table lookup in native code)
import timing_core as T  # noqa: E402  (idea 77, read only: arms file, timing reader, A/A rule)
import retime_core as R  # noqa: E402  (idea 80, read only: header rule, A/A ratio rule)
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "denser.json").read_text(encoding="utf-8"))
GATE_MESHES: Tuple[str, ...] = tuple(CFG["gate_meshes"])
TOOL = REPO / CFG["tool_80"]
LOOKUP_TOOL = REPO / CFG["tool_210"]
STORED = REPO / CFG["stored_208_dir"]
STATE208 = STORED / "state.json"
TABULAR = REPO / CFG["tabular_python"]
FOREST_TIMER = SCRIPTS / "time_forest.py"
VIEWS = int(CFG["fresh_views"])
BASE = str(CFG["baseline_level"])
DENSE = str(CFG["denser_level"])
SEED_FOREST = int(CFG["seed_forest"])
RAYS, BUCKET, BINS = int(CFG["rays"]), int(CFG["bucket"]), int(CFG["bins"])
CT, CI, WARMUP = float(CFG["ct"]), float(CFG["ci"]), int(CFG["warmup"])
ORDER_SEED = int(CFG["order_seed"])

GATE = A.GATE
DECLARED = A.DECLARED
GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_w81", "<=", float(CFG["gate"]["ratio_max"])),
              Criterion("ci_upper_vs_w81", "<=", float(CFG["gate"]["ci_upper_max"]))),
    quantifier_phrase="for every mesh",
    min_units=len(GATE_MESHES),
    model_scored=False,
    baseline="winner 81's arm: idea 75's kNN with frozen parameters on the level-13 store, the same test views",
    notes="pooled median time ratio of the denser-table arm over winner 81's arm, with pick or lookup time counted; "
          "the A/A pair (sah_b over sah) and the forest arm are reported beside it; store size and build time are not criteria",
)

STATE: Dict[str, Any] = {}
_S208: Dict[str, Any] = {}
_F208: Dict[str, Any] = {}


# -- helpers ------------------------------------------------------------------------------------------------------

def _rel(path: Path) -> str:
    """Path relative to this run's output root (the outputs of earlier stages are read through it)."""
    return path.relative_to(STATE["root"]).as_posix()


def _repo_rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def mesh_list() -> List[str]:
    """Quick runs use the first gate mesh only; full runs use all three."""
    return [GATE_MESHES[0]] if STATE["mode"] == "quick" else list(GATE_MESHES)


def check_pins(pins: Dict[str, str]) -> Dict[str, str]:
    """Every pinned file must exist and match; an empty pin ends the flow INCOMPLETE."""
    digests: Dict[str, str] = {}
    for rel, want in pins.items():
        path = REPO / rel
        if not path.is_file():
            raise Incomplete(f"pinned file not present: {rel}")
        digests[rel] = fc.sha256_file(path)
        if not want:
            raise Incomplete(f"{rel} is not pinned (sha256 {digests[rel]})")
        if digests[rel] != want:
            raise fc.StepFailed(f"{rel}: sha256 {digests[rel]}, pinned {want}")
    return digests


def mesh_args(mesh: str) -> List[Any]:
    """The mesh by path, checked against its sha256 here (a changed mesh stops the flow before the timing)."""
    entry = CFG["meshes"][mesh]
    path = REPO / entry["path"]
    if not path.is_file():
        raise Incomplete(f"{entry['path']} is missing")
    digest = fc.sha256_file(path)
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def _load_208_state() -> Dict[str, Any]:
    if not _S208:
        _S208.update(json.loads(STATE208.read_text(encoding="utf-8")))
    return _S208


def _stage208(name: str) -> Dict[str, Any]:
    """The output dict of idea 208's stage `name`, from its stored state (read only)."""
    try:
        return _load_208_state()["stages"][name]["outputs"][name]
    except KeyError as exc:
        raise Incomplete(f"idea 208's stored state has no stage {name}: {exc}") from exc


def _load_208_flow() -> ModuleType:
    """Idea 208's flow, imported by path so its assemble and kNN code can be called. Its module-level code only builds
    its config and its pipeline object; nothing runs until its main."""
    name = "idea208_flow"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, FLOW_208)
        if spec is None or spec.loader is None:
            raise Incomplete(f"cannot load idea 208's flow at {FLOW_208}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        # Idea 208's helpers read its stage outputs from its module state; give them its stored full run (read only).
        stored = _load_208_state()["stages"]
        module.STATE.update(out={stage: _stage208(stage) for stage in stored}, mode="full")
    return sys.modules[name]


def load_stored(mesh: str) -> Dict[str, Any]:
    """Idea 208's stored test views for `mesh`: counted costs, SAH and plain costs, direction ids, the poses file, and the
    three arms' picks (winner 81's kNN at level 13, the refit kNN at level 9, the forest at level 9)."""
    folder = STORED / "02_fresh_cap" / mesh
    with np.load(folder / "fresh.npz") as z:
        joined = np.asarray(z["joined"], np.float64)
        sah = np.asarray(z["sah"], np.float64)
        direction = np.asarray(z["direction_id"], np.int64)
    with np.load(STORED / "04_small" / f"picks_{mesh}.npz") as z:
        knn75 = np.asarray(z[f"knn75_{BASE}"], np.int64)
        table = np.asarray(z[f"knn_refit_all_{DENSE}"], np.int64)
    with np.load(STORED / "05_train" / mesh / DENSE / "picks.npz") as z:
        forest = np.asarray(z[f"fresh_s{SEED_FOREST}"], np.int64)
    poses = folder / "fresh_poses.csv"
    if not poses.is_file():
        raise Incomplete(f"{mesh}: idea 208's test poses are missing ({poses.name})")
    return {"joined": joined, "sah": sah, "direction": direction, "poses": poses,
            "picks": {"w81": knn75, "dense": table, "forest": forest}}


# -- stage bodies -------------------------------------------------------------------------------------------------

def body_pins() -> Dict[str, Any]:
    digests = check_pins(CFG["pins"])
    if not TABULAR.is_file():
        raise Incomplete(f"tabular environment missing: {_repo_rel(TABULAR)}")
    return {"pins": len(digests), "tabular_python": _repo_rel(TABULAR)}


def body_build() -> Dict[str, Any]:
    if not TOOL.is_file():
        raise Incomplete(f"{_repo_rel(TOOL)} is missing; build idea 80's tool first (cpp\\build_tool.bat)")
    if not LOOKUP_TOOL.is_file():
        raise Incomplete(f"{_repo_rel(LOOKUP_TOOL)} is missing; build it with this idea's cpp\\build_tool.bat")
    for mesh in mesh_list():
        mesh_args(mesh)
    fc.run([TOOL, "--self-check", "--bucket", BUCKET, "--bins", BINS], log=STATE["dir"] / "self_check.log")
    return {"tool": _repo_rel(TOOL)}


def body_inputs() -> Dict[str, Any]:
    """Idea 208's stored arrays, checked for length and saved per mesh with each arm's rejected planes."""
    meshes: Dict[str, Any] = {}
    for mesh in mesh_list():
        st = load_stored(mesh)
        if len(st["direction"]) != VIEWS:
            raise fc.StepFailed(f"{mesh}: {len(st['direction'])} stored test views, expected {VIEWS}")
        rejected = {arm: A.rejected_flags(st["joined"], np.arange(VIEWS), picks) for arm, picks in st["picks"].items()}
        for arm, picks in st["picks"].items():
            if len(picks) != VIEWS:
                raise fc.StepFailed(f"{mesh}: arm {arm} has {len(picks)} picks, expected {VIEWS}")
        folder = STATE["dir"] / mesh
        folder.mkdir(parents=True, exist_ok=True)
        np.savez(folder / "inputs.npz", direction=st["direction"], sah=st["sah"],
                 **{f"pick_{arm}": picks for arm, picks in st["picks"].items()},
                 **{f"rejected_{arm}": flags for arm, flags in rejected.items()})
        meshes[mesh] = {"dir": _rel(folder), "rejected": {arm: int(flags.sum()) for arm, flags in rejected.items()}}
        print(f"  {mesh}: {VIEWS} stored views; rejected picks {meshes[mesh]['rejected']}", flush=True)
    return {"meshes": meshes}


def body_pick_time() -> Dict[str, Any]:
    """Winner 81's lookup and the denser table's lookup, timed on the stored test views. Each recomputed pick is checked
    against the stored pick first, so the time is for the same answer. Lookup time is counted inside the timed number."""
    F = _load_208_flow()
    KNN = F.ensure_frozen()["KNN"]
    small = _stage208("small")["result"]
    out: Dict[str, Any] = {}
    for mesh in mesh_list():
        asm = F.assemble(mesh)
        view = SimpleNamespace(key_direction=asm["key_direction"], key_log_radius=asm["key_log_radius"],
                               shell_id=asm["shell_id"], sah=asm["sah"])
        fresh = asm["fresh"]
        if len(fresh) != VIEWS:
            raise fc.StepFailed(f"{mesh}: idea 208's assembly has {len(fresh)} test views, expected {VIEWS}")
        frozen = small[mesh]["frozen75"]
        refit = small[mesh]["levels"][DENSE]["refit"]
        S_base = F.level_sets(asm, None)
        S_dense = F.level_sets(asm, float(DENSE))
        args = {
            "w81": (S_base["train"], frozen["k"], frozen["beta"], frozen["lam"]),
            "dense": (S_dense["fit_all"], refit["k"], refit["beta"], refit["lam"]),
        }
        stored = load_stored(mesh)["picks"]
        folder = STATE["dir"] / mesh
        folder.mkdir(parents=True, exist_ok=True)
        ns: Dict[str, float] = {}
        python_ns: Dict[str, float] = {}
        equal: Dict[str, bool] = {}
        prepare_s: Dict[str, float] = {}
        table_bytes: Dict[str, int] = {}
        for arm, (rows, k, beta, lam) in args.items():
            # Idea 76's own function first: the stored picks must be reproduced, and its time is kept for reference.
            py = np.asarray(KNN.fit_predict(view, rows, fresh, asm["priced"], k, beta, lam), np.int64)
            seconds = []
            for _ in range(int(CFG["python_reference_repeats"])):
                t0 = time.perf_counter()
                KNN.fit_predict(view, rows, fresh, asm["priced"], k, beta, lam)
                seconds.append(time.perf_counter() - t0)
            python_ns[arm] = 1.0e9 * float(np.median(seconds)) / VIEWS
            # The same lookup in native code, one view at a time: the table is prepared once (the store's build cost).
            t0 = time.perf_counter()
            arrays = NL.table_arrays(view, rows, fresh, asm["priced"], k, beta, lam)
            table = folder / f"table_{arm}.bin"
            table_bytes[arm] = NL.write_table(table, arrays, int(CFG["pick_repeats"]))
            prepare_s[arm] = time.perf_counter() - t0
            res = NL.run_tool(LOOKUP_TOOL, table, folder / f"lookup_{arm}.txt", float(CFG["lookup_timeout_s"]))
            native = np.asarray(res["picks"], np.int64)
            equal[arm] = bool(np.array_equal(py, stored[arm]) and np.array_equal(native, stored[arm]))
            if not equal[arm]:
                raise fc.StepFailed(f"{mesh} {arm}: picks differ from idea 208's stored picks (idea 76's function "
                                    f"{int(np.sum(py != stored[arm]))} views, native lookup {int(np.sum(native != stored[arm]))} views)")
            ns[arm] = float(res["median_ns_per_view"])
        out[mesh] = {"pick_ns": ns, "python_reference_ns": python_ns, "equal_to_stored": equal,
                     "prepare_s": prepare_s, "table_bytes": table_bytes,
                     "where": "CPU, one thread, native code, one view per call",
                     "store_rows": {"w81": int(len(S_base["train"])), "dense": int(len(S_dense["fit_all"]))}}
        print(f"  {mesh}: native lookup ns per view {ns}; idea 76's Python function {python_ns}", flush=True)
    return {"pick": out}


def body_forest_time() -> Dict[str, Any]:
    """Idea 207's forest at gap 9: refit in the tabular environment, checked against the stored picks, then timed on the
    CPU with predict. The stored setting and seed are idea 208's."""
    out: Dict[str, Any] = {}
    for mesh in mesh_list():
        src = STORED / "05_train" / mesh / DENSE
        folder = STATE["dir"] / mesh
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / "forest.json"
        fc.run([TABULAR, "-B", FOREST_TIMER, "--fit-input", src / "fit_input.npz", "--result", src / "result.json",
                "--picks", src / "picks.npz", "--seed", SEED_FOREST, "--repeats", int(CFG["forest_predict_repeats"]),
                "--out", dest], log=folder / "forest.log")
        rec = json.loads(dest.read_text(encoding="utf-8"))
        out[mesh] = {"pick_ns_per_view": float(rec["pick_ns_per_view"]), "same_picks": bool(rec["same_picks"]),
                     "mismatches": int(rec["mismatches"]), "fit_s": float(rec["fit_s"]), "nodes": int(rec["nodes"]),
                     "setting": rec["setting"], "dir": _rel(folder)}
        print(f"  {mesh}: forest predict {out[mesh]['pick_ns_per_view']:.1f} ns per view, same picks "
              f"{out[mesh]['same_picks']}", flush=True)
    return {"forest": out}


def body_time() -> Dict[str, Any]:
    """Idea 80's tool on the stored test views, six arms per view (sah and sah_b on the SAH tree; plain on plain bvh-index;
    w81, dense, forest on their planes), rotated rounds. The tool's rejected planes must equal the stored costs' rejected
    planes, arm by arm; the fixed-tree arms are never rejected."""
    repeats = int(STATE["repeats"])
    inputs = STATE["out"]["inputs"]["meshes"]
    measured: Dict[str, Any] = {}
    for mesh in mesh_list():
        folder = STATE["dir"] / mesh
        folder.mkdir(parents=True, exist_ok=True)
        free_gb = shutil.disk_usage(folder).free / 1.0e9
        if free_gb < float(CFG["min_free_gb"]):
            raise Incomplete(f"{mesh}: {free_gb:.1f} GB free, {CFG['min_free_gb']} GB needed")
        with np.load(STATE["root"] / inputs[mesh]["dir"] / "inputs.npz") as z:
            picks = {arm: np.asarray(z[f"pick_{arm}"], np.int64) for arm in A.PICK_ARMS}
            expected = {arm: np.asarray(z[f"rejected_{arm}"], bool) for arm in A.PICK_ARMS}
        for arm in A.NO_PICK_ARMS:
            expected[arm] = np.zeros(VIEWS, bool)
        arms_file = folder / "arms.csv"
        T.write_arms(arms_file, A.arm_rows(list(range(VIEWS)), picks))
        out = folder / "timing.csv"
        t0 = time.time()
        proc = fc.run([TOOL, "--poses", STORED / "02_fresh_cap" / mesh / "fresh_poses.csv", "--arms", arms_file,
                       "--out", out, *mesh_args(mesh), "--rays", RAYS, "--bucket", BUCKET, "--bins", BINS,
                       "--ct", CT, "--ci", CI, "--warmup", WARMUP, "--repeats", repeats, "--order-seed", ORDER_SEED],
                      log=folder / "tool.log", ok_codes=(0, 3))
        seconds = time.time() - t0
        if proc.returncode == 3:
            raise Incomplete(f"{mesh}: not on AC power; plug in and re-run")
        problems = R.header_problems(T.read_header(out), ORDER_SEED)
        if problems:
            raise fc.StepFailed(f"{mesh}: timing.csv header: " + "; ".join(problems))
        rows = T.read_timing(out)
        for arm in A.ARMS:
            tool_rej = {r["view"]: r["rejected"] > 0 for r in rows if r["arm"] == arm}  # the tool's own flag, per view
            got = np.array([tool_rej.get(v, False) for v in range(VIEWS)], bool)
            if int(np.sum(got != expected[arm])) != 0:
                raise fc.StepFailed(f"{mesh}: arm {arm}: the tool's rejected planes differ from the stored costs on "
                                    f"{int(np.sum(got != expected[arm]))} views")
        measured[mesh] = {"dir": _rel(folder), "timing": _rel(out), "seconds": round(seconds, 1), "repeats": repeats,
                          "views": VIEWS}
        print(f"  {mesh}: {seconds:.1f} s", flush=True)
    return {"measured": measured}


def body_score() -> Dict[str, Any]:
    """Per mesh: each arm's per-view time (tool median plus its pick time), pooled medians, the direction bootstrap of the
    ratios against winner 81's arm, the A/A check (sah_b over sah), the reported ratios against SAH, and the store figures
    from idea 208."""
    boot = CFG["bootstrap"]
    pick = STATE["out"]["pick_time"]["pick"]
    forest = STATE["out"]["forest_time"]["forest"]
    measured = STATE["out"]["time"]["measured"]
    rows: List[Dict[str, Any]] = []
    scores: Dict[str, Any] = {}
    problems: List[str] = []
    for mesh in mesh_list():
        timing = T.read_timing(STATE["root"] / measured[mesh]["timing"])
        med = {arm: np.full(VIEWS, np.nan) for arm in A.ARMS}
        for r in timing:
            med[r["arm"]][int(r["view"])] = float(r["median_ns"])
        for arm, values in med.items():
            if not np.all(np.isfinite(values)):
                raise fc.StepFailed(f"{mesh}: arm {arm} is missing views in the timing file")
        direction = load_stored(mesh)["direction"]
        # The fixed-tree arms carry no pick time; each plane arm adds its own measured pick or lookup time per view.
        totals = {
            "sah": A.total_ns(med["sah"], 0.0),
            "sah_b": A.total_ns(med["sah_b"], 0.0),
            "plain": A.total_ns(med["plain"], 0.0),
            "w81": A.total_ns(med["w81"], pick[mesh]["pick_ns"]["w81"]),
            "dense": A.total_ns(med["dense"], pick[mesh]["pick_ns"]["dense"]),
            "forest": A.total_ns(med["forest"], forest[mesh]["pick_ns_per_view"]),
        }

        def ratio_of(arm: str, base: str = "w81") -> Dict[str, float]:
            point, lo, hi = A.bootstrap_ratio(totals[arm], totals[base], direction, int(boot["resamples"]),
                                              int(boot["seed"]), float(boot["ci_low_pct"]), float(boot["ci_high_pct"]))
            return {"point": point, "lo": lo, "hi": hi}

        dense, forest_r = ratio_of("dense"), ratio_of("forest")
        aa = ratio_of("sah_b", base="sah")  # the A/A pair: two copies of the default SAH tree
        vs_sah = {arm: ratio_of(arm, base="sah")["point"] for arm in ("plain", "w81", "dense", "forest")}  # reported only
        row = A.gate_row(mesh, dense, forest_r, aa, vs_sah)
        rows.append(row)
        for problem in (T.aa_problem(mesh, aa["lo"], aa["hi"], float(CFG["aa_half_width_max"])),
                        R.aa_ratio_problem(mesh, aa["point"], float(CFG["aa_ratio_max"]))):
            if problem is not None:
                problems.append(problem)
        levels = _stage208("small")["result"][mesh]["levels"]
        scores[mesh] = {"row": row, "store": A.store_summary(levels, BASE, DENSE),
                        "pick_ns": pick[mesh]["pick_ns"], "forest_ns": forest[mesh]["pick_ns_per_view"],
                        "median_ns": {arm: float(np.median(v)) for arm, v in med.items()}}
        for key in ("ratio_vs_w81", "ci_upper_vs_w81", "forest_ratio_vs_w81", "aa_ratio"):
            STATE["metrics"][f"{key}_{mesh}"] = round(float(row[key]), 6)
        print(f"  {mesh}: table/w81 {row['ratio_vs_w81']:.4f} (upper {row['ci_upper_vs_w81']:.4f}); forest/w81 "
              f"{row['forest_ratio_vs_w81']:.4f}; A/A {row['aa_ratio']:.4f}", flush=True)
    path = STATE["dir"] / "scores.json"
    path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
    if problems:
        raise Incomplete("; ".join(problems))
    return {"rows": rows, "scores": _rel(path)}


def body_summary() -> Dict[str, Any]:
    rows = STATE["out"]["score"]["rows"]
    scores = json.loads((STATE["root"] / STATE["out"]["score"]["scores"]).read_text(encoding="utf-8"))
    names = mesh_list()
    result = GATE_SPEC.evaluate(rows, expected=len(names)) if STATE["mode"] == "full" else None
    out = STATE["out"]
    stages = ["pins", "build", "inputs", "pick_time", "forest_time", "time", "score"]
    seconds = {s: float(out[s]["seconds"]) for s in stages}
    total = sum(seconds.values())
    counting = float(_stage208("extra")["counting_seconds_total"])
    lines = [f"# {IDEA.name} - summary ({STATE['mode']} run)", "", f"gate: {GATE}", "", DECLARED, "",
             "## Deciding numbers per mesh", "",
             "Time ratio of the denser-table arm over winner 81's arm, pooled medians with pick or lookup time counted; the "
             "upper end is of the 95 % bootstrap range over whole test directions.", "",
             "| mesh | dense / w81 | upper 95 % | gate | forest / w81 (reported) | A/A sah_b / sah |",
             "|---|---:|---:|---|---:|---:|"]
    for r in rows:
        ok = "pass" if GATE_SPEC.unit_passes(r) else "fail"
        lines.append(f"| {r['unit']} | {r['ratio_vs_w81']:.4f} | {r['ci_upper_vs_w81']:.4f} | {ok} | "
                     f"{r['forest_ratio_vs_w81']:.4f} (upper {r['forest_ci_upper_vs_w81']:.4f}) | {r['aa_ratio']:.4f} |")
    lines += ["", "Reported only, each arm against the default SAH tree (point ratios of pooled medians):", "",
              "| mesh | plain / sah | w81 / sah | dense / sah | forest / sah |", "|---|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['unit']} | {r['plain_vs_sah']:.4f} | {r['w81_vs_sah']:.4f} | {r['dense_vs_sah']:.4f} | "
                     f"{r['forest_vs_sah']:.4f} |")
    lines += ["", "## Validity", ""]
    lines.append(f"- Pins: {out['pins']['pins']} pinned files matched.")
    lines.append("- Stored picks: the recomputed kNN picks equal idea 208's stored picks on every mesh: "
                 + ", ".join(f"{m} {all(out['pick_time']['pick'][m]['equal_to_stored'].values())}" for m in names) + ".")
    lines.append("- Forest picks: the refit equals idea 208's stored forest picks: "
                 + ", ".join(f"{m} {out['forest_time']['forest'][m]['same_picks']}" for m in names) + ".")
    lines.append("- Rejected planes: the tool agrees with the stored costs on every arm and view (checked in the time stage).")
    lines.append("- A/A pair (two copies of the default SAH tree, sah_b over sah): clean on every mesh (checked in the score stage).")
    lines.append("- Leak check (idea 208): " + ", ".join(
        f"{m} {_stage208('extra')['per_mesh'][m]['leak_check']}" for m in names) + ".")
    lines += ["", "## Store size and build cost (measured, not criteria)", ""]
    for m in names:
        st = scores[m]["store"]
        lines.append(f"- {m}: kNN table {st['table_bytes_baseline'] / 1e6:.3f} MB at gap 13, "
                     f"{st['table_bytes_denser'] / 1e6:.3f} MB at gap 9 ({st['table_bytes_ratio']:.2f} times), "
                     f"{int(st['extra_views_denser'])} extra stored views; forest at gap 9: "
                     f"{out['forest_time']['forest'][m]['nodes']} nodes, fit "
                     f"{out['forest_time']['forest'][m]['fit_s']:.2f} s on the CPU.")
    lines.append(f"- Counting the extra views for all nine meshes (idea 208, idea 188's tool): {counting:.1f} s. "
                 "Store build is that counting cost; the kNN table has no separate build step to time.")
    lines += ["", "## Time by part", "", "| part | seconds | share of the timed parts |", "|---|---:|---:|"]
    sh = A.shares(seconds)
    for s in stages:
        lines.append(f"| {s} | {seconds[s]:.1f} | {sh[s]:.1f} % |")
    lines += ["", f"Timed parts total {total:.1f} s. Inside the time stage, idea 80's tool times traversal on the CPU, "
              "one thread; a tree is built before its timed loop and the builds are outside the timed numbers.",
              "No neural network is trained or run here: the table is a kNN and the forest is fitted and predicted on the "
              "CPU, where their answers are used. The GPU is not used.", "", "## Gate", ""]
    if result is not None:
        lines.append(f"Decision: {result.verdict}.")
    else:
        lines.append("Quick run: one mesh and 5 timed rounds, wiring only, never a verdict.")
    report = STATE["dir"] / "denser_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    if STATE["mode"] != "full":
        raise Incomplete("quick run: one mesh, wiring only, never a verdict")
    return STATE["ctx"].decide_gate(result, report=_rel(report), note=DECLARED)


# -- wrapper: per-stage output shape and seconds ------------------------------------------------------------------

def _stage(name: str, body: Callable[[], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(ctx=ctx, dir=ctx.stage_dir, root=ctx.root, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics,
                     repeats=ctx.p["repeats"])
        t0 = time.perf_counter()
        out = body()
        out.setdefault("dir", _rel(ctx.stage_dir))
        out["seconds"] = round(time.perf_counter() - t0, 2)
        top = {k: out.pop(k) for k in ("_decision",) if k in out}
        return {name: out, **top}
    return Stage(name, fn, doc)


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(mode="full", repeats=int(CFG["repeats"])),
    quick=dict(mode="quick", repeats=int(CFG["quick_repeats"])),
)

STAGES = [
    _stage("pins", body_pins, "sha256 of winner 81's tool and idea 208's stored and code files; empty pins are INCOMPLETE"),
    _stage("build", body_build, "idea 80's tool: the meshes checked by sha256, then the tool's --self-check"),
    _stage("inputs", body_inputs, "idea 208's stored test views and picks (winner 81, denser table, forest); rejected planes"),
    _stage("pick_time", body_pick_time, "lookup time of winner 81 and of the denser table on the stored views, after an equal-picks check"),
    _stage("forest_time", body_forest_time, "forest at gap 9: refit in the tabular environment, equal-picks check, CPU predict time"),
    _stage("time", body_time, "idea 80's tool, six arms per view (sah, sah_b, plain, winner 81, denser table, forest), rotated rounds"),
    _stage("score", body_score, "per arm: tool median plus pick time; pooled ratios; direction bootstrap; A/A pair; ratios to SAH"),
    _stage("summary", body_summary, "the deciding number per mesh, validity lines, store size, time by part, GateSpec decision"),
]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=["pick_time", "forest_time", "time"])

if __name__ == "__main__":
    PIPE.main()
