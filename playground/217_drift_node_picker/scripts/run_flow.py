"""
Idea 217 - a learned per-node rebuild picker for drifting motion (a variant of winner 205's growth rule, after idea 203's
count). Gate C (the owner's pick, decision 345): faster than the growth rule with the tree at most 1 % worse (no mesh more
than 3 % worse), AND faster than the drift-tuned plain threshold at a tree no worse than its. The gated learned arm is the
best on validation (trees and networks); the held meshes are newly drawn meshes that no idea has read.

Stages: source, meshes, motion, ceiling, dump, train_trees, train_networks, second_round, count, inference, timing, score,
summary. The count decides whether the timed run is spent (go rule: 3 % predicted net saving; cost limit 1.5 microseconds per
frame). The held paths are read by the timing stage only. Networks train on CUDA only; inference runs on the CPU inside the
tool (the update is CPU work) and is also timed on the GPU for the report.
Quick (--quick): 2 meshes of its own seed, 64 frames, 2 paths with its own ids (140 to 145), 3 timed rounds; wiring only,
always INCOMPLETE, no decision printed. It reads no held mesh and no held path of the full run.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
    python -B scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import importlib.util
import json
import math
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import picker_core as PC  # noqa: E402  (this idea's pure helpers)
import picker_models as PM  # noqa: E402  (this idea's learned arms; heavy libraries are imported inside its functions)
import flow_common as fc  # type: ignore # noqa: E402
import gpu_train as GT  # type: ignore # noqa: E402  (numpy at import; torch only inside functions)
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "drift_picker.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (read only). A pin mismatch is not an import error; the source
    stage ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def _json(rel: str) -> Dict[str, Any]:
    return json.loads((fc.REPO / rel).read_text(encoding="utf-8"))


F184 = _load("idea184_flow", CFG["idea184_flow"])   # read_group_table, write_tool_tree, read_tool_csv; its config
F205 = _load("idea205_flow", CFG["idea205_flow"])   # winner 205's flow: _draw_meshes, body_prepare, its config (read only)
LM = _load("idea214_motion", CFG["idea214_motion"])  # idea 214's drift motion
O203 = _load("idea203_count", CFG["idea203_count"])  # idea 203's oracle ratio grid (RATIOS)
Q118, R184, G205, F95 = F184.Q118, F184.R, F205.G, F205.F95

GATE = CFG["gate_text"]
DECLARED = "Gate C, owner's pick (decision 345, 2026-11-27). Held paths of newly drawn meshes; the gated arm is the best on validation."
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=tuple(Criterion(metric=k, op="==", threshold=1) for k in CFG["gate_criteria"]),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=1,
    baseline="the growth rule at tau 2.5 (the engine rule for the A/A control and the below-engine leg; tau_drift for leg 4 and 5)",
    notes="six legs of gate C; each is a 0/1 row value computed by picker_core.gate_c_row from the timed stats",
)

TOOL = fc.REPO / CFG["tool"]
TOOL184 = fc.REPO / CFG["tool_184"]
TAB = fc.REPO / CFG["tabular_python"]   # the interpreter of the tree arms (scikit-learn, LightGBM)
FIT = _scripts / "fit_trees.py"
TAU = float(CFG["tau"])
SAFETY = float(CFG["safety_area_ratio"])
MAX_DEPTH = int(CFG["max_root_depth"])
BINS = [(int(lo), int(hi)) for lo, hi in CFG["frame_bins"]]
TOL_MED = float(CFG["tree_tolerance_median_pct"])
TOL_MESH = float(CFG["tree_tolerance_mesh_pct"])
LIMIT_US = float(CFG["cost"]["infer_limit_us"])
FAMILIES = ("rf", "gbt", "mlp", "gnn")
TREE_FAMILIES = ("rf", "gbt")
NET_FAMILIES = ("mlp", "gnn")
GATED_FAMILIES = tuple(CFG["gated_families"])
PHASES = ("refit", "sah_terms", "features", "inference", "roots", "rebuild", "second_refit")
PHASE_LABELS = {"refit": "the refit", "sah_terms": "the area terms", "features": "the input build",
                "inference": "the inference", "roots": "the root choice", "rebuild": "the subtree rebuilds",
                "second_refit": "the second refit", "rest": "the rest of the frame"}
ROW_COLS = ["arm", "path", "frame", "cand", *[f"f{i}" for i in range(PC.NODE_FEATURES)], "refit_sah", "fresh_sah",
            "log_ratio", "own_root", "covered", "score"]
COL = {c: i for i, c in enumerate(ROW_COLS)}
F0 = COL["f0"]
DEADLINE: Dict[str, float] = {"t": float("inf")}  # the current stage's deadline (set by _stage)


# -- small helpers ----------------------------------------------------------------------------------------------------

def _f(v: Any, digits: int = 4) -> str:
    return f"{v:.{digits}f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _full(ctx: Context) -> bool:
    return ctx.mode != "quick"


def _check_deadline(what: str) -> None:
    if time.time() > DEADLINE["t"]:
        raise fc.StepFailed(f"timeout: {what} passed the stage deadline")


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be filled (empty ends the run INCOMPLETE) and must match the file's sha256 (a changed or missing
    file is a step failure: the run ends ERROR, never a verdict)."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/drift_picker.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout (as ideas 205 and 214 do)."""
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
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        DEADLINE["t"] = time.time() + limit
        t0 = time.time()
        out = dict(run_timed(name, lambda: body(ctx), limit))
        out[f"seconds_{name}"] = round(time.time() - t0, 1)  # the real time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_exe(exe: Path, args: Sequence[str], log: Path) -> None:
    """A tool with the stage deadline: past it the process tree is killed and the step fails. Exit 3 is the battery
    refusal (INCOMPLETE); any other code other than 0 fails the step. The binary goes into the ledger."""
    if not exe.is_file():
        raise Incomplete(f"{exe.relative_to(fc.REPO).as_posix()} is not built")
    fc._record_binary(str(exe))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(exe), *[str(a) for a in args]], cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT)
        while proc.poll() is None:
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
            if time.time() > DEADLINE["t"]:
                _kill(proc)
                raise fc.StepFailed(f"timeout: {exe.name} passed the stage deadline; its process tree was killed")
    if proc.returncode == 3:
        raise Incomplete("the tool reports the laptop on battery; plug in and re-run")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{exe.name} exit {proc.returncode}; see {log}")


def _power_check(ctx: Context) -> Dict[str, Any]:
    """The power plan must read Turbo before anything is timed (as ideas 205 and 214 do)."""
    g = power_guard.check(ctx.mode)
    if not g["ok"] or g.get("override"):
        raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
    return g


def _reading(g: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": bool(g["ok"]), "override": bool(g.get("override")), "message": str(g.get("message", "")),
            "plan": str(g.get("plan", ""))}


