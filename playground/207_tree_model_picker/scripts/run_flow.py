"""
Idea 207 - random forest and boosted trees as the per-view tree picker over idea 75's joined trees. Idea 201's flow
with the radial basis network replaced by tree models. Gate A of idea 188 (plan section 8; rule unchanged), on FRESH
held-out cap views.

Trees are fitted and evaluated by scripts/fit_trees.py in the TABULAR environment (config key tabular_python: scikit-
learn, LightGBM). This flow runs under the standard interpreter (numpy, torch); it never imports sklearn or LightGBM.
Native pick timing is idea 207's own tool (cpp/src/nosp_x207_tree_time.cpp); the kNN is timed by idea 188's tool.
Plan: .ignore/implementation/plan_207_tree_model_picker.md

Stages: pins, fresh_cap, train, small, export, latency, score, summary.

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
import tree_core as TC  # noqa: E402  (this idea)
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "trees.json").read_text(encoding="utf-8"))
ORDER = tuple(sorted(CFG["meshes"], key=lambda m: CFG["triangles"][m]))
TOOL188 = REPO / CFG["tool_188"]
TOOL207 = REPO / CFG["tool_207"]
FIT = SCRIPTS / "fit_trees.py"
STORED75 = REPO / CFG["stored_75_dir"]
PLANES75 = REPO / CFG["planes_75_dir"]
POSES72 = REPO / CFG["upstream_72_dir"]
RECORD81 = REPO / CFG["record_81_dir"]
CLAIM = CFG["frozen"]["claim_mesh"]
ARMS = tuple(CFG["arms"])
DIRS, SHELLS = PC.DIRS_PER_SHELL, PC.SHELLS
ORIG = DIRS * SHELLS  # 1440 views per mesh
PLANES = 153
UNIT_SHELL = PC.UNIT_SHELL
RAYS = int(CFG["rays"])

GATE = ("idea 207, gate A (idea 188's gate A, plan section 8; rule unchanged), on FRESH held-out cap views (new "
        "directions in the cap, not the views idea 188 or idea 201 read): on high_depth_complexity, the reference is "
        "the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner "
        "cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. "
        "The gated arm is the one tree arm chosen on inner-cap rows before any fresh view is scored. Every one of the "
        "three seeds of that arm must have pooled cost / pooled default SAH cost below that reference, the 95 % paired "
        "bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the "
        "reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points "
        "above that reference. This must hold for every mesh of the nine.")
DECLARED = ("One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap "
            "views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is "
            "measured in native code (CPU) and reported, not gated. Tree models: CPU, fitted in the tabular environment.")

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


def active_seeds() -> List[int]:
    return list(CFG["seeds"])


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


def run_tabular(args: List[Any], log: Path, timeout_s: float) -> None:
    """fit_trees.py in the tabular interpreter: -B, a time limit, stdout and stderr to the log. Non-zero: StepFailed."""
    tab = REPO / CFG["tabular_python"]
    if not tab.is_file():
        raise Incomplete(f"the tabular environment is missing ({CFG['tabular_python']}); no tree is fitted with another "
                         f"interpreter")
    cmd = [str(tab), "-B", str(FIT), *[str(a) for a in args]]
    with open(log, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(REPO))
        STATE["proc"] = proc
        try:
            rc = proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            raise Incomplete(f"fit_trees passed its {timeout_s:.0f} s limit ({log.name}); INCOMPLETE, never PASS")
        finally:
            STATE["proc"] = None
    if rc != 0:
        raise fc.StepFailed(f"fit_trees exited {rc}; see {log}")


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


def pinned(path: Path) -> Path:
    """Every file this idea reads from another idea or from a stage of another idea must be in pins."""
    rel = _rel(path)
    if rel not in CFG["pins"]:
        raise fc.StepFailed(f"{rel} is read from another idea but is not in pins")
    return path


def h188(path: Path) -> Path:
    return pinned(path)


def h201(path: Path) -> Path:
    return pinned(path)


def bundle(mesh: str) -> Dict[str, Any]:
    """Idea 72's dataset through idea 73's loader, and idea 75's stored joined trees. Read only."""
    if mesh in _CACHE:
        return _CACHE[mesh]
    BAR = ensure_frozen()["BAR"]
    data = BAR.load_mesh(mesh)
    z = np.load(pinned(STORED75 / mesh / "joined.npz"))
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


