"""
Idea 201 - a radial basis network as the per-view tree picker over idea 75's joined trees, a variant of idea 188 (188
is not edited). Gate A of idea 188 (plan section 8), unchanged in rule, on FRESH held-out cap views.

Stages: pins, fresh_cap, train, small, export, latency, gpu_infer, score, summary.
Counting is idea 188's tool (copied into idea 188's cpp, built there). The radial basis network trains on CUDA only
(scripts/train_rbf.py). Native pick timing is idea 201's own tool (cpp/src/nosp_x201_rbf_time.cpp).
Plan: .ignore/implementation/plan_201_radial_basis_tree_picker.md

    run_all.bat --quick   three smallest meshes, wiring only; never a verdict (INCOMPLETE)
    run_all.bat           the full flow
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
PLAYGROUND = IDEA.parent
SHARED = PLAYGROUND / "_shared"
SCRIPTS = Path(__file__).resolve().parent
IDEA188_SCRIPTS = PLAYGROUND / "188_root_bvh_network_picker" / "scripts"
for _p in (IDEA188_SCRIPTS, SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402
import picker_core as PC  # noqa: E402  (idea 188, read only)
import native_infer as NI  # noqa: E402  (idea 188, read only)
import train_picker as TP  # noqa: E402  (idea 188, read only)
import rbf_core as RB  # noqa: E402
import train_rbf as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "rbf.json").read_text(encoding="utf-8"))
ORDER = tuple(sorted(CFG["meshes"], key=lambda m: CFG["triangles"][m]))
TOOL188 = REPO / CFG["tool_188"]
TOOL201 = REPO / CFG["tool_201"]
STORED75 = REPO / CFG["stored_75_dir"]
POSES72 = REPO / CFG["upstream_72_dir"]
SCORES75 = REPO / CFG["stored_75_scores"]
RECORD81 = REPO / CFG["record_81_dir"]
CLAIM = CFG["frozen"]["claim_mesh"]
DIRS, SHELLS = PC.DIRS_PER_SHELL, PC.SHELLS
ORIG = DIRS * SHELLS  # 1440 views per mesh
PLANES = 153          # joined trees per view (idea 75)
UNIT_SHELL = PC.UNIT_SHELL
RAYS = int(CFG["rays"])

GATE = ("idea 201, gate A (idea 188's gate A, plan section 8; rule unchanged), on FRESH held-out cap views (new "
        "directions in the cap, not the views idea 188 read twice): on high_depth_complexity, the reference is the "
        "lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner "
        "cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and "
        "lam. Every one of the three seeds of the radial basis network must have pooled cost / pooled default SAH cost "
        "below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions "
        "below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed "
        "must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.")
DECLARED = ("One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap "
            "views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is "
            "measured in native code (CPU) and reported, not gated.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("unit_ok", "==", 1),),
    quantifier_phrase="for every mesh",
    min_units=9,
    model_scored=True,
    baseline=("per mesh, the lowest cap ratio of: idea 75's frozen kNN, the kNN refitted on the same views, and the kNN "
              "fitted on all training rows plus dense; the oracle is reported beside it"),
    notes="one-mesh claim with a no-harm guard; every seed must pass; pick time is reported, not gated",
)

STATE: Dict[str, Any] = {}
_FROZEN: Dict[str, Any] = {}
_CACHE: Dict[str, Dict[str, Any]] = {}
_ASM: Dict[str, Dict[str, Any]] = {}


# -- helpers ------------------------------------------------------------------------------------------------------

def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def active() -> tuple:
    return ORDER if STATE.get("mode") == "full" else ORDER[: int(CFG["quick_meshes"])]


def active_K() -> List[int]:
    return list(CFG["rbf"]["K"]) if STATE.get("mode") == "full" else list(CFG["rbf"]["quick_K"])


def active_seeds() -> List[int]:
    return list(CFG["rbf"]["seeds"]) if STATE.get("mode") == "full" else list(CFG["rbf"]["quick_seeds"])


def mesh_args(mesh: str) -> List[Any]:
    entry = CFG["meshes"][mesh]
    if entry is None:
        return []
    path = REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    if fc.sha256_file(path) != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 differs from the config")
    return ["--mesh", str(path)]


def run_tool(tool: Path, args: List[Any], log: Path) -> None:
    """A native tool as a child process, so a timeout can kill its whole tree (taskkill /T)."""
    if not tool.is_file():
        raise Incomplete(f"{tool.name} is not built: run its cpp\\build_tool.bat first")
    fc._record_binary(str(tool))
    cmd = [str(tool), *[str(a) for a in args]]
    with open(log, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT)
        STATE["proc"] = proc
        try:
            rc = proc.wait()
        finally:
            STATE["proc"] = None
    if rc != 0:
        raise fc.StepFailed(f"{tool.name} exited {rc}; see {log}")


def counting_args(threads: int) -> List[Any]:
    return ["--rays", RAYS, "--bucket", CFG["bucket"], "--bins", CFG["bins"], "--ct", CFG["ct"], "--ci", CFG["ci"],
            "--threads", threads]


def read_csv_column(path: Path, column: str) -> np.ndarray:
    with open(path, newline="", encoding="utf-8") as fh:
        return np.array([float(r[column]) for r in csv.DictReader(fh)], np.float64)


def priced_matrix(joined: np.ndarray, plain: np.ndarray) -> np.ndarray:
    return np.where(np.isfinite(joined), joined, plain[:, None])


def sha_of_array(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def dense188_dir() -> Path:
    value = CFG["inputs_188"]["dense_dir"]
    if not value:
        raise Incomplete("inputs_188.dense_dir is empty: point it at idea 188's dense stage folder")
    path = REPO / value
    if not path.is_dir():
        raise Incomplete(f"idea 188's dense folder is missing: {value}")
    return path


def train188_dir() -> Path:
    value = CFG["inputs_188"]["train_dir"]
    if not value:
        raise Incomplete("inputs_188.train_dir is empty: point it at idea 188's train stage folder")
    path = REPO / value
    if not path.is_dir():
        raise Incomplete(f"idea 188's train folder is missing: {value}")
    return path


def ensure_frozen() -> Dict[str, Any]:
    """Pins first (empty: INCOMPLETE; changed: ERROR; absent: INCOMPLETE), then the frozen modules by path."""
    if _FROZEN:
        return _FROZEN
    empty = sorted(k for k, v in CFG["pins"].items() if not v)
    if empty:
        raise Incomplete(f"{len(empty)} pins are empty (the main session fills them with sha256): first {empty[0]}")

    def digest_of(rel: str) -> Optional[str]:
        path = REPO / rel
        return fc.sha256_file(path) if path.is_file() else None

    missing, bad = PC.pin_status(CFG["pins"], digest_of)
    if bad:
        raise fc.StepFailed("pinned files changed: " + "; ".join(bad))
    if missing:
        raise Incomplete("pinned files not present: " + "; ".join(missing))
    for p in (PLAYGROUND / "56_classifier_vs_sah" / "scripts", PLAYGROUND / "69_classifier_onion_cache" / "scripts",
              PLAYGROUND / "75_root_split_bvh_index" / "scripts", PLAYGROUND / "76_fair_knn_lookup" / "scripts",
              PLAYGROUND / "73_direction_distance_table" / "scripts"):
        if str(p) not in sys.path:
            sys.path.append(str(p))
    import bar_core as BAR  # noqa: E402  (idea 73, read only)
    import knn_core as KNN  # noqa: E402  (idea 76, read only)
    import root_core as R  # noqa: E402  (idea 75, read only)
    _FROZEN.update(R=R, KNN=KNN, BAR=BAR)
    return _FROZEN


def bundle(mesh: str) -> Dict[str, Any]:
    """Idea 72's dataset through idea 73's loader, and idea 75's stored joined trees. Read only."""
    if mesh in _CACHE:
        return _CACHE[mesh]
    BAR = ensure_frozen()["BAR"]
    data = BAR.load_mesh(mesh)
    z = np.load(STORED75 / mesh / "joined.npz")
    joined = np.asarray(z["joined"], np.float64)
    plain = np.asarray(z["plain"], np.float64)
    if joined.shape != (ORIG, PLANES) or plain.shape != (ORIG,):
        raise fc.StepFailed(f"{mesh}: stored joined {joined.shape}, plain {plain.shape}")
    fit, inner = BAR.inner_cap_rows(data)
    b = {"data": data, "joined": joined, "plain": plain, "sah": np.asarray(data.sah, np.float64),
         "cap": np.asarray(data.cap_rows, np.int64), "train": np.asarray(data.train_rows, np.int64),
         "fit": np.asarray(fit, np.int64), "inner": np.asarray(inner, np.int64)}
    _CACHE[mesh] = b
    return b


