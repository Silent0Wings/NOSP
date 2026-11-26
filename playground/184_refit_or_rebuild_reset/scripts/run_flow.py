"""
Idea 184 - refit or rebuild with features that reset on rebuild (retry of loser 118). Per size tier, on idea 96's 9 merged
meshes, the single-thread time of one tree update over 16 held-out moving-object paths: the learned rule (a small MLP, 7
inputs, 8 hidden units, 1 output, trained on the GPU; features reset on every rebuild) against the growth rule (no network,
tau chosen on the calibration paths by the same chooser) and the engine rule (refit each frame, rebuild the whole tree past
1.2 times the SAH sum). The timed path is idea 184's CPU tool (build-variants/x184). Training is the only GPU work; the
network's inference inside the timed number is the tool's scalar CPU code. A reported, never gated GPU timing of the same
network sits beside it. The score stage writes the time breakdown per tier (owner's addition).

Stages: source, tool, tree, motion, dump, train, headroom, calibrate, timing, score, gpu_infer, summary.
Quick (--quick): one mesh pair, one seed, 3 timed rounds; wiring only, never a verdict.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
    python -B scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import reset_core as R  # noqa: E402  (this idea's pure helpers)
import flow_common as fc  # type: ignore # noqa: E402
import gpu_train as GT  # type: ignore # noqa: E402  (numpy at import; torch only inside functions)
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "refit_reset.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work); the source stage ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92 = F96.F95, F96.F93, F96.F92
Z = F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
F100 = _load("idea100_flow", CFG["idea100_flow"])
Q118 = _load("idea118_core", CFG["core_118"])  # idea 118's tree boxes, build and motion paths (read only)

GATE = R.GATE
DECLARED = R.DECLARED
GATE_SPEC = R.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
MAX_DEPTH = int(CFG["max_root_depth"])
INTERVAL = int(CFG["interval_frames"])
ORACLE_RATIOS = [float(r) for r in CFG["oracle_ratios"]]
ORACLE = f"oracle:{float(CFG['oracle_ratio']):g}"
GROWTH_REF = f"growth:{float(CFG['headroom_growth_tau']):g}"
PHASES = ("refit", "sah_terms", "features", "inference", "roots", "rebuild", "second_refit")
PHASE_LABELS = {"refit": "the refit", "sah_terms": "the SAH sum", "features": "the feature build",
                "inference": "the network inference", "roots": "the root choice", "rebuild": "the subtree rebuilds",
                "second_refit": "the second refit", "rest": "the rest of the frame"}
DEADLINE: Dict[str, float] = {"t": float("inf")}  # the current stage's deadline (set by _stage)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _np(v: Any) -> np.ndarray:
    return v.detach().cpu().numpy() if hasattr(v, "detach") else np.asarray(v)


def split_ids() -> Dict[str, List[int]]:
    s = CFG["split"]
    train = list(range(int(s["train"])))
    calib = list(range(int(s["train"]), int(s["train"]) + int(s["calib"])))
    held = list(range(int(s["train"]) + int(s["calib"]), int(s["paths"])))
    return {"train": train, "calib": calib, "held": held}


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


# -- binary layouts and reading -----------------------------------------------------------------------------------------

def read_group_table(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(removable, centre (G, 3), area (G,), triangles (G,)) of idea 95's groups.csv (idea 79 columns)."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    removable = np.asarray([r["removable"].strip().lower() in ("1", "true") for r in rows], bool)
    centre = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    area = np.asarray([float(r["area"]) for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centre, area, triangles


def write_tool_tree(path: Path, tree: Any, box_min: np.ndarray, box_max: np.ndarray, group_triangles: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        np.array([int(tree.left.shape[0])], "<i4").tofile(f)
        for arr in (tree.left, tree.right, tree.group):
            np.asarray(arr, "<i4").tofile(f)
        np.asarray(box_min, "<f4").reshape(-1).tofile(f)
        np.asarray(box_max, "<f4").reshape(-1).tofile(f)
        np.asarray(group_triangles, "<i4").reshape(-1).tofile(f)
    return path


def write_motion_bin(path: Path, paths: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(paths)
    with open(path, "wb") as f:
        np.array(arr.shape[:3], "<i4").tofile(f)
        arr.astype("<f4").reshape(-1).tofile(f)
    return path


def read_tool_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """(header, rows) of one of the tool's CSV files: '#' lines are key=value, the rest is a CSV table."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            if line.startswith("#"):
                if "=" in line:
                    k, v = line[1:].strip().split("=", 1)
                    header[k.strip()] = v.strip()
            else:
                body.append(line)
    return header, list(csv.DictReader(body))


def header_problems(header: Dict[str, str], order_seed: int, warmup: int, repeats: int, allow_battery: bool) -> List[str]:
    out: List[str] = []
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("max_root_depth", MAX_DEPTH),
                      ("interval", INTERVAL), ("block_min_ns", int(CFG["block_min_ns"]))):
        if header.get(key) != str(want):
            out.append(f"{key} {header.get(key)!r}, expected {want}")
    if header.get("ac_power") == "0" and not allow_battery:
        out.append("the laptop was on battery")
    return out


def gpu_name() -> str:
    try:
        text = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                              check=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0] if lines else ""


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/refit_reset.json): " + ", ".join(sorted(unpinned)))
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
    """Run one stage body in a worker thread with its own timeout. Past the timeout the stage is a step failure; the
    tool processes it started are killed by _run_tool at the same deadline."""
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
        return run_timed(name, lambda: body(ctx), limit)
    return Stage(name, fn, doc)