def planes_table(mesh: str) -> Dict[str, np.ndarray]:
    """Axis and offset of each plane id, from idea 75's plane table for this mesh (pinned, read only)."""
    R = ensure_frozen()["R"]
    rows = R.read_planes_csv(pinned(PLANES75 / mesh / "x75_planes.csv"))  # columns: plane, axis, offset, status, ...
    if len(rows) != PLANES:
        raise fc.StepFailed(f"{mesh}: plane table has {len(rows)} rows, expected {PLANES}")
    axis = np.zeros(PLANES, np.int64)
    offset = np.zeros(PLANES, np.float64)
    for r in rows:
        p = int(r["plane"])
        axis[p] = int(r["axis"])
        offset[p] = float(r["offset"])
    return {"axis": axis, "offset": offset}


def fresh201_directions() -> np.ndarray:
    """Every fresh direction idea 201 read (all nine meshes' fresh.npz, pinned). New fresh views keep 2 degrees from
    them, so no view is read twice in spirit."""
    rows = []
    for mesh in ORDER:
        z = np.load(h201(REPO / CFG["inputs_201"]["fresh_dir"] / mesh / "fresh.npz"))
        rows.append(PC.unit_rows(z["key_direction"]))
    allv = np.vstack(rows)
    uniq = np.unique(np.round(allv, 9), axis=0)
    return uniq


def assemble(mesh: str) -> Dict[str, Any]:
    """All rows of one mesh: idea 72's 1440 original views, idea 188's dense views (188's dense.npz), and this idea's
    fresh cap views. fit = train minus inner cap, plus dense; inner = idea 188's inner cap; cap = idea 73's cap rows."""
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


def chosen188() -> Dict[str, Any]:
    sel = json.loads(h188(train188_dir() / "selection.json").read_text(encoding="utf-8"))
    return next(c for c in CFG["mlp188"]["configs"] if c["name"] == sel["chosen"])


def load_layers(path: Path) -> tuple:
    z = np.load(path)
    n = sum(1 for k in z.files if k.startswith("W"))
    return [(z[f"W{i}"], z[f"b{i}"]) for i in range(n)], z["keep"]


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


# -- stage bodies -------------------------------------------------------------------------------------------------

def knn_table_picks(A: Dict[str, Any], kn: Dict[str, Any]) -> Dict[str, np.ndarray]:
    """The table's own pick (idea 75/76's kNN, refit parameters from the small stage) for the fit rows (leave-one-out,
    from the other fit rows), the inner rows and the fresh rows. Plane ids. Restricted to the kept planes."""
    keep = A["keep"]
    fit, inner, fr = A["fit"], A["inner"], A["fresh"]
    cost = A["priced"][:, keep]
    fratio = cost[fit] / A["sah"][fit][:, None]
    cbar = cost[fit].sum(axis=0) / A["sah"][fit].sum()
    shells, key, lr = A["shell_id"], A["key_direction"], A["key_log_radius"]

    def pick(rows: np.ndarray, self_index: Optional[np.ndarray]) -> np.ndarray:
        cols = TC.knn_pick(key[rows], lr[rows], shells[rows], key[fit], lr[fit], shells[fit], fratio, cbar,
                           int(kn["k"]), kn["beta"], float(kn["lam"]), self_index=self_index)
        return keep[cols]

    return {"table_fit": pick(fit, np.arange(len(fit))), "table_inner": pick(inner, None),
            "table_fresh": pick(fr, None)}


def body_pins() -> Dict[str, Any]:
    ensure_frozen()
    return {"pins": len(CFG["pins"]), "tool_188_built": TOOL188.is_file(), "tool_207_built": TOOL207.is_file(),
            "tabular_python_present": (REPO / CFG["tabular_python"]).is_file()}