def assemble(mesh: str) -> Dict[str, Any]:
    """All rows of one mesh: idea 72's 1440 original views, idea 188's 1440 dense views (read from 188's dense.npz),
    and this idea's fresh cap views. fit = train minus inner cap, plus dense; inner = idea 188's inner cap; cap =
    idea 73's cap rows (never in fit or inner, checked); fresh = the new rows. Keys follow idea 188."""
    if mesh in _ASM:
        return _ASM[mesh]
    b = bundle(mesh)
    data = b["data"]
    dn = np.load(h188(dense188_dir() / mesh / "dense.npz"))
    fr = np.load(REPO / STATE["out"]["fresh_cap"]["fresh"][mesh])
    n0 = ORIG
    nd = int(len(dn["sah"]))
    nf = int(len(fr["sah"]))
    joined_train = np.vstack([b["joined"], dn["joined"]])
    keep = PC.keep_planes(joined_train)
    joined = np.vstack([joined_train, fr["joined"]])
    plain = np.concatenate([b["plain"], dn["plain"], fr["plain"]])
    sah = np.concatenate([b["sah"], dn["sah"], fr["sah"]])
    key_dir = np.vstack([np.asarray(data.key_direction, np.float64), dn["key_direction"], fr["key_direction"]])
    key_lr = np.concatenate([np.asarray(data.key_log_radius, np.float64), dn["key_log_radius"], fr["key_log_radius"]])
    shell = np.concatenate([np.asarray(data.shell_id, np.int64), dn["shell_id"].astype(np.int64),
                            fr["shell_id"].astype(np.int64)])
    dir_id = np.concatenate([np.asarray(data.direction_id, np.int64), dn["direction_id"].astype(np.int64),
                             fr["direction_id"].astype(np.int64)])
    dense_rows = np.arange(n0, n0 + nd, dtype=np.int64)
    fresh_rows = np.arange(n0 + nd, n0 + nd + nf, dtype=np.int64)
    fit = np.concatenate([b["fit"], dense_rows])
    fit_all = np.concatenate([b["train"], dense_rows])
    PC.check_no_leak(fit, b["inner"], b["cap"])
    if set(fresh_rows.tolist()) & (set(fit.tolist()) | set(b["inner"].tolist()) | set(b["cap"].tolist())):
        raise fc.StepFailed(f"{mesh}: fresh rows overlap the fit, inner or cap rows")
    priced = priced_matrix(joined, plain)
    targets = PC.targets(joined, sah, keep)
    A = {"b": b, "data": data, "joined": joined, "plain": plain, "sah": sah, "priced": priced, "key_direction": key_dir,
         "key_log_radius": key_lr, "shell_id": shell, "direction_id": dir_id, "keep": keep, "targets": targets,
         "fit": fit, "fit_all": fit_all, "inner": b["inner"], "cap": b["cap"], "fresh": fresh_rows, "n0": n0,
         "nd": nd, "nf": nf}
    _ASM[mesh] = A
    return A


def save_layers(path: Path, layers: List[Any], keep: np.ndarray) -> None:
    arrays = {"keep": np.asarray(keep, np.int64)}
    for i, (w, b) in enumerate(layers):
        arrays[f"W{i}"] = np.asarray(w, np.float32)
        arrays[f"b{i}"] = np.asarray(b, np.float32)
    np.savez(path, **arrays)


def load_layers(path: Path) -> tuple:
    z = np.load(path)
    n = sum(1 for k in z.files if k.startswith("W"))
    return [(z[f"W{i}"], z[f"b{i}"]) for i in range(n)], z["keep"]


def gpu_device(GT: Any) -> Dict[str, Any]:
    try:
        device = GT.resolve_device("cuda")
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: no CUDA; network training refuses the CPU (owner rule): {exc}") from exc
    if device.get("device") != "cuda" or device.get("cpu_fallback"):
        raise Incomplete(f"BLOCKED: CPU network training is not allowed; device record {device}")
    return device