def _same_power(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    key = lambda g: (bool(g["ok"]), bool(g.get("override")), str(g.get("plan", "")))  # noqa: E731
    return key(a) == key(b)


# -- meshes, paths, tool calls ------------------------------------------------------------------------------------------

def _cal(ctx: Context) -> List[str]:
    names = list(CFG["calibration_meshes"])
    return names if _full(ctx) else names[: int(ctx.p["meshes"])]


def _path_ids(ctx: Context, split: str) -> List[int]:
    """The path ids this run reads for a split: the plan's ids for a full run; a quick run's own ids (above 104 to 139),
    so a wiring run never reads a path of the full run."""
    if _full(ctx):
        return PC.path_ids(split)
    return PC.path_ids(split, quick=True)[: int(ctx.p["paths"])]


def _n_paths(ctx: Context, split: str) -> int:
    return len(_path_ids(ctx, split))


def _seed_problems() -> List[str]:
    """Seed reuse, like with like (a path seed against path seeds, a mesh seed against mesh seeds: they feed different
    generators). The full run's and the quick run's seeds against every earlier idea's, read from their configs, and
    against the retired seed; and the quick run's against the full run's."""
    earlier = PC.earlier_seed_lists(F184.CFG, F95.CFG, _json(CFG["idea194_config"]), F205.CFG, _json(CFG["idea214_config"]))
    base = int(CFG["motion_seed"])
    ms, q = CFG["mesh_sources"], CFG["quick"]
    is_path = lambda k: "path seeds" in k  # noqa: E731
    old_paths = {k: v for k, v in earlier.items() if is_path(k)}
    old_meshes = {k: v for k, v in earlier.items() if not is_path(k)}
    old_meshes["a seed retired after an earlier quick run read it"] = [int(s) for s in ms["retired_mesh_seeds"]]
    full_paths = {"path seeds of the full run": [base + i for s in PC.SPLIT_RANGES for i in PC.path_ids(s)]}
    quick_paths = {"path seeds of the quick run": [base + i for s in PC.QUICK_SPLIT_RANGES for i in PC.path_ids(s, quick=True)]}
    full_meshes = {"held mesh seeds": list(ms["held_fresh_merge_seeds"]) + list(ms["held_spare_merge_seeds"])}
    quick_meshes = {"quick mesh seed": [int(q["mesh_seed"])]}
    out = PC.check_quick_splits()
    for name, (lo, hi) in PC.QUICK_SPLIT_RANGES.items():
        if list(q["path_ids"][name]) != list(range(lo, hi)):
            out.append(f"configs/drift_picker.json quick.path_ids.{name} is not picker_core's {lo} to {hi - 1}")
    out += PC.check_seed_overlap(full_paths, old_paths) + PC.check_seed_overlap(full_meshes, old_meshes)
    out += PC.check_seed_overlap(quick_paths, {**old_paths, **full_paths})
    out += PC.check_seed_overlap(quick_meshes, {**old_meshes, **full_meshes})
    return out


def _tree(ctx: Context, m: str) -> Path:
    if m in CFG["calibration_meshes"]:
        return fc.REPO / CFG["calibration_meshes"][m]["tree"]
    return ctx.root / ctx.out["held_info"][m]["tree"]


def _groups(ctx: Context, m: str) -> Path:
    if m in CFG["calibration_meshes"]:
        return fc.REPO / CFG["calibration_meshes"][m]["groups"]
    return ctx.root / ctx.out["held_info"][m]["groups"]


def _ids(n: int) -> str:
    return ",".join(str(i) for i in range(int(n)))


def _spec(ctx: Context, family: str, file_rel: str, tau: float) -> str:
    """The tool's spec of a model arm. The file is absolute with forward slashes; the tau follows the last colon."""
    kind = {"rf": "rf", "gbt": "gbt", "mlp": "mlp", "gnn": "gnn"}[family]
    return f"{kind}:{(ctx.root / file_rel).as_posix()}:{float(tau):.9g}"


def _tool(ctx: Context, folder: Path, tag: str, m: str, split: str, arms: Sequence[str], mode_args: Sequence[str],
          paths: Optional[int] = None) -> Path:
    """One call of the x217 tool on one mesh and split. The arms go through a file (hundreds of arms do not fit a command
    line). Returns the output prefix."""
    folder.mkdir(parents=True, exist_ok=True)
    arms_file = folder / f"{tag}_arms.txt"
    arms_file.write_text("\n".join(arms) + "\n", encoding="utf-8")
    prefix = folder / tag
    mo = ctx.out["motions"][m][split]
    n = int(mo["paths"]) if paths is None else min(int(paths), int(mo["paths"]))
    _run_exe(TOOL, ["--tree", _tree(ctx, m), "--motion", ctx.root / mo["file"], "--arms-file", arms_file,
                    "--path-ids", _ids(n), "--max-root-depth", MAX_DEPTH, "--safety-ratio", f"{SAFETY:.9g}",
                    "--growth-tau", f"{TAU:.9g}", "--out", prefix, *mode_args], folder / f"{tag}.log")
    return prefix


def _replay_args() -> List[str]:
    return ["--replay-only", "--no-update-csv", "--warmup", "0", "--repeats", "1",
            "--order-seed", str(int(CFG["timing"]["order_seed"]))]


def _totals(prefix: Path) -> Dict[str, Dict[str, float]]:
    """Per arm, summed over the paths of the call: rebuilt roots, rebuilt nodes, SAH sum, frames with a rebuild."""
    header, rows = F184.read_tool_csv(Path(f"{prefix}_totals.csv"))
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        t = out.setdefault(r["arm"], {"roots": 0.0, "nodes": 0.0, "sah": 0.0, "frames_rebuilt": 0.0, "frames": 0.0})
        t["roots"] += float(r["rebuilt_roots"])
        t["nodes"] += float(r["rebuilt_nodes"])
        t["sah"] += float(r["sah_total"])
        t["frames_rebuilt"] += float(r["frames_rebuilt"])
        t["frames"] += float(header["frames"])
    return out


def _fallback_rows(prefix: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    return F184.read_tool_csv(Path(f"{prefix}_fallback.csv"))


def _bad_models(prefix: Path, arms: Optional[Sequence[str]] = None) -> List[str]:
    """Arms whose model the tool could not use although the top of the tree is full (a missing or bad file): never timed
    or counted as a picker. A top that is not full is the planned fallback and is reported, not an error."""
    header, rows = _fallback_rows(prefix)
    if header.get("top_full") != "1":
        return []
    return sorted({r["arm"] for r in rows if r["model_ok"] != "1" and (arms is None or r["arm"] in arms)})


# -- the dumped rows ----------------------------------------------------------------------------------------------------

def _read_meta(path: Path) -> Dict[str, str]:
    meta: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            meta[k.strip()] = v.strip()
    return meta


def _read_rows(ctx: Context, entry: Dict[str, str]) -> Tuple[Dict[str, str], np.ndarray]:
    """(meta, states) of one dump: states is (S, candidates, columns) float32 in the tool's candidate order."""
    meta = _read_meta(ctx.root / entry["meta"])
    if meta.get("columns", "").split(",") != ROW_COLS:
        raise fc.StepFailed(f"{entry['meta']}: the dump's columns are not the ones this flow reads")
    n = int(meta["candidates"])
    data = np.fromfile(ctx.root / entry["rows"], dtype="<f4", offset=16)
    if data.size != int(meta["rows"]) * len(ROW_COLS) or n < 1:
        raise fc.StepFailed(f"{entry['rows']}: {data.size} values, the meta says {meta['rows']} rows")
    return meta, data.reshape(-1, n, len(ROW_COLS))


def _heap_states(ctx: Context, entry: Dict[str, str], what: str) -> np.ndarray:
    """States of one dump in the network's breadth-first order (S, 31, columns). A top that is not full stops the run:
    the calibration meshes must have the layout the graph network assumes."""
    meta, states = _read_rows(ctx, entry)
    if meta.get("top_full") != "1" or states.shape[1] != PC.TOP_NODES:
        raise Incomplete(f"{what}: the top five levels of the tree are not full ({states.shape[1]} candidates); the graph "
                         "network has no layout for it")
    slots = [int(v) for v in meta["heap_slots"].split(",")]
    return states[:, slots, :]


def _mesh_data(ctx: Context, m: str, split: str, rounds: Sequence[str], cap: int, seed: int) -> Dict[str, np.ndarray]:
    """Inputs and log ratios of one mesh and split, from the given dump rounds, subsampled to `cap` states."""
    parts = [_heap_states(ctx, ctx.out[tag][m][split], f"{m} {split}") for tag in rounds if tag in ctx.out]
    st = np.concatenate(parts, axis=0)
    keep = PC.split_subsample(st.shape[0], cap, seed)
    st = st[keep]
    return {"x": np.ascontiguousarray(st[:, :, F0:F0 + PC.NODE_FEATURES]), "lr": np.ascontiguousarray(st[:, :, COL["log_ratio"]])}


def _load_data(ctx: Context, rounds: Sequence[str], networks: bool = False) -> Dict[str, Dict[str, Dict[str, np.ndarray]]]:
    """Per calibration mesh, the training and validation states of the given dump rounds, subsampled to the config's caps
    (the smaller caps for the networks: every step of a fit reads all of them on the GPU)."""
    cal = _cal(ctx)
    tr = CFG["training"]
    seed = int(tr["subsample_seed"])
    cap_t = int(tr["network_train_states_max" if networks else "train_states_max"]) // len(cal)
    cap_v = int(tr["network_validation_states_max" if networks else "validation_states_max"]) // len(cal)
    out: Dict[str, Dict[str, Dict[str, np.ndarray]]] = {}
    for i, m in enumerate(cal):
        out[m] = {"train": _mesh_data(ctx, m, "train", rounds, cap_t, seed + i),
                  "validation": _mesh_data(ctx, m, "validation", rounds, cap_v, seed + 100 + i)}
    return out


def _stack(data: Dict[str, Dict[str, Dict[str, np.ndarray]]], meshes: Sequence[str], split: str,
           log_r: float) -> Dict[str, np.ndarray]:
    """x (S, 31, 12), lr (S, 31), the oracle's choice and its mask (S, 31) for the given meshes."""
    x = np.concatenate([data[m][split]["x"] for m in meshes], axis=0)
    lr = np.concatenate([data[m][split]["lr"] for m in meshes], axis=0)
    label, mask = PC.choice_labels(lr, PC.tree_neighbours(PC.TOP_NODES)[0], log_r)
    return {"x": x, "lr": lr, "label": label, "mask": mask}


# -- model settings ---------------------------------------------------------------------------------------------------

def _grid(family: str) -> List[Dict[str, Any]]:
    a = CFG["arms"][family]
    if family == "rf":
        return [{"trees": t, "depth": d} for t in a["trees"] for d in a["depths"]]
    if family == "gbt":
        return [{"trees": t, "leaves": lv, "rate": r} for t in a["trees"] for lv in a["leaves"] for r in a["rates"]]
    if family == "mlp":
        return [{"hidden": h, "rounds": 0} for h in a["hidden"]]
    return [{"hidden": h, "rounds": k} for h in a["hidden_options"] for k in a["rounds_options"]]


def _cfg_id(family: str, target: str, size: Dict[str, Any]) -> str:
    if family == "rf":
        return f"rf_{target}_t{size['trees']}_d{size['depth']}"
    if family == "gbt":
        return f"gbt_{target}_t{size['trees']}_l{size['leaves']}_r{int(round(100 * float(size['rate'])))}"
    return f"{family}_{target}_h{size['hidden']}_k{size['rounds']}"


def _natural_tau(family: str, target: str, log_r: float) -> float:
    """The threshold a perfect model would use: the oracle's ratio for a ratio target; 0.5 for a tree model's 0/1 mean;
    0 for a network's logit."""
    if target == "ratio":
        return float(log_r)
    return 0.5 if family in TREE_FAMILIES else 0.0


def _seeds(ctx: Context) -> List[int]:
    seeds = [int(s) for s in F184.CFG["seeds"]]  # idea 184's three model seeds, read from its config
    return seeds if _full(ctx) else seeds[:1]


def _folds(ctx: Context) -> List[List[str]]:
    cal = _cal(ctx)
    return PC.split_mesh_folds(cal, min(int(CFG["folds"]), len(cal)), int(CFG["fold_seed"]))


def _device() -> Dict[str, Any]:
    """The CUDA device record, or the run ends BLOCKED: this idea has no CPU fit path for a network."""
    try:
        PM.refuse_cpu_training_env()
        device = GT.resolve_device()
        PM.require_cuda(device)
    except ImportError as exc:
        raise Incomplete(f"BLOCKED: the networks need CUDA (torch import failed: {exc})") from exc
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: {exc}") from exc
    return device


def _run_tabular(args: Sequence[Any], log: Path) -> None:
    """scripts/fit_trees.py in the tabular interpreter (tools/tabular/.venv: scikit-learn, LightGBM), -B, with the stage
    deadline. A missing interpreter or any non-zero exit (a missing library, a flat file that does not match the library)
    fails the step loudly: no tree arm is fitted another way and none is dropped."""
    if not TAB.is_file():
        raise fc.StepFailed(f"the tabular environment is missing ({CFG['tabular_python']}); the tree arms need scikit-learn "
                            "and LightGBM from it. Nothing is dropped: the run stops here.")
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(TAB), "-B", str(FIT), *[str(a) for a in args]], cwd=str(fc.REPO), stdout=fh,
                                stderr=subprocess.STDOUT)
        while proc.poll() is None:
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
            if time.time() > DEADLINE["t"]:
                _kill(proc)
                raise fc.StepFailed("timeout: fit_trees.py passed the stage deadline; its process tree was killed")
    if proc.returncode != 0:
        raise fc.StepFailed(f"fit_trees.py exit {proc.returncode}; see {log}")


def _fit_trees(ctx: Context, family: str, rounds: Sequence[str], tag: str) -> Dict[str, Any]:
    """Every setting of one tree family, fitted by scripts/fit_trees.py in the tabular environment: per setting one model
    per fold (fitted without that fold's meshes) and one per seed on all meshes. Each flat file is checked there against
    the library's own prediction (raw score for the boosted trees); a mismatch fails the stage."""
    cal = _cal(ctx)
    folds = _folds(ctx)
    log_r = math.log(float(ctx.out["r_star"]))
    data = _load_data(ctx, rounds)
    tr = CFG["training"]
    out_dir = ctx.stage_dir / tag / family
    out_dir.mkdir(parents=True, exist_ok=True)
    npz = out_dir / "data.npz"
    arrays: Dict[str, np.ndarray] = {}
    for key, split in (("train", "train"), ("val", "validation")):
        arrays[f"x_{key}"] = np.concatenate([data[m][split]["x"] for m in cal], axis=0)
        arrays[f"lr_{key}"] = np.concatenate([data[m][split]["lr"] for m in cal], axis=0)
        arrays[f"mesh_{key}"] = np.concatenate([np.full(data[m][split]["x"].shape[0], i, np.int32) for i, m in enumerate(cal)])
    np.savez(npz, **arrays)
    configs = [{"cid": _cfg_id(family, target, size), "target": target, "size": size, "order": order,
                "natural": _natural_tau(family, target, log_r)}
               for target in CFG["arms"][family]["targets"] for order, size in enumerate(_grid(family))]
    result = out_dir / "result.json"
    job = {"data": str(npz), "out_dir": str(out_dir), "result": str(result), "family": family, "configs": configs,
           "folds": [[cal.index(m) for m in fold] for fold in folds], "meshes": len(cal), "seeds": _seeds(ctx),
           "log_r": log_r, "tree_rows_max": int(tr["tree_rows_max"]), "subsample_seed": int(tr["subsample_seed"]),
           "parity_rows": int(tr["parity_rows"]), "quantiles": [float(q) for q in F184.CFG["tau_quantiles"]],
           "require_versions": dict(CFG["tabular_versions"])}
    job_path = out_dir / "job.json"
    job_path.write_text(json.dumps(job, indent=1), encoding="utf-8")
    _run_tabular(["--job", job_path], out_dir / "fit_trees.log")
    npz.unlink()  # derived from the dumps; not kept
    got = json.loads(result.read_text(encoding="utf-8"))
    entries: Dict[str, Any] = {}
    for c in configs:
        g = got[c["cid"]]
        entries[c["cid"]] = {"family": family, "target": c["target"], "size": c["size"], "order": c["order"],
                             "natural": c["natural"], "flags": list(g["flags"]), "taus": [float(t) for t in g["taus"]],
                             "parity_max": float(g["parity_max"]), "nodes": g.get("nodes", {}),
                             "folds": {k: _rel(ctx, out_dir / v) for k, v in g["folds"].items()},
                             "seeds": {k: _rel(ctx, out_dir / v) for k, v in g["seeds"].items()}}
    print(f"  {tag} {family}: {len(entries)} settings fitted in the tabular environment; worst flat parity "
          f"{max(e['parity_max'] for e in entries.values()):.3g}")
    return entries


def _fit_nets(ctx: Context, family: str, rounds: Sequence[str], tag: str) -> Dict[str, Any]:
    """Every setting of one network family ('mlp': zero rounds; 'gnn'), on the given dump rounds, on CUDA only. Per setting:
    one model per fold (fitted without that fold's meshes; scored on validation paths of the fold's meshes) and one model
    per seed on all meshes (the ones that are timed). Every fit stops on validation paths of the meshes it is fitted on."""
    cal = _cal(ctx)
    folds = _folds(ctx)
    seeds = _seeds(ctx)
    log_r = math.log(float(ctx.out["r_star"]))
    data = _load_data(ctx, rounds, networks=True)
    quantiles = [float(q) for q in F184.CFG["tau_quantiles"]]  # idea 184's quantiles for a learned threshold grid
    fit_cfg = dict(F184.CFG["fit"])                              # idea 184's learning rate, patience, step cap, sync interval
    device = _device()
    out_dir = ctx.stage_dir / tag / family
    entries: Dict[str, Any] = {}
    for target in CFG["arms"][family]["targets"]:
        for order, size in enumerate(_grid(family)):
            cid = _cfg_id(family, target, size)
            entry: Dict[str, Any] = {"family": family, "target": target, "size": size, "order": order, "folds": {},
                                     "seeds": {}, "flags": [], "natural": _natural_tau(family, target, log_r)}

            def fit_one(meshes: Sequence[str], seed: int, name: str) -> Tuple[str, Callable[[np.ndarray], np.ndarray]]:
                """Fits on `meshes`, writes the flat file and returns (file, a scorer of (S, 31, 12) states)."""
                _check_deadline(f"training {cid}")
                path = out_dir / cid / f"{name}.bin"
                d = _stack(data, meshes, "train", log_r)
                v = _stack(data, meshes, "validation", log_r)  # early stopping: validation paths of the fitted meshes only
                choice = target == "choice"
                ones = np.ones_like(d["mask"])
                res = PM.train_gnn(d["x"], d["label"] if choice else d["lr"], d["mask"] if choice else ones,
                                   v["x"], v["label"] if choice else v["lr"], v["mask"] if choice else np.ones_like(v["mask"]),
                                   seed=seed, hidden=int(size["hidden"]), rounds=int(size["rounds"]),
                                   loss="bce" if choice else "mse", fit=fit_cfg, device_info=device)
                PM.write_gnn(path, res["params"])
                for flag in ("reached_max_steps", "no_improving_step"):
                    if res[flag]:
                        entry["flags"].append(f"{name}: {flag}")
                if not res["finite"]:
                    entry["flags"].append(f"{name}: not finite")
                entry.setdefault("fits", {})[name] = {k: res[k] for k in ("best_step", "steps_run", "val_loss", "seconds",
                                                                         "device", "device_name")}
                call = PM.gpu_scorer_gnn(PM.read_gnn(path))
                return _rel(ctx, path), lambda s: np.concatenate([call(np.ascontiguousarray(s[i:i + 8192], np.float32))
                                                                  for i in range(0, s.shape[0], 8192)], axis=0)

            pooled: List[np.ndarray] = []
            for k, fold in enumerate(folds):
                rest = [m for m in cal if m not in fold] or list(fold)  # one mesh only (a quick run): fit on it
                file, scorer = fit_one(rest, seeds[0], f"fold{k}")
                entry["folds"][str(k)] = file
                pooled.append(np.asarray(scorer(_stack(data, fold, "validation", log_r)["x"]), np.float64).reshape(-1))
            for seed in seeds:
                file, _ = fit_one(cal, seed, f"seed{seed}")
                entry["seeds"][str(seed)] = file
            entry["taus"] = PC.tau_candidates(np.concatenate(pooled), quantiles, entry["natural"])
            entries[cid] = entry
            print(f"  {tag} {cid}: {len(entry['folds'])} fold models, {len(entry['seeds'])} seed models, "
                  f"{len(entry['taus'])} thresholds" + (f", flags: {'; '.join(entry['flags'])}" if entry["flags"] else ""))
    return entries


