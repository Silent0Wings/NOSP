"""
Idea 192, step 1 (plan_192 stages 1, 3, 4 and 5): the source pins, the labels on fresh texture seeds on the coarse path
(113's stored walk) and the fine path (each step split into 8), the GPU training of the learned residency models, and the
untimed pre-check count. The C++ tool (x192), the schedule stage and every timing stage are NOT built here: they are built
only if the count shows room of 2 % or more on the coarse path in every tier.

The verdict is about the count only: PASS means the count is VALID. The room, the charge ratio against the cap of 1.5, the
decision cost and the build rule go into the detail and the key metrics and never into the verdict word.

    python scripts/run_flow.py --quick          one mesh, one texture seed, 3 training steps; wiring only; never a verdict
    python scripts/run_flow.py                  the full count (9 meshes, 3 texture seeds, 2 paths, 3 model seeds)
    python scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.dont_write_bytecode = True  # never write __pycache__ into idea 113's or 187's folders

import flow_common as fc  # noqa: E402  (_shared, read only)
import timed_retry_core as T  # noqa: E402  (this idea's pure helpers)
import train_gpu as TG  # noqa: E402  (this idea's GPU work, through gpu_train.py)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "mip_residency_timed_retry.json").read_text(encoding="utf-8"))
BASE, MIPS = int(CFG["base_side"]), int(CFG["mips"])
HEIGHT = int(CFG["height"])
FIRST = int(CFG["first_scored_view"])
N_IDS = int(CFG["direction_ids"])
SHARE = float(CFG["budget_share"])
CAP = float(CFG["waste_cap"])
THRESHOLD = float(CFG["build_threshold_pct"])
BOOT_N, BOOT_SEED = int(CFG["bootstrap"]["resamples"]), int(CFG["bootstrap"]["seed"])
LEVEL = float(CFG["bootstrap"]["level"])
SUB = int(CFG["fine"]["sub_views"])
HELD_FRACTION = float(CFG["held_fraction"])
MODEL_SEEDS = [int(s) for s in CFG["model_seeds"]]
PATHS = ("coarse", "fine")
KEYS = ("need", "views", "direction_index", "pos", "fwd", "rig", "radius", "fovy", "centres", "sizes")
FIELDS = ("missed", "prefetch", "stall_charged", "charged", "charged_first", "missed_calls", "prefetch_calls",
          "stall_calls", "views")
ARM_NAMES = ("feedback", "oracle", "distance", "constant", "learned")

GATE = ("idea 192, step 1: validity of the untimed pre-check count for the timed retry of loser 113 (plan_192 sections 3 to "
        "5, stages 1, 3, 4 and 5): for every mesh of idea 113's stored output (9 meshes), the need masks recomputed from the "
        "stored poses and patches equal the stored ones; the 1 % byte budget binds on every fresh texture seed (20280100, "
        "20280200, 20280300) and on both camera paths (113's stored walk and each of its steps split into 8); and the "
        "learned arm is not degenerate for any of its 3 model seeds. PASS means only that the count is VALID. The room of "
        "the learned arm against the previous-frame feedback, the charged upload ratio against the cap of 1.5, the decision "
        "cost and the build rule are reported in the detail and the key metrics, never in the verdict.")
DECLARED = ("COUNT ONLY, step 1 of plan 192. PASS means the count is VALID, never that 113 or any method wins. The build "
            "decision (room on the coarse path in every tier: build the tool; under 2 %: 192 rests; mixed: to the owner) "
            "is written in the detail. The fine path is reported only. Not built here: the C++ tool, the schedule and the "
            "timing stages.")
OUTCOME = {
    "room": "room on the coarse path in every tier: build the tool (the owner decides the next step)",
    "rest": "under 2 % on the coarse path in every tier: 192 rests",
    "owner": "mixed tiers: to the owner",
    "blocked": "no finite value: blocked",
}

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("labels_equal_113", "==", 1), Criterion("budget_binding", "==", 1),
              Criterion("learned_not_degenerate", "==", 1)),
    quantifier_phrase="for every mesh",
    min_units=9,
    model_scored=False,
    baseline="none: a validity count",
    notes="one row per mesh: the labels reproduce 113's stored need masks, the 1 % budget binds on every texture seed and "
          "path, and the learned arm is not degenerate for any model seed, texture seed and path; the room and the charge "
          "ratio are reported, never gated",
)

STATE: Dict[str, Any] = {}  # set by each stage wrapper: dir, out, mode, metrics, ctx


# -- helpers --------------------------------------------------------------------------------------------------------------
def load_private(name: str, rel: str) -> Any:
    """A module of another idea, loaded by path under a private name. Read only. No bytecode is written."""
    sys.dont_write_bytecode = True
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def core113() -> Any:
    return load_private("idea113_core_for_idea192", CFG["core_113"])


def core187() -> Any:
    return load_private("idea187_core_for_idea192", CFG["core_187"])


def mode() -> str:
    return STATE["mode"]


def seeds_for(run_mode: str) -> List[int]:
    seeds = [int(s) for s in CFG["fresh_seeds"]]
    return seeds[:1] if run_mode == "quick" else seeds


def train_steps(run_mode: str) -> int:
    return int(CFG["train"]["quick_max_steps"]) if run_mode == "quick" else int(CFG["train"]["max_steps"])


def combo(mesh: str, seed: int, path: str) -> str:
    return f"{mesh}|{int(seed)}|{path}"


def safe(key: str) -> str:
    return key.replace("|", "_")


def build_rule(values: Dict[str, float]) -> str:
    """room when every tier is at or above the threshold (2 % exactly reads as room), rest when every tier is under it,
    owner when the tiers are mixed, blocked when a value is not finite."""
    vals = [float(v) for v in values.values()]
    if not vals or any(not math.isfinite(v) for v in vals):
        return "blocked"
    if all(v >= THRESHOLD for v in vals):
        return "room"
    if all(v < THRESHOLD for v in vals):
        return "rest"
    return "owner"


def mesh_specs(run_mode: str) -> List[Dict[str, str]]:
    if run_mode == "quick":
        return [{"name": "quick_pair", "tier": "quick", "path": CFG["quick_data"]}]
    return [{"name": m, "tier": m.split("_")[0], "path": CFG["data_template"].format(mesh=m)} for m in CFG["meshes"]]


def load_mesh(name: str) -> Dict[str, np.ndarray]:
    spec = next(s for s in mesh_specs(mode()) if s["name"] == name)
    with np.load(REPO / spec["path"]) as z:
        return {k: np.array(z[k]) for k in KEYS}


def pin_problems(pins: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """(unpinned, bad): an empty pin is unpinned (INCOMPLETE); a missing or changed file is bad (ERROR)."""
    unpinned: List[str] = []
    bad: List[str] = []
    for rel, want in pins.items():
        path = REPO / rel
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            bad.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            bad.append(f"{rel} changed (pinned {want})")
    return unpinned, bad


def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def _dump(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def gpu_device() -> Dict[str, Any]:
    """The CUDA device record, or BLOCKED. No CPU training anywhere: a CPU record is refused."""
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN", "").strip() == "1":
        raise Incomplete("BLOCKED: NOSP_ALLOW_CPU_TRAIN=1 is set; CPU training is not allowed in this idea (owner rule)")
    import gpu_train as GT  # type: ignore  (playground/_shared on sys.path)
    try:
        rec = GT.resolve_device("cuda")
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: no CUDA device for the network work ({exc})") from None
    if rec.get("device") != "cuda" or bool(rec.get("cpu_fallback")):
        raise Incomplete("BLOCKED: the device record is not CUDA; CPU network work is not allowed")
    return rec


def read_plan_safely() -> Any:
    """The ASUS power plan, read only. It never fails the run."""
    try:
        import power_guard as PG  # type: ignore  (_shared)
        return PG.read_plan()
    except Exception as exc:  # read only: the run goes on whatever the reading gives
        return f"unread: {type(exc).__name__}"


def _shape_problems(name: str, d: Dict[str, np.ndarray]) -> List[str]:
    need = d["need"]
    if need.ndim != 3 or need.shape[2] != MIPS:
        return [f"{name}: need has shape {need.shape}, expected (views, textures, {MIPS})"]
    views, tex = need.shape[0], need.shape[1]
    problems: List[str] = []
    if d["pos"].shape != (views, 3) or d["fwd"].shape != (views, 3):
        problems.append(f"{name}: pos or fwd does not have shape ({views}, 3)")
    if d["direction_index"].shape != (views,):
        problems.append(f"{name}: direction_index has shape {d['direction_index'].shape}")
    elif views and (int(d["direction_index"].min()) < 0 or int(d["direction_index"].max()) >= N_IDS):
        problems.append(f"{name}: direction_index outside 0..{N_IDS - 1}")
    if d["centres"].shape != (tex, 3) or d["sizes"].shape != (tex,):
        problems.append(f"{name}: centres or sizes do not match {tex} textures")
    return problems


def pct(values: List[float]) -> Dict[str, float]:
    arr = np.asarray(values, np.float64)
    return {"p50": float(np.percentile(arr, 50)), "p95": float(np.percentile(arr, 95)), "n": int(arr.size)}


def measure_costs(core: Any, state: Dict[str, np.ndarray], feats: np.ndarray, need: np.ndarray, bytes_: np.ndarray,
                  budget: float, rec: Dict[str, Any]) -> Dict[str, Any]:
    """Decision cost per view in microseconds for one combination: the network's forward on the GPU at batch 1 (input and
    answer moved, synchronized), on the CPU at batch 1 (one torch thread), batched on the GPU per view, and the feedback plan
    step (113's baseline_score plus plan_residency), which is Python here, not the C++ tool. Inference only."""
    rows = np.asarray(feats[FIRST:], np.float32)
    dec = TG.measure_decision_costs(state, rows, rec, int(CFG["cost"]["reps"]), int(CFG["cost"]["warmup"]))
    times: List[float] = []
    resident = np.zeros(need.shape[1:], bool)
    for v in range(FIRST, need.shape[0]):
        t0 = time.perf_counter()
        score = core.baseline_score(need[v - 1], resident, MIPS)
        resident = core.plan_residency(score, bytes_, budget)
        times.append((time.perf_counter() - t0) * 1e6)
    dec["feedback_plan_python_us"] = pct(times)
    dec["textures"] = int(need.shape[1])
    return dec


def part_table(res: Dict[str, Dict[str, Any]], tier_keys: List[Tuple[str, str, List[str]]]) -> Dict[str, Any]:
    """Per path and tier and arm: bytes and calls summed over the tier's combinations (the learned arm is the mean over its
    model seeds), shares of the charged bytes (prefetch against stall), calls per scored view, and the peak resident bytes
    (budget plus the largest stall of one view; the largest over combinations and model seeds)."""
    out: Dict[str, Any] = {}
    for path, tier, keys in tier_keys:
        row: Dict[str, Any] = {}
        for arm in ARM_NAMES:
            names = [f"learned_seed{s}" for s in MODEL_SEEDS] if arm == "learned" else [arm]
            acc = {f: 0.0 for f in FIELDS}
            peak = 0.0
            for k in keys:
                for nm in names:
                    rec_arm = res[k]["arms"][nm]
                    for f in FIELDS:
                        acc[f] += float(rec_arm[f])
                    peak = max(peak, float(res[k]["budget_bytes"]) + float(rec_arm["stall_peak"]))
            for f in FIELDS:
                acc[f] /= float(len(names))
            views = max(acc["views"], 1.0)
            sh = T.shares({"prefetch": acc["prefetch"], "stall": acc["stall_charged"]})
            row[arm] = {"missed_bytes": acc["missed"], "prefetch_bytes": acc["prefetch"],
                        "stall_charged_bytes": acc["stall_charged"], "charged_bytes": acc["charged"],
                        "charged_first_view_bytes": acc["charged_first"],
                        "share_prefetch": sh["prefetch"], "share_stall": sh["stall"],
                        "missed_calls_per_view": acc["missed_calls"] / views,
                        "prefetch_calls_per_view": acc["prefetch_calls"] / views,
                        "stall_calls_per_view": acc["stall_calls"] / views,
                        "charged_calls_per_view": (acc["prefetch_calls"] + acc["stall_calls"]) / views,
                        "peak_resident_bytes": peak}
        out.setdefault(path, {})[tier] = row
    return out


# -- stage bodies ---------------------------------------------------------------------------------------------------------
def body_source() -> Dict[str, Any]:
    run_mode = mode()
    pins = CFG["quick_pins"] if run_mode == "quick" else CFG["pins"]
    unpinned, bad = pin_problems(pins)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned))
    c113 = json.loads((REPO / CFG["config_113"]).read_text(encoding="utf-8"))
    for key in ("base_side", "mips", "width", "height"):
        if int(c113[key]) != int(CFG[key]):
            raise fc.StepFailed(f"{key}: 113 has {c113[key]}, this idea has {CFG[key]}")
    if float(c113["textures_per_triangle"]) != float(CFG["textures_per_triangle"]):
        raise fc.StepFailed("textures_per_triangle differs from idea 113")
    if [float(x) for x in c113["patch_size_range"]] != [float(x) for x in CFG["patch_size_range"]]:
        raise fc.StepFailed("patch_size_range differs from idea 113")
    # Whole ranges: each fresh seed plus the mesh index 0..8 must avoid 113's seed and idea 187's seeds (same ranges).
    banned = set()
    for lo_b, hi_b in CFG["seed_ranges_banned"]:
        banned.update(range(int(lo_b), int(hi_b) + 1))
    for s in CFG["fresh_seeds"]:
        for i in range(len(CFG["meshes"])):
            if int(s) + i in banned:
                raise fc.StepFailed(f"fresh seed {s} with mesh index {i} falls in a banned seed range")
    if len({int(s) for s in CFG["fresh_seeds"]}) != len(CFG["fresh_seeds"]):
        raise fc.StepFailed("fresh texture seeds must be distinct")
    meshes: List[Dict[str, Any]] = []
    ids: set = set()
    for spec in mesh_specs(run_mode):
        if not (REPO / spec["path"]).is_file():
            raise Incomplete(f"{spec['path']} is missing")
        d = load_mesh(spec["name"])
        problems = _shape_problems(spec["name"], d)
        if problems:
            raise fc.StepFailed("; ".join(problems))
        ids.update(int(x) for x in np.unique(d["direction_index"]))
        meshes.append({"name": spec["name"], "tier": spec["tier"], "textures": int(d["need"].shape[1]),
                       "views": int(d["need"].shape[0]), "data": spec["path"]})
    # Idea 187's check, restored: the stored data holds exactly direction ids 0..35 (quick: a subset).
    if run_mode == "full" and ids != set(range(N_IDS)):
        raise fc.StepFailed(f"the stored meshes hold {len(ids)} distinct direction ids (max {max(ids)}); the config says "
                            f"{N_IDS} (0..{N_IDS - 1})")
    if run_mode == "quick" and not ids <= set(range(N_IDS)):
        raise fc.StepFailed(f"the quick pair holds direction ids outside 0..{N_IDS - 1}")
    if run_mode == "full":
        short = [t for t in CFG["tiers"] if sum(1 for m in meshes if m["tier"] == t) != 3]
        if short:
            raise Incomplete("tier shortfall: " + ", ".join(short))
    rec = gpu_device()  # a missing GPU blocks the run here, before any labels are made
    print(f"  {len(meshes)} meshes read from idea 113's stored output; {len(ids)} direction ids; GPU {rec['device_name']}",
          flush=True)
    return {"meshes": meshes, "direction_ids_in_data": len(ids), "device_name": rec["device_name"]}