def h188(path: Path) -> Path:
    """Every file read from idea 188's output must be listed in pins (no unpinned read)."""
    rel = _rel(path)
    if rel not in CFG["pins"]:
        raise fc.StepFailed(f"{rel} is read from idea 188's output but is not in pins")
    return path


def chosen188() -> Dict[str, Any]:
    sel = json.loads(h188(train188_dir() / "selection.json").read_text(encoding="utf-8"))
    return next(c for c in CFG["mlp188"]["configs"] if c["name"] == sel["chosen"])


def tune_refit(KNN: Any, view: Any, A: Dict[str, Any], grid: Dict[str, Any]) -> Dict[str, Any]:
    """k, beta and lam chosen on the inner cap, fitted on the fit rows. Idea 75's rule, as idea 188 applies it."""
    table = []
    for bi, beta in enumerate(grid["beta"]):
        for k in sorted(int(v) for v in grid["k"]):
            for lam in sorted(float(v) for v in grid["lam"]):
                picks = np.asarray(KNN.fit_predict(view, A["fit"], A["inner"], A["priced"], k, beta, lam), np.int64)
                cost = A["priced"][A["inner"], picks]
                pooled = float(cost.sum() / A["sah"][A["inner"]].sum())
                table.append((pooled, k, lam, bi, beta))
    best = min(table, key=lambda r: (r[0], r[1], r[2], r[3]))
    return {"k": best[1], "beta": best[4], "lam": best[2], "inner_pooled": best[0], "grid_size": len(table)}


def gpu_pick(torch: Any, tp: Dict[str, Any], x: Any) -> Any:
    """Radial basis pick on the GPU: the same formula as rbf_core.blend, then argmin over the kept planes."""
    dot = x[:, :3] @ tp["dirs"].t()
    chord = torch.sqrt(torch.clamp(2.0 - 2.0 * dot, min=1e-12))
    ang = 2.0 * torch.asin(torch.clamp(chord * 0.5, max=1.0))
    lw = -((ang / tp["wa"]) ** 2) - (((x[:, 3:4] - tp["logr"]) / tp["wr"]) ** 2)
    y = torch.softmax(lw, dim=1) @ tp["cost"]
    return tp["plane"][torch.argmin(y, dim=1)]


# -- stage bodies -------------------------------------------------------------------------------------------------

def body_pins() -> Dict[str, Any]:
    ensure_frozen()
    return {"pins": len(CFG["pins"]), "tool_188_built": TOOL188.is_file(), "tool_201_built": TOOL201.is_file()}


def body_fresh_cap() -> Dict[str, Any]:
    """Fresh held-out cap views per mesh (idea 72's poses for the rig shells), counted by idea 188's tool."""
    R = ensure_frozen()["R"]
    out = STATE["dir"]
    fcfg = CFG["fresh"]
    threads = max(1, os.cpu_count() or 1)
    files: Dict[str, str] = {}
    summary: Dict[str, Any] = {}
    for mesh in active():
        b = bundle(mesh)
        data = b["data"]
        folder = out / mesh
        folder.mkdir(parents=True, exist_ok=True)
        poses = PC.read_poses(POSES72 / mesh / "poses.csv")
        if len(poses["fovy"]) != ORIG:
            raise fc.StepFailed(f"{mesh}: idea 72 poses has {len(poses['fovy'])} rows, expected {ORIG}")
        dn = np.load(h188(dense188_dir() / mesh / "dense.npz"))
        key_dir = np.asarray(data.key_direction, np.float64)
        cap_dirs = PC.unit_rows(key_dir[b["cap"]])
        train_dirs = PC.unit_rows(key_dir[b["train"]])
        cap_y = float(fcfg["cap_unit_y"])
        if not (cap_dirs[:, 1] > cap_y).all():
            raise fc.StepFailed(f"{mesh}: an old cap direction has unit y at most {cap_y}")
        if not (train_dirs[:, 1] <= cap_y).all():
            raise fc.StepFailed(f"{mesh}: a training direction has unit y above {cap_y}")
        dense_dirs = PC.unit_rows(dn["key_direction"])
        known = np.vstack([train_dirs, dense_dirs])
        guard = float(PC.min_angle_deg(train_dirs, cap_dirs).min())
        new = RB.split_fresh_cap_directions(int(fcfg["directions"]), cap_dirs, known, guard,
                                            float(fcfg["min_gap_deg"]), int(fcfg["seed"]),
                                            cap_unit_y=float(fcfg["cap_unit_y"]), max_tries=int(fcfg["max_tries"]))
        try:
            leak = RB.check_fresh_leak(new, known, cap_dirs, guard, float(fcfg["min_gap_deg"]))
        except ValueError as exc:
            raise fc.StepFailed(f"{mesh}: {exc}") from exc
        dv = PC.dense_views(new, poses, DIRS, SHELLS, UNIT_SHELL)
        fresh_check = PC.min_angle_deg(dv["key_direction"], known).min()
        if float(fresh_check) < guard - 1e-9:
            raise fc.StepFailed(f"{mesh}: a fresh view is {float(fresh_check):.4f} degrees from training or dense views")
        nf = len(dv["fovy"])
        PC.write_poses(folder / "fresh_poses.csv", {k: dv[k] for k in ("eye", "target", "up", "fovy", "radius")},
                       f"fresh cap views for {mesh} (idea 201; not idea 188's cap views)")
        run_tool(TOOL188, ["--poses", folder / "fresh_poses.csv", "--out", folder / "x201", *mesh_args(mesh),
                           *counting_args(threads), "--sah"], folder / "fresh.log")
        fcost = R.joined_matrix(R.read_costs_bin(folder / "x201_costs.bin", nf))
        fplain = R.read_plain_csv(folder / "x201_plain.csv", nf)
        fsah = read_csv_column(folder / "x201_sah.csv", "sah_composite")
        np.savez(folder / "fresh.npz", joined=fcost, plain=fplain, sah=fsah, key_direction=dv["key_direction"],
                 key_log_radius=dv["key_log_radius"], shell_id=dv["shell_id"], direction_id=dv["direction_id"])
        files[mesh] = _rel(folder / "fresh.npz")
        summary[mesh] = {"fresh_directions": int(len(new)), "fresh_views": int(nf), "guard_deg": guard,
                         **{k: float(v) for k, v in leak.items()}}
        print(f"  {mesh}: {nf} fresh cap views counted; guard {guard:.2f} degrees; closest fresh-to-known "
              f"{leak['closest_known_deg']:.2f} degrees", flush=True)
    return {"dir": _rel(out), "fresh": files, "summary": summary}