# -- stages ---------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Splits; seeds not used by ideas 184, 194, 205 and 214 (read from their configs); pins; both tools at their pins; the
    x217 tool's --self-check; and the parity check of x217 against the pinned x184 tool on the same paths."""
    problems = PC.check_splits()
    if problems:
        raise fc.StepFailed("split plan: " + "; ".join(problems))
    for name, (lo, hi) in PC.SPLIT_RANGES.items():
        if CFG["splits"][name]["path_ids"] != [lo, hi - 1]:
            raise fc.StepFailed(f"configs/drift_picker.json splits.{name} is not picker_core's {lo} to {hi - 1}")
    base = int(CFG["motion_seed"])
    ms = CFG["mesh_sources"]
    # Like with like (main session, 2026-11-27): a path seed is compared with earlier path seeds and a mesh seed with
    # earlier mesh seeds. They feed different generators, so the same number in both is not a reuse (held path id 128
    # is seeded 20261246, which is also one of idea 95's mesh merge seeds). The quick run's own mesh seed and path ids
    # go through the same check, and must also differ from every seed of the full run.
    overlap = _seed_problems()
    if overlap:
        raise fc.StepFailed("seed check: " + "; ".join(overlap))
    pins = dict(F205.CFG["pins"])  # the files winner 205's draw and preparation read, at winner 205's own pins
    pins.update(CFG["pins"])
    pins[CFG["tool_source_184"]] = CFG["tool_source_184_sha256"]
    for v in CFG["calibration_meshes"].values():
        pins[v["tree"]] = v["tree_sha256"]
        pins[v["groups"]] = v["groups_sha256"]
    _pin_check(pins)
    if ms["prepare_tool_sha256"] != F205.CFG["prepare_tool_sha256"]:
        raise fc.StepFailed("the prepare tool's pin differs from winner 205's")
    for exe, key, how in ((TOOL, "tool", "playground/217_drift_node_picker/cpp/build_tool.bat"),
                          (TOOL184, "tool_184", "playground/184_refit_or_rebuild_reset/cpp/build_tool.bat")):
        if not exe.is_file():
            raise Incomplete(f"{CFG[key]} is not built; build it with {how}")
        digest = fc.sha256_file(exe)
        if not CFG[f"{key}_sha256"]:
            raise Incomplete(f"configs/drift_picker.json {key}_sha256 is empty; pin {CFG[key]} ({digest})")
        if digest != CFG[f"{key}_sha256"]:
            raise fc.StepFailed(f"{CFG[key]} is {digest}, pinned {CFG[key + '_sha256']}")
    state205 = _json(CFG["idea205_state"])["stages"]["meshes"]["outputs"]
    if list(state205["calibration_kept"]) != list(CFG["calibration_meshes"]):
        raise fc.StepFailed("the calibration meshes of the config are not the ones idea 205's state file lists")
    log = ctx.stage_dir / "self_check.log"
    _run_exe(TOOL, ["--self-check"], log)

    # Parity: the same tree, the same short drift paths (two training path seeds), the same arms through both tools.
    par = CFG["parity"]
    m = _cal(ctx)[0]
    frames = min(int(par["frames"]), int(ctx.p["frames"]))
    _, centre, area, _ = F184.read_group_table(_groups(ctx, m))
    motion = ctx.stage_dir / "parity" / "motion.bin"
    LM.write_motion(motion, Q118.group_boxes_from_table(centre, area), "drift", int(par["paths"]), frames,
                    base + _path_ids(ctx, "train")[0], CFG["motion"]["drift"])
    specs = {"baseline": "baseline", "growth": f"growth:{TAU:g}", "oracle": f"oracle:{float(par['oracle_ratio']):g}",
             "always_refit": "always_refit"}
    arm_args = [x for name, spec in specs.items() for x in ("--arm", f"{name}={spec}")]
    common = ["--tree", _tree(ctx, m), "--motion", motion, *arm_args, "--path-ids", _ids(par["paths"]),
              "--warmup", "0", "--repeats", "1", "--order-seed", "1", "--max-root-depth", MAX_DEPTH]
    p184, p217 = ctx.stage_dir / "parity" / "x184", ctx.stage_dir / "parity" / "x217"
    _run_exe(TOOL184, [*common, "--allow-battery", "--out", p184], ctx.stage_dir / "parity" / "x184.log")
    _run_exe(TOOL, [*common, "--replay-only", "--out", p217], ctx.stage_dir / "parity" / "x217.log")
    rows = {}
    for tag, prefix in (("x184", p184), ("x217", p217)):
        _, urows = F184.read_tool_csv(Path(f"{prefix}_update.csv"))
        rows[tag] = {(r["path"], r["frame"], r["arm"]): (r["rebuilt_roots"], r["rebuilt_nodes"], r["sah_sum"]) for r in urows}
    want = int(par["paths"]) * frames * len(specs)
    if len(rows["x184"]) != want or len(rows["x217"]) != want:
        raise fc.StepFailed(f"parity: {len(rows['x184'])} and {len(rows['x217'])} update rows, expected {want}")
    diff = [f"{k}: x184 {rows['x184'][k]}, x217 {rows['x217'].get(k)}" for k in rows["x184"] if rows["x184"][k] != rows["x217"].get(k)]
    if diff:
        raise fc.StepFailed(f"parity: x217 differs from the pinned x184 tool on {len(diff)} rows; first: " + "; ".join(diff[:3]))
    rebuilt = sum(int(v[0]) for (_, _, arm), v in rows["x184"].items() if arm == "growth")
    print(f"  parity with x184: {want} rows equal (the growth rule rebuilt {rebuilt} subtrees on them)")
    return {"splits_ok": True, "pins_checked": True, "tool_self_check": _rel(ctx, log), "parity_rows": want,
            "parity_growth_roots": rebuilt}


def body_meshes(ctx: Context) -> Dict[str, Any]:
    """Newly drawn held meshes, through winner 205's own functions (imported, not restated): its draw and merge with its
    fresh-mesh check (_draw_meshes, growth_core.fresh_mesh_problems), then its preparation (body_prepare: idea 79's prepare
    mode at its pin, with its self-check). Then the tool's tree file per mesh, as idea 205's tree stage builds it."""
    ms = CFG["mesh_sources"]
    want = int(ctx.p["meshes"])
    st205 = _json(CFG["idea205_state"])["stages"]
    src_out, mesh_out = st205["source"]["outputs"], st205["meshes"]["outputs"]
    banned: List[List[str]] = [list(v) for v in src_out["members184"].values()] + [list(v) for v in src_out["members194"]]
    banned += [list(mesh_out["merged"][m]["members"]) for m in list(mesh_out["calibration_kept"]) + list(mesh_out["kept"])]
    cal_members = {m: list(mesh_out["merged"][m]["members"]) for m in mesh_out["calibration_kept"]}
    src = F95.members_of_idea89()
    proxy = SimpleNamespace(stage_dir=ctx.stage_dir, root=ctx.root, mode=ctx.mode, out={})
    held: List[str] = []
    info: Dict[str, Any] = {}
    dropped: Dict[str, List[str]] = {}
    used: List[int] = []
    # A full run draws the four held seeds, then the spares only if needed. A quick run draws its OWN seed (never a held
    # or spare seed), so a wiring run reads no mesh of the full run.
    rounds = [("H", list(ms["held_fresh_merge_seeds"])), ("HS", list(ms["held_spare_merge_seeds"]))] if _full(ctx) \
        else [("Q", [int(CFG["quick"]["mesh_seed"])])]
    batch = 0
    for prefix, seeds in rounds:
        if len(held) >= want:
            break
        kept, drop, made, members = F205._draw_meshes(proxy, src, seeds, prefix, banned)
        used += [int(s) for s in seeds]
        dropped.update(drop)
        fresh: List[str] = []
        for name in kept:  # a held mesh identical to one kept before is dropped by the same check
            again = G205.fresh_mesh_problems(made[name]["triangles"], members[name], banned)
            if again:
                dropped[name] = again
                continue
            fresh.append(name)
            banned.append(list(members[name]))
        # Prepare and build only as many candidates as are still needed; a candidate whose top is not full is dropped
        # and the next one takes its place (then the next round's seeds).
        while fresh and len(held) < want:
            take, fresh = fresh[: want - len(held)], fresh[want - len(held):]
            batch += 1
            prep_dir = ctx.stage_dir / "prepare" / f"batch{batch}"
            prep_dir.mkdir(parents=True, exist_ok=True)
            prep = F205.body_prepare(SimpleNamespace(stage_dir=prep_dir, root=ctx.root, mode=ctx.mode,
                                                     out={"calibration_kept": [], "kept": take, "merged": made}))
            for m in take:
                _check_deadline("the tree build")
                groups = ctx.root / prep["prepared"][m]["dir"] / "groups.csv"
                _, centre, area, triangles = F184.read_group_table(groups)
                boxes = Q118.group_boxes_from_table(centre, area)
                tree = Q118.build_tree(centre, triangles)
                if not PC.top_all_inner(tree.left, tree.right, MAX_DEPTH):
                    dropped[m] = [f"the top {MAX_DEPTH + 1} levels of its tree are not {PC.TOP_NODES} inner nodes "
                                  f"({int(centre.shape[0])} groups): the graph network has no layout for it"]
                    print(f"  {m}: dropped ({dropped[m][0]})")
                    continue
                bmin, bmax = Q118.refit_boxes(tree, boxes[:, :3], boxes[:, 3:])
                tree_bin = F184.write_tool_tree(ctx.stage_dir / "tree" / m / "tree.bin", tree, bmin, bmax, triangles)
                overlap = {c: PC.member_overlap(made[m]["members"], v) for c, v in cal_members.items()}
                near = max(overlap, key=lambda c: overlap[c])
                info[m] = {"tree": _rel(ctx, tree_bin), "groups": _rel(ctx, groups),
                           "groups_sha256": prep["prepared"][m]["groups_sha256"], "tree_sha256": fc.sha256_file(tree_bin),
                           "triangles": int(made[m]["triangles"]), "members": list(made[m]["members"]),
                           "obj_sha256": made[m]["sha256"], "groups_count": int(centre.shape[0]),
                           "largest_member_overlap": float(overlap[near]), "largest_member_overlap_with": near}
                held.append(m)
                print(f"  {m}: {info[m]['triangles']} triangles, {info[m]['groups_count']} groups; largest member overlap with a "
                      f"calibration mesh: {100 * overlap[near]:.0f} % of its members ({near})")
    if len(held) < want:
        raise Incomplete(f"INCOMPLETE: {len(held)} held meshes kept, {want} are needed (seeds {used}). Dropped: "
                         f"{json.dumps(dropped, sort_keys=True)}")
    worst = max(held, key=lambda m: info[m]["largest_member_overlap"])
    print(f"  largest member overlap of any held mesh with a calibration mesh: "
          f"{100 * info[worst]['largest_member_overlap']:.0f} % ({worst} with {info[worst]['largest_member_overlap_with']})")
    return {"held": held, "held_info": info, "held_dropped": dropped, "held_seeds_used": used}


def body_motion(ctx: Context) -> Dict[str, Any]:
    """Idea 214's drift motion, one file per mesh and split. Path i of a file is seeded motion_seed + first id + i, so the
    ids are 104 to 115 (train), 116 to 123 (validation) on the calibration meshes and 124 to 139 (held) on the new meshes."""
    frames = int(ctx.p["frames"])
    base = int(CFG["motion_seed"])
    plan = [(m, s) for m in _cal(ctx) for s in ("train", "validation")] + [(m, "held") for m in ctx.out["held"]]
    need = 0.0
    boxes: Dict[str, np.ndarray] = {}
    for m, split in plan:
        if m not in boxes:
            _, centre, area, _ = F184.read_group_table(_groups(ctx, m))
            boxes[m] = Q118.group_boxes_from_table(centre, area)
        need += 12 + 4.0 * LM.BOX_FLOATS * boxes[m].shape[0] * frames * _n_paths(ctx, split)
    free = shutil.disk_usage(ctx.root).free
    if free < float(CFG["disk_margin"]) * need:
        raise Incomplete(f"BLOCKED: the motion files need {need / 1e9:.1f} GB, {free / 1e9:.1f} GB is free")
    motions: Dict[str, Any] = {}
    for m, split in plan:
        _check_deadline("the motion files")
        first = _path_ids(ctx, split)[0]
        n = _n_paths(ctx, split)
        path = ctx.stage_dir / m / f"{split}.bin"
        info = LM.write_motion(path, boxes[m], "drift", n, frames, base + first, CFG["motion"]["drift"])
        if info["bytes"] != info["expected_bytes"]:
            raise fc.StepFailed(f"{m} {split}: {info['bytes']} bytes written, {info['expected_bytes']} expected")
        motions.setdefault(m, {})[split] = {"file": _rel(ctx, path), "paths": n, "first_id": first, "frames": frames,
                                            "groups": info["groups"]}
        print(f"  {m} {split}: path ids {first} to {first + n - 1}, {frames} frames, {info['bytes'] / 1e6:.1f} MB")
    return {"motions": motions, "motion_bytes": need}