def body_fresh_cap() -> Dict[str, Any]:
    """Fresh held-out cap views per mesh (idea 72's poses for the rig shells), counted by idea 188's tool. The old cap
    directions are idea 188's cap rows AND idea 201's fresh directions; both are kept 2 degrees away."""
    R = ensure_frozen()["R"]
    out = STATE["dir"]
    fcfg = CFG["fresh"]
    threads = max(1, os.cpu_count() or 1)
    old201 = fresh201_directions()
    files: Dict[str, str] = {}
    summary: Dict[str, Any] = {}
    for mesh in active():
        b = bundle(mesh)
        data = b["data"]
        folder = out / mesh
        folder.mkdir(parents=True, exist_ok=True)
        poses = PC.read_poses(pinned(POSES72 / mesh / "poses.csv"))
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
        old = np.vstack([cap_dirs, old201])
        guard = float(PC.min_angle_deg(train_dirs, cap_dirs).min())
        new = TC.split_fresh_cap_directions(int(fcfg["directions"]), old, known, guard,
                                            float(fcfg["min_gap_deg"]), int(fcfg["seed"]),
                                            cap_unit_y=cap_y, max_tries=int(fcfg["max_tries"]))
        try:
            leak = TC.check_fresh_leak(new, known, old, guard, float(fcfg["min_gap_deg"]))
        except ValueError as exc:
            raise fc.StepFailed(f"{mesh}: {exc}") from exc
        dv = PC.dense_views(new, poses, DIRS, SHELLS, UNIT_SHELL)
        fresh_check = PC.min_angle_deg(dv["key_direction"], known).min()
        if float(fresh_check) < guard - 1e-9:
            raise fc.StepFailed(f"{mesh}: a fresh view is {float(fresh_check):.4f} degrees from training or dense views")
        nf = len(dv["fovy"])
        PC.write_poses(folder / "fresh_poses.csv", {k: dv[k] for k in ("eye", "target", "up", "fovy", "radius")},
                       f"fresh cap views for {mesh} (idea 207; not idea 188's or idea 201's cap views)")
        run_tool(TOOL188, ["--poses", folder / "fresh_poses.csv", "--out", folder / "x207", *mesh_args(mesh),
                           *counting_args(threads), "--sah"], folder / "fresh.log")
        fcost = R.joined_matrix(R.read_costs_bin(folder / "x207_costs.bin", nf))
        fplain = R.read_plain_csv(folder / "x207_plain.csv", nf)
        fsah = read_csv_column(folder / "x207_sah.csv", "sah_composite")
        np.savez(folder / "fresh.npz", joined=fcost, plain=fplain, sah=fsah, key_direction=dv["key_direction"],
                 key_log_radius=dv["key_log_radius"], shell_id=dv["shell_id"], direction_id=dv["direction_id"])
        files[mesh] = _rel(folder / "fresh.npz")
        summary[mesh] = {"fresh_directions": int(len(new)), "fresh_views": int(nf), "guard_deg": guard,
                         "old_201_directions": int(len(old201)), **{k: float(v) for k, v in leak.items()}}
        print(f"  {mesh}: {nf} fresh cap views counted; guard {guard:.2f} degrees; closest fresh-to-known "
              f"{leak['closest_known_deg']:.2f}, to old cap or 201 {leak['closest_old_cap_deg']:.2f} degrees",
              flush=True)
    return {"dir": _rel(out), "fresh": files, "summary": summary}


