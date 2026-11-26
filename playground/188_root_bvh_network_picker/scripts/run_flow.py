"""
Idea 188 - a learned picker over idea 75's joined trees, against idea 75's kNN, two kNNs refitted on the same views,
the oracle and plain bvh-index, on the held-out cap (cap_holdout). Gate A of plan section 8 (owner's choice 2026-11-25).

Stages: pins, parity, precheck, dense, train, small, export, latency, gpu_infer, score, summary.
Counting is idea 75's (copied as cpp/src/nosp_x188_pick.cpp). The MLP trains on CUDA only, through gpu_train.py.
Plan: .ignore/implementation/plan_188_root_bvh_network_picker.md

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
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402
import picker_core as PC  # noqa: E402
import native_infer as NI  # noqa: E402
import train_picker as TP  # noqa: E402
import precheck as PRE  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "picker.json").read_text(encoding="utf-8"))
ORDER = tuple(sorted(CFG["meshes"], key=lambda m: CFG["triangles"][m]))
TOOL = REPO / "build-variants" / "x188" / "bin" / "nosp_x188_pick.exe"
STORED75 = REPO / CFG["stored_75_dir"]
POSES72 = REPO / CFG["upstream_72_dir"]
SCORES75 = REPO / CFG["stored_75_scores"]
RECORD81 = REPO / CFG["record_81_dir"]
CLAIM = CFG["frozen"]["claim_mesh"]
DIRS, SHELLS = PC.DIRS_PER_SHELL, PC.SHELLS
ORIG = DIRS * SHELLS  # 1440 views per mesh
PLANES = 153
RAYS = int(CFG["rays"])
SEED_NAMES = None  # filled from the config when needed

GATE = ("idea 188, gate A (plan section 8; the owner's choice of 2026-11-25): on high_depth_complexity, cap_holdout, the "
        "reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train "
        "minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, "
        "beta and lam. Every one of the three seeds of the learned picker must have pooled cost / pooled default SAH "
        "cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole "
        "directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes "
        "every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.")
DECLARED = ("One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight. Counted cost only "
            "for the gate; traversal is not timed. Inference is timed in native code (CPU) and reported, not gated.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("unit_ok", "==", 1),),
    quantifier_phrase="for every mesh",
    min_units=9,
    model_scored=True,
    baseline=("per mesh, the lowest cap ratio of: idea 75's frozen kNN, the kNN refitted on the same views, and the kNN "
              "fitted on all training rows plus dense; the oracle is reported beside it"),
    notes="one-mesh claim with a no-harm guard; every seed must pass; inference and traversal costs are reported, not gated",
)

STATE: Dict[str, Any] = {}
_FROZEN: Dict[str, Any] = {}
_CACHE: Dict[str, Dict[str, Any]] = {}


# -- helpers --------------------------------------------------------------------------------------------------

def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def active() -> tuple:
    return ORDER if STATE.get("mode") == "full" else ORDER[: int(CFG["quick_meshes"])]


def active_configs() -> List[Dict[str, Any]]:
    mlp = CFG["mlp"]
    if STATE.get("mode") == "full":
        return list(mlp["configs"])
    return [c for c in mlp["configs"] if c["name"] in mlp["quick_configs"]]


def active_seeds() -> List[int]:
    mlp = CFG["mlp"]
    return list(mlp["seeds"]) if STATE.get("mode") == "full" else list(mlp["quick_seeds"])


def ensure_frozen() -> Dict[str, Any]:
    """Pins first (changed: ERROR; absent: INCOMPLETE), then the frozen modules by path. The pins include the two
    modules bar_core imports, so they are checked before that import."""
    if _FROZEN:
        return _FROZEN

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
    import bar_core as BAR  # noqa: E402  (idea 73, read only; imports 56 and 69 by name)
    import knn_core as KNN  # noqa: E402  (idea 76, read only)
    import root_core as R  # noqa: E402  (idea 75, read only)
    _FROZEN.update(R=R, KNN=KNN, BAR=BAR)
    return _FROZEN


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


def run_tool(args: List[Any], log: Path) -> None:
    """The counting tool as a child process, so a timeout can kill its whole tree (taskkill /T)."""
    if not TOOL.is_file():
        raise Incomplete("the tool is not built: run cpp\\build_tool.bat first (build-variants\\x188)")
    fc._record_binary(str(TOOL))
    cmd = [str(TOOL), *[str(a) for a in args]]
    with open(log, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT)
        STATE["proc"] = proc
        try:
            rc = proc.wait()
        finally:
            STATE["proc"] = None
    if rc != 0:
        raise fc.StepFailed(f"{TOOL.name} exited {rc}; see {log}")


def counting_args(threads: int) -> List[Any]:
    return ["--rays", RAYS, "--bucket", CFG["bucket"], "--bins", CFG["bins"], "--ct", CFG["ct"], "--ci", CFG["ci"],
            "--threads", threads]


def read_csv_column(path: Path, column: str) -> np.ndarray:
    with open(path, newline="", encoding="utf-8") as fh:
        return np.array([float(r[column]) for r in csv.DictReader(fh)], np.float64)


def priced_matrix(joined: np.ndarray, plain: np.ndarray) -> np.ndarray:
    return np.where(np.isfinite(joined), joined, plain[:, None])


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


def combined(mesh: str) -> Dict[str, Any]:
    """Original 1440 views plus this mesh's dense views. The cap is never in fit or inner (checked)."""
    b = bundle(mesh)
    data = b["data"]
    dn = np.load(REPO / STATE["out"]["dense"]["dense"][mesh])
    n0 = ORIG
    dense_rows = n0 + np.arange(len(dn["sah"]), dtype=np.int64)
    joined = np.vstack([b["joined"], dn["joined"]])
    plain = np.concatenate([b["plain"], dn["plain"]])
    sah = np.concatenate([b["sah"], dn["sah"]])
    keep = PC.keep_planes(joined)
    fit = np.concatenate([b["fit"], dense_rows])
    PC.check_no_leak(fit, b["inner"], b["cap"])
    return {"joined": joined, "plain": plain, "sah": sah, "priced": priced_matrix(joined, plain),
            "key_direction": np.vstack([np.asarray(data.key_direction, np.float64), dn["key_direction"]]),
            "key_log_radius": np.concatenate([np.asarray(data.key_log_radius, np.float64), dn["key_log_radius"]]),
            "shell_id": np.concatenate([np.asarray(data.shell_id, np.int64), dn["shell_id"].astype(np.int64)]),
            "direction_id": np.concatenate([np.asarray(data.direction_id, np.int64),
                                            dn["direction_id"].astype(np.int64)]),
            "keep": keep, "targets": PC.targets(joined, sah, keep),
            "fit": fit, "fit_all": np.concatenate([b["train"], dense_rows]),
            "inner": b["inner"], "cap": b["cap"]}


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