def body_ceiling(ctx: Context) -> Dict[str, Any]:
    """On the calibration meshes only. (1) R*: the oracle at idea 203's 15 ratios on the training paths; one ratio for all
    meshes (picker_core.choose_r_star). (2) tau_drift: winner 205's grid replayed and timed on the training paths with
    winner 205's replay settings and chooser, against the growth rule at 2.5. (3) The one-ratio ceiling and tau_drift on the
    validation paths. Everything here is fixed before a held path is read."""
    before = _power_check(ctx)
    cal = _cal(ctx)
    ratios = sorted(float(r) for r in O203.RATIOS)
    nodes = np.zeros((len(ratios), len(cal)))
    sah = np.zeros((len(ratios), len(cal)))
    for j, m in enumerate(cal):
        arms = [f"growth=growth:{TAU:g}"] + [f"oracle_{i}=oracle:{r:g}" for i, r in enumerate(ratios)]
        tot = _totals(_tool(ctx, ctx.stage_dir / m, "oracle_train", m, "train", arms, _replay_args()))
        for i in range(len(ratios)):
            nodes[i, j] = tot[f"oracle_{i}"]["nodes"] / max(tot["growth"]["nodes"], 1.0)
            sah[i, j] = tot[f"oracle_{i}"]["sah"] / tot["growth"]["sah"]
        print(f"  {m}: oracle ratios replayed on the training paths (growth rebuilt {tot['growth']['nodes']:.0f} nodes)")
    idx = PC.choose_r_star(ratios, nodes, sah)
    oracle_table = [{"ratio": r, "median_nodes_over_growth": float(np.median(nodes[i])), "max_sah_over_growth": float(sah[i].max()),
                     "per_mesh_nodes": dict(zip(cal, map(float, nodes[i]))), "per_mesh_sah": dict(zip(cal, map(float, sah[i])))}
                    for i, r in enumerate(ratios)]
    quick_note = ""
    if idx is None:
        if _full(ctx):
            (ctx.stage_dir / "ceiling.json").write_text(json.dumps({"oracle_table": oracle_table}, indent=1), encoding="utf-8")
            raise Incomplete("INCOMPLETE: no oracle ratio keeps the tree no worse than the growth rule on every training "
                             "mesh; see ceiling.json")
        idx = int(np.argmin(sah.max(axis=1)))  # a quick run is wiring only: the ratio with the best worst mesh
        quick_note = "quick run: no ratio qualified; the ratio with the best worst mesh was taken for the wiring"
    r_star = ratios[idx]
    r_dump = PC.neighbour_ratios(ratios, idx)

    # tau_drift: winner 205's grid, replay settings and chooser; the reference is the growth rule at 2.5.
    grid = [float(v) for v in F205.CFG["growth_grid"]]
    t_ratio = np.zeros((len(grid), len(cal)))
    s_ratio = np.zeros((len(grid), len(cal)))
    battery = ["--allow-battery"] if CFG["timing"]["allow_battery"] else []
    for j, m in enumerate(cal):
        arms = ["baseline=baseline", f"growth=growth:{TAU:g}"] + [f"cal_growth_{i}=growth:{t:.9g}" for i, t in enumerate(grid)]
        prefix = _tool(ctx, ctx.stage_dir / m, "tau_train", m, "train", arms,
                       ["--tau-replay", "--no-update-csv", "--warmup", str(int(F205.CFG["calib_warmup"])),
                        "--repeats", str(int(F205.CFG["calib_repeats"])), "--order-seed", str(int(CFG["timing"]["order_seed"])),
                        *battery])
        _, trows = F184.read_tool_csv(Path(f"{prefix}_timing.csv"))
        t: Dict[str, float] = {}
        for r in trows:
            t[r["arm"]] = t.get(r["arm"], 0.0) + float(r["block_ns_median"]) / float(r["k_repeats"])
        tot = _totals(prefix)
        for i in range(len(grid)):
            t_ratio[i, j] = t[f"cal_growth_{i}"] / t["growth"]
            s_ratio[i, j] = tot[f"cal_growth_{i}"]["sah"] / tot["growth"]["sah"]
    ok = [i for i in range(len(grid)) if np.isfinite(s_ratio[i]).all() and s_ratio[i].max() <= 1.0 + TOL_MESH / 100.0]
    pick, cap = None, 1.0 + TOL_MED / 100.0
    if ok:
        pick, _, cap = G205.choose_tau_205([grid[i] for i in ok], [t_ratio[i] for i in ok], [s_ratio[i] for i in ok],
                                           limit=1.0 + TOL_MED / 100.0, margin=0.0)
    # Every threshold stays in the table, with its tree numbers; the ones outside the tolerance are marked, not removed.
    rows = PC.tau_table(grid, t_ratio, s_ratio, cap, 1.0 + TOL_MESH / 100.0, None if pick is None else grid[ok[pick]])
    for r, i in zip(rows, range(len(grid))):
        r["per_mesh_sah_ratio"] = dict(zip(cal, map(float, s_ratio[i])))
        r["per_mesh_time_ratio"] = dict(zip(cal, map(float, t_ratio[i])))
    if pick is None:
        (ctx.stage_dir / "ceiling.json").write_text(json.dumps({"oracle_table": oracle_table, "tau_table": rows}, indent=1,
                                                               default=float), encoding="utf-8")
        raise Incomplete("INCOMPLETE: no threshold of winner 205's grid keeps the tree inside the tolerance on the training "
                         "paths (the growth rule at 2.5 itself should; check the replay); see ceiling.json")
    tau_drift = grid[ok[pick]]
    after = power_guard.check(ctx.mode)
    if not _same_power(before, after):
        raise Incomplete("INCOMPLETE: the power plan changed during the threshold replay: " + str(after.get("message", "")))

    # Validation: the one-ratio ceiling and tau_drift against the growth rule, per mesh.
    val: Dict[str, Any] = {}
    for m in cal:
        arms = ["baseline=baseline", f"growth=growth:{TAU:g}", f"tau_drift=growth:{tau_drift:.9g}", f"oracle=oracle:{r_star:g}"]
        tot = _totals(_tool(ctx, ctx.stage_dir / m, "ceiling_validation", m, "validation", arms, _replay_args()))
        val[m] = {a: {"avoided": PC.avoided_share(tot[a]["nodes"], tot["growth"]["nodes"]),
                      "tree_pct": PC.tree_cost_pct(tot[a]["sah"], tot["growth"]["sah"])} for a in ("oracle", "tau_drift", "baseline")}
        val[m]["growth_nodes"] = tot["growth"]["nodes"]
    med = lambda a, k: PC.median_of([val[m][a][k] for m in cal])  # noqa: E731
    ceiling = {"r_star": r_star, "avoided_median": med("oracle", "avoided"), "tree_pct_median": med("oracle", "tree_pct"),
               "tau_drift_avoided_median": med("tau_drift", "avoided"), "tau_drift_tree_pct_median": med("tau_drift", "tree_pct"),
               "per_mesh": val}
    out = {"oracle_table": oracle_table, "r_star": r_star, "r_dump": r_dump, "tau_grid": grid, "tau_table": rows,
           "tau_cap": cap, "tau_drift": tau_drift, "ceiling_validation": ceiling, "note": quick_note}
    (ctx.stage_dir / "ceiling.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    print(f"  R* {r_star:g} (dumped with {r_dump}); tau_drift {tau_drift:g}; one-ratio ceiling on validation: "
          f"{100 * ceiling['avoided_median']:.1f} % of rebuilt nodes avoided, tree {ceiling['tree_pct_median']:+.2f} %")
    return {"r_star": r_star, "r_dump": r_dump, "tau_drift": tau_drift, "tau_table": rows, "ceiling_validation": ceiling,
            "ceiling": _rel(ctx, ctx.stage_dir / "ceiling.json"), "power_ceiling": {"before": _reading(before), "after": _reading(after)}}


def _dump(ctx: Context, tag: str, arms: Sequence[str]) -> Dict[str, Any]:
    """The tool's --dump on the training and validation paths of every calibration mesh: the given arms are the
    trajectories whose states are labelled."""
    dumped: Dict[str, Any] = {}
    for m in _cal(ctx):
        for split in ("train", "validation"):
            prefix = _tool(ctx, ctx.stage_dir / tag / m, split, m, split, arms, ["--dump"])
            entry = {"rows": _rel(ctx, Path(f"{prefix}_rows.bin")), "meta": _rel(ctx, Path(f"{prefix}_rows.txt"))}
            meta = _read_meta(ctx.root / entry["meta"])
            want = len(arms) * _n_paths(ctx, split) * int(ctx.p["frames"]) * int(meta["candidates"])
            if int(meta["rows"]) != want:
                raise fc.StepFailed(f"{m} {split}: the dump has {meta['rows']} rows, expected {want}")
            if "0" in meta.get("model_ok", "").split(","):
                raise fc.StepFailed(f"{m} {split}: the tool could not use a model of the dump ({meta.get('arms')}: {meta.get('model_ok')})")
            dumped.setdefault(m, {})[split] = entry
        print(f"  {m}: {len(arms)} trajectories labelled on the training and validation paths")
    return dumped


def body_dump(ctx: Context) -> Dict[str, Any]:
    """Inputs and oracle labels per node and frame, from the states of four trajectories: the growth rule at 2.5 (what the
    gate's reference sees) and the oracle at R* and one grid step each side (what a good picker sees)."""
    arms = [f"growth=growth:{TAU:g}"] + [f"oracle_{i}=oracle:{r:g}" for i, r in enumerate(ctx.out["r_dump"])]
    return {"dumped": _dump(ctx, "round1", arms), "folds": _folds(ctx), "dump_arms": arms}


def body_train_trees(ctx: Context) -> Dict[str, Any]:
    """Random forest (scikit-learn) and boosted trees (LightGBM), both targets, every size of the grid; CPU (not a
    network). A missing library ends the run loudly; no arm is dropped."""
    versions = ctx.stage_dir / "versions.json"
    _run_tabular(["--versions", versions], ctx.stage_dir / "versions.log")  # both libraries must import, or the stage fails
    found = json.loads(versions.read_text(encoding="utf-8"))
    wrong = PC.version_problems(found, CFG["tabular_versions"])
    if wrong:  # the plan names the versions; every fit job checks them again before it fits
        raise fc.StepFailed("the tabular environment has the wrong library version: " + "; ".join(wrong)
                            + ". No tree is fitted with it; nothing is dropped: the run stops here.")
    return {"models_trees": {fam: _fit_trees(ctx, fam, ["dumped"], "round1") for fam in TREE_FAMILIES},
            "tabular_versions": found}


def body_train_networks(ctx: Context) -> Dict[str, Any]:
    """The per-node network and the graph network, on CUDA only, stopped on the validation paths."""
    return {"models_nets": {fam: _fit_nets(ctx, fam, ["dumped"], "round1") for fam in NET_FAMILIES}}


def _provisional(entries: Dict[str, Any]) -> Optional[Tuple[str, Dict[str, Any]]]:
    """The first trained picker of a family for the second round: its largest setting on the choice target without a
    flag (the last of the grid), at its natural threshold."""
    ok = [(e["order"], cid) for cid, e in entries.items() if e["target"] == "choice" and not e["flags"]]
    if not ok:
        return None
    cid = max(ok)[1]
    return cid, entries[cid]


def body_second_round(ctx: Context) -> Dict[str, Any]:
    """The first trained picker of each family is replayed, its own states are dumped and labelled, and every setting is
    fitted again on the union of both rounds (idea 184 trained on growth-rule states only)."""
    first = {**ctx.out["models_trees"], **ctx.out["models_nets"]}
    seed = str(_seeds(ctx)[0])
    arms: List[str] = []
    picked: Dict[str, str] = {}
    for fam in FAMILIES:
        got = _provisional(first[fam])
        if got is None:
            print(f"  {fam}: no setting without a flag; no states of its own are added")
            continue
        cid, e = got
        picked[fam] = cid
        arms.append(f"own_{fam}={_spec(ctx, fam, e['seeds'][seed], e['natural'])}")
    out: Dict[str, Any] = {"second_round_pickers": picked}
    rounds = ["dumped"]
    if arms:
        out["dumped2"] = _dump(ctx, "round2", arms)
        ctx.out["dumped2"] = out["dumped2"]  # read by the fits below, inside this stage
        rounds.append("dumped2")
    out["models"] = {fam: (_fit_trees if fam in TREE_FAMILIES else _fit_nets)(ctx, fam, rounds, "round2") for fam in FAMILIES}
    return out


def _combo_rows(ctx: Context, per_mesh: Dict[str, Dict[str, Dict[str, float]]], names: Sequence[str],
                cost_us: float) -> Dict[str, Any]:
    """One arm's validation reading over the meshes: nodes avoided, tree cost, usability, predicted net saving."""
    cal = [m for m in _cal(ctx) if m in per_mesh]
    avoided = [PC.avoided_share(per_mesh[m][n]["nodes"], per_mesh[m]["growth"]["nodes"]) for m, n in zip(cal, names)]
    tree = [PC.tree_cost_pct(per_mesh[m][n]["sah"], per_mesh[m]["growth"]["sah"]) for m, n in zip(cal, names)]
    usable = PC.usable_picker([per_mesh[m][n]["roots"] for m, n in zip(cal, names)],
                              [per_mesh[m][n]["frames_rebuilt"] for m, n in zip(cal, names)],
                              [per_mesh[m][n]["frames"] for m, n in zip(cal, names)])
    med = PC.median_of(avoided)
    return {"avoided": med, "avoided_per_mesh": dict(zip(cal, avoided)), "tree_pct": PC.median_of(tree),
            "max_mesh_pct": float(np.max(tree)) if tree and np.isfinite(tree).all() else float("nan"),
            "tree_per_mesh": dict(zip(cal, tree)), "usable": bool(usable), "infer_us": float(cost_us),
            "net_saving": PC.predicted_net_saving(med, float(CFG["cost"]["rebuild_us"]), float(CFG["cost"]["frame_us"]), cost_us)}