def body_train() -> Dict[str, Any]:
    ensure_frozen()
    out = STATE["dir"]
    tab_log = out / "versions.log"
    run_tabular(["--versions", out / "versions.json"], tab_log, 120)
    versions = json.loads((out / "versions.json").read_text(encoding="utf-8"))
    print(f"  tabular environment: {versions}", flush=True)
    timeout = float(CFG["fit"]["mesh_timeout_s"])
    per_mesh: Dict[str, Any] = {}
    provenance: List[Dict[str, Any]] = []
    for mesh in active():
        A = assemble(mesh)
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        pl = planes_table(mesh)
        keep = np.asarray(A["keep"], np.int64)
        fit, inner, fr = A["fit"], A["inner"], A["fresh"]
        kn = json.loads((REPO / STATE["out"]["small"]["dir"] / f"knn_{mesh}.json").read_text(encoding="utf-8"))["refit"]
        tables = knn_table_picks(A, kn)
        inp = mdir / "fit_input.npz"
        np.savez(inp, fit_dir=A["key_direction"][fit], fit_logr=A["key_log_radius"][fit], fit_sah=A["sah"][fit],
                 fit_cost=A["joined"][fit][:, keep], inner_dir=A["key_direction"][inner],
                 inner_logr=A["key_log_radius"][inner], inner_sah=A["sah"][inner],
                 inner_cost=A["joined"][inner][:, keep], fresh_dir=A["key_direction"][fr],
                 fresh_logr=A["key_log_radius"][fr], keep=keep, plane_axis=pl["axis"], plane_offset=pl["offset"],
                 **tables)
        run_tabular(["--input", inp, "--out", mdir, "--arms", ",".join(ARMS)], mdir / "fit.log", timeout)
        res = json.loads((mdir / "result.json").read_text(encoding="utf-8"))
        per_mesh[mesh] = res
        for arm in ARMS:
            a = res["arms"][arm]
            model = mdir / a["flat_model_file"]
            provenance.append({"mesh": mesh, "arm": arm, "model": _rel(model),
                               "model_sha256": fc.sha256_file(model), "train_sha256": sha_of_array(fit),
                               "eval_sha256": sha_of_array(inner)})
            if a["flat_parity"]["parity_share"] < float(CFG["agreement_min"]):
                raise fc.StepFailed(f"{mesh} {arm}: exported model agrees with the fitted model on counted inner cost "
                                    f"for {a['flat_parity']['parity_share']:.4f} of inner views (minimum "
                                    f"{CFG['agreement_min']})")
        line = ", ".join(f"{arm} {per_mesh[mesh]['arms'][arm]['inner_mean']:.5f}" for arm in ARMS)
        print(f"  {mesh}: inner ratios {line}", flush=True)
    seeds = active_seeds()
    means = {arm: float(np.mean([per_mesh[m]["arms"][arm]["inner_mean"] for m in per_mesh])) for arm in ARMS}
    chosen_arm = min(ARMS, key=lambda a: (means[a], ARMS.index(a)))
    sel = {"chosen_arm": chosen_arm, "mean_inner_ratio_by_arm": means, "seeds": seeds,
           "rule": "the arm with the lowest mean inner-cap pooled ratio over meshes and seeds, chosen before any fresh "
                   "view is scored; each arm's setting is chosen per mesh on inner rows (prefer_smallest, 0.001)",
           "versions": versions,
           "per_mesh": {m: {arm: {"setting": per_mesh[m]["arms"][arm]["chosen_setting"],
                                  "inner_mean": per_mesh[m]["arms"][arm]["inner_mean"],
                                  "nodes": per_mesh[m]["arms"][arm]["nodes_mean_chosen"],
                                  "flat_bytes": per_mesh[m]["arms"][arm]["flat_bytes"],
                                  "cpu_s_grid": per_mesh[m]["arms"][arm]["cpu_s_grid"],
                                  "cpu_s_refit": per_mesh[m]["arms"][arm]["cpu_s_chosen_refit"],
                                  "parity_share": per_mesh[m]["arms"][arm]["flat_parity"]["parity_share"]}
                            for arm in ARMS} for m in per_mesh}}
    sel_path = out / "selection.json"
    sel_path.write_text(json.dumps(sel, indent=1, default=float), encoding="utf-8")
    return {"dir": _rel(out), "selection": _rel(sel_path), "chosen_arm": chosen_arm, "seeds": seeds,
            "versions": versions, "prediction_provenance": provenance, "mean_inner_ratio_by_arm": means}