def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_tool(args: List[str], log: Path) -> Any:
    """The tool with the stage deadline: past it the process tree is killed (taskkill /T) and the step fails. Exit 3 is the
    battery refusal (INCOMPLETE); any other code other than 0 fails the step. The binary goes into the ledger."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/184_refit_or_rebuild_reset/cpp/build_tool.bat")
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(TOOL), *args], cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT)
        while proc.poll() is None:
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
            if time.time() > DEADLINE["t"]:
                _kill(proc)
                raise fc.StepFailed(f"timeout: {TOOL.name} passed the stage deadline; its process tree was killed")
    if proc.returncode == 3:
        raise Incomplete("the tool reports the laptop on battery; plug in and re-run")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log.name}")
    return proc


def _reading(g: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": bool(g["ok"]), "override": bool(g.get("override")), "message": str(g.get("message", "")),
            "plan": str(g.get("plan", ""))}


def _power_check(ctx: Context) -> Dict[str, Any]:
    """The power plan must read Turbo before any timed stage (as idea 190 and 191 do)."""
    g = power_guard.check(ctx.mode)
    if not g["ok"] or g.get("override"):
        raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
    return g


def _meshes(ctx: Context) -> List[str]:
    return list(ctx.out["order"])


def _tier_of(ctx: Context, m: str) -> str:
    return ctx.out["meshes"][m]["tier"]


# -- stages ---------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    run = CFG["source_runs"][ctx.mode]
    state96 = f"{run['root']}/state.json"
    state95 = f"{run['idea95_root']}/state.json"
    pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
            state95: run["idea95_state_sha256"], **run["group_pins"]}
    # files whose pinned hash in ideas 95 / 96 is out of date for a reviewed, value-free reason (config key reviewed_pin_changes)
    pins.update({rel: v["sha256"] for rel, v in CFG["reviewed_pin_changes"].items() if rel in pins})
    _pin_check(pins)
    st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
    st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
    if "inputs" not in st96 or "prepare" not in st95:
        raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the inputs or prepare stage")
    order = list(st96["inputs"]["outputs"]["order"])
    if sorted(order) != sorted(ctx.p["mesh_names"]):
        raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
    inputs96 = st96["inputs"]["outputs"]["meshes"]
    prep95 = st95["prepare"]["outputs"]["meshes"]
    meshes: Dict[str, Any] = {}
    for m in order:
        meshes[m] = {"triangles": int(inputs96[m]["triangles"]), "tier": inputs96[m]["tier"],
                     "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
    print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; groups.csv of idea 95 pinned for each")
    return {"meshes": meshes, "order": order}


def body_tool(ctx: Context) -> Dict[str, Any]:
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with cpp/build_tool.bat")
    if not CFG["tool_sha256"]:
        raise Incomplete(f"configs/refit_reset.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
    if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
        raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
    log = ctx.stage_dir / "self_check.log"
    _run_tool(["--self-check"], log)
    return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}


def body_tree(ctx: Context) -> Dict[str, Any]:
    trees: Dict[str, Any] = {}
    for m in _meshes(ctx):
        removable, centre, area, triangles = read_group_table(fc.REPO / ctx.out["meshes"][m]["groups"])
        boxes = Q118.group_boxes_from_table(centre, area)
        tree = Q118.build_tree(centre, triangles)
        bmin, bmax = Q118.refit_boxes(tree, boxes[:, :3], boxes[:, 3:])
        npz = ctx.stage_dir / m / "tree.npz"
        F100.save_tree(npz, tree, removable)
        bin_path = write_tool_tree(ctx.stage_dir / m / "tree.bin", tree, bmin, bmax, triangles)
        trees[m] = {"npz": _rel(ctx, npz), "bin": _rel(ctx, bin_path), "groups": int(centre.shape[0]),
                    "nodes": int(tree.left.shape[0]), "candidates": int(Q118.candidate_nodes(tree, MAX_DEPTH).sum())}
        print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes, {trees[m]['candidates']} candidate roots")
    return {"trees": trees}


def body_motion(ctx: Context) -> Dict[str, Any]:
    motions: Dict[str, Any] = {}
    for m in _meshes(ctx):
        _, centre, area, _ = read_group_table(fc.REPO / ctx.out["meshes"][m]["groups"])
        boxes0 = Q118.group_boxes_from_table(centre, area)
        paths = Q118.split_motion_paths(boxes0, int(CFG["split"]["paths"]), int(CFG["frames"]), int(CFG["motion_seed"]),
                                        slab_share=float(CFG["motion"]["slab_share"]), turn=float(CFG["motion"]["turn"]),
                                        shift=float(CFG["motion"]["shift"]))
        path = write_motion_bin(ctx.stage_dir / m / "motion.bin", paths)
        motions[m] = {"file": _rel(ctx, path), "paths": int(paths.shape[0]), "frames": int(paths.shape[1])}
    return {"motions": motions}


def body_dump(ctx: Context) -> Dict[str, Any]:
    """The labels and features from live trees (tool --dump): training and calibration paths, three growth thresholds."""
    sp = split_ids()
    ids = ",".join(str(p) for p in sp["train"] + sp["calib"])
    thresholds = ",".join(f"{float(t):g}" for t in CFG["dump_thresholds"])
    dumped: Dict[str, Any] = {}
    for m in _meshes(ctx):
        folder = ctx.stage_dir / m
        folder.mkdir(parents=True, exist_ok=True)
        prefix = folder / "dump"
        _run_tool(["--dump", "--tree", str(ctx.root / ctx.out["trees"][m]["bin"]),
                   "--motion", str(ctx.root / ctx.out["motions"][m]["file"]), "--path-ids", ids,
                   "--thresholds", thresholds, "--max-root-depth", str(MAX_DEPTH), "--out", str(prefix)],
                  log=folder / "dump.log")
        rows = Path(f"{prefix}_rows.csv")
        if not rows.is_file():
            raise fc.StepFailed(f"{m}: the dump wrote no rows file")
        dumped[m] = {"rows": _rel(ctx, rows)}
        print(f"  {m}: labels and features written")
    return {"dumped": dumped}


def _load_rows(ctx: Context, m: str) -> np.ndarray:
    path = ctx.root / ctx.out["dumped"][m]["rows"]
    with open(path, encoding="utf-8") as fh:  # the tool writes "# key=value" lines first; names=True would read one as the header
        skip = 0
        for line in fh:
            if not line.startswith("#"):
                break
            skip += 1
    return np.genfromtxt(path, delimiter=",", skip_header=skip, names=True, dtype=float)


def _feature_matrix(rows: np.ndarray) -> np.ndarray:
    return np.column_stack([rows[f"f{i}"] for i in range(R.N_IN)])


def body_train(ctx: Context) -> Dict[str, Any]:
    """One network per mesh and seed, trained on the GPU through playground/_shared/gpu_train.py (three seeds stacked in one
    call). This idea has no CPU fit path: a device other than CUDA, or a CPU fallback, ends the run BLOCKED. Each fit records
    its steps, and a fit that reached max_steps is flagged (the score stage refuses it)."""
    sp = split_ids()
    fit = CFG["fit"]
    try:
        device = GT.resolve_device()
    except ImportError as exc:
        raise Incomplete(f"BLOCKED: training needs CUDA (torch import failed: {exc})") from exc
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: {exc}") from exc
    if device.get("device") != "cuda" or device.get("cpu_fallback"):
        raise Incomplete("BLOCKED: training needs CUDA")
    seeds = [int(s) for s in ctx.p["seeds"]]
    trained: Dict[str, Any] = {}
    for m in _meshes(ctx):
        rows = _load_rows(ctx, m)
        path_col = rows["path"].astype(int)
        tr = np.isin(path_col, sp["train"])
        ca = np.isin(path_col, sp["calib"])
        x_all = _feature_matrix(rows)
        y_all = rows["target"]
        fit_rows, held_rows = R.split_fit_rows(int(tr.sum()), seeds, float(CFG["held_fraction"]))
        res = GT.train_stacked_mlps(x_all[tr].astype(np.float32), y_all[tr].reshape(-1, 1).astype(np.float32), fit_rows,
                                    held_rows, seeds=seeds, hidden=list(fit["hidden"]),
                                    learning_rate=float(fit["learning_rate"]), max_steps=int(fit["max_steps"]),
                                    patience=int(fit["patience"]), loss=str(fit["loss"]), device=device,
                                    sync_every=int(fit["sync_every"]), precision=str(fit["precision"]))
        folder = ctx.stage_dir / m
        out_seeds: Dict[str, Any] = {}
        for seed, model in zip(seeds, res["models"]):
            vals = [_np(v) for v in model["state_dict"].values()]
            weights = folder / f"seed{seed}.bin"
            R.write_flat(weights, vals[0], vals[1], vals[2], vals[3])
            net = R.read_flat(weights)
            grid = R.tau_grid(R.mlp_forward(net, x_all[ca]), CFG["tau_quantiles"])
            steps = int(model["steps_run"])
            out_seeds[str(seed)] = {"weights": _rel(ctx, weights), "grid": grid, "best_step": int(model["best_step"]),
                                    "val_loss": float(model["val_loss"]), "steps_run": steps,
                                    "reached_max_steps": steps >= int(fit["max_steps"])}
            print(f"  {m} seed {seed}: {steps} steps (best {model['best_step']}), validation loss "
                  f"{_num(model['val_loss'])}, {len(grid)} calibration taus")
        trained[m] = {"seeds": out_seeds, "device_name": str(res.get("device_name", "")), "train_rows": int(tr.sum())}
    return {"trained": trained}


def body_headroom(ctx: Context) -> Dict[str, Any]:
    """Untimed count on the calibration paths: one oracle per ratio in oracle_ratios (true labels) against the growth rule at
    one reference tau. The gain of an oracle is the share of the growth rule's rebuilt nodes it does not rebuild, counted only
    when its SAH sum is no worse than growth's; the mesh's gain is the best such oracle. Below the config's share on the median
    mesh, the run ends INCOMPLETE: no headroom (the owner decides)."""
    sp = split_ids()
    ids = ",".join(str(p) for p in sp["calib"])
    names = [f"oracle_{i}" for i in range(len(ORACLE_RATIOS))]
    oracle_args: List[str] = []
    for name, ratio in zip(names, ORACLE_RATIOS):
        oracle_args += ["--arm", f"{name}=oracle:{ratio:g}"]
    gains: Dict[str, float] = {}
    best_ratio: Dict[str, float] = {}
    for m in _meshes(ctx):
        folder = ctx.stage_dir / m
        folder.mkdir(parents=True, exist_ok=True)
        prefix = folder / "headroom"
        _run_tool(["--tree", str(ctx.root / ctx.out["trees"][m]["bin"]), "--motion", str(ctx.root / ctx.out["motions"][m]["file"]),
                   "--arm", "baseline=baseline", "--arm", f"growth_ref={GROWTH_REF}", *oracle_args,
                   "--path-ids", ids, "--warmup", "0", "--repeats", "1", "--order-seed", str(int(CFG["order_seed"])),
                   "--max-root-depth", str(MAX_DEPTH), "--allow-battery", "--out", str(prefix)], log=folder / "headroom.log")
        _, urows = read_tool_csv(Path(f"{prefix}_update.csv"))
        tot: Dict[str, Dict[str, float]] = {a: {"nodes": 0.0, "sah": 0.0} for a in ["growth_ref", *names]}
        for r in urows:
            if r["arm"] in tot:
                tot[r["arm"]]["nodes"] += float(r["rebuilt_nodes"])
                tot[r["arm"]]["sah"] += float(r["sah_sum"])
        g = tot["growth_ref"]
        best, pick = 0.0, float("nan")
        for name, ratio in zip(names, ORACLE_RATIOS):
            o = tot[name]
            if g["nodes"] > 0 and o["sah"] <= g["sah"]:
                saving = 100.0 * (1.0 - o["nodes"] / g["nodes"])
                if saving > best:
                    best, pick = saving, ratio
        gains[m] = best
        best_ratio[m] = pick
        print(f"  {m}: best oracle ratio {pick:g} saves {best:.2f} % of the growth rule's rebuilt nodes at SAH no worse")
    median_gain = float(np.median(list(gains.values())))
    if median_gain < float(CFG["headroom_min_pct"]):
        raise Incomplete(f"no headroom: the best oracle saves {median_gain:.2f} % of the growth rule's rebuilt nodes at equal "
                         f"or better SAH (median over the meshes; config {CFG['headroom_min_pct']} %). Recorded for the owner: "
                         "FAIL or a measurement.")
    return {"gains_pct": gains, "best_ratio": best_ratio, "median_gain_pct": median_gain}


def body_calibrate(ctx: Context) -> Dict[str, Any]:
    """Tau by measurement, the same chooser for both arms: the tool replays every tau of each grid on the calibration paths
    (timed, untimed SAH), and choose_tau keeps the fastest one whose SAH sum is at most the baseline's."""
    _power_check(ctx)
    sp = split_ids()
    ids = ",".join(str(p) for p in sp["calib"])
    chosen: Dict[str, Any] = {}
    for m in _meshes(ctx):
        folder = ctx.stage_dir / m
        folder.mkdir(parents=True, exist_ok=True)
        tr = ctx.out["trained"][m]
        grow = [float(v) for v in CFG["growth_grid"]]
        arms = ["--arm", "baseline=baseline"]
        names: Dict[str, Tuple[str, List[float]]] = {}
        for i, tau in enumerate(grow):
            name = f"cal_growth_{i}"
            arms += ["--arm", f"{name}=growth:{tau:.9g}"]
            names[name] = ("growth", [tau])
        for seed in ctx.p["seeds"]:
            info = tr["seeds"][str(seed)]
            weights = ctx.root / info["weights"]
            for j, tau in enumerate(info["grid"]):
                name = f"cal_learned_s{seed}_{j}"
                arms += ["--arm", f"{name}=learned:{weights.as_posix()}:{tau:.9g}"]
                names[name] = (f"learned_s{seed}", [tau])
        prefix = folder / "calibrate"
        _run_tool(["--tau-replay", "--tree", str(ctx.root / ctx.out["trees"][m]["bin"]),
                   "--motion", str(ctx.root / ctx.out["motions"][m]["file"]), *arms, "--path-ids", ids,
                   "--warmup", str(int(CFG["calib_warmup"])), "--repeats", str(int(CFG["calib_repeats"])),
                   "--order-seed", str(int(CFG["order_seed"])), "--max-root-depth", str(MAX_DEPTH), "--out", str(prefix)],
                  log=folder / "calibrate.log")
        trows = read_tool_csv(Path(f"{prefix}_timing.csv"))[1]
        urows = read_tool_csv(Path(f"{prefix}_update.csv"))[1]
        time_sum: Dict[str, float] = {}
        sah_sum: Dict[str, float] = {}
        for r in trows:
            time_sum[r["arm"]] = time_sum.get(r["arm"], 0.0) + float(r["block_ns_median"])
        for r in urows:
            sah_sum[r["arm"]] = sah_sum.get(r["arm"], 0.0) + float(r["sah_sum"])
        base_t, base_s = time_sum["baseline"], sah_sum["baseline"]
        out_m: Dict[str, Any] = {}
        for family in ["growth"] + [f"learned_s{s}" for s in ctx.p["seeds"]]:
            arm_names = sorted([n for n, (fam, _) in names.items() if fam == family],
                               key=lambda n: int(n.rsplit("_", 1)[1]))
            grid_vals = [names[n][1][0] for n in arm_names]
            t_ratio = [time_sum[n] / base_t for n in arm_names]
            s_ratio = [sah_sum[n] / base_s for n in arm_names]
            idx = R.choose_tau(grid_vals, t_ratio, s_ratio)
            if idx is None:
                raise Incomplete(f"BLOCKED: {m} {family}: no tau of the grid keeps the SAH sum at most the baseline's on the "
                                 "calibration paths")
            out_m[family] = {"tau": grid_vals[idx], "time_ratio": t_ratio[idx], "sah_ratio": s_ratio[idx],
                             "grid": grid_vals, "time_ratios": t_ratio, "sah_ratios": s_ratio}
            print(f"  {m} {family}: tau {_num(grid_vals[idx])} (calibration time ratio {_f(t_ratio[idx])}, SAH ratio "
                  f"{_f(s_ratio[idx])})")
        chosen[m] = out_m
    return {"chosen": chosen}