def body_labels() -> Dict[str, Any]:
    """Need masks on each fresh texture seed for the coarse path (113's stored walk) and the fine path, and the training pairs
    of a 2000-view synthetic path for each (the fine training path is 113's training path construction, fine-stepped)."""
    core = core113()
    lo, hi = CFG["patch_size_range"]
    run_mode = mode()
    seeds = seeds_for(run_mode)
    equal: Dict[str, bool] = {}
    files: Dict[str, str] = {}
    folder = STATE["dir"] / "labels"
    folder.mkdir(parents=True, exist_ok=True)
    for index, m in enumerate(STATE["out"]["meshes"]):
        d = load_mesh(m["name"])
        n_tex = int(d["need"].shape[1])
        rig, radius, fovy = d["rig"], float(d["radius"]), float(d["fovy"])
        stored = core.wanted_mips(d["pos"], d["fwd"], d["centres"], d["sizes"], fovy, HEIGHT, BASE, MIPS)
        equal[m["name"]] = bool(np.array_equal(core.need_masks(stored, MIPS), d["need"].astype(bool)))
        print(f"  {m['name']}: stored need masks {'equal' if equal[m['name']] else 'DIFFER'} from the recomputed ones",
              flush=True)
        train_seed = int(CFG["train_path_seed_base"]) + index
        for seed in seeds:
            tex = core.split_textures(int(seed) + index, n_tex, rig - radius, rig + radius,
                                      [float(lo) * radius, float(hi) * radius])
            coarse_need = None
            for path in PATHS:
                if path == "coarse":
                    pos, fwd, dirs = d["pos"], d["fwd"], d["direction_index"]
                    tp, tf = core.split_camera_path(train_seed, int(CFG["train_views"]), rig, radius)
                else:
                    pos, fwd, dirs = T.fine_path(d["pos"], d["fwd"], d["direction_index"], rig, SUB)
                    ctp, ctf = core.split_camera_path(train_seed, int(CFG["train_views"]) // SUB + 1, rig, radius)
                    tp, tf, _ = T.fine_path(ctp, ctf, np.zeros(ctp.shape[0], np.int64), rig, SUB)
                wanted = core.wanted_mips(pos, fwd, tex["centres"], tex["sizes"], fovy, HEIGHT, BASE, MIPS)
                need = core.need_masks(wanted, MIPS)
                if path == "coarse":
                    coarse_need = need
                elif not np.array_equal(need[::SUB], coarse_need):
                    raise fc.StepFailed(f"{m['name']} seed {seed}: the fine path's end points do not reproduce the coarse "
                                        "need masks")
                wanted_t = core.wanted_mips(tp, tf, tex["centres"], tex["sizes"], fovy, HEIGHT, BASE, MIPS)
                tx, ty = core.training_pairs(tp, tf, core.need_masks(wanted_t, MIPS), rig, radius)
                n_pairs = int(tx.shape[0])
                cut = int(round(n_pairs * (1.0 - HELD_FRACTION)))
                held = np.arange(n_pairs) >= cut  # the held part: the last 20 % of the training path, a contiguous block
                key = combo(m["name"], seed, path)
                path_file = folder / f"{safe(key)}.npz"
                np.savez_compressed(path_file, need=need, pos=pos, fwd=fwd, direction_index=dirs, rig=rig,
                                    radius=np.float64(radius), fovy=np.float64(fovy), centres=tex["centres"],
                                    sizes=tex["sizes"], train_x=tx.astype(np.float32), train_y=ty.astype(np.uint8),
                                    held=held)
                files[key] = _rel(path_file)
                print(f"  {key}: {need.shape[0]} scored views, {n_pairs} training pairs, {int(need.sum())} needed mips",
                      flush=True)
    return {"labels_equal": equal, "files": files, "seeds": seeds}


def body_train() -> Dict[str, Any]:
    """Per combination: 3 model seeds stacked on the GPU (gpu_train.train_stacked_mlps), one saved npz per model."""
    rec = gpu_device()
    cfg = dict(CFG["train"])
    cfg["max_steps"] = train_steps(mode())
    models: Dict[str, Dict[str, Any]] = {}
    folder = STATE["dir"] / "models"
    folder.mkdir(parents=True, exist_ok=True)
    for key, rel in STATE["out"]["files"].items():
        with np.load(REPO / rel) as z:
            x = np.array(z["train_x"], np.float32)
            y = np.array(z["train_y"], np.float32)
            held = np.array(z["held"], bool)
        res = TG.train_stacked_fits(x, y, held, seeds=MODEL_SEEDS, cfg=cfg, device=rec)
        entry: Dict[str, Any] = {"device_name": res["device_name"], "seconds": res["seconds"], "models": {}}
        for model in res["models"]:
            path = folder / f"{safe(key)}_model{model['seed']}.npz"
            TG.save_model(path, model["state_dict"])
            entry["models"][str(model["seed"])] = {"path": _rel(path), "best_step": model["best_step"],
                                                   "steps_run": model["steps_run"], "val_loss": model["val_loss"],
                                                   "first_loss": model["first_loss"], "final_loss": model["final_loss"]}
        models[key] = entry
        print(f"  {key}: {len(MODEL_SEEDS)} models on {res['device_name']} in {res['seconds']:.1f} s; best steps "
              + ", ".join(str(m['best_step']) for m in res["models"]), flush=True)
    index_path = STATE["dir"] / "models_index.json"
    _dump(index_path, models)
    return {"models": _rel(index_path), "device_name": rec["device_name"]}


def body_count() -> Dict[str, Any]:
    """Untimed count per combination: feedback, oracle, the learned arm of each model seed, the distance rule and the constant
    plan (reported). Stall and charged bytes per arm (corrected accounting), the peak resident bytes, the flags. The decision
    cost is measured once per tier, on the coarse combination with the most textures in that tier."""
    core = core113()
    H = core187()
    rec = gpu_device()
    bytes_ = H.mip_bytes(BASE, MIPS)
    run_mode = mode()
    seeds = STATE["out"]["seeds"]
    models: Dict[str, Dict[str, Any]] = json.loads((REPO / STATE["out"]["models"]).read_text(encoding="utf-8"))
    cost_key: Dict[str, str] = {}
    for tier in (list(CFG["tiers"]) if run_mode == "full" else ["quick"]):
        best = max((m for m in STATE["out"]["meshes"] if m["tier"] == tier), key=lambda m: int(m["textures"]))
        cost_key[combo(best["name"], seeds[0], "coarse")] = tier
    results: Dict[str, Dict[str, Any]] = {}
    costs: Dict[str, Any] = {"per_tier": {}}
    for key, rel in STATE["out"]["files"].items():
        mesh, seed_text, path = key.split("|")
        tier = next(m["tier"] for m in STATE["out"]["meshes"] if m["name"] == mesh)
        with np.load(REPO / rel) as z:
            need = np.array(z["need"], bool)
            pos, fwd = np.array(z["pos"]), np.array(z["fwd"])
            dirs = np.array(z["direction_index"], np.int64)
            rig, radius, fovy = np.array(z["rig"]), float(z["radius"]), float(z["fovy"])
            centres, sizes = np.array(z["centres"]), np.array(z["sizes"])
        n_views, n_tex, _ = need.shape
        budget = H.budget_bytes(n_tex, SHARE, bytes_)
        binding = bool(H.budget_binding(need[FIRST:], bytes_, budget))
        if not binding:
            raise Incomplete(f"BLOCKED: the 1 % budget does not bind on {key}: the scored views need no more than the budget, "
                             "so no plan can differ (plan section 6)")
        feats = core.path_features(pos, fwd, rig, radius)
        states = [TG.load_model(REPO / models[key]["models"][str(s)]["path"]) for s in MODEL_SEEDS]
        probs = TG.predict_stacked(states, feats, rec)  # (models, views, textures * mips), one batched forward each
        fb = H.residency_plans(need, bytes_, budget, first=FIRST)
        orc = H.residency_plans(need, bytes_, budget, oracle=True, first=FIRST)
        p_hat, f_hat = core.extrapolated_poses(pos, fwd)
        predicted = core.wanted_mips(p_hat, f_hat, centres, sizes, fovy, HEIGHT, BASE, MIPS)
        dist = np.zeros(need.shape, bool)
        for v in range(FIRST, n_views):
            dist[v] = H.plan_greedy(H.distance_score(predicted[v], MIPS), bytes_, budget)
        arms: Dict[str, np.ndarray] = {"feedback": fb, "oracle": orc, "distance": dist,
                                       "constant": H.constant_plan(n_views, n_tex, MIPS, bytes_, budget, FIRST)}
        degenerate: Dict[str, List[str]] = {}
        for k, model_seed in enumerate(MODEL_SEEDS):
            scores = np.asarray(probs[k], np.float64).reshape(n_views, n_tex, MIPS)
            scores[:FIRST] = 0.0
            learned = np.zeros(need.shape, bool)
            for v in range(FIRST, n_views):
                learned[v] = H.plan_greedy(scores[v], bytes_, budget)
            arms[f"learned_seed{model_seed}"] = learned
            degenerate[str(model_seed)] = core.degenerate_reasons(scores[FIRST:], learned[FIRST:], fb[FIRST:],
                                                                  need[FIRST:])
        if key in cost_key:
            costs["per_tier"][cost_key[key]] = {**measure_costs(core, states[0], feats, need, bytes_, budget, rec),
                                                "combo": key}
        sums = {name: T.arm_sums(need, plan, bytes_, dirs, N_IDS, FIRST) for name, plan in arms.items()}
        results[key] = {"mesh": mesh, "tier": tier, "seed": int(seed_text), "path": path, "budget_binding": binding,
                        "budget_bytes": float(budget), "degenerate": degenerate, "arms": sums}
        print(f"  {key}: budget binds {binding}; reasons {sum(len(v) for v in degenerate.values())}", flush=True)
    costs["power_plan"] = read_plan_safely()
    costs["indicative"] = not (isinstance(costs["power_plan"], str) and "turbo" in costs["power_plan"].lower())
    path_out = STATE["dir"] / "results.json"
    _dump(path_out, results)
    costs_out = STATE["dir"] / "costs.json"
    _dump(costs_out, costs)
    return {"count_file": _rel(path_out), "costs_file": _rel(costs_out)}


def body_summary() -> Dict[str, Any]:
    ctx: Context = STATE["ctx"]
    out = STATE["out"]
    res: Dict[str, Dict[str, Any]] = json.loads((REPO / out["count_file"]).read_text(encoding="utf-8"))
    costs: Dict[str, Any] = json.loads((REPO / out["costs_file"]).read_text(encoding="utf-8"))
    run_mode = STATE["mode"]
    seeds = out["seeds"]
    counts = T.split_direction_draws(N_IDS, BOOT_N, BOOT_SEED)
    names = [m["name"] for m in out["meshes"]]
    tier_of = {m["name"]: m["tier"] for m in out["meshes"]}
    tiers = list(CFG["tiers"]) if run_mode == "full" else ["quick"]
    stats: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for path in PATHS:
        stats[path] = {}
        for tier in tiers:
            meshes = [n for n in names if tier_of[n] == tier]
            chosen: List[Dict[str, Any]] = []
            chosen_ratio: List[float] = []
            ratios: List[float] = []
            cold: List[float] = []
            for n in meshes:
                per_seed: List[Dict[str, Any]] = []
                for s in seeds:
                    recs = []
                    for k in MODEL_SEEDS:
                        arms = res[combo(n, s, path)]["arms"]
                        rec_k = T.pair_record(arms["feedback"], arms[f"learned_seed{k}"])
                        recs.append(rec_k)
                        ratios.append(float(rec_k["charge_ratio"]))
                        cold.append(float(rec_k["charge_ratio_cold"]))
                    per_seed.append(T.worst_of(recs))
                best = T.worst_of(per_seed)
                chosen.append(best)
                chosen_ratio.append(float(best["charge_ratio"]))
            stat = T.tier_room(chosen, counts, LEVEL)
            stats[path][tier] = {**stat, "meshes": meshes, "charge_ratio_median": float(np.median(chosen_ratio)),
                                 "charge_ratio_max": float(np.max(ratios)), "charge_ratio_cold_max": float(np.max(cold)),
                                 "cap_holds": bool(T.cap_holds(ratios, CAP))}
            STATE["metrics"][f"room_pct_median_{path}_{tier}"] = float(stat["median"])
            STATE["metrics"][f"room_pct_ci_lower_{path}_{tier}"] = float(stat["ci_lower"])
            STATE["metrics"][f"room_pct_ci_upper_{path}_{tier}"] = float(stat["ci_upper"])
            STATE["metrics"][f"charge_ratio_max_{path}_{tier}"] = float(np.max(ratios))
            print(f"  {path} {tier}: median room {stat['median']:.3f} % (CI {stat['ci_lower']:.3f} to "
                  f"{stat['ci_upper']:.3f}); charge ratio max {np.max(ratios):.3f} after the first view, "
                  f"{np.max(cold):.3f} with the cold fill", flush=True)
    rule = build_rule({t: stats["coarse"][t]["median"] for t in tiers})
    rows: List[Dict[str, Any]] = []
    for n in names:
        keys = [combo(n, s, p) for s in seeds for p in PATHS]
        clean = all(not reasons for k in keys for reasons in res[k]["degenerate"].values())
        rows.append({"unit": n,
                     "labels_equal_113": 1.0 if out["labels_equal"][n] else 0.0,
                     "budget_binding": 1.0 if all(res[k]["budget_binding"] for k in keys) else 0.0,
                     "learned_not_degenerate": 1.0 if clean else 0.0})
    tier_keys = [(p, t, [combo(n, s, p) for n in names if tier_of[n] == t for s in seeds]) for p in PATHS for t in tiers]
    parts_out = part_table(res, tier_keys)
    largest: Dict[str, str] = {}
    for p in PATHS:
        for t in tiers:
            for arm in ("feedback", "learned"):
                r = parts_out[p][t][arm]
                largest[f"{p}|{t}|{arm}"] = "prefetch" if r["share_prefetch"] >= r["share_stall"] else "stall"
    per_tier = costs["per_tier"]
    cost_lines = "; ".join(
        f"{t}: network CPU batch 1 {per_tier[t]['cpu_batch1_us']['p50']:.1f} us, GPU batch 1 "
        f"{per_tier[t]['gpu_batch1_us']['p50']:.1f} us, GPU batched {per_tier[t]['gpu_batched_per_view_us']['p50']:.1f} us "
        f"per view" for t in tiers if t in per_tier)
    plan_lines = "; ".join(f"{t}: {per_tier[t]['feedback_plan_python_us']['p50']:.1f} us" for t in tiers if t in per_tier)
    shares_text = ", ".join(
        f"{t} {largest[f'coarse|{t}|learned']} "
        f"({100.0 * parts_out['coarse'][t]['learned']['share_' + ('prefetch' if largest[f'coarse|{t}|learned'] == 'prefetch' else 'stall')]:.1f} %)"
        for t in tiers)
    paragraph = (f"Largest part: of the learned arm's charged upload bytes on the coarse path, the largest part is {shares_text}. "
                 f"Decision cost per view, measured (p50, {'indicative' if costs['indicative'] else 'Turbo read'}): "
                 f"{cost_lines}. The feedback plan step is Python, not the C++ tool, and is not added to the network time "
                 f"here: {plan_lines}. Whether the decision cost is small or large against the upload it saves cannot be "
                 f"judged yet: upload time is not measured at this step (bytes and calls only); it is measured only once "
                 f"the tool exists.")
    part_lines: List[str] = ["", "## Breakdown by part (bytes and calls summed over the tier's meshes and texture seeds)", "",
                             "| path | tier | arm | missed MB | prefetch MB | stall MB | charged MB | first view MB | share "
                             "prefetch (%) | share stall (%) | missed calls/view | charged calls/view | peak resident MB |",
                             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for p, t, _ in tier_keys:
        for arm in ARM_NAMES:
            r = parts_out[p][t][arm]
            part_lines.append(
                f"| {p} | {t} | {arm} | {r['missed_bytes'] / 1e6:.3f} | {r['prefetch_bytes'] / 1e6:.3f} | "
                f"{r['stall_charged_bytes'] / 1e6:.3f} | {r['charged_bytes'] / 1e6:.3f} | "
                f"{r['charged_first_view_bytes'] / 1e6:.3f} | {100.0 * r['share_prefetch']:.1f} | "
                f"{100.0 * r['share_stall']:.1f} | {r['missed_calls_per_view']:.2f} | "
                f"{r['charged_calls_per_view']:.2f} | {r['peak_resident_bytes'] / 1e6:.3f} |")
    part_lines += ["", f"Decision cost per view, microseconds, one coarse combination per tier. Power plan: "
                   f"{costs['power_plan']}. Table is {'INDICATIVE (plan not read as Turbo)' if costs['indicative'] else 'read as Turbo'}.",
                   "", "| tier | combination | part | p50 | p95 | n |", "|---|---|---|---:|---:|---:|"]
    for t in tiers:
        if t not in per_tier:
            continue
        c = per_tier[t]
        for field, label in (("gpu_batch1_us", "network, GPU, batch 1 (input and answer moved, synchronized)"),
                             ("cpu_batch1_us", "network, CPU torch, batch 1, one thread"),
                             ("gpu_batched_per_view_us", "network, GPU, all scored views batched, per view"),
                             ("feedback_plan_python_us", "feedback plan step, Python (not the C++ tool)")):
            v = c[field]
            part_lines.append(f"| {t} | {c['combo']} | {label} | {v['p50']:.2f} | {v['p95']:.2f} | {v['n']} |")
    part_lines += ["", paragraph, ""]
    lines = [f"# {IDEA.name} - step 1 count ({run_mode} run)", "", f"gate: {GATE}", "", DECLARED, "",
             f"Coarse-path build rule on the tier medians (2 % reads as room): {rule}. Outcome: "
             f"{OUTCOME.get(rule, 'no finite value')}.",
             f"Waste cap (charged upload ratio against feedback, from the view after the first scored one): {CAP}.", "",
             "| path | tier | meshes | median room (%) | CI lower | CI upper | charge ratio median | charge ratio max | "
             "charge ratio max with cold fill | cap holds |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for path in PATHS:
        for t, s in stats[path].items():
            lines.append(f"| {path} | {t} | {len(s['meshes'])} | {s['median']:.3f} | {s['ci_lower']:.3f} | "
                         f"{s['ci_upper']:.3f} | {s['charge_ratio_median']:.3f} | {s['charge_ratio_max']:.3f} | "
                         f"{s['charge_ratio_cold_max']:.3f} | {'yes' if s['cap_holds'] else 'NO'} |")
    lines += ["", "Validity rows (GateSpec, one per mesh): " + ", ".join(
        f"{r['unit']} labels {'yes' if r['labels_equal_113'] else 'NO'}, budget binds "
        f"{'yes' if r['budget_binding'] else 'NO'}, learned not degenerate "
        f"{'yes' if r['learned_not_degenerate'] else 'NO'}" for r in rows), "",
        "Room: the learned arm against the previous-frame feedback, in percent of the needed bytes. Per mesh the worst model "
        "seed, then the worst texture seed. CI: 95 % percentile bootstrap over the 36 direction ids, joint across the tier's "
        f"meshes ({BOOT_N} resamples, seed {BOOT_SEED}). Budget {100.0 * SHARE:.1f} % of all mip bytes.", "",
        "Prefetch is planned and not present after the previous view; stall is needed and not planned (113's miss).", "",
        *part_lines, "## What this does not say", "",
        "- Bytes and calls, not time. Upload time and stall cost per call are not measured at this step.",
        "- Textures are synthetic; the visibility test is a centre test, as in 113.",
        "- A room result is never a win. It only permits building the timed tool.", ""]
    report = STATE["dir"] / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    _dump(STATE["dir"] / "breakdown.json", {"rule": rule, "rows": rows, "stats": stats, "parts": parts_out,
                                            "largest_part": largest, "decision_costs": costs, "paragraph": paragraph})
    if run_mode == "quick":
        raise Incomplete(f"quick run: one mesh, one texture seed, {train_steps('quick')} training steps; wiring only, "
                         f"never a verdict (the build rule would read {rule})")
    result = GATE_SPEC.evaluate(rows, expected=9)
    return ctx.decide_gate(result, report=_rel(report),
                           note=f"{DECLARED} Count outcome: {OUTCOME.get(rule, 'no finite value')}")


# -- stages: the timeout helper and the wrapper that hands each stage its state ------------------------------------------
def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout. Past the timeout the stage is a step failure (ERROR);
    the abandoned thread ends with the process."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # handed back to the caller unchanged
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(dir=ctx.stage_dir, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics, ctx=ctx)
        return run_timed(name, body, float(CFG["stage_limits"][name]["timeout_s"]))
    return Stage(name, fn, doc)


PARAMS = Params(
    full=dict(meshes=list(CFG["meshes"]), budget_share=SHARE, model_seeds=MODEL_SEEDS,
              fresh_seeds=list(CFG["fresh_seeds"])),
    quick=dict(meshes=["quick_pair"], budget_share=SHARE, model_seeds=MODEL_SEEDS,
               fresh_seeds=list(CFG["fresh_seeds"])[:1], train_steps=int(CFG["train"]["quick_max_steps"])),
)
STAGES = [
    _stage("source", body_source, "pins, idea 113's setup values, fresh seeds vs banned ranges, direction ids, GPU"),
    _stage("labels", body_labels, "need masks on 3 fresh texture seeds, coarse and fine paths; fine end-point check; pairs"),
    _stage("train", body_train, "GPU only: per combination, 3 model seeds stacked, early stop on the held tail block"),
    _stage("count", body_count, "untimed: feedback, oracle, learned (3 seeds), distance, constant; bytes, calls, peak"),
    _stage("summary", body_summary, "tier rooms with joint bootstrap; validity rows; GateSpec; the build rule in the detail"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