def body_train() -> Dict[str, Any]:
    ensure_frozen()
    try:
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete("torch is not installed in the flow interpreter; nothing to train") from exc
    import gpu_train as GT  # noqa: E402  (_shared, read only)
    device = gpu_device(GT)
    out = STATE["dir"]
    rb = CFG["rbf"]
    Ks, seeds = active_K(), active_seeds()
    rows: List[Dict[str, Any]] = []
    prov: List[Dict[str, Any]] = []
    capped: Dict[str, int] = {}
    for mesh in active():
        A = assemble(mesh)
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        X4 = PC.features(A["key_direction"], A["key_log_radius"], "dir_logr")
        capped[mesh] = 0
        for K in Ks:
            for seed in seeds:
                init = TR.train_init_centres(X4[A["fit"]], A["targets"][A["fit"]], K, seed)
                res = TR.train_rbf_models(X4, A["targets"], A["fit"], A["inner"], init, seed=seed,
                                          max_steps=int(rb["max_steps"]), patience=int(rb["patience"]),
                                          lr=float(rb["lr"]), batch=int(rb["batch"]), device=device,
                                          eval_every=int(rb["eval_every"]))
                prm = res["params"]
                inner_picks = RB.pick(prm, X4[A["inner"]], A["keep"])
                inner_ratio = PC.pooled_ratio(A["joined"][A["inner"], inner_picks], A["sah"][A["inner"]])
                tag = f"K{K}_s{seed}"
                mp = mdir / f"model_{tag}.npz"
                RB.save_model(mp, prm, A["keep"])
                reached = bool(res["reached_max_steps"])
                capped[mesh] += int(reached)
                rows.append({"mesh": mesh, "K": K, "seed": seed, "inner_ratio": inner_ratio,
                             "best_step": res["best_step"], "steps_run": res["steps_run"],
                             "reached_max_steps": reached, "val_mse": res["val_mse"], "seconds": res["seconds"]})
                prov.append({"mesh": mesh, "K": K, "seed": seed, "model": _rel(mp),
                             "model_sha256": fc.sha256_file(mp), "train_sha256": sha_of_array(A["fit"]),
                             "eval_sha256": sha_of_array(A["inner"])})
                cap_note = " (REACHED THE STEP CAP)" if reached else ""
                print(f"  {mesh} {tag}: inner ratio {inner_ratio:.5f}, best step {res['best_step']}, "
                      f"{res['seconds']:.1f} s on {res['device_name']}{cap_note}", flush=True)
    means = {K: float(np.mean([r["inner_ratio"] for r in rows if r["K"] == K])) for K in Ks}
    chosen_K = min(Ks, key=lambda K: (means[K], K))
    # Fresh picks only for the chosen K: reloaded from the saved models.
    for mesh in active():
        A = assemble(mesh)
        X4 = PC.features(A["key_direction"], A["key_log_radius"], "dir_logr")
        picks_mesh: Dict[str, np.ndarray] = {}
        for seed in seeds:
            tag = f"K{chosen_K}_s{seed}"
            prm, keep = RB.load_model(out / mesh / f"model_{tag}.npz")
            picks_mesh[tag] = RB.pick(prm, X4[A["fresh"]], A["keep"])
        np.savez(out / f"picks_{mesh}.npz", **picks_mesh)
    sel = {"chosen_K": chosen_K, "mean_inner_ratio_by_K": means, "rows": rows,
           "device": {k: device[k] for k in ("device", "device_name", "torch_build")}, "precision": "fp32",
           "selection_rule": "lowest mean inner-cap pooled ratio over meshes and seeds; ties to the smaller K"}
    sel_path = out / "selection.json"
    sel_path.write_text(json.dumps(sel, indent=1, default=float), encoding="utf-8")
    return {"dir": _rel(out), "selection": _rel(sel_path), "chosen_K": chosen_K, "seeds": seeds,
            "device": sel["device"], "prediction_provenance": [p for p in prov if p["K"] == chosen_K],
            "capped_fits": capped}