def body_small() -> Dict[str, Any]:
    F = ensure_frozen()
    KNN, R = F["KNN"], F["R"]
    out = STATE["dir"]
    grid = CFG["knn_grid"]
    cfg188 = chosen188()
    k201 = int(CFG["inputs_201"]["model_K"])
    s201 = int(CFG["inputs_201"]["model_seed"])
    result: Dict[str, Any] = {}
    for mesh in active():
        A = assemble(mesh)
        b, data, n0 = A["b"], A["data"], A["n0"]
        view = SimpleNamespace(key_direction=A["key_direction"], key_log_radius=A["key_log_radius"],
                               shell_id=A["shell_id"], sah=A["sah"])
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
        # Idea 201's stored radial basis network, read only, one seed, as a reference arm.
        z = np.load(h201(REPO / CFG["inputs_201"]["model_dir"] / mesh / f"model_K{k201}_s{s201}.npz"))
        if not np.array_equal(np.asarray(z["keep"], np.int64), np.asarray(A["keep"], np.int64)):
            raise fc.StepFailed(f"{mesh}: idea 201's kept planes differ from the rows used here")
        params201 = {k: np.asarray(z[k], np.float32) for k in ("dirs", "logr", "wa", "wr", "cost")}
        X4f = PC.features(A["key_direction"][A["fresh"]], A["key_log_radius"][A["fresh"]], "dir_logr")
        rbf201 = TC.rbf_pick(params201, X4f, A["keep"])
        np.savez(out / f"picks_refs_{mesh}.npz", knn75=knn75, knn_refit=knn_refit, knn_refit_all=knn_all,
                 linear=linear, mlp188=mlp188, rbf201=rbf201)
        save_layers_lin = out / f"linear_{mesh}.npz"
        np.savez(save_layers_lin, **{f"W{i}": w for i, (w, _) in enumerate(lin)},
                 **{f"b{i}": bb for i, (_, bb) in enumerate(lin)}, keep=np.asarray(A["keep"], np.int64))
        p75_out = {k: v for k, v in p75.items() if k != "table"}
        (out / f"knn_{mesh}.json").write_text(json.dumps({"refit": refit, "frozen75": p75_out, "cap_ratio_75": ratio75},
                                                         indent=1, default=float), encoding="utf-8")
        result[mesh] = {"knn75": p75_out, "knn_refit": refit, "cap_ratio_75": ratio75}
        print(f"  {mesh}: frozen kNN 75 k={p75['k']}; refit k={refit['k']}; cap ratio 75 {ratio75:.6f}", flush=True)
    return {"dir": _rel(out), "result": result, "feature_kind": cfg188["features"], "mlp188_config": cfg188["name"]}


def body_export() -> Dict[str, Any]:
    ensure_frozen()
    out = STATE["dir"]
    train = STATE["out"]["train"]
    train_dir = REPO / train["dir"]
    seed0 = active_seeds()[0]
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
        tp = np.load(train_dir / mesh / "picks.npz")
        expect_sizes = {}
        for arm in ARMS:
            picks = np.asarray(tp[f"{arm}_fresh_s{seed0}"], np.int64)
            TC.write_pick_csv(mdir / f"expect_{arm}.csv", picks)
            expect_sizes[arm] = int((train_dir / mesh / f"{arm}_s{seed0}.bin").stat().st_size)
        res = json.loads((train_dir / mesh / "result.json").read_text(encoding="utf-8"))
        fixed = int(res["fixed_plane"])
        fit = A["fit"]
        ratio_fit = A["priced"][fit] / A["sah"][fit][:, None]
        lab = A["keep"][np.argmin(ratio_fit[:, A["keep"]], axis=1)]
        pl = planes_table(mesh)
        rr_bytes = TC.write_rerank_table(mdir / "rerank.bin", PC.unit_rows(A["key_direction"][fit]),
                                         A["key_log_radius"][fit], lab, pl["axis"], pl["offset"], fixed)
        # the table's own pick for the fresh views (computed in the train stage's input): read by the native tool
        np.asarray(np.load(train_dir / mesh / "fit_input.npz")["table_fresh"], "<i4").tofile(mdir / "table_picks.bin")
        params = json.loads((small_dir / f"knn_{mesh}.json").read_text(encoding="utf-8"))["refit"]
        keys4 = np.column_stack([A["key_direction"], A["key_log_radius"]])[fit]
        ratio = A["priced"][fit] / A["sah"][fit][:, None]
        cbar = A["priced"][fit].sum(axis=0) / A["sah"][fit].sum()
        same = params["beta"] == "same_shell"
        NI.write_knn(mdir / "knn.bin", keys4, A["shell_id"][fit], ratio, cbar, int(params["k"]),
                     1.0 if same else float(params["beta"]), float(params["lam"]), same)
        exported[mesh] = {"dir": _rel(mdir), "knn_table_bytes": int((mdir / "knn.bin").stat().st_size),
                          "rerank_table_bytes": rr_bytes, "model_bytes": expect_sizes}
        print(f"  {mesh}: queries, expected picks per arm, rerank table ({rr_bytes} bytes), kNN table", flush=True)
    return {"dir": _rel(out), "export": exported, "seed": seed0}