def body_timing(ctx: Context) -> Dict[str, Any]:
    """Every arm on the 16 held-out paths, timed in the same rounds, with the phase pass (--profile). The power plan is read
    before the first mesh and again after the last; a change in between ends INCOMPLETE."""
    before = _power_check(ctx)
    sp = split_ids()
    held = ",".join(str(p) for p in sp["held"])
    name_gpu = gpu_name()
    print(f"  GPU named by nvidia-smi: {name_gpu or 'none'}")
    timed: Dict[str, Any] = {}
    for m in _meshes(ctx):
        folder = ctx.stage_dir / m
        folder.mkdir(parents=True, exist_ok=True)
        ch = ctx.out["chosen"][m]
        tr = ctx.out["trained"][m]
        arms = ["--arm", "baseline=baseline", "--arm", "baseline_b=baseline",
                "--arm", f"growth=growth:{ch['growth']['tau']:.9g}", "--arm", f"growth_b=growth:{ch['growth']['tau']:.9g}"]
        for seed in ctx.p["seeds"]:
            info = tr["seeds"][str(seed)]
            arms += ["--arm", f"learned_seed{seed}=learned:{(ctx.root / info['weights']).as_posix()}:"
                              f"{ch[f'learned_s{seed}']['tau']:.9g}"]
        arms += ["--arm", "always_refit=always_refit", "--arm", f"interval_{INTERVAL}=interval:{INTERVAL}",
                 "--arm", "always_rebuild=always_rebuild", "--arm", f"oracle={ORACLE}"]
        prefix = folder / "run"
        _run_tool(["--tree", str(ctx.root / ctx.out["trees"][m]["bin"]), "--motion", str(ctx.root / ctx.out["motions"][m]["file"]),
                   *arms, "--path-ids", held, "--warmup", str(int(CFG["warmup"])), "--repeats", str(ctx.p["repeats"]),
                   "--order-seed", str(int(CFG["order_seed"])), "--max-root-depth", str(MAX_DEPTH), "--profile",
                   "--out", str(prefix)], log=folder / "tool.log")
        n_arms = len(arms) // 2
        timed_arms = n_arms - 2  # always_rebuild and oracle are replay only
        checks = {"timing": (Path(f"{prefix}_timing.csv"), len(sp["held"]) * timed_arms),
                  "update": (Path(f"{prefix}_update.csv"), len(sp["held"]) * int(CFG["frames"]) * n_arms),
                  "profile": (Path(f"{prefix}_profile.csv"), len(sp["held"]) * timed_arms)}
        for key, (path, want) in checks.items():
            if not path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {path.name}")
            header, rows = read_tool_csv(path)
            problems = header_problems(header, int(CFG["order_seed"]), int(CFG["warmup"]), ctx.p["repeats"],
                                       bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: {path.name} header: " + "; ".join(problems))
            if len(rows) != want:
                raise fc.StepFailed(f"{m}: {path.name} has {len(rows)} rows, expected {want}")
        timed[m] = {"timing": _rel(ctx, checks["timing"][0]), "update": _rel(ctx, checks["update"][0]),
                    "profile": _rel(ctx, checks["profile"][0]), "gpu": name_gpu}
        print(f"  {m}: {timed_arms} timed arms and {n_arms - timed_arms} replay arms on {len(sp['held'])} paths")
    after = power_guard.check(ctx.mode)
    if (bool(after["ok"]), bool(after.get("override")), str(after.get("plan", ""))) != \
            (bool(before["ok"]), bool(before.get("override")), str(before.get("plan", ""))):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timed": timed, "power": {"before": _reading(before), "after": _reading(after)}}


def gap_sentence(a_name: str, a: Dict[str, Any], b_name: str, b: Dict[str, Any]) -> str:
    """The phase with the largest per-frame difference between two arms, and that difference as a percent of b's frame."""
    diffs = {p: a["per_frame_us"][p] - b["per_frame_us"][p] for p in (*PHASES, "rest")}
    top = max(diffs, key=lambda p: abs(diffs[p]))
    gap = 100.0 * diffs[top] / b["total_per_frame_us"] if b["total_per_frame_us"] > 0 else float("nan")
    verb = "slower" if a["total_per_frame_us"] > b["total_per_frame_us"] else "faster"
    return (f"{a_name} is {verb} than {b_name} ({a['total_per_frame_us']:.2f} against {b['total_per_frame_us']:.2f} us per "
            f"frame). The largest per-frame difference is {PHASE_LABELS[top]}: {a['per_frame_us'][top]:.2f} against "
            f"{b['per_frame_us'][top]:.2f} us, {gap:+.0f} % of the {b_name} frame.")


def breakdown_for(ctx: Context, meshes: List[str], arm: str) -> Dict[str, Any]:
    """Per-frame time of each phase of one arm (sums over the tier's meshes and held paths) and the phase shares."""
    sums = {p: 0.0 for p in PHASES}
    total = 0.0
    denom = 0.0
    for m in meshes:
        _, prows = read_tool_csv(ctx.root / ctx.out["timed"][m]["profile"])
        for r in prows:
            if r["arm"] != arm:
                continue
            denom += float(r["k_repeats"]) * int(CFG["frames"])
            total += float(r["total_ns"])
            for p in PHASES:
                sums[p] += float(r[f"{p}_ns"])
    if denom <= 0:
        raise fc.StepFailed(f"no profile rows for {arm}")
    try:
        shares = R.phase_shares(sums, total)
    except ValueError as exc:
        raise fc.StepFailed(f"{arm}: the phase timers do not add up: {exc}") from exc
    per_frame_us = {p: sums[p] / denom / 1e3 for p in PHASES}
    per_frame_us["rest"] = max(total - sum(sums.values()), 0.0) / denom / 1e3
    return {"per_frame_us": per_frame_us, "total_per_frame_us": total / denom / 1e3, "share": shares}


def write_breakdown(ctx: Context, tiers: Dict[str, Any]) -> Dict[str, Any]:
    """breakdown.json: per tier, the learned arm (worst seed) against growth and against the engine rule, phase by phase.
    Written before the score stage can block, so the table exists on failures too."""
    out: Dict[str, Any] = {}
    for t, u in tiers.items():
        worst = str(u["worst_seed"])
        bb = breakdown_for(ctx, u["meshes"], "baseline")
        bg = breakdown_for(ctx, u["meshes"], "growth")
        bl = breakdown_for(ctx, u["meshes"], f"learned_seed{worst}")
        out[t] = {"learned_seed": worst, "baseline": bb, "growth": bg, "learned": bl,
                  "sentence_vs_growth": gap_sentence("the learned arm", bl, "the growth rule", bg),
                  "sentence_vs_baseline": gap_sentence("the learned arm", bl, "the engine rule", bb)}
    (ctx.stage_dir / "breakdown.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    return out


def body_score(ctx: Context) -> Dict[str, Any]:
    """Per tier: guards first, then the pooled A/A controls, the pooled time ratios of the learned arms (all seeds pooled,
    per 118) against the growth rule and the engine rule with joint CIs, the SAH-sum ratios, the reported arms (never gated),
    the unearned check, the phase-timer check and the block-length check. Held paths are the bootstrap units."""
    sp = split_ids()
    held = sp["held"]
    pos = {p: i for i, p in enumerate(held)}
    frames = int(CFG["frames"])
    seeds = [int(s) for s in ctx.p["seeds"]]
    learned = [f"learned_seed{s}" for s in seeds]
    reported_arms = ["always_refit", f"interval_{INTERVAL}"]
    arms_t = ["baseline", "baseline_b", "growth", "growth_b", *learned, *reported_arms]
    arms_all = [*arms_t, "always_rebuild", "oracle"]
    half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
    block_min = float(CFG["block_min_ns"])
    block: Dict[str, Dict[str, np.ndarray]] = {}
    upd: Dict[str, Dict[str, Dict[str, np.ndarray]]] = {}
    guard_reasons: List[str] = []
    timer_problems: List[str] = []
    notes: List[str] = []
    problems: List[str] = []
    per_mesh: Dict[str, Any] = {}
    fields = ("rebuilt_roots", "rebuilt_nodes", "sah_sum", "score_min", "score_max")
    for m in _meshes(ctx):
        _, trows = read_tool_csv(ctx.root / ctx.out["timed"][m]["timing"])
        _, urows = read_tool_csv(ctx.root / ctx.out["timed"][m]["update"])
        _, prows = read_tool_csv(ctx.root / ctx.out["timed"][m]["profile"])
        block[m] = {a: np.zeros(len(held)) for a in arms_t}
        for r in trows:
            p, a = int(r["path"]), r["arm"]
            if p in pos and a in block[m]:
                block[m][a][pos[p]] = float(r["block_ns_median"])
                if float(r["block_ns_median"]) < block_min:
                    # a short block blocks the verdict only for an arm the gate reads; for a reported ablation it is a note
                    (notes if a in reported_arms else problems).append(f"{m} {a} path {p}: the timed block lasts {float(r['block_ns_median']):.0f} ns, under "
                                    f"{block_min:.0f} ns")
        upd[m] = {a: {k: np.zeros((len(held), frames)) for k in fields} for a in arms_all}
        for r in urows:
            p, f, a = int(r["path"]), int(r["frame"]), r["arm"]
            if p in pos and a in upd[m]:
                for k in fields:
                    upd[m][a][k][pos[p], f] = float(r[k])
        for a in block[m]:  # the phase pass against the gated medians: per mesh and arm, summed over the 16 paths
            rows_a = [r for r in prows if r["arm"] == a]
            if not rows_a:
                continue
            named = sum(sum(float(r[f"{p}_ns"]) for p in PHASES) for r in rows_a)
            if a in reported_arms and named == 0.0:
                continue  # the tool writes no phase timers for the two reported ablations (their phase columns are zero)
            gated = float(block[m][a].sum())
            if not R.within_tolerance(named, gated):
                timer_problems.append(f"{m} {a}: phases {named:.0f} ns against gated {gated:.0f} ns over the held paths")
        base, growth = upd[m]["baseline"], upd[m]["growth"]
        guard_reasons += [f"{m}: {x}" for x in R.reference_guard(base["rebuilt_roots"], "the engine rule")]
        guard_reasons += [f"{m}: {x}" for x in R.reference_guard(growth["rebuilt_roots"], "the growth rule")]
        nodes = int(ctx.out["trees"][m]["nodes"])
        for s in seeds:
            guard_reasons += [f"{m} seed {s}: {x}" for x in R.network_guard(upd[m][f"learned_seed{s}"], growth, nodes)]
        sah = {a: float(upd[m][a]["sah_sum"].sum()) for a in arms_all}
        per_mesh[m] = {"tier": _tier_of(ctx, m), "triangles": int(ctx.out["meshes"][m]["triangles"]),
                       "q_growth": {s: sah[f"learned_seed{s}"] / max(sah["growth"], 1e-12) for s in seeds},
                       "q_base": {s: sah[f"learned_seed{s}"] / max(sah["baseline"], 1e-12) for s in seeds},
                       "sah_base": {a: sah[a] / max(sah["baseline"], 1e-12) for a in arms_all},
                       "gpu": ctx.out["timed"][m]["gpu"]}
        for s in seeds:
            info = ctx.out["trained"][m]["seeds"][str(s)]
            if info["reached_max_steps"]:
                problems.append(f"{m} seed {s}: the fit reached max_steps ({info['steps_run']} steps)")
    draws = K.split_bootstrap_draws(len(held), BAR.CI_RESAMPLES, BAR.CI_SEED)
    level = BAR.CI_LEVEL
    tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
    tiers: Dict[str, Any] = {}
    for tier in tier_names:
        meshes = [m for m in _meshes(ctx) if _tier_of(ctx, m) == tier]
        if not meshes:
            continue
        per_seed: Dict[str, Any] = {}
        for s in seeds:
            arm = f"learned_seed{s}"
            per_seed[str(s)] = {
                "vs_growth": P.pooled_median_ci({m: [block[m][arm]] for m in meshes}, {m: block[m]["growth"] for m in meshes},
                                                draws, level),
                "vs_baseline": P.pooled_median_ci({m: [block[m][arm]] for m in meshes},
                                                  {m: block[m]["baseline"] for m in meshes}, draws, level)}
        worst = max(seeds, key=lambda s: float(per_seed[str(s)]["vs_growth"]["median"]))
        # The gate pools the learned arms of all seeds, as idea 118 does; the worst seed is the one reported and broken down.
        gate_g = P.pooled_median_ci({m: [block[m][f"learned_seed{s}"] for s in seeds] for m in meshes},
                                    {m: block[m]["growth"] for m in meshes}, draws, level)
        gate_b = P.pooled_median_ci({m: [block[m][f"learned_seed{s}"] for s in seeds] for m in meshes},
                                    {m: block[m]["baseline"] for m in meshes}, draws, level)
        ctrl_b = P.pooled_control({m: block[m]["baseline_b"] for m in meshes}, {m: block[m]["baseline"] for m in meshes},
                                  draws, level, limit, half)
        ctrl_g = P.pooled_control({m: block[m]["growth_b"] for m in meshes}, {m: block[m]["growth"] for m in meshes},
                                  draws, level, limit, half)
        for name, c in (("engine rule", ctrl_b), ("growth rule", ctrl_g)):
            if c["fails"]:
                problems.append(f"{tier}: A/A control of the {name} failed, median {_f(c['median'])}, half-width "
                                f"{100.0 * c['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, {100.0 * half:.2f} %)")
        q_g = float(np.median([max(per_mesh[m]["q_growth"].values()) for m in meshes]))
        q_b = float(np.median([max(per_mesh[m]["q_base"].values()) for m in meshes]))
        gate_row = {"median_ratio_vs_growth": float(gate_g["median"]), "ci_upper_vs_growth": float(gate_g["ci_upper"]),
                    "ci_upper_vs_baseline": float(gate_b["ci_upper"]), "median_quality_vs_growth": q_g,
                    "median_quality_vs_baseline": q_b}
        reported: Dict[str, Any] = {}
        for arm in [*reported_arms, "growth"]:
            t_b = P.pooled_median_ci({m: [block[m][arm]] for m in meshes}, {m: block[m]["baseline"] for m in meshes}, draws, level)
            reported[arm] = {"time_vs_baseline": float(t_b["median"]), "ci_upper_vs_baseline": float(t_b["ci_upper"]),
                             "quality_vs_baseline": float(np.median([per_mesh[m]["sah_base"][arm] for m in meshes]))}
        unearned = R.unearned_pass(float(gate_b["median"]), q_b,  # the learned arm against the engine rule, as the gate reads it
                                   {a: {"time": v["time_vs_baseline"], "quality": v["quality_vs_baseline"]}
                                    for a, v in reported.items()})
        tiers[tier] = {"meshes": meshes, "gate": gate_row, "worst_seed": worst, "per_seed": per_seed,
                       "control_baseline": ctrl_b, "control_growth": ctrl_g, "reported": reported, "unearned": unearned}
        ctx.metrics[f"median_ratio_vs_growth_{tier}"] = round(gate_row["median_ratio_vs_growth"], 9)
        ctx.metrics[f"ci_upper_vs_growth_{tier}"] = round(gate_row["ci_upper_vs_growth"], 9)
        ctx.metrics[f"ci_upper_vs_baseline_{tier}"] = round(gate_row["ci_upper_vs_baseline"], 9)
        ctx.metrics[f"median_quality_vs_growth_{tier}"] = round(q_g, 9)
        ctx.metrics[f"median_quality_vs_baseline_{tier}"] = round(q_b, 9)
        print(f"  {tier}: {len(meshes)} meshes, learned / growth {_f(gate_row['median_ratio_vs_growth'])} (CI upper "
              f"{_f(gate_row['ci_upper_vs_growth'])}), learned / engine CI upper {_f(gate_row['ci_upper_vs_baseline'])}, "
              f"SAH growth {_f(q_g)}, SAH engine {_f(q_b)}")
    for m in _meshes(ctx):
        want_gpu = str(CFG["renderer_required"])
        gpu = ctx.out["timed"][m]["gpu"]
        if not gpu:
            problems.append(f"{m}: nvidia-smi named no GPU")
        elif want_gpu not in gpu:
            problems.append(f"{m}: the GPU named by nvidia-smi is {gpu!r}, not the {want_gpu}")
    if ctx.mode == "full":
        problems += Z.tier_shortfalls({m: _tier_of(ctx, m) for m in _meshes(ctx)}, _meshes(ctx))
    breakdown = write_breakdown(ctx, tiers)
    out = {"tiers": tiers, "per_mesh": per_mesh, "guard_reasons": guard_reasons, "timer_problems": timer_problems,
           "notes": notes,
           "problems": problems, "held": held}
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    reported_path = ctx.stage_dir / "reported_arms.json"
    reported_path.write_text(json.dumps({t: u["reported"] for t, u in tiers.items()}, indent=1, default=float), encoding="utf-8")
    if guard_reasons:
        raise Incomplete("BLOCKED: degenerate " + "; ".join(guard_reasons))
    # The phase pass feeds the reported breakdown only; the gate text does not name it as a reason for INCOMPLETE.
    # A disagreement above 5 % is written to scores.json (timer_problems) and printed, and the verdict goes on.
    for line in timer_problems:
        print("  note, phase timers against gated time (5 %): " + line)
    if problems:
        raise Incomplete("BLOCKED: " + "; ".join(problems))
    return {"tier_scores": _rel(ctx, path), "breakdown": _rel(ctx, ctx.stage_dir / "breakdown.json"),
            "reported_arms": _rel(ctx, reported_path)}


def body_gpu_infer(ctx: Context) -> Dict[str, Any]:
    """Reported, never gated: one frame's batch of candidate rows (31 at most) through the same network on the GPU (weights
    moved to the GPU once; the input moved in and the answer back out inside each timed call; synchronized around it; warm-up
    excluded) against the tool's scalar CPU inference for one frame, taken from the profile pass."""
    try:
        import torch  # noqa: WPS433  (lazy: only this stage needs torch)
    except ImportError:
        torch = None
    m = _meshes(ctx)[0]
    sp = split_ids()
    seed = int(ctx.p["seeds"][0])
    rows = _load_rows(ctx, m)
    pick = (rows["path"].astype(int) == sp["calib"][0]) & (rows["frame"].astype(int) == 0) & \
           (np.isclose(rows["threshold"], float(CFG["dump_thresholds"][0])))
    x = _feature_matrix(rows[pick]).astype(np.float32)
    net = R.read_flat(ctx.root / ctx.out["trained"][m]["seeds"][str(seed)]["weights"])
    cfg = CFG["gpu_infer"]
    result: Dict[str, Any] = {"mesh": m, "seed": seed, "rows": int(x.shape[0])}
    if torch is None or not torch.cuda.is_available():
        result["gpu"] = {"status": "GPU not available"}
    else:
        dev = torch.device("cuda")
        w1 = torch.as_tensor(net["w1"], dtype=torch.float32, device=dev)
        b1 = torch.as_tensor(net["b1"], dtype=torch.float32, device=dev)
        w2 = torch.as_tensor(net["w2"], dtype=torch.float32, device=dev)
        b2 = float(net["b2"][0])

        def call() -> Any:
            xt = torch.as_tensor(x).to(dev)
            h = torch.relu(xt @ w1.T + b1)
            return (h @ w2 + b2).cpu()

        for _ in range(int(cfg["warmup_calls"])):
            call()
        torch.cuda.synchronize()
        times: List[float] = []
        for _ in range(int(cfg["timed_calls"])):
            torch.cuda.synchronize()
            t0 = time.perf_counter()
            call()
            torch.cuda.synchronize()
            times.append((time.perf_counter() - t0) * 1e6)
        arr = np.asarray(times)
        result["gpu"] = {"status": "ok", "device_name": torch.cuda.get_device_name(0), "calls": int(arr.size),
                         "p50_us": float(np.percentile(arr, 50)), "p95_us": float(np.percentile(arr, 95))}
    _, prows = read_tool_csv(ctx.root / ctx.out["timed"][m]["profile"])
    per_frame = []
    for r in prows:
        if r["arm"] == f"learned_seed{seed}":
            per_frame.append(float(r["inference_ns"]) / (float(r["k_repeats"]) * int(CFG["frames"])))
    cpu_us = float(np.median(per_frame)) / 1e3 if per_frame else float("nan")
    result["cpu_us_per_frame"] = cpu_us
    result["faster_at_this_batch"] = ("GPU" if result["gpu"]["p50_us"] < cpu_us else "CPU") \
        if result["gpu"]["status"] == "ok" else "n/a"
    path = ctx.stage_dir / "gpu_infer.json"
    path.write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    print(f"  one frame ({result['rows']} rows): CPU scalar {_f(cpu_us)} us; GPU {result['gpu']}")
    return {"gpu_infer": _rel(ctx, path)}


def body_summary(ctx: Context) -> Dict[str, Any]:
    scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
    breakdown = json.loads((ctx.root / ctx.out["breakdown"]).read_text(encoding="utf-8"))
    tiers = scores["tiers"]
    rows = [{"unit": t, **u["gate"]} for t, u in tiers.items()]
    result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
    gpu = ctx.out.get("gpu_infer")
    gpu_info = json.loads((ctx.root / gpu).read_text(encoding="utf-8")) if gpu else {}
    lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
             f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
             "| tier | learned / growth (pooled, all seeds) | CI upper | learned / engine CI upper | SAH / growth | SAH / engine | "
             "gate |", "|---|---:|---:|---:|---:|---:|---|"]
    for row in rows:
        lines.append(f"| {row['unit']} | {_f(row['median_ratio_vs_growth'])} | {_f(row['ci_upper_vs_growth'])} | "
                     f"{_f(row['ci_upper_vs_baseline'])} | {_f(row['median_quality_vs_growth'])} | "
                     f"{_f(row['median_quality_vs_baseline'])} | {'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
    lines += ["", "## Time breakdown per frame (profile pass, microseconds; share of the arm's frame)", ""]
    for t, bd in breakdown.items():
        lines += [f"### {t}", "", "| arm | " + " | ".join(PHASE_LABELS[p] for p in (*PHASES, "rest")) + " | total |",
                  "|---|" + "---:|" * (len(PHASES) + 2)]
        for label, key in (("baseline", "baseline"), ("growth", "growth"), (f"learned (seed {bd['learned_seed']})", "learned")):
            d = bd[key]
            cells = [f"{d['per_frame_us'][p]:.2f} us ({100.0 * d['share'][p]:.0f} %)" for p in (*PHASES, "rest")]
            lines.append(f"| {label} | " + " | ".join(cells) + f" | {d['total_per_frame_us']:.2f} us |")
        lines += ["", bd["sentence_vs_growth"], "", bd["sentence_vs_baseline"], ""]
    lines += ["## Reported arms (never gated; time against the engine rule, pooled over the held paths)", "",
              "| tier | arm | time / engine (pooled) | CI upper | SAH / engine (median) |", "|---|---|---:|---:|---:|"]
    for t, u in tiers.items():
        for arm, v in u["reported"].items():
            lines.append(f"| {t} | {arm} | {_f(v['time_vs_baseline'])} | {_f(v['ci_upper_vs_baseline'])} | "
                         f"{_f(v['quality_vs_baseline'])} |")
    unearned = {t: u["unearned"] for t, u in tiers.items() if u["unearned"]}
    if gpu_info:
        g = gpu_info.get("gpu", {})
        lines += ["", "## Inference of the same network, one frame of candidate rows (reported, never gated)", "",
                  f"- rows: {gpu_info.get('rows')}; CPU scalar inference inside the tool (profile pass): "
                  f"{_f(gpu_info.get('cpu_us_per_frame'))} us per frame.",
                  f"- GPU ({g.get('device_name', g.get('status'))}): p50 {_f(g.get('p50_us'))} us, p95 {_f(g.get('p95_us'))} us, "
                  "input in and answer out inside each call.",
                  f"- Faster at this batch size: {gpu_info.get('faster_at_this_batch')}. The gated path stays the CPU "
                  "inference inside the tool.", ""]
    lines += ["", "## What this does not say", "",
              "- The denominators are the growth rule (tau chosen on the calibration paths) and the engine rule.",
              "- Group boxes are cubes of side sqrt(area) around idea 79's centroid; the motion is synthetic (idea 118's).",
              "- Labels come from live trees at three growth thresholds; the network is trained on the GPU and its inference "
              "is the CPU tool's.", f"- Quick runs use one mesh pair, one seed and {CFG['quick_repeats']} timed rounds; never a verdict.", ""]
    report = ctx.stage_dir / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:8]))
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only, never a verdict")
    note = DECLARED + "."
    if result.verdict == "PASS" and unearned:
        note += " [PASS unearned: " + "; ".join(f"{t}: {', '.join(v)}" for t, v in unearned.items()) + "]"
        lines.append("PASS unearned" + note)
        report.write_text("\n".join(lines), encoding="utf-8")
    return ctx.decide_gate(result, report=_rel(ctx, report), note=note)


