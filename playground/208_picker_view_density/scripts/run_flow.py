"""
Idea 208 - a measurement of view density. Does the stored-view table, and a forest, improve as training views are
allowed closer to the held-out test views? Idea 207's flow in five stages: pins, fresh_cap (test views), extra (nested
extra training views inside the cap, counted by idea 188's tool), small (the table at each level), train (the forest
at each level, fitted in the tabular environment by scripts/fit_trees.py), score and summary.

MEASUREMENT ONLY. PASS means the measurement is valid, never a win.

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
from typing import Any, Callable, Dict, List, Optional, Tuple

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
import tree_core as TC  # noqa: E402  (copied from idea 207)
import density_core as DC  # noqa: E402  (this idea)
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "density.json").read_text(encoding="utf-8"))
ORDER = tuple(sorted(CFG["meshes"], key=lambda m: CFG["triangles"][m]))
TOOL188 = REPO / CFG["tool_188"]
FIT = SCRIPTS / "fit_trees.py"
STORED75 = REPO / CFG["stored_75_dir"]
POSES72 = REPO / CFG["upstream_72_dir"]
CLAIM = CFG["frozen"]["claim_mesh"]
DIRS, SHELLS = PC.DIRS_PER_SHELL, PC.SHELLS
ORIG = DIRS * SHELLS  # 1440 views per mesh
PLANES = 153
UNIT_SHELL = PC.UNIT_SHELL
RAYS = int(CFG["rays"])
GAPS = tuple(float(g) for g in CFG["extra"]["gaps"])
LEVELS: Tuple[Tuple[str, Optional[float]], ...] = (("13", None),) + tuple((f"{g:g}", g) for g in GAPS)
TEST_VIEWS = int(CFG["fresh"]["directions"]) * SHELLS

GATE = ("idea 208, a measurement of view density: the stored-view table and a random forest at four extra-view levels "
        "(gaps 9, 6.5, 4 and 2 degrees from the held-out test views) against the baseline level 13 (no extra views), "
        "on fresh held-out cap views, for every mesh of the nine. PASS means the measurement is valid, never a win.")
DECLARED = ("Measurement only: valid means every mesh and level finished on all test views, the level-13 table is "
            "computed by idea 207's code path, no test direction is within its level's gap of an extra direction, and "
            "the pins match. Nothing is gated on which arm wins.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("unit_ok", "==", 1),),
    quantifier_phrase="for every mesh",
    min_units=9,
    model_scored=False,
    baseline="none: a measurement; the level-13 baseline is reported, not gated",
    notes="PASS means the measurement is valid, never a win",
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
    """scripts/fit_trees.py in the tabular interpreter: -B, a time limit, stdout and stderr to the log."""
    tab = REPO / CFG["tabular_python"]
    if not tab.is_file():
        raise Incomplete(f"the tabular environment is missing ({CFG['tabular_python']}); no forest is fitted with another "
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


def pinned(path: Path) -> Path:
    """Every file this idea reads from another idea or stage must be in pins (no unpinned read)."""
    rel = _rel(path)
    if rel not in CFG["pins"]:
        raise fc.StepFailed(f"{rel} is read from another idea but is not in pins")
    return path


def dense188_dir() -> Path:
    path = REPO / CFG["inputs_188"]["dense_dir"]
    if not path.is_dir():
        raise Incomplete(f"idea 188's dense folder is missing: {CFG['inputs_188']['dense_dir']}")
    return path


def prior_fresh_directions(section: str) -> np.ndarray:
    """Unique fresh held-out directions of an earlier idea (201 or 207), read per mesh from its pinned fresh.npz."""
    rows = []
    for mesh in ORDER:
        z = np.load(pinned(REPO / CFG[section]["fresh_dir"] / mesh / "fresh.npz"))
        rows.append(PC.unit_rows(z["key_direction"]))
    return np.unique(np.round(np.vstack(rows), 9), axis=0)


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


def assemble(mesh: str) -> Dict[str, Any]:
    """Rows of one mesh: idea 72's 1440 views, idea 188's dense views, this idea's 216 test views and the extra views
    of the stage 'extra'. fit = train minus inner cap, plus dense; fit_all = train plus dense (idea 207's refit-on-all)."""
    if mesh in _ASM:
        return _ASM[mesh]
    b = bundle(mesh)
    data = b["data"]
    dn = np.load(pinned(dense188_dir() / mesh / "dense.npz"))
    fr = np.load(REPO / STATE["out"]["fresh_cap"]["fresh"][mesh])
    ex = np.load(REPO / STATE["out"]["extra"]["files"][mesh])
    n0 = ORIG
    nd, nf, ne = int(len(dn["sah"])), int(len(fr["sah"])), int(len(ex["sah"]))
    joined_train = np.vstack([b["joined"], dn["joined"]])
    keep = PC.keep_planes(joined_train)
    joined = np.vstack([joined_train, fr["joined"], ex["joined"]])
    plain = np.concatenate([b["plain"], dn["plain"], fr["plain"], ex["plain"]])
    sah = np.concatenate([b["sah"], dn["sah"], fr["sah"], ex["sah"]])
    key_dir = np.vstack([np.asarray(data.key_direction, np.float64), dn["key_direction"], fr["key_direction"],
                         ex["key_direction"]])
    key_lr = np.concatenate([np.asarray(data.key_log_radius, np.float64), dn["key_log_radius"], fr["key_log_radius"],
                             ex["key_log_radius"]])
    shell = np.concatenate([np.asarray(data.shell_id, np.int64), dn["shell_id"].astype(np.int64),
                            fr["shell_id"].astype(np.int64), ex["shell_id"].astype(np.int64)])
    dir_id = np.concatenate([np.asarray(data.direction_id, np.int64), dn["direction_id"].astype(np.int64),
                             fr["direction_id"].astype(np.int64), ex["direction_id"].astype(np.int64)])
    dense_rows = np.arange(n0, n0 + nd, dtype=np.int64)
    test_rows = np.arange(n0 + nd, n0 + nd + nf, dtype=np.int64)
    extra_rows = np.arange(n0 + nd + nf, n0 + nd + nf + ne, dtype=np.int64)
    fit = np.concatenate([b["fit"], dense_rows])
    fit_all = np.concatenate([b["train"], dense_rows])
    PC.check_no_leak(fit, b["inner"], b["cap"])
    if set(test_rows.tolist()) & (set(fit.tolist()) | set(b["inner"].tolist()) | set(b["cap"].tolist())):
        raise fc.StepFailed(f"{mesh}: test rows overlap the fit, inner or cap rows")
    priced = priced_matrix(joined, plain)
    A = {"b": b, "data": data, "joined": joined, "plain": plain, "sah": sah, "priced": priced, "key_direction": key_dir,
         "key_log_radius": key_lr, "shell_id": shell, "direction_id": dir_id, "keep": keep, "fit": fit,
         "fit_all": fit_all, "inner": b["inner"], "cap": b["cap"], "fresh": test_rows, "extra_rows": extra_rows,
         "ex_dist": np.asarray(ex["dist"], np.float64), "n0": n0, "nd": nd, "nf": nf, "ne": ne}
    _ASM[mesh] = A
    return A


def level_sets(A: Dict[str, Any], gap: Optional[float]) -> Dict[str, np.ndarray]:
    """The row sets of one level: nested, so level g adds every extra view whose distance is at least g. Level 13
    (gap None) adds nothing: the same arrays idea 207 used."""
    if gap is None:
        extra = np.zeros(0, np.int64)
    else:
        extra = A["extra_rows"][DC.level_mask(A["ex_dist"], gap)]
    return {"fit": np.concatenate([A["fit"], extra]), "fit_all": np.concatenate([A["fit_all"], extra]),
            "train": np.concatenate([A["b"]["train"], extra]), "extra": extra}


def tune_refit(KNN: Any, view: Any, A: Dict[str, Any], grid: Dict[str, Any], store: np.ndarray) -> Dict[str, Any]:
    """k, beta and lam chosen on the inner cap rows, the store is the level's fit rows (idea 207's rule)."""
    table = []
    for bi, beta in enumerate(grid["beta"]):
        for k in sorted(int(v) for v in grid["k"]):
            for lam in sorted(float(v) for v in grid["lam"]):
                picks = np.asarray(KNN.fit_predict(view, store, A["inner"], A["priced"], k, beta, lam), np.int64)
                cost = A["priced"][A["inner"], picks]
                pooled = float(cost.sum() / A["sah"][A["inner"]].sum())
                table.append((pooled, k, lam, bi, beta))
    best = min(table, key=lambda r: (r[0], r[1], r[2], r[3]))
    return {"k": best[1], "beta": best[4], "lam": best[2], "inner_pooled": best[0], "grid_size": len(table)}


# -- stage bodies -------------------------------------------------------------------------------------------------

def body_pins() -> Dict[str, Any]:
    ensure_frozen()
    return {"pins": len(CFG["pins"]), "tool_188_built": TOOL188.is_file(),
            "tabular_python_present": (REPO / CFG["tabular_python"]).is_file()}


def body_fresh_cap() -> Dict[str, Any]:
    """Test views: 36 new held-out cap directions x 6 shells per mesh, 2 degrees from idea 188's cap directions and from
    idea 201's and idea 207's fresh directions, counted by idea 188's tool exactly as idea 207 does."""
    R = ensure_frozen()["R"]
    out = STATE["dir"]
    fcfg = CFG["fresh"]
    threads = max(1, os.cpu_count() or 1)
    old_prior = np.vstack([prior_fresh_directions("inputs_201"), prior_fresh_directions("inputs_207")])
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
        dn = np.load(pinned(dense188_dir() / mesh / "dense.npz"))
        key_dir = np.asarray(data.key_direction, np.float64)
        cap_dirs = PC.unit_rows(key_dir[b["cap"]])
        train_dirs = PC.unit_rows(key_dir[b["train"]])
        cap_y = float(fcfg["cap_unit_y"])
        if not (cap_dirs[:, 1] > cap_y).all():
            raise fc.StepFailed(f"{mesh}: an old cap direction has unit y at most {cap_y}")
        if not (train_dirs[:, 1] <= cap_y).all():
            raise fc.StepFailed(f"{mesh}: a training direction has unit y above {cap_y}")
        known = np.vstack([train_dirs, PC.unit_rows(dn["key_direction"])])
        old = np.vstack([cap_dirs, old_prior])
        guard = float(PC.min_angle_deg(train_dirs, cap_dirs).min())
        new = TC.split_fresh_cap_directions(int(fcfg["directions"]), old, known, guard, float(fcfg["min_gap_deg"]),
                                            int(fcfg["seed"]), cap_unit_y=cap_y, max_tries=int(fcfg["max_tries"]))
        try:
            leak = TC.check_fresh_leak(new, known, old, guard, float(fcfg["min_gap_deg"]))
        except ValueError as exc:
            raise fc.StepFailed(f"{mesh}: {exc}") from exc
        dv = PC.dense_views(new, poses, DIRS, SHELLS, UNIT_SHELL)
        if float(PC.min_angle_deg(dv["key_direction"], known).min()) < guard - 1e-9:
            raise fc.StepFailed(f"{mesh}: a test view is closer than the guard to training or dense views")
        nf = len(dv["fovy"])
        PC.write_poses(folder / "fresh_poses.csv", {k: dv[k] for k in ("eye", "target", "up", "fovy", "radius")},
                       f"test views for {mesh} (idea 208; not idea 207's views)")
        run_tool(TOOL188, ["--poses", folder / "fresh_poses.csv", "--out", folder / "x208", *mesh_args(mesh),
                           *counting_args(threads), "--sah"], folder / "fresh.log")
        fcost = R.joined_matrix(R.read_costs_bin(folder / "x208_costs.bin", nf))
        fplain = R.read_plain_csv(folder / "x208_plain.csv", nf)
        fsah = read_csv_column(folder / "x208_sah.csv", "sah_composite")
        np.savez(folder / "fresh.npz", joined=fcost, plain=fplain, sah=fsah, key_direction=dv["key_direction"],
                 key_log_radius=dv["key_log_radius"], shell_id=dv["shell_id"], direction_id=dv["direction_id"])
        np.savez(folder / "test_directions.npz", directions=new)
        files[mesh] = _rel(folder / "fresh.npz")
        summary[mesh] = {"test_directions": int(len(new)), "test_views": int(nf), "guard_deg": guard,
                         **{k: float(v) for k, v in leak.items()}}
        print(f"  {mesh}: {nf} test views counted; guard {guard:.2f} degrees", flush=True)
    return {"dir": _rel(out), "fresh": files, "summary": summary}


def body_extra() -> Dict[str, Any]:
    """Extra training views per gap level, nested by realised distance to the test directions; counted by 188's tool
    (one call per mesh for the union). Counting seconds are measured here."""
    out = STATE["dir"]
    ecfg = CFG["extra"]
    threads = max(1, os.cpu_count() or 1)
    files: Dict[str, str] = {}
    per_mesh: Dict[str, Any] = {}
    counting_s = 0.0
    for mesh in active():
        folder = out / mesh
        folder.mkdir(parents=True, exist_ok=True)
        test = np.load(REPO / STATE["out"]["fresh_cap"]["dir"] / mesh / "test_directions.npz")["directions"]
        existing = np.zeros((0, 3), np.float64)
        pools: Dict[str, int] = {}
        for i, g in enumerate(GAPS):
            new = DC.split_extra_directions(int(ecfg["directions_per_level"]), g, test, existing,
                                            int(ecfg["seed_base"]) + i, cap_unit_y=float(ecfg["cap_unit_y"]),
                                            spacing_deg=float(ecfg["spacing_deg"]), max_tries=int(ecfg["max_tries"]),
                                            max_deg=GAPS[i - 1] if i else None)  # pool fills the band to the next larger gap
            pools[f"{g:g}"] = int(len(new))
            existing = np.vstack([existing, new])
        viol = DC.leak_violations(existing, test, GAPS)
        if viol:
            raise fc.StepFailed(f"{mesh}: leak check failed: " + "; ".join(viol))
        dist_dir = DC.nearest_distance_deg(existing, test)
        poses = PC.read_poses(pinned(POSES72 / mesh / "poses.csv"))
        dv = PC.dense_views(existing, poses, DIRS, SHELLS, UNIT_SHELL)
        nE = len(dv["fovy"])
        view_dist = DC.nearest_distance_deg(dv["key_direction"], test)
        PC.write_poses(folder / "extra_poses.csv", {k: dv[k] for k in ("eye", "target", "up", "fovy", "radius")},
                       f"extra training views for {mesh} (idea 208)")
        t0 = time.perf_counter()
        run_tool(TOOL188, ["--poses", folder / "extra_poses.csv", "--out", folder / "x208e", *mesh_args(mesh),
                           *counting_args(threads), "--sah"], folder / "extra.log")
        secs = time.perf_counter() - t0
        counting_s += secs
        R = ensure_frozen()["R"]
        joined = R.joined_matrix(R.read_costs_bin(folder / "x208e_costs.bin", nE))
        plain = R.read_plain_csv(folder / "x208e_plain.csv", nE)
        sah = read_csv_column(folder / "x208e_sah.csv", "sah_composite")
        np.savez(folder / "extra.npz", joined=joined, plain=plain, sah=sah, key_direction=dv["key_direction"],
                 key_log_radius=dv["key_log_radius"], shell_id=dv["shell_id"], direction_id=dv["direction_id"],
                 dist=view_dist)
        files[mesh] = _rel(folder / "extra.npz")
        per_mesh[mesh] = {"pools": pools, "directions": int(len(existing)), "views": int(nE),
                          "per_level_directions": {f"{g:g}": int(np.sum(dist_dir >= g - 1e-9)) for g in GAPS},
                          "counting_seconds": secs, "min_distance_deg": float(dist_dir.min()),
                          "leak_check": "passed"}
        print(f"  {mesh}: {len(existing)} extra directions, {nE} views, counted in {secs:.1f} s", flush=True)
    return {"dir": _rel(out), "files": files, "per_mesh": per_mesh, "counting_seconds_total": counting_s}


def body_small() -> Dict[str, Any]:
    F = ensure_frozen()
    KNN, R = F["KNN"], F["R"]
    out = STATE["dir"]
    grid = CFG["knn_grid"]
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
        picks: Dict[str, np.ndarray] = {}
        info: Dict[str, Any] = {}
        test_key = A["key_direction"][A["fresh"]]
        for L, g in LEVELS:
            S = level_sets(A, g)
            knn75 = np.asarray(KNN.fit_predict(view, S["train"], A["fresh"], A["priced"], p75["k"], p75["beta"],
                                               p75["lam"]), np.int64)
            refit = tune_refit(KNN, view, A, grid, S["fit"])
            knn_all = np.asarray(KNN.fit_predict(view, S["fit_all"], A["fresh"], A["priced"], refit["k"], refit["beta"],
                                                 refit["lam"]), np.int64)
            picks[f"knn75_{L}"] = knn75
            picks[f"knn_refit_all_{L}"] = knn_all
            dist = DC.nearest_distance_deg(test_key, A["key_direction"][S["fit_all"]])
            if g is not None and float(np.min(dist)) < float(g) - 1e-4:
                raise fc.StepFailed(f"{mesh} level {L}: a stored view is {float(np.min(dist)):.4f} degrees from a test view, "
                                    f"closer than the level's gap of {g} degrees (leak)")
            extra_dirs = int(len(S["extra"]) // SHELLS)
            info[L] = {"gap_deg": g, "extra_views": int(len(S["extra"])), "extra_directions": extra_dirs,
                       "stored_rows_refit_all": int(len(S["fit_all"])), "stored_rows_knn75": int(len(S["train"])),
                       "fit_rows_tuning": int(len(S["fit"])), "refit": refit,
                       "nearest_stored_deg_median": float(np.median(dist)), "nearest_stored_deg_min": float(dist.min()),
                       "same_path_as_207_level13": bool(np.array_equal(S["train"], data.train_rows)) if g is None else None,
                       "table_bytes": DC.knn_table_bytes(int(len(S["fit_all"])), int(len(A["keep"])))}
            print(f"  {mesh} level {L}: refit k={refit['k']} beta={refit['beta']} lam={refit['lam']}; extra views "
                  f"{len(S['extra'])}; nearest stored median {float(np.median(dist)):.2f} degrees", flush=True)
        np.savez(out / f"picks_{mesh}.npz", **picks)
        result[mesh] = {"frozen75": {k: v for k, v in p75.items() if k != "table"}, "cap_ratio_75": ratio75,
                        "levels": info}
    return {"dir": _rel(out), "result": result}


def body_train() -> Dict[str, Any]:
    ensure_frozen()
    out = STATE["dir"]
    timeout = float(CFG["fit"]["level_timeout_s"])
    summary: Dict[str, Any] = {}
    for mesh in active():
        A = assemble(mesh)
        mdir = out / mesh
        keep = np.asarray(A["keep"], np.int64)
        priced = A["priced"]
        summary[mesh] = {}
        for L, g in LEVELS:
            S = level_sets(A, g)
            ldir = mdir / L
            ldir.mkdir(parents=True, exist_ok=True)
            fit, inner, fr = S["fit"], A["inner"], A["fresh"]
            inp = ldir / "fit_input.npz"
            np.savez(inp, fit_dir=A["key_direction"][fit], fit_logr=A["key_log_radius"][fit], fit_sah=A["sah"][fit],
                     fit_cost=priced[fit][:, keep], inner_dir=A["key_direction"][inner],
                     inner_logr=A["key_log_radius"][inner], inner_sah=A["sah"][inner],
                     inner_cost=priced[inner][:, keep], fresh_dir=A["key_direction"][fr],
                     fresh_logr=A["key_log_radius"][fr], keep=keep)
            run_tabular(["--input", inp, "--out", ldir], ldir / "fit.log", timeout)
            res = json.loads((ldir / "result.json").read_text(encoding="utf-8"))
            summary[mesh][L] = {"chosen_setting": res["chosen_setting"], "fit_rows": res["fit_rows"],
                                "inner_rows": res["inner_rows"], "cpu_s": res["cpu_s"],
                                "inner_mean": res["grid"][res["chosen_setting_index"]]["inner_mean"],
                                "nodes_mean": res["grid"][res["chosen_setting_index"]]["nodes_mean"]}
            print(f"  {mesh} level {L}: forest setting {res['chosen_setting']}, {res['cpu_s']:.0f} CPU s", flush=True)
    path = out / "train_summary.json"
    path.write_text(json.dumps(summary, indent=1, default=float), encoding="utf-8")
    return {"dir": _rel(out), "summary": _rel(path)}


def body_score() -> Dict[str, Any]:
    R = ensure_frozen()["R"]
    out = STATE["dir"]
    scores: Dict[str, Any] = {}
    seeds = CFG["seeds"]
    for mesh in active():
        A = assemble(mesh)
        fr = A["fresh"]
        joined, plain = A["joined"], A["plain"]
        sah = A["sah"][fr]
        oracle_r = PC.pooled_ratio(R.oracle_cost(joined, plain, fr), sah)
        sm = np.load(REPO / STATE["out"]["small"]["dir"] / f"picks_{mesh}.npz")
        small_info = STATE["out"]["small"]["result"][mesh]["levels"]
        levels: Dict[str, Any] = {}
        for L, g in LEVELS:
            tr = np.load(REPO / STATE["out"]["train"]["dir"] / mesh / L / "picks.npz")
            rf = {str(s): PC.pooled_ratio(R.pick_cost(joined, plain, fr, tr[f"fresh_s{s}"]), sah) for s in seeds}
            levels[L] = {"knn75": PC.pooled_ratio(R.pick_cost(joined, plain, fr, sm[f"knn75_{L}"]), sah),
                         "knn_refit_all": PC.pooled_ratio(R.pick_cost(joined, plain, fr, sm[f"knn_refit_all_{L}"]), sah),
                         "rf_pick_by_seed": rf, "rf_pick_worst": max(rf.values()),
                         **{k: small_info[L][k] for k in ("gap_deg", "extra_views", "extra_directions",
                                                          "stored_rows_refit_all", "nearest_stored_deg_median",
                                                          "nearest_stored_deg_min", "table_bytes")}}
        ev = [levels[L]["extra_views"] for L, _ in LEVELS]
        views_ok = len(fr) == TEST_VIEWS and all(
            len(sm[f"knn75_{L}"]) == TEST_VIEWS and len(sm[f"knn_refit_all_{L}"]) == TEST_VIEWS and
            len(np.load(REPO / STATE["out"]["train"]["dir"] / mesh / L / "picks.npz")[f"fresh_s{seeds[0]}"]) == TEST_VIEWS
            for L, _ in LEVELS)
        extra_ok = ev[0] == 0 and all(ev[i] > ev[i - 1] for i in range(1, len(ev)))
        leak_ok = STATE["out"]["extra"]["per_mesh"][mesh]["leak_check"] == "passed"
        unit_ok = bool(views_ok and extra_ok and leak_ok)  # an invalid mesh fails the gate
        scores[mesh] = {"oracle": oracle_r, "plain": PC.pooled_ratio(plain[fr], sah), "levels": levels,
                        "test_views": int(len(fr)), "unit_ok": unit_ok}
        print(f"  {mesh}: oracle {oracle_r:.5f}; table at 13 {levels['13']['knn_refit_all']:.5f}, at 2 "
              f"{levels['2']['knn_refit_all']:.5f}", flush=True)
    path = out / "scores.json"
    path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
    return {"file": _rel(path)}


def _share_text(share: float) -> str:
    """The deciding band on the table's share of the 13-to-oracle gap closed at 2 degrees."""
    if not np.isfinite(share):
        return "no gap to close on this mesh"
    if share >= 0.5:
        return "mainly view density"
    if share < 0.1:
        return "not view density"
    return "both"


def _pct(share: float) -> str:
    return "n/a" if not np.isfinite(share) else f"{100.0 * share:.0f} %"


def _mesh_block(lv: Dict[str, Any], oracle: float) -> Dict[str, Dict[str, float]]:
    """Per level: ratios, gap closed against level 13, and the realised nearest-stored-view distances."""
    r13 = lv["13"]
    block: Dict[str, Dict[str, float]] = {}
    for L, _ in LEVELS:
        x = lv[L]
        block[L] = {"extra": float(x["extra_views"]), "table": float(x["knn_refit_all"]),
                    "table_closed": DC.gap_closed(r13["knn_refit_all"], x["knn_refit_all"], oracle),
                    "knn75": float(x["knn75"]), "forest": float(x["rf_pick_worst"]),
                    "forest_closed": DC.gap_closed(r13["rf_pick_worst"], x["rf_pick_worst"], oracle),
                    "oracle": float(oracle), "median": float(x["nearest_stored_deg_median"]),
                    "min": float(x["nearest_stored_deg_min"])}
    return block


def _block_table(title: str, block: Dict[str, Dict[str, float]]) -> List[str]:
    out = [f"### {title}", "",
           "| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | "
           "forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for L, _ in LEVELS:
        b = block[L]
        out.append(f"| {L} | {b['extra']:.0f} | {b['table']:.5f} | {_pct(b['table_closed'])} | {b['knn75']:.5f} | "
                   f"{b['forest']:.5f} | {_pct(b['forest_closed'])} | {b['oracle']:.5f} | {b['median']:.2f} | "
                   f"{b['min']:.2f} |")
    return out + [""]


def _sentence(name: str, block: Dict[str, Dict[str, float]]) -> str:
    b13, b65, b2 = block["13"], block["6.5"], block["2"]
    return (f"- {name}: halving the gap from 13 to 6.5 degrees moves the table from {b13['table']:.4f} to "
            f"{b65['table']:.4f} and the forest from {b13['forest']:.4f} to {b65['forest']:.4f}; the oracle is "
            f"{b13['oracle']:.4f}. At 2 degrees the table closes {_pct(b2['table_closed'])} of the gap and the forest "
            f"{_pct(b2['forest_closed'])}: {_share_text(b2['table_closed'])}.")


def body_summary() -> Dict[str, Any]:
    ctx: Context = STATE["ctx"]
    out = STATE["out"]
    scores = json.loads((REPO / out["score"]["file"]).read_text(encoding="utf-8"))
    names = list(scores)
    rows = [{"unit": m, "unit_ok": 1.0 if scores[m]["unit_ok"] else 0.0} for m in names]
    result = GATE_SPEC.evaluate(rows, expected=9) if STATE["mode"] == "full" else None
    pool_lv: Dict[str, Dict[str, float]] = {}
    for L, _ in LEVELS:
        pool_lv[L] = {"extra_views": float(np.mean([scores[m]["levels"][L]["extra_views"] for m in names])),
                      "knn_refit_all": float(np.mean([scores[m]["levels"][L]["knn_refit_all"] for m in names])),
                      "knn75": float(np.mean([scores[m]["levels"][L]["knn75"] for m in names])),
                      "rf_pick_worst": float(np.mean([scores[m]["levels"][L]["rf_pick_worst"] for m in names])),
                      "nearest_stored_deg_median": float(np.mean([scores[m]["levels"][L]["nearest_stored_deg_median"]
                                                                  for m in names])),
                      "nearest_stored_deg_min": float(np.min([scores[m]["levels"][L]["nearest_stored_deg_min"]
                                                              for m in names]))}
    pool_oracle = float(np.mean([scores[m]["oracle"] for m in names]))
    pooled_block = _mesh_block(pool_lv, pool_oracle)
    lines = [f"# {IDEA.name} - summary ({STATE['mode']} run)", "", f"gate: {GATE}", "", DECLARED, "",
             "## Pooled over meshes", "",
             "Pooled ratios are means of the per-mesh ratios; the pooled minimum distance is the smallest over meshes.",
             "", *_block_table("Pooled", pooled_block), "## Per mesh", ""]
    for m in names:
        lines += _block_table(m, _mesh_block(scores[m]["levels"], scores[m]["oracle"]))
    lines += ["## Read-out", ""]
    for m in names:
        lines.append(_sentence(m, _mesh_block(scores[m]["levels"], scores[m]["oracle"])))
    lines += [_sentence("Pooled", pooled_block), ""]
    counting = STATE["out"]["extra"]["counting_seconds_total"]
    lines += [f"Counting the extra views (idea 188's tool, all levels, all meshes): {counting:.1f} s.", "",
              "## Gate", ""]
    if result is not None:
        lines.append(f"Decision: {result.verdict}. {DECLARED}")
    else:
        lines.append("Quick run: wiring only, never a verdict.")
    report = ctx.stage_dir / "density_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    (ctx.stage_dir / "density.json").write_text(json.dumps({"pooled": pool_lv, "pooled_block": pooled_block,
                                                            "per_mesh": scores}, indent=1, default=float),
                                                encoding="utf-8")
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
    _stage("fresh_cap", body_fresh_cap, "test views: 36 new cap directions x 6 shells, 2 degrees from 188's, 201's and 207's directions, counted"),
    _stage("extra", body_extra, "nested extra training views per gap level, leak-checked, counted by 188's tool (one call per mesh)"),
    _stage("small", body_small, "table at every level: frozen kNN 75 and the refit kNN on all rows, nearest-stored distances, table bytes"),
    _stage("train", body_train, "forest (random forest on the pick) per level, fitted in the tabular environment on the inner rows"),
    _stage("score", body_score, "every arm and level on the same test views; oracle; per-seed forest ratios"),
    _stage("summary", body_summary, "pooled and per-mesh read-out, gap closed, the density-or-model sentence, GateSpec validity"),
]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