def body_latency() -> Dict[str, Any]:
    ensure_frozen()
    R = ensure_frozen()["R"]
    out = STATE["dir"]
    exp = STATE["out"]["export"]["export"]
    train_dir = REPO / STATE["out"]["train"]["dir"]
    seed0 = active_seeds()[0]
    rep = str(CFG["latency_repeat"])
    arms_out: Dict[str, Any] = {}
    for mesh in active():
        ed = REPO / exp[mesh]["dir"]
        mdir = out / mesh
        mdir.mkdir(parents=True, exist_ok=True)
        A = assemble(mesh)
        fr = A["fresh"]
        per_arm: Dict[str, Any] = {}
        for arm in ARMS:
            pref = mdir / arm
            args: List[Any] = ["--arm", arm, "--model", train_dir / mesh / f"{arm}_s{seed0}.bin", "--queries",
                               ed / "queries.bin", "--out", pref, "--repeat", rep]
            if arm == "gbt_rerank":
                args += ["--table", ed / "rerank.bin", "--table-picks", ed / "table_picks.bin"]
            run_tool(TOOL207, args, mdir / f"{arm}.log")
            lat_rows = [r for r in csv.DictReader(open(f"{pref}_latency.csv", newline="", encoding="utf-8"))]
            lat = next(r for r in lat_rows if r["arm"] == arm)
            with open(f"{pref}_picks.csv", newline="", encoding="utf-8") as fh:
                native = np.array([int(r["pick"]) for r in csv.DictReader(fh)], np.int64)
            expected = np.loadtxt(ed / f"expect_{arm}.csv", delimiter=",", skiprows=1, dtype=np.int64)[:, 1]
            c_native = np.asarray(R.pick_cost(A["joined"], A["plain"], fr, native), np.float64)
            c_python = np.asarray(R.pick_cost(A["joined"], A["plain"], fr, expected), np.float64)
            agree = float(np.mean(np.isclose(c_native, c_python, rtol=1e-9, atol=0.0)))
            r_native = PC.pooled_ratio(c_native, A["sah"][fr])
            r_python = PC.pooled_ratio(c_python, A["sah"][fr])
            if agree < float(CFG["agreement_min"]) or abs(r_native - r_python) > float(CFG["native_ratio_tolerance"]):
                raise fc.StepFailed(f"{mesh} {arm}: native picks agree on counted cost {agree:.4f} (minimum "
                                    f"{CFG['agreement_min']}); ratio native {r_native:.6f} vs Python {r_python:.6f}")
            per_arm[arm] = {"queries": int(lat["queries"]), "build_p50_us": float(lat["build_p50_us"]),
                            "build_p95_us": float(lat["build_p95_us"]), "p50_us": float(lat["p50_us"]),
                            "p95_us": float(lat["p95_us"]), "mean_us": float(lat["mean_us"]),
                            "agreement_cost": agree, "ratio_native": r_native, "ratio_python": r_python,
                            "model_bytes": int(exp[mesh]["model_bytes"][arm])}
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
        info = {"arms": per_arm, "knn": knn_lat, "knn_source": knn_src, "knn_table_bytes": exp[mesh]["knn_table_bytes"]}
        (mdir / "latency.json").write_text(json.dumps(info, indent=1, default=float), encoding="utf-8")
        arms_out[mesh] = {"file": _rel(mdir / "latency.json"), "knn_source": knn_src}
        print(f"  {mesh}: " + "; ".join(f"{a} p50 {per_arm[a]['p50_us']:.2f} us" for a in ARMS) +
              f"; knn: {knn_src}", flush=True)
    return {"dir": _rel(out), "latency": arms_out}