def body_small() -> Dict[str, Any]:
    F = ensure_frozen()
    KNN, R = F["KNN"], F["R"]
    out = STATE["dir"]
    grid = CFG["knn_grid"]
    cfg188 = chosen188()
    result: Dict[str, Any] = {}
    for mesh in active():
        A = assemble(mesh)
        b, data, n0 = A["b"], A["data"], A["n0"]
        view = SimpleNamespace(key_direction=A["key_direction"], key_log_radius=A["key_log_radius"],
                               shell_id=A["shell_id"], sah=A["sah"])
        # Frozen kNN of idea 75: parameters tuned on the original rows as idea 188's parity does; parity checked.
        priced_orig = A["priced"][:n0]
        p75 = KNN.tune(data, priced_orig, grid)
        cap_picks = np.asarray(KNN.fit_predict(data, data.train_rows, data.cap_rows, priced_orig, p75["k"],
                                               p75["beta"], p75["lam"]), np.int64)
        ratio75 = PC.pooled_ratio(R.pick_cost(b["joined"], b["plain"], b["cap"], cap_picks), b["sah"][b["cap"]])
        if mesh == CLAIM and abs(ratio75 - CFG["frozen"]["knn75_ratio"]) > CFG["frozen"]["tolerance"]:
            raise fc.StepFailed(f"{mesh}: recomputed idea 75 kNN {ratio75!r} differs from the frozen value")
        knn75 = np.asarray(KNN.fit_predict(view, data.train_rows, A["fresh"], A["priced"], p75["k"], p75["beta"],
                                           p75["lam"]), np.int64)
        refit = tune_refit(KNN, view, A, grid)
        knn_refit = np.asarray(KNN.fit_predict(view, A["fit"], A["fresh"], A["priced"], refit["k"], refit["beta"],
                                               refit["lam"]), np.int64)
        knn_all = np.asarray(KNN.fit_predict(view, A["fit_all"], A["fresh"], A["priced"], refit["k"], refit["beta"],
                                             refit["lam"]), np.int64)
        X188 = PC.features(A["key_direction"], A["key_log_radius"], cfg188["features"])
        lin = TP.train_linear(X188, A["targets"], A["fit"], float(CFG["linear"]["ridge"]))
        linear = PC.argmin_pick(PC.mlp_forward(lin, X188[A["fresh"]]), A["keep"])
        seed188 = int(CFG["mlp188"]["seeds"][0])
        layers, keep188 = load_layers(h188(train188_dir() / mesh / f"model_{cfg188['name']}_{seed188}.npz"))
        if not np.array_equal(np.asarray(keep188, np.int64), np.asarray(A["keep"], np.int64)):
            raise fc.StepFailed(f"{mesh}: idea 188's kept planes differ from the rows used here")
        mlp188 = PC.argmin_pick(PC.mlp_forward(layers, X188[A["fresh"]]), keep188)
        np.savez(out / f"picks_{mesh}.npz", knn75=knn75, knn_refit=knn_refit, knn_refit_all=knn_all, linear=linear,
                 mlp188=mlp188)
        save_layers(out / f"linear_{mesh}.npz", lin, A["keep"])
        p75_out = {k: v for k, v in p75.items() if k != "table"}
        (out / f"knn_{mesh}.json").write_text(json.dumps({"refit": refit, "frozen75": p75_out, "cap_ratio_75": ratio75},
                                                         indent=1, default=float), encoding="utf-8")
        result[mesh] = {"knn75": p75_out, "knn_refit": refit, "cap_ratio_75": ratio75}
        print(f"  {mesh}: frozen kNN 75 k={p75['k']} beta={p75['beta']} lam={p75['lam']}; refit k={refit['k']} "
              f"beta={refit['beta']} lam={refit['lam']}; cap ratio 75 {ratio75:.6f}", flush=True)
    return {"dir": _rel(out), "result": result, "feature_kind": cfg188["features"], "mlp188_config": cfg188["name"]}


def body_export() -> Dict[str, Any]:
    ensure_frozen()
    out = STATE["dir"]
    K = STATE["out"]["train"]["chosen_K"]
    seed0 = active_seeds()[0]
    train_dir = REPO / STATE["out"]["train"]["dir"]
    small_dir = REPO / STATE["out"]["small"]["dir"]
    exported: Dict[str, Any] = {}
    for mesh in active():
        A = assemble(mesh)
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        X4 = PC.features(A["key_direction"], A["key_log_radius"], "dir_logr")
        fr = A["fresh"]
        NI.write_queries(mdir / "queries.bin", X4[fr], A["shell_id"][fr], A["direction_id"][fr] * SHELLS + A["shell_id"][fr],
                         A["key_direction"][fr], A["key_log_radius"][fr])
        tag = f"K{K}_s{seed0}"
        prm, keep = RB.load_model(train_dir / mesh / f"model_{tag}.npz")
        RB.write_rbf(mdir / "rbf.bin", prm, keep)
        picks = RB.pick(prm, X4[fr], keep)
        if not np.array_equal(np.load(train_dir / f"picks_{mesh}.npz")[tag], picks):
            raise fc.StepFailed(f"{mesh}: exported RBF picks differ from the trained network's picks")
        RB.write_pick_csv(mdir / "expect_rbf.csv", picks)
        params = json.loads((small_dir / f"knn_{mesh}.json").read_text(encoding="utf-8"))["refit"]
        fit = A["fit"]
        keys4 = np.column_stack([A["key_direction"], A["key_log_radius"]])[fit]
        ratio = A["priced"][fit] / A["sah"][fit][:, None]
        cbar = A["priced"][fit].sum(axis=0) / A["sah"][fit].sum()
        same = params["beta"] == "same_shell"
        NI.write_knn(mdir / "knn.bin", keys4, A["shell_id"][fit], ratio, cbar, int(params["k"]),
                     1.0 if same else float(params["beta"]), float(params["lam"]), same)
        exported[mesh] = {"dir": _rel(mdir), "rbf_bytes": int((mdir / "rbf.bin").stat().st_size),
                          "knn_table_bytes": int((mdir / "knn.bin").stat().st_size)}
        print(f"  {mesh}: exported queries, RBF model ({K} centres), refit kNN table", flush=True)
    return {"dir": _rel(out), "export": exported, "seed": seed0, "K": K}