def _bench(ctx: Context, folder: Path, arms_by_name: Dict[str, str], reps: int) -> Dict[str, Dict[str, float]]:
    """The tool's --infer-bench on the first bench_paths validation paths of every calibration mesh. Per arm, the median
    over meshes and paths of: the input build per frame, and the model alone per frame (p50, p95, p99), in microseconds."""
    acc: Dict[str, Dict[str, List[float]]] = {}
    arms = [f"{n}={s}" for n, s in arms_by_name.items()]
    for m in _cal(ctx):
        prefix = _tool(ctx, folder / m, "bench", m, "validation", arms, ["--infer-bench", "--bench-reps", str(int(reps))],
                       paths=int(CFG["cost"]["bench_paths"]))
        _, rows = F184.read_tool_csv(Path(f"{prefix}_infer.csv"))
        for r in rows:
            if r["model_ok"] != "1":
                raise fc.StepFailed(f"{m}: the tool could not use the model of arm {r['arm']}")
            a = acc.setdefault(r["arm"], {"inputs": [], "p50": [], "p95": [], "p99": []})
            a["inputs"].append(float(r["inputs_ns_per_frame"]) / 1e3)
            for k in ("p50", "p95", "p99"):
                a[k].append(float(r[f"infer_ns_{k}"]) / 1e3)
    return {n: {k: float(np.median(v)) for k, v in a.items()} for n, a in acc.items()}