STAGES = [
    _stage("source", body_source, "the pins and idea 96's and idea 95's recorded outputs, read, not re-run"),
    _stage("tool", body_tool, "idea 184's tool at its pin, then its --self-check"),
    _stage("tree", body_tree, "per mesh: idea 79's group boxes, idea 100's build_tree, the tool's tree file"),
    _stage("motion", body_motion, "per mesh: 32 seeded moving-object paths (idea 118's split_motion_paths)"),
    _stage("dump", body_dump, "per mesh: features and labels (refit SAH against a fresh split) from live trees, three thresholds"),
    _stage("train", body_train, "per mesh and seed: a 7-8-1 MLP on the GPU (gpu_train.py, MSE), its flat weights, its tau grid"),
    _stage("headroom", body_headroom, "untimed: oracles against the growth rule on the calibration paths (no headroom: INCOMPLETE)"),
    _stage("calibrate", body_calibrate, "per mesh: the tau replay of each arm's grid, one chooser for both arms"),
    _stage("timing", body_timing, "per mesh: every arm on the 16 held-out paths, K runs per block, phase pass"),
    _stage("score", body_score, "per tier: guards, A/A controls, pooled ratios with CIs, SAH ratios, reported arms, breakdown"),
    _stage("gpu_infer", body_gpu_infer, "reported: one frame's 31 rows through the network on the GPU and on the CPU tool"),
    _stage("summary", body_summary, "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)"),
]

PARAMS = Params(
    common=dict(config=CFG, config96=F96.CFG, warmup=int(CFG["warmup"]), frames=int(CFG["frames"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["group_pins"])]}),
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=3, seeds=list(CFG["seeds"]),
              repeats=int(CFG["repeats"])),
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=["calibrate", "timing"])

if __name__ == "__main__":
    PIPE.main()