def body_score() -> Dict[str, Any]:
    R = ensure_frozen()["R"]
    out = STATE["dir"]
    chosen = STATE["out"]["train"]["chosen_arm"]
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
        sm = np.load(REPO / STATE["out"]["small"]["dir"] / f"picks_refs_{mesh}.npz")
        tr = np.load(REPO / STATE["out"]["train"]["dir"] / mesh / "picks.npz")
        lat = json.loads((REPO / STATE["out"]["latency"]["latency"][mesh]["file"]).read_text(encoding="utf-8"))
        cost = {"knn75": R.pick_cost(joined, plain, fr, sm["knn75"]),
                "knn_refit": R.pick_cost(joined, plain, fr, sm["knn_refit"]),
                "knn_refit_all": R.pick_cost(joined, plain, fr, sm["knn_refit_all"]),
                "linear": R.pick_cost(joined, plain, fr, sm["linear"]),
                "mlp188": R.pick_cost(joined, plain, fr, sm["mlp188"]),
                "rbf201": R.pick_cost(joined, plain, fr, sm["rbf201"])}
        for arm in ARMS:
            for s in seeds:
                cost[f"{arm}_seed{s}"] = R.pick_cost(joined, plain, fr, tr[f"{arm}_fresh_s{s}"])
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
            cost_s = cost[f"{chosen}_seed{s}"]
            ratio_s = ratios[f"{chosen}_seed{s}"]
            diff = PC.paired_ratio_difference(cost_s, ref_cost, sah, dir_index, counts, float(boot["level"]))
            if mesh == CLAIM:
                row = PC.claim_high_depth(ratio_s, ref_ratio, ratios["oracle"], diff["upper"], float(gate["gap_closed_min"]))
                upper_max = max(upper_max, diff["upper"])
                gap_min_seen = min(gap_min_seen, row["gap_closed"])
            else:
                row = PC.no_harm(ratio_s, ref_ratio, float(gate["no_harm_max"]))
            per_seed[str(s)] = {"ratio": ratio_s, "diff_vs_reference": diff, "row": row, "ok": bool(row["ok"])}
            all_ok = all_ok and bool(row["ok"])
        worst = max(seeds, key=lambda s: ratios[f"{chosen}_seed{s}"])
        arm_table = {arm: {"worst_seed_ratio": max(ratios[f"{arm}_seed{s}"] for s in seeds),
                           "per_seed_ratio": {str(s): ratios[f"{arm}_seed{s}"] for s in seeds}} for arm in ARMS}
        rows_out[mesh] = {"arm": chosen, "ratios_vs_sah": ratios, "reference": ref_name, "reference_ratio": ref_ratio,
                          "worst_seed": int(worst), "picker_worst_ratio": ratios[f"{chosen}_seed{worst}"],
                          "per_seed": per_seed, "unit_ok": bool(all_ok), "all_arms": arm_table,
                          "claim_upper_max": upper_max if mesh == CLAIM else None,
                          "claim_gap_closed_min": gap_min_seen if mesh == CLAIM else None,
                          "latency": lat["arms"], "knn_latency": lat["knn"], "knn_source": lat["knn_source"],
                          "counted_sah_per_view": float(np.mean(sah)), "fresh_views": int(len(fr)),
                          "fresh_directions": int(n_dirs)}
        print(f"  {mesh}: reference {ref_name} {ref_ratio:.5f}; {chosen} worst seed {worst} "
              f"{ratios[f'{chosen}_seed{worst}']:.5f}; unit_ok {all_ok}", flush=True)
    path = out / "scores.json"
    path.write_text(json.dumps(rows_out, indent=1, default=float), encoding="utf-8")
    return {"file": _rel(path), "arm": chosen}