def body_latency() -> Dict[str, Any]:
    ensure_frozen()
    out = STATE["dir"]
    exp = STATE["out"]["export"]["export"]
    rep = str(CFG["latency_repeat"])
    arms_out: Dict[str, Any] = {}
    for mesh in active():
        ed = REPO / exp[mesh]["dir"]
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        pref = mdir / "rbf"
        run_tool(TOOL201, ["--model", ed / "rbf.bin", "--queries", ed / "queries.bin", "--expect",
                           ed / "expect_rbf.csv", "--out", pref, "--repeat", rep, "--top-m", str(CFG["top_m"])],
                 mdir / "rbf.log")
        lat = NI.read_latency_csv(Path(f"{pref}_latency.csv"))
        native = NI.read_picks_csv(Path(f"{pref}_picks.csv"))
        np.savez(mdir / "native_picks.npz", rbf_full=native["rbf_full"], rbf_top8=native["rbf_top8"])
        agree_top8 = NI.agreement(native["rbf_top8"], native["rbf_full"])
        expected = np.loadtxt(ed / "expect_rbf.csv", delimiter=",", skiprows=1, dtype=np.int64)[:, 1]
        A = assemble(mesh)
        fr = A["fresh"]
        R = ensure_frozen()["R"]
        agree_full = NI.agreement(native["rbf_full"], expected)
        # Planes with identical cost columns (the same split of the mesh) tie; float32 and float64 then pick different
        # indices of the same cost. Agreement is therefore taken on the counted cost of the pick, per view.
        c_native = np.asarray(R.pick_cost(A["joined"], A["plain"], fr, native["rbf_full"]), np.float64)
        c_python = np.asarray(R.pick_cost(A["joined"], A["plain"], fr, expected), np.float64)
        agree_index = agree_full
        agree_full = float(np.mean(np.isclose(c_native, c_python, rtol=1e-9, atol=0.0)))
        r_native = PC.pooled_ratio(R.pick_cost(A["joined"], A["plain"], fr, native["rbf_full"]), A["sah"][fr])
        r_python = PC.pooled_ratio(R.pick_cost(A["joined"], A["plain"], fr, expected), A["sah"][fr])
        if agree_full < float(CFG["agreement_min"]) or abs(r_native - r_python) > float(CFG["native_ratio_tolerance"]):
            raise fc.StepFailed(f"{mesh}: native picks agree on cost {agree_full:.4f}, on index {agree_index:.4f} (minimum {CFG['agreement_min']}); "
                                f"ratio native {r_native:.6f} vs Python {r_python:.6f}")
        knn_lat: Optional[Dict[str, Any]] = None
        knn_src = ""
        try:
            kpref = mdir / "knn"
            run_tool(TOOL188, ["--latency", "--queries", ed / "queries.bin", "--knn", ed / "knn.bin", "--out", kpref,
                               "--repeat", rep], mdir / "knn.log")
            kl = NI.read_latency_csv(Path(f"{kpref}_latency.csv"))
            knn_lat = {"knn": kl["knn"], "features4": kl.get("features4")}
            knn_src = "measured here, by idea 188's native tool on these queries"
        except fc.StepFailed as exc:
            knn_src = f"not measured here: idea 188's tool refused these queries ({exc})"
            rec = CFG["recorded_188_knn_latency_csv"]
            if rec and (REPO / rec).is_file():
                kl = NI.read_latency_csv(REPO / rec)
                knn_lat = {"knn": kl["knn"], "features4": kl.get("features4")}
                knn_src = f"recorded, from idea 188's latency file {rec}"
        info = {"rbf": lat, "agreement_top8_vs_full": agree_top8, "agreement_full_vs_python": agree_full,
                "ratio_native_full": r_native, "ratio_python_full": r_python, "knn": knn_lat, "knn_source": knn_src}
        (mdir / "latency.json").write_text(json.dumps(info, indent=1, default=float), encoding="utf-8")
        arms_out[mesh] = {"file": _rel(mdir / "latency.json"), "agreement_top8_vs_full": agree_top8,
                          "knn_source": knn_src}
        print(f"  {mesh}: rbf_full p50 {lat['rbf_full']['p50_us']:.3f} us; rbf_top8 agreement {agree_top8:.4f}; "
              f"knn: {knn_src}", flush=True)
    return {"dir": _rel(out), "latency": arms_out}


def body_gpu_infer() -> Dict[str, Any]:
    """Reported, never gated. Batch-1 forward on CUDA (input to the GPU, answer back, synchronized) and one batched
    forward of all fresh views. A missing CUDA is recorded, not an error."""
    out = STATE["dir"]
    target = out / "gpu_infer.json"
    try:
        import torch
    except ImportError:
        target.write_text(json.dumps({"gpu_available": False, "note": "GPU not available (torch not installed)"}),
                          encoding="utf-8")
        return {"file": _rel(target), "gpu_available": False}
    if not torch.cuda.is_available():
        target.write_text(json.dumps({"gpu_available": False, "note": "GPU not available"}), encoding="utf-8")
        return {"file": _rel(target), "gpu_available": False}
    dev = torch.device("cuda")
    K = STATE["out"]["train"]["chosen_K"]
    seed0 = active_seeds()[0]
    train_dir = REPO / STATE["out"]["train"]["dir"]
    res: Dict[str, Any] = {"gpu_available": True, "device_name": torch.cuda.get_device_name(0),
                           "torch": torch.__version__, "precision": "fp32", "meshes": {}}
    warm, batch_passes = 20, 5
    for mesh in active():
        A = assemble(mesh)
        prm, keep = RB.load_model(train_dir / mesh / f"model_K{K}_s{seed0}.npz")
        X = PC.features(A["key_direction"], A["key_log_radius"], "dir_logr")[A["fresh"]]
        tp = {"dirs": torch.as_tensor(prm["dirs"], device=dev), "logr": torch.as_tensor(prm["logr"], device=dev),
              "wa": torch.as_tensor(prm["wa"], device=dev), "wr": torch.as_tensor(prm["wr"], device=dev),
              "cost": torch.as_tensor(prm["cost"], device=dev), "plane": torch.as_tensor(keep, device=dev)}
        cpu_picks = RB.pick(prm, X, keep)
        times, gpu_picks = [], []
        for i in range(len(X)):
            torch.cuda.synchronize()
            t0 = time.perf_counter()
            x1 = torch.as_tensor(X[i:i + 1], device=dev)
            pk = int(gpu_pick(torch, tp, x1)[0].item())
            torch.cuda.synchronize()
            t1 = time.perf_counter()
            if i >= warm:
                times.append((t1 - t0) * 1e6)
            gpu_picks.append(pk)
        Xg = torch.as_tensor(X, device=dev)
        torch.cuda.synchronize()
        batch_times, picks_b = [], None
        for _ in range(batch_passes):
            t0 = time.perf_counter()
            picks_b = gpu_pick(torch, tp, Xg).cpu().numpy()
            torch.cuda.synchronize()
            batch_times.append((time.perf_counter() - t0) * 1e6 / len(X))
        t_arr = np.asarray(times)
        res["meshes"][mesh] = {"batch1_p50_us": float(np.percentile(t_arr, 50)),
                               "batch1_p95_us": float(np.percentile(t_arr, 95)),
                               "batched_us_per_view": float(np.median(batch_times)),
                               "agreement_with_cpu": float(np.mean(np.asarray(gpu_picks) == cpu_picks)),
                               "batched_agreement_with_cpu": float(np.mean(picks_b == cpu_picks)),
                               "views": int(len(X))}
        print(f"  {mesh}: GPU batch 1 p50 {res['meshes'][mesh]['batch1_p50_us']:.1f} us; batched "
              f"{res['meshes'][mesh]['batched_us_per_view']:.2f} us per view", flush=True)
    target.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return {"file": _rel(target), "gpu_available": True}