def _parity_arms(chosen: Dict[str, Any], gated: Optional[str], seeds: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """The model files whose C++ scores are checked against Python: the first seed file of every chosen setting, and EVERY
    seed file of the gated arm (all of them are timed)."""
    arms = {fam: {"family": fam, "file": c["file"], "tau": c["tau"], "cfg": c["cfg"]} for fam, c in chosen.items()}
    if gated and gated in chosen:
        c = chosen[gated]
        arms.update({f"{gated}_seed{s}": {"family": gated, "file": c["files"][s], "tau": c["tau"], "cfg": f"{c['cfg']} seed {s}"}
                     for s in seeds})
    return arms


def _score_parity(ctx: Context, folder: Path, arms_by_name: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """C++ scores against the Python scores of the same flat file, on the same dumped inputs, within 0.0001 (plan section
    6), on at least score_frames frames of the first calibration mesh's validation paths (fewer in a quick run)."""
    m = _cal(ctx)[0]
    frames = int(ctx.p["frames"])
    paths = min(_n_paths(ctx, "validation"), max(1, math.ceil(int(CFG["parity"]["score_frames"]) / frames)))
    arms = [f"{name}={_spec(ctx, a['family'], a['file'], a['tau'])}" for name, a in arms_by_name.items()]
    prefix = _tool(ctx, folder, "scores", m, "validation", arms, ["--dump", "--no-truth"], paths=paths)
    meta, states = _read_rows(ctx, {"rows": _rel(ctx, Path(f"{prefix}_rows.bin")), "meta": _rel(ctx, Path(f"{prefix}_rows.txt"))})
    names = meta["arms"].split(",")
    slots = [int(v) for v in meta["heap_slots"].split(",")]
    out: Dict[str, Any] = {"mesh": m, "frames": paths * frames, "files": sorted(arms_by_name)}
    for name, a in arms_by_name.items():
        st = states[states[:, 0, COL["arm"]] == float(names.index(name))]
        x = st[:, :, F0:F0 + PC.NODE_FEATURES]
        got = st[:, :, COL["score"]]
        if a["family"] in TREE_FAMILIES:
            ref = PM.forest_predict(*PM.read_forest(ctx.root / a["file"]), x.reshape(-1, PC.NODE_FEATURES)).reshape(got.shape)
        else:
            ref = np.empty_like(got)
            ref[:, slots] = PM.gnn_scores(PM.read_gnn(ctx.root / a["file"]), x[:, slots, :])
        try:
            out[name] = PM.check_flat_parity(got, ref, f"C++ against Python scores of {a['cfg']}")
        except PM.ParityError as exc:
            raise fc.StepFailed(str(exc)) from exc
    return out


def body_count(ctx: Context) -> Dict[str, Any]:
    """The count that decides whether the timed run is spent (plan section 7); validation paths only, nothing held.
    Every setting and threshold is replayed on each mesh with the model fitted WITHOUT that mesh's fold. The cost of a
    setting is its input build plus its model alone, measured natively. Predicted net saving = share of rebuilt nodes
    avoided times the growth rule's rebuild time, minus that cost, over the growth rule's frame. Per family the best setting
    inside the cost limit and the tree tolerance; the gated arm is the best of rf, gbt and gnn. Then the three seeds of
    each chosen setting, the C++ against Python score check, and the go rule."""
    before = _power_check(ctx)
    cal = _cal(ctx)
    folds = ctx.out["folds"]
    fold_of = {m: str(k) for k, fold in enumerate(folds) for m in fold}
    models = ctx.out["models"]
    seeds = [str(s) for s in _seeds(ctx)]
    val_x = np.concatenate([d["validation"]["x"].reshape(-1, PC.NODE_FEATURES)
                            for d in _load_data(ctx, ["dumped"]).values()], axis=0)
    quantiles = [float(q) for q in F184.CFG["tau_quantiles"]]
    one_inputs = [int(k) for k in CFG["arms"]["one_input"]["inputs_zero_based"]]
    one_taus = {k: PC.tau_candidates(val_x[:, k], quantiles, float(np.median(val_x[:, k]))) for k in one_inputs}
    usable_cfgs = {fam: {cid: e for cid, e in models[fam].items() if not e["flags"]} for fam in FAMILIES}
    flagged = {fam: {cid: e["flags"] for cid, e in models[fam].items() if e["flags"]} for fam in FAMILIES}

    # 1. Cost per setting (the seed model, natural threshold), natively.
    bench_arms = {cid: _spec(ctx, fam, e["seeds"][seeds[0]], e["natural"]) for fam in FAMILIES for cid, e in usable_cfgs[fam].items()}
    bench_arms.update({f"one{k}": f"one:{k}:{one_taus[k][0]:.9g}" for k in one_inputs})
    bench = _bench(ctx, ctx.stage_dir / "bench", bench_arms, int(CFG["cost"]["bench_reps"]))
    cost = {n: b["inputs"] + b["p50"] for n, b in bench.items()}

    # 2. Replays: per mesh, the fold model that did not see it.
    per_mesh: Dict[str, Dict[str, Dict[str, float]]] = {}
    for m in cal:
        arms = ["baseline=baseline", f"growth=growth:{TAU:g}", f"tau_drift=growth:{float(ctx.out['tau_drift']):.9g}"]
        arms += [f"one{k}__{i}=one:{k}:{t:.9g}" for k in one_inputs for i, t in enumerate(one_taus[k])]
        for fam in FAMILIES:
            for cid, e in usable_cfgs[fam].items():
                arms += [f"x__{cid}__{i}={_spec(ctx, fam, e['folds'][fold_of[m]], t)}" for i, t in enumerate(e["taus"])]
        prefix = _tool(ctx, ctx.stage_dir / "replay" / m, "crossfit", m, "validation", arms, _replay_args())
        bad = _bad_models(prefix)
        if bad:
            raise fc.StepFailed(f"{m}: the tool could not use the models of {len(bad)} arms (first: {bad[0]})")
        per_mesh[m] = _totals(prefix)
        print(f"  {m}: {len(arms)} arms replayed on the validation paths (models fitted without this mesh)")
    combos: Dict[str, Dict[str, Any]] = {fam: {} for fam in FAMILIES}
    for fam in FAMILIES:
        for cid, e in usable_cfgs[fam].items():
            for i, t in enumerate(e["taus"]):
                name = f"x__{cid}__{i}"
                row = _combo_rows(ctx, per_mesh, [name] * len(cal), cost[cid])
                row.update(cfg=cid, tau=float(t), tau_index=i, target=e["target"], size=e["size"])
                combos[fam][name] = row
    plain: Dict[str, Any] = {"tau_drift": _combo_rows(ctx, per_mesh, ["tau_drift"] * len(cal), 0.0)}
    one_rows = {f"one{k}__{i}": {**_combo_rows(ctx, per_mesh, [f"one{k}__{i}"] * len(cal), cost[f"one{k}"]), "tau": float(t), "input": k}
                for k in one_inputs for i, t in enumerate(one_taus[k])}
    best_one = PC.choose_gated_arm({n: r for n, r in one_rows.items() if r["usable"]}, LIMIT_US, TOL_MED, TOL_MESH)
    plain["one_input"] = {**one_rows[best_one], "arm": best_one} if best_one else None

    # 3. Per family the best setting inside the limits; the gated arm is the best of the gated families.
    chosen: Dict[str, Any] = {}
    notes: List[str] = []
    for fam in FAMILIES:
        ok = {n: r for n, r in combos[fam].items() if r["usable"]}
        best = PC.choose_gated_arm(ok, LIMIT_US, TOL_MED, TOL_MESH)
        if best is None and not _full(ctx) and combos[fam]:
            best = max(combos[fam], key=lambda n: (combos[fam][n]["net_saving"] if np.isfinite(combos[fam][n]["net_saving"]) else -1e9))
            notes.append(f"quick run: no {fam} setting met the limits; the largest predicted saving was taken for the wiring")
        if best is None:
            notes.append(f"{fam}: no setting is usable inside the cost limit and the tree tolerance on validation")
            continue
        row = combos[fam][best]
        e = models[fam][row["cfg"]]
        chosen[fam] = {**row, "arm": best, "file": e["seeds"][seeds[0]], "files": {s: e["seeds"][s] for s in seeds}}
    gated = PC.choose_gated_arm({fam: chosen[fam] for fam in GATED_FAMILIES if fam in chosen}, LIMIT_US, TOL_MED, TOL_MESH)
    if gated is None and not _full(ctx):
        gated = next((fam for fam in GATED_FAMILIES if fam in chosen), None)

    # 4. The three seeds of every chosen setting (fitted on all meshes), on the same paths.
    per_seed: Dict[str, Any] = {}
    if chosen:
        seed_mesh: Dict[str, Dict[str, Dict[str, float]]] = {}
        for m in cal:
            arms = [f"growth=growth:{TAU:g}"] + [f"s__{fam}__{s}={_spec(ctx, fam, c['files'][s], c['tau'])}"
                                                 for fam, c in chosen.items() for s in seeds]
            prefix = _tool(ctx, ctx.stage_dir / "replay" / m, "seeds", m, "validation", arms, _replay_args())
            if _bad_models(prefix):
                raise fc.StepFailed(f"{m}: the tool could not use a seed model ({_bad_models(prefix)})")
            seed_mesh[m] = _totals(prefix)
        for fam, c in chosen.items():
            per_seed[fam] = {s: _combo_rows(ctx, seed_mesh, [f"s__{fam}__{s}"] * len(cal), c["infer_us"]) for s in seeds}
    # The C++ scores against Python: the first seed file of every chosen setting and all seed files of the gated arm.
    parity = _score_parity(ctx, ctx.stage_dir / "parity", _parity_arms(chosen, gated, seeds)) if chosen else {}
    # The cost limit on the models that are timed: every seed file of the gated arm is benched; the worst one counts.
    seed_cost: Dict[str, float] = {}
    if gated:
        sb = _bench(ctx, ctx.stage_dir / "bench_seeds",
                    {f"{gated}_seed{s}": _spec(ctx, gated, chosen[gated]["files"][s], chosen[gated]["tau"]) for s in seeds},
                    int(CFG["cost"]["bench_reps"]))
        seed_cost = {s: sb[f"{gated}_seed{s}"]["inputs"] + sb[f"{gated}_seed{s}"]["p50"] for s in seeds}
    after = power_guard.check(ctx.mode)
    if not _same_power(before, after):
        # Its own INCOMPLETE: the native cost numbers are not valid, so nothing is decided and no no-go file is written.
        raise Incomplete("INCOMPLETE: power plan changed during the count: " + str(after.get("message", ""))
                         + ". The cost numbers are not valid; nothing was decided. Re-run from the count stage.")

    # 5. The go rule (unchanged: predicted net saving of the gated arm and its tree on validation, cross-fitted). Beside
    # it: the three timed seed models must be usable and inside the cost limit; their tree on validation is reported.
    net = chosen[gated]["net_saving"] if gated else float("nan")
    tree_ok = bool(gated) and chosen[gated]["tree_pct"] <= TOL_MED and chosen[gated]["max_mesh_pct"] <= TOL_MESH
    seeds_ok = bool(gated) and all(r["usable"] for r in per_seed.get(gated, {}).values())
    cost_worst = max(seed_cost.values()) if seed_cost else float("nan")
    seed_cost_ok = bool(gated) and PC.within_cost_limit(cost_worst, LIMIT_US)
    go = (bool(gated) and PC.go_rule(net, tree_ok, float(CFG["go_rule"]["min_predicted_net_saving"])) and seeds_ok
          and seed_cost_ok)
    seed_tree: Dict[str, Any] = {}
    if gated and per_seed.get(gated):
        rows_g = per_seed[gated]
        seed_tree = {"median_pct_worst_seed": float(max(r["tree_pct"] for r in rows_g.values())),
                     "max_mesh_pct_worst_seed": float(max(r["max_mesh_pct"] for r in rows_g.values()))}
        seed_tree["inside_tolerance"] = bool(seed_tree["median_pct_worst_seed"] <= TOL_MED
                                             and seed_tree["max_mesh_pct_worst_seed"] <= TOL_MESH)
        notes.append(f"tree of the three timed seed models of {gated} on validation (fitted on all meshes, so these meshes were "
                     f"seen): worst seed {seed_tree['median_pct_worst_seed']:+.2f} % at the median, "
                     f"{seed_tree['max_mesh_pct_worst_seed']:+.2f} % on the worst mesh; "
                     + ("inside" if seed_tree["inside_tolerance"] else "OUTSIDE") + f" the tolerance ({TOL_MED:g} % and "
                     f"{TOL_MESH:g} %). Reported only: the go rule reads the cross-fitted numbers")
        notes.append(f"cost of the three timed seed models (inputs + model, us per frame): "
                     + ", ".join(f"seed {s} {v:.2f}" for s, v in seed_cost.items())
                     + f"; worst {cost_worst:.2f}, limit {LIMIT_US:g}" + ("" if seed_cost_ok else ": OVER THE LIMIT"))
    power_note = ""
    ceiling = ctx.out["ceiling_validation"]
    result = {"gated": gated, "go": go, "chosen": chosen, "per_seed": per_seed, "plain": plain, "ceiling": ceiling,
              "seed_cost_us": seed_cost, "seed_cost_ok": seed_cost_ok, "seed_tree_validation": seed_tree,
              "cost_us": cost, "bench": bench, "flagged": flagged, "notes": notes, "power_note": power_note, "score_parity": parity,
              "combos": {fam: len(combos[fam]) for fam in FAMILIES}, "limit_us": LIMIT_US,
              "tau_drift": ctx.out["tau_drift"], "r_star": ctx.out["r_star"]}
    path = ctx.stage_dir / "count.json"
    path.write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    need = 100 * float(CFG["go_rule"]["min_predicted_net_saving"])
    lines = [f"# {IDEA.name} - the count ({ctx.mode} run; validation paths, nothing timed on held paths)", "",
             (f"Deciding number: predicted net saving of the gated arm ({gated}) {100 * net:.2f} % of the update; the go rule needs "
              f"{need:.0f} %. " if gated else "Deciding number: no arm qualifies for the gate. ") + ("GO." if go else "NO GO."), "",
             f"One-ratio ceiling (the oracle at R* {ctx.out['r_star']:g}): {100 * ceiling['avoided_median']:.1f} % of the growth "
             f"rule's rebuilt nodes avoided, tree {ceiling['tree_pct_median']:+.2f} % (median over meshes).", "",
             "| arm | setting | threshold | rebuilt nodes avoided | tree against growth (median, worst mesh) | inputs + model, us | "
             "predicted net saving |", "|---|---|---:|---:|---:|---:|---:|"]
    for fam in FAMILIES:
        if fam in chosen:
            c = chosen[fam]
            lines.append(f"| {fam}{' (gated)' if fam == gated else ''} | {c['cfg']} | {c['tau']:.4g} | {100 * c['avoided']:.1f} % | "
                         f"{c['tree_pct']:+.2f} %, {c['max_mesh_pct']:+.2f} % | {c['infer_us']:.2f} | {100 * c['net_saving']:.2f} % |")
        else:
            lines.append(f"| {fam} | none inside the limits | | | | | |")
    td = plain["tau_drift"]
    lines.append(f"| tau_drift | growth:{float(ctx.out['tau_drift']):g} | | {100 * td['avoided']:.1f} % | {td['tree_pct']:+.2f} %, "
                 f"{td['max_mesh_pct']:+.2f} % | 0.00 | {100 * td['net_saving']:.2f} % |")
    if plain["one_input"]:
        o = plain["one_input"]
        lines.append(f"| one_input | input {o['input']} (0-based) | {o['tau']:.4g} | {100 * o['avoided']:.1f} % | {o['tree_pct']:+.2f} %, "
                     f"{o['max_mesh_pct']:+.2f} % | {o['infer_us']:.2f} | {100 * o['net_saving']:.2f} % |")
    lines += ["", "Per seed (models fitted on all meshes), rebuilt nodes avoided and tree against growth (median over meshes):", ""]
    for fam, rows in per_seed.items():
        lines.append(f"- {fam}: " + "; ".join(f"seed {s}: {100 * r['avoided']:.1f} %, {r['tree_pct']:+.2f} %"
                                              + ("" if r["usable"] else " (NOT USABLE)") for s, r in rows.items()))
    lines += ["", "Notes: " + ("; ".join(notes + ([power_note] if power_note else [])) or "none"), "",
              "The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result.", ""]
    report = ctx.stage_dir / "count.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:4]))
    out = {"count": _rel(ctx, path), "count_report": _rel(ctx, report), "gated": gated, "chosen": chosen, "go": go,
           "one_input": plain["one_input"]}
    if not go and _full(ctx):
        # The count's result is the result: the held paths stay unread and the owner decides (plan section 7).
        (ctx.root / "count_no_go.json").write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
        why = (f"the gated arm ({gated}) predicts {100 * net:.2f} % net saving (the go rule needs {need:.0f} %)"
               if gated else "no arm is usable inside the cost limit and the tree tolerance")
        if gated and not seeds_ok:
            why += "; a seed of the gated arm never rebuilds or always rebuilds on a validation mesh"
        if gated and not seed_cost_ok:
            why += f"; the worst timed seed model costs {cost_worst:.2f} us per frame (limit {LIMIT_US:g})"
        raise Incomplete(f"INCOMPLETE: count, no go: {why}. Held paths not read; see {_rel(ctx, report)}")
    return out


def body_inference(ctx: Context) -> Dict[str, Any]:
    """Inference of every chosen setting, reported, never gated: on the CPU alone (the tool's --infer-bench: input build,
    and the model p50, p95, p99 per frame) and on the GPU (batch 1 with the full round trip, and batched). The gated path is
    the CPU one inside the tool: the update is CPU work."""
    before = _power_check(ctx)
    chosen = ctx.out["chosen"]
    seeds = [str(s) for s in _seeds(ctx)]
    arms = {fam: _spec(ctx, fam, c["file"], c["tau"]) for fam, c in chosen.items()}
    gated = ctx.out["gated"]
    if gated:
        arms.update({f"{gated}_seed{s}": _spec(ctx, gated, chosen[gated]["files"][s], chosen[gated]["tau"]) for s in seeds})
    cpu = _bench(ctx, ctx.stage_dir / "bench", arms, 3 * int(CFG["cost"]["bench_reps"]))
    try:
        import torch
        cuda = bool(torch.cuda.is_available())
    except ImportError:
        cuda = False
    if not cuda:
        raise Incomplete("BLOCKED: the report needs the GPU inference timing and CUDA is not available")
    g = CFG["gpu_infer"]
    states = _heap_states(ctx, ctx.out["dumped"][_cal(ctx)[0]]["validation"], "inference")[: int(g["states"]), :, F0:F0 + PC.NODE_FEATURES]
    gpu: Dict[str, Any] = {}
    for fam, c in chosen.items():
        _check_deadline("the GPU inference timing")
        call = (PM.gpu_scorer_forest(*PM.read_forest(ctx.root / c["file"])) if fam in TREE_FAMILIES
                else PM.gpu_scorer_gnn(PM.read_gnn(ctx.root / c["file"])))
        gpu[fam] = PM.gpu_time(call, states, int(g["warmup_calls"]), int(g["timed_calls"]), int(g["batch_frames"]))
    after = power_guard.check(ctx.mode)
    out = {"cpu": cpu, "gpu": gpu, "limit_us": LIMIT_US, "power_changed": not _same_power(before, after),
           "cpu_note": "inputs: area terms, the 12 inputs and the end-of-frame bookkeeping per frame (each lap adds one clock "
                       "read); model: blocks of 32 frames, per frame"}
    path = ctx.stage_dir / "inference.json"
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    for fam in chosen:
        print(f"  {fam}: CPU inputs {cpu[fam]['inputs']:.2f} us + model p50 {cpu[fam]['p50']:.2f} us; GPU batch 1 p50 "
              f"{gpu[fam]['batch1_p50_us']:.0f} us, batched {gpu[fam]['batched_us_per_frame']:.3f} us per frame")
    return {"inference": _rel(ctx, path)}


def _header_problems(header: Dict[str, str], frames: int, repeats: int) -> List[str]:
    t = CFG["timing"]
    out: List[str] = []
    for key, want in (("order_seed", int(t["order_seed"])), ("warmup", int(t["warmup"])), ("max_root_depth", MAX_DEPTH),
                      ("block_min_ns", int(t["block_min_ns"])), ("frames", frames), ("repeats", repeats), ("mode", "timed")):
        if header.get(key) != str(want):
            out.append(f"{key} {header.get(key)!r}, expected {want}")
    if header.get("ac_power") == "0" and not t["allow_battery"]:
        out.append("the laptop was on battery")
    return out


def body_timing(ctx: Context) -> Dict[str, Any]:
    """The timed run, the only stage that reads the held paths. Per held mesh: first the oracle at R* replayed untimed and
    its rebuild roots recorded; then every arm timed in the same rounds, inputs and inference inside the timed block, with
    the profile pass. The power plan is read before the first mesh and after the last."""
    if not ctx.out.get("gated"):
        raise Incomplete("INCOMPLETE: the count chose no gated arm")
    before = _power_check(ctx)
    t = CFG["timing"]
    frames, paths, repeats = int(ctx.p["frames"]), _n_paths(ctx, "held"), int(ctx.p["repeats"])
    chosen, gated = ctx.out["chosen"], ctx.out["gated"]
    seeds = [str(s) for s in _seeds(ctx)]
    pickers = [f"picker_s{s}" for s in seeds]
    others = [fam for fam in FAMILIES if fam in chosen and fam != gated]
    battery = ["--allow-battery"] if t["allow_battery"] else []
    timed: Dict[str, Any] = {}
    arm_names: List[str] = []
    for m in ctx.out["held"]:
        folder = ctx.stage_dir / m
        oracle = _tool(ctx, folder, "oracle", m, "held", [f"oracle=oracle:{float(ctx.out['r_star']):g}"],
                       ["--replay-only", "--write-roots", "--no-update-csv", "--warmup", "0", "--repeats", "1",
                        "--order-seed", str(int(t["order_seed"]))])
        roots = Path(f"{oracle}_roots_oracle.bin")
        arms = ["baseline=baseline", "baseline_b=baseline", f"growth=growth:{TAU:g}",
                f"tau_drift=growth:{float(ctx.out['tau_drift']):.9g}"]
        arms += [f"{name}={_spec(ctx, gated, chosen[gated]['files'][s], chosen[gated]['tau'])}" for name, s in zip(pickers, seeds)]
        arms += [f"{fam}={_spec(ctx, fam, chosen[fam]['file'], chosen[fam]['tau'])}" for fam in others]
        arms += [f"perfect=replay:{roots.as_posix()}", "always_refit=always_refit"]
        arm_names = [a.split("=", 1)[0] for a in arms]
        prefix = _tool(ctx, folder, "run", m, "held", arms,
                       ["--profile", "--warmup", str(int(t["warmup"])), "--repeats", str(repeats),
                        "--order-seed", str(int(t["order_seed"])), *battery])
        checks = {"timing": paths * len(arms), "update": paths * frames * len(arms), "profile": paths * len(arms)}
        for key, want in checks.items():
            path = Path(f"{prefix}_{key}.csv")
            if not path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {path.name}")
            header, rows = F184.read_tool_csv(path)
            problems = _header_problems(header, frames, repeats)
            if problems:
                raise fc.StepFailed(f"{m}: {path.name} header: " + "; ".join(problems))
            if len(rows) != want:
                raise fc.StepFailed(f"{m}: {path.name} has {len(rows)} rows, expected {want}")
        bad = _bad_models(prefix)
        if bad:
            raise fc.StepFailed(f"{m}: the tool could not use the model of {bad}; the arm would have timed the growth rule")
        # The replay must reproduce the oracle: the same rebuilt roots, nodes and SAH total on every path.
        key = lambda rows, arm: [(r["path"], r["rebuilt_roots"], r["rebuilt_nodes"], r["sah_total"]) for r in rows if r["arm"] == arm]  # noqa: E731
        if key(F184.read_tool_csv(Path(f"{oracle}_totals.csv"))[1], "oracle") != key(F184.read_tool_csv(Path(f"{prefix}_totals.csv"))[1], "perfect"):
            raise fc.StepFailed(f"{m}: the replay arm does not reproduce the oracle's tree")
        timed[m] = {k: _rel(ctx, Path(f"{prefix}_{k}.csv")) for k in ("timing", "update", "profile", "fallback", "totals")}
        print(f"  {m}: {len(arms)} arms timed on {paths} held paths")
    after = power_guard.check(ctx.mode)
    if not _same_power(before, after):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timed": timed, "timed_arms": arm_names, "pickers": pickers, "other_arms": others,
            "power": {"before": _reading(before), "after": _reading(after)}, "rows_complete": True}


def _read_mesh(ctx: Context, m: str, arms: Sequence[str], paths: int, frames: int) -> Dict[str, Any]:
    t = ctx.out["timed"][m]
    block = {a: np.zeros(paths) for a in arms}   # nanoseconds of one run of a whole path (block / K)
    sah = {a: np.zeros((paths, frames)) for a in arms}
    roots = {a: np.zeros((paths, frames)) for a in arms}
    nodes = {a: np.zeros((paths, frames)) for a in arms}
    for r in F184.read_tool_csv(ctx.root / t["timing"])[1]:
        block[r["arm"]][int(r["path"])] = float(r["block_ns_median"]) / float(r["k_repeats"])
    for r in F184.read_tool_csv(ctx.root / t["update"])[1]:
        p, f, a = int(r["path"]), int(r["frame"]), r["arm"]
        sah[a][p, f], roots[a][p, f], nodes[a][p, f] = float(r["sah_sum"]), float(r["rebuilt_roots"]), float(r["rebuilt_nodes"])
    return {"block": block, "sah": sah, "roots": roots, "nodes": nodes, "prof": F184.read_tool_csv(ctx.root / t["profile"])[1],
            "fallback": F184.read_tool_csv(ctx.root / t["fallback"])[1], "blocks_raw": F184.read_tool_csv(ctx.root / t["timing"])[1]}


def _phase_table(prows_list: List[Any], arm: str, frames: int) -> Dict[str, Any]:
    """Per-frame time of each part of one arm (summed over meshes and paths) and the shares (idea 205's method)."""
    sums = {p: 0.0 for p in PHASES}
    total = 0.0
    denom = 0.0
    for prows in prows_list:
        for r in prows:
            if r["arm"] != arm:
                continue
            denom += float(r["k_repeats"]) * frames
            total += float(r["total_ns"])
            for p in PHASES:
                sums[p] += float(r[f"{p}_ns"])
    if denom <= 0:
        raise fc.StepFailed(f"no profile rows for {arm}")
    try:
        shares = R184.phase_shares(sums, total)
    except ValueError as exc:
        raise fc.StepFailed(f"{arm}: the phase timers do not add up: {exc}") from exc
    per_frame = {p: sums[p] / denom / 1e3 for p in PHASES}
    per_frame["rest"] = max(total - sum(sums.values()), 0.0) / denom / 1e3
    return {"per_frame_us": per_frame, "total_per_frame_us": total / denom / 1e3, "share": shares}


def body_score(ctx: Context) -> Dict[str, Any]:
    """From the timed files: per mesh the time of an arm over the growth rule's (sum over the held paths); the median over
    meshes with its 95 % range (bootstrap over whole paths and meshes); the tree cost per mesh; the A/A control; worst of the
    seeds for every leg. Writes stats.json (the gate's numbers) and scores.json (everything reported)."""
    held = list(ctx.out["held"])
    arms = list(ctx.out["timed_arms"])
    pickers = list(ctx.out["pickers"])
    frames, paths = int(ctx.p["frames"]), _n_paths(ctx, "held")
    t = CFG["timing"]
    data = {m: _read_mesh(ctx, m, arms, paths, frames) for m in held}
    blk = {a: np.stack([data[m]["block"][a] for m in held]) for a in arms}      # (meshes, paths)
    sah = {a: np.stack([data[m]["sah"][a] for m in held]) for a in arms}        # (meshes, paths, frames)
    roots = {a: np.stack([data[m]["roots"][a] for m in held]) for a in arms}
    nodes = {a: np.stack([data[m]["nodes"][a] for m in held]) for a in arms}
    pd = PC.split_bootstrap_draws(paths, int(t["ci_resamples"]), int(t["ci_seed"]))
    md = PC.split_bootstrap_mesh_draws(len(held), int(t["ci_resamples"]), int(t["ci_seed"]))
    level = float(t["ci_level"])
    ratio = lambda a, b: PC.median_ratio_range(blk[a], blk[b], pd, md, level)  # noqa: E731

    def tree(a: str, b: str) -> Dict[str, Any]:
        per = [PC.tree_cost_pct(float(sah[a][i].sum()), float(sah[b][i].sum())) for i in range(len(held))]
        return {"median_pct": PC.median_of(per), "max_mesh_pct": float(np.max(per)), "per_mesh": dict(zip(held, per))}

    notes: List[str] = []
    degenerate = [m for i, m in enumerate(held) if not roots["growth"][i].any()]
    short = sum(1 for m in held for r in data[m]["blocks_raw"] if float(r["block_ns_median"]) < float(t["block_min_ns"]))
    if short:
        notes.append(f"{short} timed blocks are shorter than {float(t['block_min_ns']) / 1e6:.0f} ms (a precision note, not a gate rule)")
    per_seed = {p: {"vs_growth": ratio(p, "growth"), "vs_engine": ratio(p, "baseline"), "vs_tau": ratio(p, "tau_drift"),
                    "tree_vs_growth": tree(p, "growth"), "tree_vs_tau": tree(p, "tau_drift"), "tree_vs_engine": tree(p, "baseline")}
                for p in pickers}
    worst = max(pickers, key=lambda p: per_seed[p]["vs_growth"]["median"])
    aa = ratio("baseline_b", "baseline")
    top = lambda f: float(max(f(per_seed[p]) for p in pickers))  # noqa: E731  (the worst of the seeds for a leg)
    stats = {
        "time_vs_growth_med": top(lambda s: s["vs_growth"]["median"]), "time_vs_growth_hi": top(lambda s: s["vs_growth"]["hi"]),
        "time_vs_engine_med": top(lambda s: s["vs_engine"]["median"]),
        "time_vs_tau_med": top(lambda s: s["vs_tau"]["median"]), "time_vs_tau_hi": top(lambda s: s["vs_tau"]["hi"]),
        "tree_vs_growth_med_pct": top(lambda s: s["tree_vs_growth"]["median_pct"]),
        "tree_vs_growth_max_mesh_pct": top(lambda s: s["tree_vs_growth"]["max_mesh_pct"]),
        "tree_vs_tau_med_pct": top(lambda s: s["tree_vs_tau"]["median_pct"]),
        "aa_ratio": aa["median"], "aa_half_width": aa["half_width"],
    }
    reported = [a for a in arms if a not in ("growth", "baseline_b")]
    arm_table = {a: {"time_vs_growth": ratio(a, "growth"), "tree_vs_growth": tree(a, "growth"),
                     "us_per_frame": float(blk[a].sum() / (blk[a].size * frames) / 1e3),
                     "rebuilt_nodes_per_frame": float(nodes[a].mean()), "rebuilt_subtrees_per_frame": float(roots[a].mean())}
                 for a in reported + ["growth"]}
    bins = PC.frame_bins(BINS, frames)
    by_bin = {a: {label: {"tree_vs_growth_pct": PC.tree_cost_pct(float(sah[a][:, :, lo:hi + 1].sum()), float(sah["growth"][:, :, lo:hi + 1].sum())),
                          "tree_vs_engine_pct": PC.tree_cost_pct(float(sah[a][:, :, lo:hi + 1].sum()), float(sah["baseline"][:, :, lo:hi + 1].sum())),
                          "rebuilt_nodes_per_frame": float(nodes[a][:, :, lo:hi + 1].mean()),
                          "rebuilt_subtrees_per_frame": float(roots[a][:, :, lo:hi + 1].mean())} for label, lo, hi in bins}
              for a in (worst, "growth", "tau_drift", "perfect")}
    fallback: Dict[str, Dict[str, float]] = {}
    for m in held:
        for r in data[m]["fallback"]:
            f = fallback.setdefault(r["arm"], {"growth_rule_frames": 0.0, "safety_frames": 0.0, "safety_nodes": 0.0,
                                               "nonfinite_frames": 0.0, "nonfinite_nodes": 0.0, "paths_without_model": 0.0})
            for k in ("growth_rule_frames", "safety_frames", "safety_nodes", "nonfinite_frames", "nonfinite_nodes"):
                f[k] += float(r[k])
            f["paths_without_model"] += 0.0 if r["model_ok"] == "1" else 1.0
    no_model = {p: fallback.get(p, {}).get("paths_without_model", 0.0) for p in pickers}
    no_model = {p: v for p, v in no_model.items() if v > 0}
    if no_model:
        notes.append("a gated seed ran the growth rule instead of its model on some held paths ("
                     + ", ".join(f"{p}: {v:.0f} paths" for p, v in no_model.items()) + "); its time there is the growth rule's, "
                     "so the picker is not measured")
    # When the drift-tuned threshold IS 2.5, the tau_drift arm is the growth rule timed a second time: legs 4 and 5 then
    # repeat legs 1 and 3, and the arm is a second A/A control at the gate's own reference.
    tau_is_growth = float(ctx.out["tau_drift"]) == TAU
    second_aa = ratio("tau_drift", "growth") if tau_is_growth else None
    us = lambda a: arm_table[a]["us_per_frame"]  # noqa: E731
    span = us("growth") - us("perfect")
    gap_closed = (us("growth") - us(worst)) / span if span > 0 else float("nan")
    prof = [data[m]["prof"] for m in held]
    breakdown = {a: _phase_table(prof, a, frames) for a in ("baseline", "growth", "tau_drift", worst, "perfect")}
    diffs = {p: breakdown[worst]["per_frame_us"][p] - breakdown["growth"]["per_frame_us"][p] for p in (*PHASES, "rest")}
    part = max(diffs, key=lambda p: abs(diffs[p]))
    verb = "slower" if breakdown[worst]["total_per_frame_us"] > breakdown["growth"]["total_per_frame_us"] else "faster"
    sentence = (f"The picker (worst seed) is {verb} than the growth rule ({breakdown[worst]['total_per_frame_us']:.2f} against "
                f"{breakdown['growth']['total_per_frame_us']:.2f} us per frame in the profile pass). The part that decides is "
                f"{PHASE_LABELS[part]}: {breakdown[worst]['per_frame_us'][part]:.2f} against "
                f"{breakdown['growth']['per_frame_us'][part]:.2f} us.")
    pb = breakdown[worst]["per_frame_us"]
    inside = {"inputs_us": pb["sah_terms"] + pb["features"], "model_us": pb["inference"],
              "total_us": pb["sah_terms"] + pb["features"] + pb["inference"], "limit_us": LIMIT_US}
    inside["over_limit"] = bool(inside["total_us"] > LIMIT_US)
    if inside["over_limit"]:
        print(f"  over the limit inside the frame: the worst seed's inputs and inference cost {inside['total_us']:.2f} us per "
              f"frame in the profile pass (limit {LIMIT_US:g})")
        notes.append(f"over the limit inside the frame: inputs and inference of the worst seed cost {inside['total_us']:.2f} us "
                     f"per frame in the profile pass, the limit is {LIMIT_US:g} (the limit is a rule of the count, not a gate leg)")
    aa_ok = bool(abs(aa["median"] - 1.0) <= float(CFG["aa_ratio_max"]) and aa["half_width"] <= float(CFG["aa_half_width_max"]))
    first_run = ctx.root / "scores_first_timed_run_aa_failed.json"
    rerun_used = first_run.is_file()
    scores = {"held": held, "frames": frames, "paths": paths, "gated": ctx.out["gated"], "worst_seed": worst,
              "tau_is_growth": tau_is_growth, "second_aa": second_aa, "aa_ok": aa_ok, "gated_paths_without_model": no_model,
              "rerun_of_failed_aa": rerun_used,
              "per_seed": per_seed, "aa": aa, "arms": arm_table, "bins": by_bin, "bin_labels": [b[0] for b in bins],
              "fallback": fallback, "gap_closed": gap_closed, "breakdown": breakdown, "sentence": sentence,
              "inference_inside_frame": inside, "notes": notes, "degenerate": degenerate, "stats": stats}
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
    (ctx.root / "stats.json").write_text(json.dumps(stats, indent=1, default=float), encoding="utf-8")
    for k, v in stats.items():
        ctx.metrics[k] = round(float(v), 9) if np.isfinite(v) else float("nan")
    if _full(ctx):
        if degenerate:
            raise Incomplete("INCOMPLETE: the growth rule (the reference) rebuilt no subtree on: " + ", ".join(degenerate))
        if no_model:
            raise Incomplete("INCOMPLETE: a gated seed ran the growth rule instead of its model on held paths ("
                             + ", ".join(f"{p}: {v:.0f} paths" for p, v in no_model.items()) + "); the picker is not measured")
        if not aa_ok:
            # The declared re-run rule (config rerun_rule): the timing stage may be repeated once, same config, same models.
            # The first run's scores are kept beside the second's, so both are reported.
            if rerun_used:
                more = " This was the one allowed repeat (config rerun_rule): no further timed run on the held paths."
            else:
                first_run.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
                more = (" The timing stage may be repeated once with the same config and models (config rerun_rule: "
                        "run_flow.py --from timing); this run's scores are kept in " + first_run.name + " and reported with it.")
            raise Incomplete(f"INCOMPLETE: the A/A control failed: ratio {_f(aa['median'])}, half-width {_f(aa['half_width'])} "
                             f"(limits {100 * float(CFG['aa_ratio_max']):.1f} %)." + more)
    return {"scores": _rel(ctx, path), "stats": "stats.json"}


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Reads stats.json (written by the score stage), builds one row of six 0/1 legs (picker_core.gate_c_row) and decides
    through GateSpec. The report leads with the deciding number. Quick mode is always INCOMPLETE and its report prints no
    decision ("not judged"); the same when the A/A leg is not met."""
    stats_path = ctx.root / "stats.json"
    if not stats_path.is_file() or "scores" not in ctx.out:
        raise Incomplete("INCOMPLETE: no stats.json; the score stage has not run")
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    sc = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    count = json.loads((ctx.root / ctx.out["count"]).read_text(encoding="utf-8"))
    inf = json.loads((ctx.root / ctx.out["inference"]).read_text(encoding="utf-8"))
    legs = PC.gate_c_row(stats, tree_max_pct=TOL_MED, mesh_max_pct=TOL_MESH,
                         aa_ratio_max=float(CFG["aa_ratio_max"]), aa_half_max=float(CFG["aa_half_width_max"]))
    row = {"unit": "run", **legs}
    result = GATE_SPEC.evaluate([row], expected=1)
    gated, worst = sc["gated"], sc["worst_seed"]
    chosen = count["chosen"][gated]
    held, n_seeds = sc["held"], len(sc["per_seed"])
    pct = lambda r: 100.0 * (1.0 - r)  # noqa: E731
    lines = [f"# {IDEA.name} - summary ({ctx.mode} run)", "",
             f"Deciding number: the picker's update time over the growth rule's, worst of {n_seeds} seeds, median over "
             f"{len(held)} new meshes: {_f(stats['time_vs_growth_med'])} ({pct(stats['time_vs_growth_med']):+.1f} % faster; the "
             f"95 % range ends at {_f(stats['time_vs_growth_hi'])}; both must be below 1). Against the drift-tuned plain threshold "
             f"(growth:{float(count['tau_drift']):g}): {_f(stats['time_vs_tau_med'])} (range end {_f(stats['time_vs_tau_hi'])}). "
             f"Tree cost against the growth rule: {stats['tree_vs_growth_med_pct']:+.2f} % at the median, "
             f"{stats['tree_vs_growth_max_mesh_pct']:+.2f} % on the worst mesh (limits {TOL_MED:g} % and {TOL_MESH:g} %); against "
             f"the plain threshold: {stats['tree_vs_tau_med_pct']:+.2f} % (limit 0).", "",
             f"gate: {GATE}", "", DECLARED, ""]
    # A decision is printed only when the run can be judged: a full run whose A/A control holds. Otherwise the six leg
    # values are wiring output and are marked so.
    not_judged = ("quick run: wiring only, 2 meshes of the quick seed, never a result" if ctx.mode == "quick"
                  else ("the A/A control is not met, so the timed numbers are not valid" if not legs["aa_control_ok"] else ""))
    if not_judged:
        lines += [f"Decision: not judged ({not_judged}).", ""]
        lines += [f"- {k}: wiring only, not judged (the value reads {'met' if legs[k] else 'not met'})" for k in CFG["gate_criteria"]]
    else:
        lines += [f"Decision: {result.verdict} ({result.detail}).", ""]
        lines += [f"- {k}: {'met' if legs[k] else 'not met'}" for k in CFG["gate_criteria"]]
    if sc.get("tau_is_growth"):
        sa = sc["second_aa"]
        lines += ["", f"The drift-tuned plain threshold is {TAU:g}, the growth rule's own value: legs 4 and 5 repeat legs 1 and 3 "
                  "(the plain threshold arm is the growth rule timed a second time), so this run tests four separate legs, not "
                  f"six. That arm is a second A/A control at the gate's own reference: ratio {_f(sa['median'])}, 95 % range "
                  f"{_f(sa['lo'])} to {_f(sa['hi'])}, half-width {_f(sa['half_width'])}."]
    first_run = ctx.root / "scores_first_timed_run_aa_failed.json"
    if first_run.is_file():
        fr = json.loads(first_run.read_text(encoding="utf-8"))
        lines += ["", "This is the one allowed repeat of the timing stage after a failed A/A control (config rerun_rule; same "
                  f"config, same models). First run: A/A ratio {_f(fr['aa']['median'])}, half-width {_f(fr['aa']['half_width'])} "
                  f"(failed); its picker time over growth read {_f(fr['stats']['time_vs_growth_med'])} (range end "
                  f"{_f(fr['stats']['time_vs_growth_hi'])}), tree {fr['stats']['tree_vs_growth_med_pct']:+.2f} %. This run is the "
                  "one judged."]
    lines += ["", f"Gated arm: {gated}, setting {chosen['cfg']}, threshold {chosen['tau']:.4g} (the best on validation among "
              f"{', '.join(GATED_FAMILIES)}; the count predicted {100 * chosen['net_saving']:.2f} % net saving). Oracle ratio R* "
              f"{float(count['r_star']):g}. A/A control (engine rule timed twice): ratio {_f(stats['aa_ratio'])}, half-width "
              f"{_f(stats['aa_half_width'])}.", "",
              "## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)", "",
              "| arm | time / growth | 95 % range | tree median | tree worst mesh | us per frame | rebuilt nodes per frame |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for a, v in sc["arms"].items():
        tv, tr = v["time_vs_growth"], v["tree_vs_growth"]
        lines.append(f"| {a} | {_f(tv['median'])} | {_f(tv['lo'])} to {_f(tv['hi'])} | {tr['median_pct']:+.2f} % | "
                     f"{tr['max_mesh_pct']:+.2f} % | {v['us_per_frame']:.2f} | {v['rebuilt_nodes_per_frame']:.2f} |")
    lines += ["", f"Gap closed between the growth rule and the perfect picker (the oracle's roots replayed at no decision cost): "
              f"{100 * sc['gap_closed']:.0f} %." if np.isfinite(sc["gap_closed"]) else "Gap closed: n/a (the perfect picker is not faster).",
              "", "## Per seed and per mesh (time over growth; tree against growth)", "",
              "| seed arm | median time | range end | tree median | " + " | ".join(held) + " |",
              "|---|---:|---:|---:|" + "---:|" * len(held)]
    for p, s in sc["per_seed"].items():
        cells = [f"{t:.3f} / {s['tree_vs_growth']['per_mesh'][m]:+.1f} %" for m, t in zip(held, s["vs_growth"]["per_mesh"])]
        lines.append(f"| {p}{' (worst)' if p == worst else ''} | {_f(s['vs_growth']['median'])} | {_f(s['vs_growth']['hi'])} | "
                     f"{s['tree_vs_growth']['median_pct']:+.2f} % | " + " | ".join(cells) + " |")
    lines += ["", "## Time by part per frame (profile pass; microseconds and share of the arm's frame)", "",
              "| arm | " + " | ".join(PHASE_LABELS[p] for p in (*PHASES, "rest")) + " | total |",
              "|---|" + "---:|" * (len(PHASES) + 2)]
    for a, bd in sc["breakdown"].items():
        cells = [f"{bd['per_frame_us'][p]:.2f} ({100.0 * bd['share'][p]:.0f} %)" for p in (*PHASES, "rest")]
        lines.append(f"| {a} | " + " | ".join(cells) + f" | {bd['total_per_frame_us']:.2f} |")
    ins = sc["inference_inside_frame"]
    lines += ["", sc["sentence"], "", "## Inference (reported, never gated; the gated path is the CPU one inside the tool)", "",
              f"- CPU, inside the frame (profile pass, worst seed): inputs {ins['inputs_us']:.2f} us + model {ins['model_us']:.2f} us = "
              f"{ins['total_us']:.2f} us per frame (limit {ins['limit_us']:g})"
              + (": OVER THE LIMIT inside the frame." if ins.get("over_limit") else "."),
              "", "| arm | CPU inputs, us | CPU model p50 | p95 | p99 | GPU batch 1 p50 | p95 | p99 | GPU batched, us per frame |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for fam, g in inf["gpu"].items():
        c = inf["cpu"][fam]
        lines.append(f"| {fam} | {c['inputs']:.2f} | {c['p50']:.2f} | {c['p95']:.2f} | {c['p99']:.2f} | {g['batch1_p50_us']:.0f} | "
                     f"{g['batch1_p95_us']:.0f} | {g['batch1_p99_us']:.0f} | {g['batched_us_per_frame']:.3f} |")
    lines += ["", PC.gpu_round_trip_sentence([g["batch1_p50_us"] for g in inf["gpu"].values()],
                                             sc["arms"]["growth"]["us_per_frame"]),
              "", "## The plain threshold on the training paths (every value of winner 205's grid, against growth at 2.5)", "",
              "| tau | median time ratio | median tree ratio | worst mesh tree ratio | status |", "|---:|---:|---:|---:|---|"]
    lines += [f"| {r['tau']:g} | {_f(r['median_time_ratio'])} | {_f(r['median_sah_ratio'])} | {_f(r['max_sah_ratio'])} | "
              f"{r['status']} |" for r in ctx.out["tau_table"]]
    lines += ["", "## Tree cost and rebuilds per frame bin (pooled over meshes and paths)", "",
              "| arm | frames | tree against growth | tree against the engine rule | rebuilt nodes per frame | rebuilt subtrees per frame |",
              "|---|---|---:|---:|---:|---:|"]
    for a, bins in sc["bins"].items():
        for label in sc["bin_labels"]:
            b = bins[label]
            lines.append(f"| {a} | {label} | {b['tree_vs_growth_pct']:+.2f} % | {b['tree_vs_engine_pct']:+.2f} % | "
                         f"{b['rebuilt_nodes_per_frame']:.3f} | {b['rebuilt_subtrees_per_frame']:.4f} |")
    lines += ["", "## Fallbacks on the held paths (frames, summed over meshes and paths)", ""]
    for a, f in sc["fallback"].items():
        lines.append(f"- {a}: safety rule {f['safety_frames']:.0f} frames ({f['safety_nodes']:.0f} nodes); non-finite score "
                     f"{f['nonfinite_frames']:.0f} frames; growth rule for the whole arm {f['growth_rule_frames']:.0f} frames")
    lines += ["", "## Notes", ""] + [f"- {x}" for x in (sc["notes"] + count["notes"] or ["none"])]
    lines += ["", "## Real time per stage (seconds)", "", "| stage | seconds |", "|---|---:|"]
    lines += [f"| {k[len('seconds_'):]} | {v} |" for k, v in ctx.out.items() if k.startswith("seconds_")]
    lines += ["", "## Not verified", "",
              "- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205 and 214.",
              "- The held meshes are new groupings of idea 89's closed meshes (new seeds), not new source models.",
              "- Group boxes are cubes around idea 79's centroids, not triangle boxes; drift is translation only, synthetic.",
              "- Growing and short motion: not trained on, not timed. Outside drift the growth rule at 2.5 stays the rule.",
              "- Larger meshes (T250k, T500k): not run.",
              "- The count's predicted net saving is a model from idea 214's part times, not a measurement.",
              "- The profile pass and the inference bench add one clock read per timed part; their numbers run slightly high.",
              "- No picture is produced (no rendering), so there are no screenshots.",
              "- A quick run uses 2 meshes of its own seed, its own path ids (140 to 145) and 64 frames; never a result.",
              "- An earlier quick run (2026-11-27) drew held seed 20261931 and read its first two meshes (H1_T100k_1, "
              "H1_T100k_2) on path ids 124 and 125. That seed was then retired and replaced by 20261937 before any full run; "
              "the held meshes of this run come from seeds " + ", ".join(str(s) for s in ctx.out.get("held_seeds_used", [])) + ".",
              "- Largest member overlap of a held mesh with a calibration mesh: "
              + "; ".join(f"{m} {100 * v['largest_member_overlap']:.0f} % ({v['largest_member_overlap_with']})"
                          for m, v in ctx.out.get("held_info", {}).items()) + ". Held meshes share source models with the "
              "calibration meshes (new groupings of one pool).", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only, never a verdict")
    if not_judged:
        raise Incomplete("INCOMPLETE: not judged: " + not_judged)
    return ctx.decide_gate(result, report=str(report.relative_to(ctx.root).as_posix()), note=DECLARED)


STAGES = [
    _stage("source", body_source, "splits, seeds, pins, both tools at their pins, self-check, parity with the x184 tool"),
    _stage("meshes", body_meshes, "newly drawn held meshes: winner 205's draw, check and preparation; the tool's tree files"),
    _stage("motion", body_motion, "idea 214's drift paths: ids 104 to 123 on the calibration meshes, 124 to 139 on the new ones"),
    _stage("ceiling", body_ceiling, "R* and tau_drift on the training paths; the one-ratio ceiling on validation"),
    _stage("dump", body_dump, "inputs and oracle labels from four trajectories, training and validation paths"),
    _stage("train_trees", body_train_trees, "rf and gbt on the CPU; flat files checked against the libraries"),
    _stage("train_networks", body_train_networks, "mlp and gnn on CUDA only, stopped on the validation paths"),
    _stage("second_round", body_second_round, "the first pickers' own states dumped and labelled; every setting fitted on the union"),
    _stage("count", body_count, "validation replays, native cost, predicted net saving, the gated arm, the go rule"),
    _stage("inference", body_inference, "inference timed alone on the CPU and on the GPU (reported)"),
    _stage("timing", body_timing, "the timed run on the held paths, inputs and inference inside the number"),
    _stage("score", body_score, "medians, ranges, A/A, tree costs, time by part into stats.json and scores.json"),
    _stage("summary", body_summary, "gate C from stats.json (GateSpec, six legs)"),
]

PARAMS = Params(common=dict(config=CFG, seeds=[int(s) for s in F184.CFG["seeds"]]),
                full=dict(frames=int(CFG["frames"]), paths=len(PC.path_ids("held")),
                          meshes=int(CFG["mesh_sources"]["held_mesh_count"]),
                          repeats=int(CFG["timing"]["repeats"])),
                quick=dict(frames=int(CFG["quick"]["frames"]), paths=int(CFG["quick"]["paths"]),
                           meshes=int(CFG["quick"]["meshes"]), repeats=int(CFG["quick"]["repeats"])))

# Timed on the hardware: ceiling (the threshold replay), count and inference (native cost of the models), timing (the gate).
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=["ceiling", "count", "inference", "timing"])

if __name__ == "__main__":
    PIPE.main()