def chosen_config() -> Dict[str, Any]:
    sel = json.loads((REPO / STATE["out"]["train"]["selection"]).read_text(encoding="utf-8"))
    return next(c for c in CFG["mlp"]["configs"] if c["name"] == sel["chosen"])


def tune_refit(KNN: Any, view: Any, A: Dict[str, Any], grid: Dict[str, Any]) -> Dict[str, Any]:
    """k, beta and lam chosen on the inner cap, fitted on the fit rows (train minus inner, plus dense). Idea 75's rule."""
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


def sha_of_array(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


# -- stage bodies ----------------------------------------------------------------------------------------------

def body_pins() -> Dict[str, Any]:
    ensure_frozen()
    return {"pins": len(CFG["pins"]), "tool_built": TOOL.is_file()}


def body_parity() -> Dict[str, Any]:
    F = ensure_frozen()
    R, KNN = F["R"], F["KNN"]
    out = STATE["dir"]
    stored = json.loads(SCORES75.read_text(encoding="utf-8"))
    rows: Dict[str, Any] = {}
    for mesh in active():
        b = bundle(mesh)
        data = b["data"]
        priced = priced_matrix(b["joined"], b["plain"])
        params = KNN.tune(data, priced, CFG["knn_grid"])
        picks = np.asarray(KNN.fit_predict(data, data.train_rows, data.cap_rows, priced, params["k"], params["beta"],
                                           params["lam"]), np.int64)
        static = R.static_best_root(b["joined"], b["plain"], data.train_rows)
        arms = R.arm_report(b["joined"], b["plain"], b["sah"], b["cap"], picks, static)
        knn_ratio = float(arms["ratio_vs_sah"]["gated-knn"])
        oracle_ratio = float(arms["ratio_vs_sah"]["oracle-joined"])
        want = float(stored[mesh]["arms"]["ratio_vs_sah"]["gated-knn"])
        if abs(knn_ratio - want) > CFG["frozen"]["tolerance"]:
            raise fc.StepFailed(f"{mesh}: recomputed idea 75 kNN {knn_ratio!r} differs from the stored {want!r}")
        if mesh == CLAIM:
            for got, frozen in ((knn_ratio, CFG["frozen"]["knn75_ratio"]), (oracle_ratio, CFG["frozen"]["oracle_ratio"])):
                if abs(got - frozen) > CFG["frozen"]["tolerance"]:
                    raise fc.StepFailed(f"{mesh}: {got!r} differs from the frozen {frozen}")
        np.savez(out / f"{mesh}.npz", knn75=picks)
        rows[mesh] = {"knn75_ratio_vs_sah": knn_ratio, "oracle_ratio_vs_sah": oracle_ratio,
                      "k_beta_lam": [params["k"], params["beta"], params["lam"]]}
        print(f"  {mesh}: kNN 75 {knn_ratio:.6f}, oracle {oracle_ratio:.6f} (stored {want:.6f})", flush=True)
    return {"dir": _rel(out), "parity": rows}


def body_precheck() -> Dict[str, Any]:
    res = PRE.run_precheck(SCORES75, float(CFG["room_threshold_pct"]))
    path = STATE["dir"] / "precheck.json"
    path.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return {"file": _rel(path), "queued": res["queued_meshes"]}


def body_dense() -> Dict[str, Any]:
    F = ensure_frozen()
    R = F["R"]
    out = STATE["dir"]
    if not TOOL.is_file():
        raise Incomplete("the tool is not built: run cpp\\build_tool.bat first (build-variants\\x188)")
    threads = max(1, os.cpu_count() or 1)
    run_tool(["--self-check", "--bucket", CFG["bucket"], "--bins", CFG["bins"]], out / "self_check.log")
    dense_files: Dict[str, str] = {}
    summary: Dict[str, Any] = {}
    dense_cfg = CFG["dense"]
    for mesh in active():
        b = bundle(mesh)
        folder = out / mesh
        (folder / "orig").mkdir(parents=True, exist_ok=True)
        (folder / "dense").mkdir(parents=True, exist_ok=True)
        poses_path = POSES72 / mesh / "poses.csv"
        poses = PC.read_poses(poses_path)
        if len(poses["fovy"]) != ORIG:
            raise fc.StepFailed(f"{mesh}: idea 72 poses has {len(poses['fovy'])} rows, expected {ORIG}")
        # The tool traces the cap views here only, to prove its counts equal idea 75's stored costs (exit 2 if not).
        run_tool(["--poses", poses_path, "--out", folder / "orig" / "x188", *mesh_args(mesh), *counting_args(threads),
                  "--sah", "--reference-costs", STORED75 / mesh / "x75_costs.bin"], folder / "orig.log")
        sah_t = read_csv_column(folder / "orig" / "x188_sah.csv", "sah_composite")
        if not np.allclose(sah_t, b["sah"], rtol=float(dense_cfg["sah_rel_tolerance"]), atol=0.0):
            raise fc.StepFailed(f"{mesh}: the tool's default SAH differs from the dataset's sahCost; the dense views "
                                "would not carry the stored cost. The SAH settings must be fixed before any verdict.")
        plain_t = read_csv_column(folder / "orig" / "x188_plain.csv", "plain_composite")
        if not np.allclose(plain_t, b["plain"], rtol=1e-9, atol=0.0):
            raise fc.StepFailed(f"{mesh}: the tool's plain bvh-index differs from 75's stored plain")
        # The guard's angle is per mesh: the closest original training direction to any cap direction.
        data = b["data"]
        cap_dirs = PC.unit_rows(np.asarray(data.key_direction, np.float64)[b["cap"]])
        train_dirs = PC.unit_rows(np.asarray(data.key_direction, np.float64)[b["train"]])
        min_cap = float(PC.min_angle_deg(train_dirs, cap_dirs).min())
        dirs_all = PC.unit_rows(poses["eye"][:DIRS] - poses["target"][:DIRS])
        new = PC.split_dense_directions(int(dense_cfg["directions"]), cap_dirs, dirs_all, min_cap,
                                        float(dense_cfg["min_gap_deg"]), int(dense_cfg["seed"]),
                                        max_unit_y=float(dense_cfg["max_unit_y"]))
        dv = PC.dense_views(new, poses, DIRS, SHELLS, int(dense_cfg["unit_shell"]))
        cap_rows = b["cap"]
        cap_poses = {k: poses[k][cap_rows] for k in ("eye", "target", "up", "fovy", "radius")}
        PC.write_poses(folder / "cap_poses.csv", cap_poses, f"cap rows of idea 72 for {mesh}")
        PC.write_poses(folder / "dense_poses.csv", {k: dv[k] for k in ("eye", "target", "up", "fovy", "radius")},
                       f"dense views of idea 188 for {mesh}; nearest stored direction")
        closest = float(PC.min_angle_deg(dv["key_direction"], cap_dirs).min())
        if closest < min_cap - 1e-9:
            raise fc.StepFailed(f"{mesh}: a dense view is {closest:.4f} degrees from the cap, below {min_cap:.4f}")
        run_tool(["--poses", folder / "dense_poses.csv", "--out", folder / "dense" / "x188",
                  "--cap-poses", folder / "cap_poses.csv", "--min-cap-angle-deg", repr(min_cap),
                  "--sah", *mesh_args(mesh), *counting_args(threads)], folder / "dense.log")
        nd = len(dv["fovy"])
        dcost = R.joined_matrix(R.read_costs_bin(folder / "dense" / "x188_costs.bin", nd))
        dplain = R.read_plain_csv(folder / "dense" / "x188_plain.csv", nd)
        dsah = read_csv_column(folder / "dense" / "x188_sah.csv", "sah_composite")
        np.savez(folder / "dense.npz", joined=dcost, plain=dplain, sah=dsah, key_direction=dv["key_direction"],
                 key_log_radius=dv["key_log_radius"], shell_id=dv["shell_id"], direction_id=dv["direction_id"])
        dense_files[mesh] = _rel(folder / "dense.npz")
        summary[mesh] = {"dense_directions": int(new.shape[0]), "dense_views": int(nd),
                         "min_train_to_cap_deg": min_cap, "closest_dense_to_cap_deg": closest}
        print(f"  {mesh}: {nd} dense views counted; guard {min_cap:.2f} degrees", flush=True)
    return {"dir": _rel(out), "dense": dense_files, "summary": summary}


def body_train() -> Dict[str, Any]:
    ensure_frozen()
    try:
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete("torch is not installed in the flow interpreter; nothing to train") from exc
    import gpu_train as GT  # noqa: E402  (_shared, read only)
    device = gpu_device(GT)
    out = STATE["dir"]
    mlp = CFG["mlp"]
    cfgs, seeds = active_configs(), active_seeds()
    rows: List[Dict[str, Any]] = []
    paths: Dict[str, Dict[str, Any]] = {}
    capped: Dict[str, int] = {}  # fits that ran to the step cap, per mesh (reported only; never gates)
    for mesh in active():
        A = combined(mesh)
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        capped[mesh] = 0
        picks_mesh: Dict[str, np.ndarray] = {}
        for cfg in cfgs:
            X = PC.features(A["key_direction"], A["key_log_radius"], cfg["features"])
            res = TP.train_mlp_models(GT, X, A["targets"], A["fit"], A["inner"], seeds=seeds, hidden=mlp["hidden"],
                                      learning_rate=cfg["learning_rate"], max_steps=mlp["max_steps"],
                                      patience=mlp["patience"], device=device)
            per_net = res["seconds"] / max(1, len(res["models"]))
            for m in res["models"]:
                tag = f"{cfg['name']}_{m['seed']}"
                inner_picks = PC.argmin_pick(PC.mlp_forward(m["layers"], X[A["inner"]]), A["keep"])
                inner_ratio = PC.pooled_ratio(A["joined"][A["inner"], inner_picks], A["sah"][A["inner"]])
                picks_mesh[tag] = PC.argmin_pick(PC.mlp_forward(m["layers"], X[A["cap"]]), A["keep"])
                model_path = mdir / f"model_{tag}.npz"
                save_layers(model_path, m["layers"], A["keep"])
                paths[f"{mesh}|{tag}"] = {"mesh": mesh, "config": cfg["name"], "seed": int(m["seed"]),
                                          "model": _rel(model_path), "fit_sha256": sha_of_array(A["fit"]),
                                          "inner_sha256": sha_of_array(A["inner"])}
                reached = bool(m["reached_max_steps"])
                capped[mesh] += int(reached)
                rows.append({"mesh": mesh, "config": cfg["name"], "seed": m["seed"], "inner_ratio": inner_ratio,
                             "best_step": m["best_step"], "steps_run": m["steps_run"],
                             "reached_max_steps": reached, "seconds_per_network": per_net})
                cap_note = " (REACHED THE STEP CAP)" if reached else ""
                print(f"  {mesh} {tag}: inner ratio {inner_ratio:.5f}, best step {m['best_step']}, "
                      f"{per_net:.2f} s on {res['device']}{cap_note}", flush=True)
        np.savez(out / f"picks_{mesh}.npz", **picks_mesh)
    chosen = choose_config(rows, cfgs)
    provenance = []
    for key, rec in paths.items():
        if rec["config"] != chosen:
            continue
        model_sha = fc.sha256_file(REPO / rec["model"])
        provenance.append({"mesh": rec["mesh"], "config": chosen, "seed": rec["seed"], "model_sha256": model_sha,
                           "train_sha256": rec["fit_sha256"], "eval_sha256": rec["inner_sha256"],
                           "model": rec["model"]})
    sel = {"chosen": chosen, "rows": rows, "device": {k: device[k] for k in ("device", "device_name", "torch_build")},
           "precision": "fp32", "selection_rule": "lowest mean inner-cap pooled ratio over meshes and seeds; ties to "
                                                   "the first config"}
    sel_path = out / "selection.json"
    sel_path.write_text(json.dumps(sel, indent=1, default=float), encoding="utf-8")
    return {"dir": _rel(out), "selection": _rel(sel_path), "chosen": chosen, "seeds": seeds,
            "device": sel["device"], "prediction_provenance": provenance, "capped_fits": capped}


def choose_config(rows: List[Dict[str, Any]], cfgs: List[Dict[str, Any]]) -> str:
    best_name, best = cfgs[0]["name"], float("inf")
    for cfg in cfgs:
        vals = [r["inner_ratio"] for r in rows if r["config"] == cfg["name"]]
        mean = float(np.mean(vals)) if vals else float("inf")
        if mean < best:
            best, best_name = mean, cfg["name"]
    return best_name


def body_small() -> Dict[str, Any]:
    F = ensure_frozen()
    KNN = F["KNN"]
    cfg = chosen_config()
    out = STATE["dir"]
    grid = CFG["knn_grid"]
    result: Dict[str, Any] = {}
    for mesh in active():
        A = combined(mesh)
        view = SimpleNamespace(key_direction=A["key_direction"], key_log_radius=A["key_log_radius"],
                               shell_id=A["shell_id"], sah=A["sah"])
        params = tune_refit(KNN, view, A, grid)
        k, beta, lam = params["k"], params["beta"], params["lam"]
        knn_cap = np.asarray(KNN.fit_predict(view, A["fit"], A["cap"], A["priced"], k, beta, lam), np.int64)
        knn_all_cap = np.asarray(KNN.fit_predict(view, A["fit_all"], A["cap"], A["priced"], k, beta, lam), np.int64)
        X = PC.features(A["key_direction"], A["key_log_radius"], cfg["features"])
        lin = TP.train_linear(X, A["targets"], A["fit"], float(CFG["linear"]["ridge"]))
        arrays = {"knn_refit": knn_cap, "knn_refit_all": knn_all_cap,
                  "linear": PC.argmin_pick(PC.mlp_forward(lin, X[A["cap"]]), A["keep"])}
        bst = TP.train_boosted(X, A["targets"], A["fit"], int(CFG["boosted"]["max_iter"]))
        if bst is not None:
            arrays["boosted"] = PC.argmin_pick(TP.predict_boosted(bst, X[A["cap"]]), A["keep"])
        np.savez(out / f"picks_{mesh}.npz", **arrays)
        save_layers(out / f"linear_{mesh}.npz", lin, A["keep"])
        (out / f"knn_{mesh}.json").write_text(json.dumps(params, indent=1, default=float), encoding="utf-8")
        result[mesh] = {"knn_refit": params, "boosted": bst is not None}
        print(f"  {mesh}: refit kNN k={k} beta={beta} lam={lam}; boosted "
              f"{'fitted' if bst is not None else 'not run (no scikit-learn)'}", flush=True)
    return {"dir": _rel(out), "result": result, "feature_kind": cfg["features"]}


def body_export() -> Dict[str, Any]:
    ensure_frozen()
    cfg = chosen_config()
    seed0 = active_seeds()[0]
    out = STATE["dir"]
    train_dir = REPO / STATE["out"]["train"]["dir"]
    small_dir = REPO / STATE["out"]["small"]["dir"]
    exported: Dict[str, Any] = {}
    for mesh in active():
        A = combined(mesh)
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        X_all = PC.features(A["key_direction"][:ORIG], A["key_log_radius"][:ORIG], cfg["features"])
        cap = A["cap"]
        shell = A["shell_id"][cap]
        dirs_id = A["direction_id"][cap]
        NI.write_queries(mdir / "queries.bin", X_all[cap], shell, dirs_id * SHELLS + shell,
                         A["key_direction"][cap], A["key_log_radius"][cap])
        params = json.loads((small_dir / f"knn_{mesh}.json").read_text(encoding="utf-8"))
        same = params["beta"] == "same_shell"
        fit = A["fit"]
        keys4 = np.column_stack([A["key_direction"], A["key_log_radius"]])[fit]
        ratio = A["priced"][fit] / A["sah"][fit][:, None]
        cbar = A["priced"][fit].sum(axis=0) / A["sah"][fit].sum()
        NI.write_knn(mdir / "knn.bin", keys4, A["shell_id"][fit], ratio, cbar, int(params["k"]),
                     1.0 if same else float(params["beta"]), float(params["lam"]), same)
        layers, keep = load_layers(train_dir / mesh / f"model_{cfg['name']}_{seed0}.npz")
        NI.write_mlp(mdir / "mlp.bin", layers, keep)
        lin_layers, lin_keep = load_layers(small_dir / f"linear_{mesh}.npz")
        NI.write_mlp(mdir / "linear.bin", lin_layers, lin_keep)
        pick_all = PC.argmin_pick(PC.mlp_forward(layers, X_all), keep)
        grid = NI.table_from_view_picks(pick_all, DIRS, SHELLS)
        if not np.array_equal(grid[dirs_id, shell], pick_all[cap]):
            raise fc.StepFailed(f"{mesh}: the pick table disagrees with the network on the cap views")
        NI.write_table(mdir / "table.bin", grid)
        with np.load(train_dir / f"picks_{mesh}.npz") as tz:
            if not np.array_equal(tz[f"{cfg['name']}_{seed0}"], pick_all[cap]):
                raise fc.StepFailed(f"{mesh}: exported network picks differ from the trained network's picks")
        exported[mesh] = {"dir": _rel(mdir)}
        print(f"  {mesh}: exported queries, kNN, network, linear and table (table = network at the 1440 rig poses)",
              flush=True)
    return {"dir": _rel(out), "export": exported, "seed": seed0, "config": cfg["name"]}


def body_latency() -> Dict[str, Any]:
    F = ensure_frozen()
    R = F["R"]
    out = STATE["dir"]
    exp = STATE["out"]["export"]["export"]
    small_dir = REPO / STATE["out"]["small"]["dir"]
    train_dir = REPO / STATE["out"]["train"]["dir"]
    seed0 = active_seeds()[0]
    cfg = chosen_config()
    repeat = str(CFG["latency_repeat"])
    arms_out: Dict[str, Any] = {}
    for mesh in active():
        ed = REPO / exp[mesh]["dir"]
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        pa, pb = mdir / "run_a", mdir / "run_b"
        run_tool(["--latency", "--queries", ed / "queries.bin", "--knn", ed / "knn.bin", "--mlp", ed / "mlp.bin",
                  "--table", ed / "table.bin", "--out", pa, "--repeat", repeat], mdir / "run_a.log")
        run_tool(["--latency", "--queries", ed / "queries.bin", "--mlp", ed / "linear.bin", "--out", pb,
                  "--repeat", repeat], mdir / "run_b.log")
        arms = NI.read_latency_csv(Path(f"{pa}_latency.csv"))
        arms["linear"] = NI.read_latency_csv(Path(f"{pb}_latency.csv"))["mlp"]
        native = NI.read_picks_csv(Path(f"{pa}_picks.csv"))
        native["linear"] = NI.read_picks_csv(Path(f"{pb}_picks.csv"))["mlp"]
        small = np.load(small_dir / f"picks_{mesh}.npz")
        with np.load(train_dir / f"picks_{mesh}.npz") as tz:
            ref_mlp = tz[f"{cfg['name']}_{seed0}"]
        refs = {"knn": small["knn_refit"], "mlp": ref_mlp, "table": ref_mlp, "linear": small["linear"]}
        b = bundle(mesh)
        cap = b["cap"]
        sah = b["sah"][cap]
        scored: Dict[str, Any] = {}
        agree: Dict[str, float] = {}
        for arm in ("knn", "mlp", "table", "linear"):
            agree[arm] = NI.agreement(native[arm], refs[arm])
            r_native = PC.pooled_ratio(R.pick_cost(b["joined"], b["plain"], cap, native[arm]), sah)
            r_python = PC.pooled_ratio(R.pick_cost(b["joined"], b["plain"], cap, refs[arm]), sah)
            scored[arm] = {"native_ratio": r_native, "python_ratio": r_python, "diff": r_native - r_python}
            if abs(r_native - r_python) > float(CFG["native_ratio_tolerance"]):
                raise fc.StepFailed(f"{mesh}: native {arm} scores {r_native:.6f}, Python {r_python:.6f}")
        if min(agree.values()) < float(CFG["agreement_min"]):
            raise fc.StepFailed(f"{mesh}: native picks disagree with the Python picks: {agree}")
        (mdir / "latency.json").write_text(json.dumps({"arms": arms, "agreement": agree, "scored": scored}, indent=1),
                                           encoding="utf-8")
        arms_out[mesh] = {"file": _rel(mdir / "latency.json"), "agreement": agree}
        print(f"  {mesh}: native picks score within {CFG['native_ratio_tolerance']} of Python: " +
              ", ".join(f"{k} {v['diff']:+.2e}" for k, v in scored.items()), flush=True)
    return {"dir": _rel(out), "latency": arms_out}


def body_gpu_infer() -> Dict[str, Any]:
    """Reported, never gated. Batch-1 forward on CUDA (input to the GPU, answer back, synchronized) and one batched
    forward of all cap views. Torch is imported here, lazily; a missing CUDA is recorded, not an error."""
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
    cfg = chosen_config()
    seed0 = active_seeds()[0]
    train_dir = REPO / STATE["out"]["train"]["dir"]
    res: Dict[str, Any] = {"gpu_available": True, "device_name": torch.cuda.get_device_name(0),
                           "torch": torch.__version__, "precision": "fp32", "meshes": {}}

    def forward(layers_t: List[Any], x: Any) -> Any:
        h = x
        for i, (w, b) in enumerate(layers_t):
            h = h @ w.t() + b
            if i < len(layers_t) - 1:
                h = torch.relu(h)
        return h

    warm, batch_passes = 20, 5
    for mesh in active():
        A = combined(mesh)
        layers, keep = load_layers(train_dir / mesh / f"model_{cfg['name']}_{seed0}.npz")
        X = PC.features(A["key_direction"][:ORIG], A["key_log_radius"][:ORIG], cfg["features"])[A["cap"]]
        layers_t = [(torch.as_tensor(w, device=dev), torch.as_tensor(b, device=dev)) for w, b in layers]
        keep_t = torch.as_tensor(keep, device=dev)
        cpu_picks = PC.argmin_pick(PC.mlp_forward(layers, X), keep)
        times, gpu_picks = [], []
        for i in range(len(X)):
            torch.cuda.synchronize()
            t0 = time.perf_counter()
            x1 = torch.as_tensor(X[i:i + 1], device=dev)                 # input to the GPU
            idx = torch.argmin(forward(layers_t, x1), dim=1)
            pick = int(keep_t[idx].item())                               # answer back to the host
            torch.cuda.synchronize()
            t1 = time.perf_counter()
            if i >= warm:
                times.append((t1 - t0) * 1e6)
            gpu_picks.append(pick)
        Xg = torch.as_tensor(X, device=dev)
        torch.cuda.synchronize()
        batch_times = []
        picks_b = None
        for _ in range(batch_passes):
            t0 = time.perf_counter()
            idx = torch.argmin(forward(layers_t, Xg), dim=1)
            picks_b = keep_t[idx].cpu().numpy()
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
    F = ensure_frozen()
    R = F["R"]
    out = STATE["dir"]
    cfg = chosen_config()
    seeds = active_seeds()
    gate = CFG["gate"]
    boot = CFG["bootstrap"]
    rows_out: Dict[str, Any] = {}
    for mesh in active():
        b = bundle(mesh)
        cap = b["cap"]
        joined, plain, sah = b["joined"], b["plain"], b["sah"][cap]
        oracle_cost = R.oracle_cost(joined, plain, cap)
        parity = np.load(REPO / STATE["out"]["parity"]["dir"] / f"{mesh}.npz")["knn75"]
        small = np.load(REPO / STATE["out"]["small"]["dir"] / f"picks_{mesh}.npz")
        with np.load(REPO / STATE["out"]["train"]["dir"] / f"picks_{mesh}.npz") as tz:
            mlp_picks = {s: tz[f"{cfg['name']}_{s}"] for s in seeds}
        cost = {"knn75": R.pick_cost(joined, plain, cap, parity),
                "knn_refit": R.pick_cost(joined, plain, cap, small["knn_refit"]),
                "knn_refit_all": R.pick_cost(joined, plain, cap, small["knn_refit_all"]),
                "linear": R.pick_cost(joined, plain, cap, small["linear"])}
        if "boosted" in small.files:
            cost["boosted"] = R.pick_cost(joined, plain, cap, small["boosted"])
        for s in seeds:
            cost[f"picker_seed{s}"] = R.pick_cost(joined, plain, cap, mlp_picks[s])
        # The table holds the network's picks at the 1440 rig poses (checked equal in export): same counted cost.
        cost["table"] = cost[f"picker_seed{seeds[0]}"]
        ratios = {k: PC.pooled_ratio(v, sah) for k, v in cost.items()}
        ratios["oracle"] = PC.pooled_ratio(oracle_cost, sah)
        ratios["plain"] = PC.pooled_ratio(plain[cap], sah)
        # The reference: the strongest kNN, the lowest cap ratio of the three.
        ref_name = min(("knn75", "knn_refit", "knn_refit_all"), key=lambda k: ratios[k])
        ref_cost, ref_ratio = cost[ref_name], ratios[ref_name]
        dir_index, n_dirs = PC.split_by_direction(b["data"].direction_id[cap])
        counts = PC.split_paired_draws(n_dirs, int(boot["resamples"]), int(boot["seed"]))
        per_seed: Dict[str, Any] = {}
        all_ok = True
        upper_max, gap_min_seen = -float("inf"), float("inf")
        for s in seeds:
            cost_s = cost[f"picker_seed{s}"]
            ratio_s = ratios[f"picker_seed{s}"]
            diff = PC.paired_ratio_difference(cost_s, ref_cost, sah, dir_index, counts, float(boot["level"]))
            if mesh == CLAIM:
                row = PC.claim_high_depth(ratio_s, ref_ratio, ratios["oracle"], diff["upper"],
                                          float(gate["gap_closed_min"]))
                upper_max = max(upper_max, diff["upper"])
                gap_min_seen = min(gap_min_seen, row["gap_closed"])
            else:
                row = PC.no_harm(ratio_s, ref_ratio, float(gate["no_harm_max"]))
            per_seed[str(s)] = {"ratio": ratio_s, "diff_vs_reference": diff, "row": row, "ok": bool(row["ok"])}
            all_ok = all_ok and bool(row["ok"])
        worst = max(seeds, key=lambda s: ratios[f"picker_seed{s}"])
        lat = json.loads((REPO / STATE["out"]["latency"]["latency"][mesh]["file"]).read_text(encoding="utf-8"))["arms"]
        rows_out[mesh] = {"ratios_vs_sah": ratios, "reference": ref_name, "reference_ratio": ref_ratio,
                          "worst_seed": int(worst), "picker_worst_ratio": ratios[f"picker_seed{worst}"],
                          "per_seed": per_seed, "unit_ok": bool(all_ok),
                          "claim_upper_max": upper_max if mesh == CLAIM else None,
                          "claim_gap_closed_min": gap_min_seen if mesh == CLAIM else None,
                          "latency_us": lat,
                          "counted_cost_per_view": {k: float(np.mean(v)) for k, v in cost.items()},
                          "counted_sah_per_view": float(np.mean(sah)),
                          "cap_views": int(len(cap)), "cap_directions": int(n_dirs)}
        print(f"  {mesh}: reference {ref_name} {ref_ratio:.5f}; worst seed {worst} "
              f"{ratios[f'picker_seed{worst}']:.5f}; unit_ok {all_ok}", flush=True)
    path = out / "scores.json"
    path.write_text(json.dumps(rows_out, indent=1, default=float), encoding="utf-8")
    return {"file": _rel(path)}


def traversal_estimate_us(mesh: str) -> Optional[float]:
    """Per-view traversal time of the default SAH tree, estimated from idea 81's record: its measured SAH ns per ray
    times this flow's rays per view. Only for the meshes idea 81 recorded; None for the others (no timed traversal on
    record). An estimate from 81's record, not a timing here."""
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
    names = list(scores)
    rows = [{"unit": m, "unit_ok": 1.0 if scores[m]["unit_ok"] else 0.0} for m in names]
    result = GATE_SPEC.evaluate(rows, expected=9) if STATE["mode"] == "full" else None
    breakdown: Dict[str, Any] = {
        "per_mesh": {},
        "traversal_estimate": "idea 81's sah_ns_per_ray x 64 x 64 rays; covers only the meshes in idea 81's record",
    }
    lines = [f"# {IDEA.name} - summary ({STATE['mode']} run)", "", f"gate: {GATE}", "", DECLARED, ""]
    lines += ["## Breakdown per pick (native CPU, batch 1; p50 us)", "",
              "The kNN is charged only the 4-feature build it needs. The table charges no feature build: it reads the "
              "network's picks at the 1440 rig poses, not a picker for new poses.", "",
              "| mesh | arm | feature build | inference | total | counted cost per view | SAH per view | ratio vs SAH | "
              "share of traversal estimate |",
              "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for m in names:
        s = scores[m]
        lat = s["latency_us"]
        est = traversal_estimate_us(m)
        worst = str(s["worst_seed"])
        arm_specs = [
            ("knn_refit", "knn", lat["features4"]["p50_us"], s["ratios_vs_sah"]["knn_refit"],
             s["counted_cost_per_view"]["knn_refit"]),
            ("picker_mlp", "mlp", lat["features"]["p50_us"], s["picker_worst_ratio"],
             s["counted_cost_per_view"][f"picker_seed{worst}"]),
            ("linear", "linear", lat["features"]["p50_us"], s["ratios_vs_sah"]["linear"],
             s["counted_cost_per_view"]["linear"]),
            ("table", "table", 0.0, s["ratios_vs_sah"]["table"], s["counted_cost_per_view"]["table"]),
        ]
        per_arm = {}
        for arm, key, feat, ratio, cpv in arm_specs:
            if key not in lat:
                continue
            inf = lat[key]["p50_us"]
            total = feat + inf
            share = PC.time_share(total, est) if est else None
            share_txt = f"{share:.3f}" if share is not None else "no timed traversal on record"
            per_arm[arm] = {"feature_us": feat, "inference_us": inf, "total_us": total,
                            "share_of_traversal_est": share}
            lines.append(f"| {m} | {arm} | {feat:.2f} | {inf:.2f} | {total:.2f} | {cpv:.1f} | "
                         f"{s['counted_sah_per_view']:.1f} | {ratio:.5f} | {share_txt} |")
        gap = (s["reference_ratio"] - s["picker_worst_ratio"]) * 100.0
        share_mlp = per_arm.get("picker_mlp", {}).get("share_of_traversal_est")
        which = PC.decider(gap, share_mlp)
        breakdown["per_mesh"][m] = {"arms": per_arm, "gap_points_picker_vs_reference": gap, "decides": which,
                                    "traversal_estimate_us": est}
        lines.append("")
        lines.append(f"- {PC.decider_sentence(m, which)}" + ("" if est else " No timed traversal on record for this "
                                                                             "mesh, so the share is not stated."))
    lines += ["", "Traversal is counted (composite of node and triangle tests); it is not timed by this flow. The share "
              "column divides pick time by an estimate of per-view traversal time from idea 81's record, which covers "
              "only the meshes in that record.", ""]
    lines += ["## GPU inference (reported, never gated)", ""]
    if gpu.get("gpu_available"):
        lines += ["| mesh | GPU batch 1 p50 us | GPU batch 1 p95 us | GPU batched us per view | CPU native MLP p50 us | "
                  "faster at batch 1 |", "|---|---:|---:|---:|---:|---|"]
        for m, g in gpu["meshes"].items():
            cpu = scores[m]["latency_us"]["mlp"]["p50_us"]
            faster = "CPU native" if cpu < g["batch1_p50_us"] else "GPU"
            lines.append(f"| {m} | {g['batch1_p50_us']:.1f} | {g['batch1_p95_us']:.1f} | {g['batched_us_per_view']:.2f} | "
                         f"{cpu:.2f} | {faster} |")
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


# -- wrappers: timeouts that kill the child tree, and the per-stage output shape --------------------------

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
        if name == "train" and "train" in out:
            pass
        return {name: out, **top}
    return Stage(name, fn, doc)


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(mode="full"),
    quick=dict(mode="quick"),
)

STAGES = [
    _stage("pins", body_pins, "sha256 of every imported and stored file; the frozen modules by path"),
    _stage("parity", body_parity, "idea 75's kNN and oracle recomputed from stored data; must match 0.944338 and 0.846421"),
    _stage("precheck", body_precheck, "room per mesh from idea 75's stored scores; reports only"),
    _stage("dense", body_dense, "self-check; original views equal to 75's costs; dense views outside the cap, counted"),
    _stage("train", body_train, "MLP on CUDA only (gpu_train); 6 configs x 3 seeds; selection on the inner cap"),
    _stage("small", body_small, "kNN refitted on the same views (two arms); linear and boosted tree (CPU); cap picks"),
    _stage("export", body_export, "queries, kNN, network, linear and pick table for the native tool"),
    _stage("latency", body_latency, "native CPU timing at batch 1 per arm; native picks scored against Python"),
    _stage("gpu_infer", body_gpu_infer, "reported only: CUDA forward at batch 1 and batched; GPU not available is recorded"),
    _stage("score", body_score, "arms, reference kNN, every seed, paired bootstrap over whole directions, gate rows"),
    _stage("summary", body_summary, "breakdown, gate_summary.md and the gate decision (GateSpec)"),
]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