def body_score() -> Dict[str, Any]:
    R = ensure_frozen()["R"]
    out = STATE["dir"]
    K = STATE["out"]["train"]["chosen_K"]
    seeds = active_seeds()
    gate = CFG["gate"]
    boot = CFG["bootstrap"]
    rows_out: Dict[str, Any] = {}
    for mesh in active():
        A = assemble(mesh)
        fr = A["fresh"]
        joined, plain = A["joined"], A["plain"]
        sah = A["sah"][fr]
        oracle_cost = R.oracle_cost(joined, plain, fr)
        sm = np.load(REPO / STATE["out"]["small"]["dir"] / f"picks_{mesh}.npz")
        tr = np.load(REPO / STATE["out"]["train"]["dir"] / f"picks_{mesh}.npz")
        native = np.load(REPO / STATE["out"]["latency"]["dir"] / mesh / "native_picks.npz")
        lat = json.loads((REPO / STATE["out"]["latency"]["latency"][mesh]["file"]).read_text(encoding="utf-8"))
        cost = {"knn75": R.pick_cost(joined, plain, fr, sm["knn75"]),
                "knn_refit": R.pick_cost(joined, plain, fr, sm["knn_refit"]),
                "knn_refit_all": R.pick_cost(joined, plain, fr, sm["knn_refit_all"]),
                "linear": R.pick_cost(joined, plain, fr, sm["linear"]),
                "mlp188": R.pick_cost(joined, plain, fr, sm["mlp188"]),
                "rbf_top8": R.pick_cost(joined, plain, fr, native["rbf_top8"])}
        for s in seeds:
            cost[f"rbf_seed{s}"] = R.pick_cost(joined, plain, fr, tr[f"K{K}_s{s}"])
        ratios = {k: PC.pooled_ratio(v, sah) for k, v in cost.items()}
        ratios["oracle"] = PC.pooled_ratio(oracle_cost, sah)
        ratios["plain"] = PC.pooled_ratio(plain[fr], sah)
        ref_name = min(("knn75", "knn_refit", "knn_refit_all"), key=lambda k: ratios[k])
        ref_cost, ref_ratio = cost[ref_name], ratios[ref_name]
        dir_index, n_dirs = PC.split_by_direction(A["direction_id"][fr])
        counts = PC.split_paired_draws(n_dirs, int(boot["resamples"]), int(boot["seed"]))
        per_seed: Dict[str, Any] = {}
        all_ok = True
        upper_max, gap_min_seen = -float("inf"), float("inf")
        for s in seeds:
            cost_s = cost[f"rbf_seed{s}"]
            ratio_s = ratios[f"rbf_seed{s}"]
            diff = PC.paired_ratio_difference(cost_s, ref_cost, sah, dir_index, counts, float(boot["level"]))
            if mesh == CLAIM:
                row = PC.claim_high_depth(ratio_s, ref_ratio, ratios["oracle"], diff["upper"], float(gate["gap_closed_min"]))
                upper_max = max(upper_max, diff["upper"])
                gap_min_seen = min(gap_min_seen, row["gap_closed"])
            else:
                row = PC.no_harm(ratio_s, ref_ratio, float(gate["no_harm_max"]))
            per_seed[str(s)] = {"ratio": ratio_s, "diff_vs_reference": diff, "row": row, "ok": bool(row["ok"])}
            all_ok = all_ok and bool(row["ok"])
        worst = max(seeds, key=lambda s: ratios[f"rbf_seed{s}"])
        rows_out[mesh] = {"ratios_vs_sah": ratios, "reference": ref_name, "reference_ratio": ref_ratio,
                          "worst_seed": int(worst), "picker_worst_ratio": ratios[f"rbf_seed{worst}"],
                          "per_seed": per_seed, "unit_ok": bool(all_ok),
                          "claim_upper_max": upper_max if mesh == CLAIM else None,
                          "claim_gap_closed_min": gap_min_seen if mesh == CLAIM else None,
                          "latency": lat["rbf"], "knn_latency": lat["knn"], "knn_source": lat["knn_source"],
                          "agreement_top8_vs_full": lat["agreement_top8_vs_full"],
                          "counted_cost_per_view": {k: float(np.mean(v)) for k, v in cost.items()},
                          "counted_sah_per_view": float(np.mean(sah)),
                          "fresh_views": int(len(fr)), "fresh_directions": int(n_dirs), "K": int(K)}
        print(f"  {mesh}: reference {ref_name} {ref_ratio:.5f}; worst seed {worst} "
              f"{ratios[f'rbf_seed{worst}']:.5f}; unit_ok {all_ok}", flush=True)
    path = out / "scores.json"
    path.write_text(json.dumps(rows_out, indent=1, default=float), encoding="utf-8")
    return {"file": _rel(path)}


def traversal_estimate_us(mesh: str) -> Optional[float]:
    """Per-view traversal time of the default SAH tree, from idea 81's record: its measured SAH ns per ray times this
    flow's rays per view. Only for the meshes idea 81 recorded; None for the others. An estimate, not a timing here."""
    path = RECORD81 / "04_score" / "scores.json"
    if not path.is_file():
        return None
    rec = json.loads(path.read_text(encoding="utf-8"))
    if mesh not in rec or "sah_ns_per_ray" not in rec[mesh]:
        return None
    return float(rec[mesh]["sah_ns_per_ray"]) * RAYS * RAYS / 1000.0