def traversal_estimate_us(mesh: str) -> Optional[float]:
    """Per-view traversal time of the default SAH tree, from idea 81's record (sah_ns_per_ray x 64 x 64 rays)."""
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
    train = json.loads((REPO / out["train"]["dir"] / "selection.json").read_text(encoding="utf-8"))
    exp = out["export"]["export"]
    names = list(scores)
    chosen = out["train"]["chosen_arm"]
    rows = [{"unit": m, "unit_ok": 1.0 if scores[m]["unit_ok"] else 0.0} for m in names]
    result = GATE_SPEC.evaluate(rows, expected=9) if STATE["mode"] == "full" else None
    breakdown: Dict[str, Any] = {"per_mesh": {}, "chosen_arm": chosen, "mean_inner_ratio_by_arm": train["mean_inner_ratio_by_arm"],
                                 "device": "CPU only: tree ensembles of this size are a CPU method; no GPU arm",
                                 "traversal_estimate": "idea 81's sah_ns_per_ray x 64 x 64 rays; only meshes in 81's record"}
    lines = [f"# {IDEA.name} - summary ({STATE['mode']} run)", "", f"gate: {GATE}", "", DECLARED, "",
             f"Gated arm (chosen on inner-cap rows before any fresh view was scored): **{chosen}**. Mean inner ratio by arm: "
             + ", ".join(f"{a} {v:.5f}" for a, v in train["mean_inner_ratio_by_arm"].items()) + ".", "",
             "## Pick time, model size and training time per arm (native CPU, batch 1; p50 us)", "",
             "Feature build = the 8 view features (for gbt_rerank also the 8-nearest search and the pair features). Model "
             "evaluation = the tree walks and the reduction; the p50 of the model part is the full pick minus the build "
             "(a difference of two p50s, reported as such).", "",
             "| mesh | arm | build p50 us | pick p50 us | pick p95 us | build share | model share | "
             "ratio vs SAH (worst seed) | model bytes | knn-table bytes |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in names:
        s = scores[m]
        est = traversal_estimate_us(m)
        lat = s["latency"]
        per_arm = {}
        for arm in ARMS:
            L = lat[arm]
            build, full = L["build_p50_us"], L["p50_us"]
            model = max(full - build, 0.0)
            b_share = build / full if full > 0 else 0.0
            m_share = model / full if full > 0 else 0.0
            ratio = s["all_arms"][arm]["worst_seed_ratio"]
            per_arm[arm] = {"build_p50_us": build, "pick_p50_us": full, "pick_p95_us": L["p95_us"],
                            "model_p50_us": model, "build_share": b_share, "model_share": m_share,
                            "ratio_worst_seed": ratio, "model_bytes": L["model_bytes"],
                            "share_of_traversal_est": (full / est) if est else None}
            lines.append(f"| {m} | {arm} | {build:.3f} | {full:.3f} | {L['p95_us']:.3f} | {b_share:.2f} | {m_share:.2f} | "
                         f"{ratio:.5f} | {L['model_bytes']} | {exp[m]['knn_table_bytes']} |")
        if s["knn_latency"] is not None:
            feat4 = s["knn_latency"].get("features4") or {"p50_us": 0.0, "p95_us": 0.0}
            kp50 = s["knn_latency"]["knn"]["p50_us"] + feat4["p50_us"]
            lines.append(f"| {m} | knn_refit (feature build + lookup; {s['knn_source']}) | - | {kp50:.3f} | - | - | - | "
                         f"{s['ratios_vs_sah']['knn_refit']:.5f} | - | {exp[m]['knn_table_bytes']} |")
        gap = (s["reference_ratio"] - s["picker_worst_ratio"]) * 100.0
        decides = "quality of the pick" if abs(gap) >= 0.5 else "pick time share"
        breakdown["per_mesh"][m] = {"arms": per_arm, "gap_points_picker_vs_reference": gap, "decides": decides,
                                    "reference": s["reference"]}
        lines += ["", f"- {m}: the gated arm {chosen} is {gap:+.2f} points against the reference {s['reference']}; "
                      f"the part that decides here is the {decides}."]
    lines += ["", "## Training (CPU seconds, grid plus refit, per arm and mesh)", ""]
    for arm in ARMS:
        cpu = sum(train["per_mesh"][m][arm]["cpu_s_grid"] + train["per_mesh"][m][arm]["cpu_s_refit"]
                  for m in train["per_mesh"])
        lines.append(f"- {arm}: {cpu:.1f} s in total over {len(train['per_mesh'])} meshes")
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
    _stage("fresh_cap", body_fresh_cap, "fresh held-out cap directions, 2 degrees from 188's and 201's cap directions, counted by 188's tool"),
    _stage("small", body_small, "frozen kNN 75 (parity checked), kNN refitted, linear, 188's stored network, 201's stored network on fresh views"),
    _stage("train", body_train, "tree models fitted in the tabular environment (scripts/fit_trees.py): four arms, grids, inner rows only"),
    _stage("export", body_export, "queries, kNN table, expected picks per arm, rerank table for the native tool"),
    _stage("latency", body_latency, "native CPU pick timing per arm (idea 207's tool, build and model split); kNN by idea 188's tool"),
    _stage("score", body_score, "chosen arm, references, every seed, paired bootstrap over whole directions, gate rows"),
    _stage("summary", body_summary, "breakdown, gate_summary.md and the gate decision (GateSpec)"),
]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