def body_summary() -> Dict[str, Any]:
    ctx: Context = STATE["ctx"]
    out = STATE["out"]
    scores = json.loads((REPO / out["score"]["file"]).read_text(encoding="utf-8"))
    gpu = json.loads((REPO / out["gpu_infer"]["file"]).read_text(encoding="utf-8"))
    exp = out["export"]["export"]
    names = list(scores)
    rows = [{"unit": m, "unit_ok": 1.0 if scores[m]["unit_ok"] else 0.0} for m in names]
    result = GATE_SPEC.evaluate(rows, expected=9) if STATE["mode"] == "full" else None
    breakdown: Dict[str, Any] = {"per_mesh": {}, "capped_fits": out["train"]["capped_fits"],
                                 "chosen_K": out["train"]["chosen_K"],
                                 "traversal_estimate": "idea 81's sah_ns_per_ray x 64 x 64 rays; only meshes in 81's record"}
    lines = [f"# {IDEA.name} - summary ({STATE['mode']} run)", "", f"gate: {GATE}", "", DECLARED, "",
             f"Chosen K (inner cap only): {out['train']['chosen_K']}. Capped fits (reported only): "
             f"{out['train']['capped_fits']}.", "",
             "## Pick time and model size per mesh (native CPU, batch 1; p50 us)", "",
             "The radial basis pick is timed as one unit (feature build, blend, argmin); its parts are not timed "
             "separately. The kNN is idea 188's native tool on the same queries, or recorded, as stated.", "",
             "| mesh | arm | pick p50 us | pick p95 us | counted cost per view | ratio vs SAH | model bytes | "
             "share of traversal estimate |",
             "|---|---|---:|---:|---:|---:|---:|---|"]
    for m in names:
        s = scores[m]
        est = traversal_estimate_us(m)
        worst = str(s["worst_seed"])
        lat = s["latency"]
        rbf_bytes = exp[m]["rbf_bytes"]
        knn_bytes = exp[m]["knn_table_bytes"]
        arm_rows = [
            ("rbf_full", lat["rbf_full"]["p50_us"], lat["rbf_full"]["p95_us"], s["picker_worst_ratio"],
             s["counted_cost_per_view"][f"rbf_seed{worst}"], rbf_bytes),
            ("rbf_top8", lat["rbf_top8"]["p50_us"], lat["rbf_top8"]["p95_us"], s["ratios_vs_sah"]["rbf_top8"],
             s["counted_cost_per_view"]["rbf_top8"], rbf_bytes),
        ]
        if s["knn_latency"] is not None:
            feat4 = s["knn_latency"].get("features4") or {"p50_us": 0.0, "p95_us": 0.0}
            arm_rows.append(("knn_refit (feature build + lookup; " + s["knn_source"] + ")",
                             s["knn_latency"]["knn"]["p50_us"] + feat4["p50_us"],
                             s["knn_latency"]["knn"]["p95_us"] + feat4["p95_us"], s["ratios_vs_sah"]["knn_refit"],
                             s["counted_cost_per_view"]["knn_refit"], knn_bytes))
        per_arm = {}
        for arm, p50, p95, ratio, cpv, nbytes in arm_rows:
            share = PC.time_share(p50, est) if est else None
            share_txt = f"{share:.4f}" if share is not None else "no timed traversal on record"
            per_arm[arm] = {"p50_us": p50, "p95_us": p95, "share_of_traversal_est": share, "bytes": nbytes}
            lines.append(f"| {m} | {arm} | {p50:.3f} | {p95:.3f} | {cpv:.1f} | {ratio:.5f} | {nbytes} | {share_txt} |")
        gap = (s["reference_ratio"] - s["picker_worst_ratio"]) * 100.0
        which = PC.decider(gap, per_arm["rbf_full"]["share_of_traversal_est"])
        breakdown["per_mesh"][m] = {"arms": per_arm, "gap_points_picker_vs_reference": gap, "decides": which,
                                    "agreement_top8_vs_full": s["agreement_top8_vs_full"]}
        lines += ["", f"- {PC.decider_sentence(m, which)} Top-8 shortcut agrees with the full blend on "
                      f"{s['agreement_top8_vs_full']:.4f} of views."]
    lines += ["", "## GPU inference (reported, never gated)", ""]
    if gpu.get("gpu_available"):
        lines += ["| mesh | GPU batch 1 p50 us | GPU batch 1 p95 us | GPU batched us per view | CPU native rbf_full p50 us | "
                  "faster at batch 1 |", "|---|---:|---:|---:|---:|---|"]
        for m, g in gpu["meshes"].items():
            cpu = scores[m]["latency"]["rbf_full"]["p50_us"]
            faster = "CPU native" if cpu < g["batch1_p50_us"] else "GPU"
            lines.append(f"| {m} | {g['batch1_p50_us']:.1f} | {g['batch1_p95_us']:.1f} | {g['batched_us_per_view']:.2f} | "
                         f"{cpu:.3f} | {faster} |")
    else:
        lines.append(f"- {gpu.get('note', 'GPU not available')}")
    lines += ["", "## Gate", ""]
    if result is not None:
        lines.append(f"Decision: {result.verdict}. {DECLARED}")
    else:
        lines.append("Quick run: wiring only, never a verdict.")
    report = ctx.stage_dir / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    (ctx.stage_dir / "breakdown.json").write_text(json.dumps(breakdown, indent=1, default=float), encoding="utf-8")
    print("\n".join(lines))
    if STATE["mode"] != "full":
        raise Incomplete("quick run: three meshes, wiring only, never a verdict")
    return ctx.decide_gate(result, report=_rel(report), note=DECLARED)


# -- wrappers: timeouts that kill the child tree, and the per-stage output shape ----------------------------------

def kill_tree(proc: Any) -> None:
    if proc is not None and proc.poll() is None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)


def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # handed back unchanged
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        kill_tree(STATE.get("proc"))
        raise Incomplete(f"stage {name} passed its {timeout_s:.0f} s timeout; INCOMPLETE, never PASS")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(dir=ctx.stage_dir, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics, ctx=ctx, proc=None)
        out = run_timed(name, body, float(CFG["stage_limits"][name]["timeout_s"]))
        out.setdefault("dir", _rel(ctx.stage_dir))
        top = {k: out.pop(k) for k in ("_decision", "prediction_provenance") if k in out}
        return {name: out, **top}
    return Stage(name, fn, doc)


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(mode="full"),
    quick=dict(mode="quick"),
)

STAGES = [
    _stage("pins", body_pins, "sha256 of every imported and stored file; empty pins are INCOMPLETE"),
    _stage("fresh_cap", body_fresh_cap, "fresh held-out cap directions (unit y > 0.7), leak-checked, counted by 188's tool"),
    _stage("train", body_train, "radial basis networks on CUDA only; K grid x 3 seeds; K chosen on the inner cap"),
    _stage("small", body_small, "frozen kNN 75 (parity checked), kNN refitted (two arms), linear and 188's stored network on fresh views"),
    _stage("export", body_export, "queries, RBF model, kNN table for the native tools; picks checked against training"),
    _stage("latency", body_latency, "native CPU pick timing: RBF full and top-8 (idea 201's tool), kNN by idea 188's tool"),
    _stage("gpu_infer", body_gpu_infer, "reported only: CUDA forward at batch 1 and batched; GPU not available is recorded"),
    _stage("score", body_score, "arms, reference kNN, every seed, paired bootstrap over whole directions, gate rows"),
    _stage("summary", body_summary, "breakdown, gate_summary.md and the gate decision (GateSpec)"),
]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
