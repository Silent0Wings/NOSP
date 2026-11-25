"""
Idea 192, steps 1 and 2 (plan_192).

Step 1 (--count-only, and the first stages of the default run): the source pins, the labels on fresh texture seeds on the
coarse path (113's stored walk) and the fine path (each step split into 8), the GPU training of the learned residency models,
and the untimed pre-check count. The verdict of --count-only is about the count only: PASS means the count is VALID.

Step 2 (default run): the tool (x192, pinned, --self-check), the weight export and expected plans, the uploads schedule with a
plans-only parity check before any timing, the timed coarse path (A/A twin, oracle, learned arms), the timed fine path
(reported only, never changes the verdict), the score (A/A first in every run; pooled ratios of the per-round sum of
decide and stall; worst of 9 per mesh; median over meshes; 95 % bootstrap over the 36 direction ids), and the summary.
The gate is owner's gate A of 2026-11-25 without the upload cap: ratio and CI upper end below 1 for every tier.

    python scripts/run_flow.py --quick          one mesh, one texture seed, 36 views, coarse only: wiring and the upload
                                                rate; the summary ends INCOMPLETE (never a verdict)
    python scripts/run_flow.py                  the full run: step 1's count, then step 2 (the quick run must come first)
    python scripts/run_flow.py --count-only     step 1 alone: the untimed count and its validity verdict
    python scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import os
import subprocess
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
import power_guard  # noqa: E402  (_shared, standard library only; the Turbo check before every timed stage)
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

# -- step 2 (timed): declarations ----------------------------------------------------------------------------------------------
TOOL = REPO / CFG["tool"]
CPP_SRC = IDEA / "cpp" / "src" / "nosp_x192_mip_residency_timed.cpp"
TIMING = CFG["timing"]
WARM = int(TIMING["warmup"])
INNER = int(TIMING["inner"])
DECIDE_INNER = int(TIMING["decide_inner"])
RENDERER = str(CFG["renderer_required"])
ORDER_SEED = int(CFG["order_seed"])
FRAME_US = float(CFG["frame_us"])
QUICK_VIEWS = int(CFG["quick_views"])
QUICK_RATE = REPO / "playground" / "_output" / IDEA.name / "quick_rate.json"
MODEL_INPUTS = 16  # 113's path_features: 8 pose features of view v-1 and their change from v-2
DEADLINE: Dict[str, float] = {"t": 0.0}  # the stage deadline the process runner obeys (set by each timed stage wrapper)
SIDES = [BASE >> m for m in range(MIPS)]
LEARNED_ARMS = [f"learned_seed{s}" for s in MODEL_SEEDS]
GATE_TIMED = ("idea 192, step 2: the timed retry of loser 113 (plan_192 gate A, the owner's rule of 2026-11-25 without the "
              "upload cap): on the coarse camera path (113's stored walk), the learned residency decision plus its stall "
              "uploads, timed per view by idea 192's tool on the RTX 3080 with the laptop on mains in the Turbo power plan, "
              "against previous-frame feedback at the same 1 % byte budget. Per round, the sum of decide and stall is taken; "
              "the median of that sum per view gives the pooled ratio, with 3 model seeds x 3 fresh texture seeds per mesh "
              "(the worst of the 9 per mesh, then the median over 3 meshes per tier) and a 95 % bootstrap over the 36 direction "
              "ids. PASS needs the ratio below 1 and the CI upper end below 1 for every tier. Upload totals and the fine path "
              "are timed and reported only, never gated. Plan parity, power, the renderer, a failed A/A control in any coarse "
              "run, a tier with no runs or a NaN ratio, or a degenerate arm give INCOMPLETE.")
DECLARED_TIMED = ("STEP 2, timed, gate A without the upload cap (owner, 2026-11-25). The untimed count of step 1 is re-run "
                  "inside this flow (stages source to count), then the timed stages. Gated: decision plus stall of the learned "
                  "arm over feedback, per tier, coarse path. Reported only: upload totals (stall plus prefetch), the fine path, "
                  "the oracle. The distance rule is not timed.")
GATE_SPEC_TIMED = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("ratio_median", "<", 1.0), Criterion("ci_upper", "<", 1.0)),
    quantifier_phrase="for every tier",
    min_units=3,
    model_scored=True,
    baseline="previous-frame feedback residency at the same 1 % byte budget, timed twice as the A/A control",
    notes="one row per tier, coarse path: the median over the tier's 3 meshes of each mesh's worst-of-9 pooled ratio of the "
          "per-round sum (decide + stall) of the learned arms over feedback, with its 95 % bootstrap CI over the 36 direction ids",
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
    path.parent.mkdir(parents=True, exist_ok=True)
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


# -- step 1 stage bodies ----------------------------------------------------------------------------------------------------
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


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Step 1's summary (--count-only): the validity rows and the GateSpec verdict of the count."""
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


# -- step 2: the process runner, the power guard, the labels view --------------------------------------------------------------
def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_tool(args: List[str], log: Path) -> int:
    """The tool with the stage deadline: past it the process tree is killed (taskkill /T) and the step fails. The tree is also
    killed when this function leaves with the process still running. Exit 3 is the battery refusal (INCOMPLETE); any other
    code other than 0 fails the step. The binary goes into the ledger."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/192_mip_residency_timed_retry/cpp/build_tool.bat")
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(TOOL), *args], cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT)
        try:
            while proc.poll() is None:
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass
                if time.time() > DEADLINE["t"]:
                    raise fc.StepFailed(f"timeout: {TOOL.name} passed the stage deadline; its process tree was killed")
        finally:
            if proc.poll() is None:
                _kill(proc)
    if proc.returncode == 3:
        raise Incomplete("INCOMPLETE: the tool reports the laptop is not on mains; plug in and re-run")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log.name}")
    return proc.returncode


def read_tool_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """The tool's output: '# key=value' header lines and the CSV rows after them (or any plain CSV with no header lines)."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "=" in line:
                key, value = line[1:].split("=", 1)
                header[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return header, list(csv.DictReader(body))


def _reading(g: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": bool(g["ok"]), "override": bool(g.get("override")), "message": str(g.get("message", "")),
            "plan": str(g.get("plan", ""))}


def _power_check(ctx: Context) -> Dict[str, Any]:
    """The power plan must read Turbo before any timed stage (as idea 184 and 190 do); an override or another plan is
    INCOMPLETE. Called first in every timed body."""
    g = power_guard.check(ctx.mode)
    if not g["ok"] or g.get("override"):
        raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
    return g


def labels_of(key: str) -> Dict[str, Any]:
    """One combination's arrays from the labels stage (need masks, poses, direction ids, rig, radius, fovy, textures)."""
    with np.load(REPO / STATE["out"]["files"][key]) as z:
        return {k: np.array(z[k]) for k in ("need", "pos", "fwd", "direction_index", "rig", "radius", "fovy", "centres", "sizes")}


def scored_ids(n_views: int) -> List[int]:
    """The scored view numbers of a path: from FIRST on; the quick run keeps the first QUICK_VIEWS of them."""
    last = min(n_views, FIRST + QUICK_VIEWS) if mode() == "quick" else n_views
    return list(range(FIRST, last))


def _write_decide_inputs(folder: Path, L: Dict[str, Any], ids: List[int]) -> Tuple[Path, Path, Path]:
    """The tool's inputs of one combination: the poses of views v-1 and v-2 for each scored view (decide inputs), the need
    masks of v-1 and v (need file, uint8, per row: prev then now), and the view rows. Rows follow the view rows in order."""
    folder.mkdir(parents=True, exist_ok=True)
    pos, fwd = L["pos"], L["fwd"]
    rig = np.asarray(L["rig"], np.float64)
    radius = float(L["radius"])
    dec = folder / "decide_inputs.csv"
    with open(dec, "w", encoding="utf-8", newline="") as f:
        f.write("# rig=" + ",".join(f"{float(x):.17g}" for x in rig) + "\n")
        f.write(f"# radius={radius:.17g}\n")
        f.write("view,p1x,p1y,p1z,f1x,f1y,f1z,p2x,p2y,p2z,f2x,f2y,f2z\n")
        for v in ids:
            vals = list(pos[v - 1]) + list(fwd[v - 1]) + list(pos[v - 2]) + list(fwd[v - 2])
            f.write(f"{v}," + ",".join(f"{float(x):.17g}" for x in vals) + "\n")
    rows_path = folder / "view_rows.txt"
    rows_path.write_text("\n".join(str(v) for v in ids) + "\n", encoding="utf-8")
    need = np.stack([L["need"][[v - 1 for v in ids]], L["need"][list(ids)]], axis=1).astype(np.uint8)
    need_path = folder / "need.bin"
    need.tofile(need_path)
    return dec, rows_path, need_path


def _unpack(arr: Any, tm: int) -> np.ndarray:
    """Packed expected plans back to (rows, textures * mips) bool."""
    return np.unpackbits(np.asarray(arr), axis=1)[:, :tm].astype(bool)


def _arms_of(key: str) -> List[Tuple[str, str]]:
    """The arms of one run: the feedback arm and its A/A twin, the oracle, and the learned arm of each model seed."""
    return [("baseline", "feedback"), ("baseline_b", "feedback"), ("oracle", "oracle")] + \
        [(f"learned_seed{s}", "learned") for s in MODEL_SEEDS]


def _check_parity(plans_path: Path, arms: List[Tuple[str, str]], ids: List[int], ex: Any, tm: int, n_tex: int, key: str) -> None:
    """The tool's plan of every arm on every view must equal the flow's expected plan exactly."""
    _, plan_rows = read_tool_csv(plans_path)
    pick = [v - FIRST for v in ids]
    for name, kind in arms:
        src = "feedback" if name.startswith("baseline") else ("oracle" if kind == "oracle" else name)
        want = _unpack(ex[src], tm)[pick]
        got_rows = [(int(r["view"]), int(r["tex"]), int(r["mip"])) for r in plan_rows if r["arm"] == name]
        got = T.plan_from_rows(got_rows, ids, n_tex, MIPS)
        if not np.array_equal(got, want):
            raise Incomplete(f"INCOMPLETE: plan parity failed for {name} on {key}: the tool's plan differs from the flow's")


def _measured_rate(rows: List[Dict[str, str]], entries: int) -> Dict[str, float]:
    """Bytes per nanosecond of one replay (stall and prefetch lists, the per-replay times the tool writes), and the median
    decision time per entry (textures x mips)."""
    replay_bytes = sum(float(r["stall_bytes"]) + float(r["prefetch_bytes"]) for r in rows)
    replay_ns = sum(float(r["stall_ns"]) + float(r["prefetch_ns"]) for r in rows)
    decide = sorted(float(r["decide_ns"]) for r in rows)
    if replay_bytes <= 0.0 or replay_ns <= 0.0 or not decide:
        raise fc.StepFailed("the quick run measured no upload time; the rate cannot be read")
    return {"bytes_per_ns": replay_bytes / replay_ns, "decide_ns_per_entry": decide[len(decide) // 2] / float(entries)}


def _rate(ctx: Context) -> Dict[str, Any]:
    if mode() == "quick":
        return {"bytes_per_ns": float(CFG["rate_default_bytes_per_ns"]),
                "decide_ns_per_entry": float(CFG["decide_default_ns_per_entry"]), "source": "default values (quick run)"}
    if not QUICK_RATE.is_file():
        raise Incomplete("BLOCKED: no measured upload rate yet; run the quick timing first (python scripts/run_flow.py --quick)")
    d = json.loads(QUICK_RATE.read_text(encoding="utf-8"))
    return {"bytes_per_ns": float(d["bytes_per_ns"]), "decide_ns_per_entry": float(d["decide_ns_per_entry"]),
            "source": str(d["measured_in"])}


# -- step 2 stage bodies -----------------------------------------------------------------------------------------------------
def body_tool(ctx: Context) -> Dict[str, Any]:
    """The tool at its pin, then --self-check against feature values this flow computes (113's path_features)."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/192_mip_residency_timed_retry/cpp/build_tool.bat")
    if not CFG["tool_sha256"]:
        raise Incomplete(f"configs tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
    if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
        raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
    key0 = next(k for k in STATE["out"]["files"] if k.endswith("|coarse"))
    L = labels_of(key0)
    core = core113()
    n = int(L["need"].shape[0])
    ids = list(range(FIRST, min(n, FIRST + 200)))
    feats = core.path_features(L["pos"], L["fwd"], L["rig"], float(L["radius"]))
    rig = np.asarray(L["rig"], np.float64)
    check = STATE["dir"] / "features_check.txt"
    with open(check, "w", encoding="utf-8", newline="") as f:
        f.write("# rig=" + ",".join(f"{float(x):.17g}" for x in rig) + "\n")
        f.write(f"# radius={float(L['radius']):.17g}\n")
        for v in ids:
            vals = list(L["pos"][v - 1]) + list(L["fwd"][v - 1]) + list(L["pos"][v - 2]) + list(L["fwd"][v - 2])
            vals += list(feats[v])
            f.write(",".join(f"{float(x):.17g}" for x in vals) + "\n")
    log = STATE["dir"] / "self_check.log"
    _run_tool(["--self-check", "--check-features", str(check)], log=log)
    return {"tool": CFG["tool"], "tool_self_check": _rel(log), "features_check": _rel(check)}


def body_export(ctx: Context) -> Dict[str, Any]:
    """Per combination: each model as a flat float32 file, and the expected plans of both arms (feedback and oracle from
    idea 187's residency_plans; learned from the exported weights in the tool's float32 order, then idea 187's greedy step),
    packed."""
    core = core113()
    H = core187()
    bytes_ = H.mip_bytes(BASE, MIPS)
    wdir = STATE["dir"] / "weights"
    edir = STATE["dir"] / "expected"
    wdir.mkdir(parents=True, exist_ok=True)
    edir.mkdir(parents=True, exist_ok=True)
    models: Dict[str, Dict[str, Any]] = json.loads((REPO / STATE["out"]["models"]).read_text(encoding="utf-8"))
    weights_index: Dict[str, Dict[str, str]] = {}
    digests: Dict[str, Dict[str, str]] = {}
    expected_index: Dict[str, str] = {}
    for key in STATE["out"]["files"]:
        L = labels_of(key)
        n_views, n_tex = int(L["need"].shape[0]), int(L["need"].shape[1])
        budget = H.budget_bytes(n_tex, SHARE, bytes_)
        feats = core.path_features(L["pos"], L["fwd"], L["rig"], float(L["radius"]))
        fb = H.residency_plans(L["need"], bytes_, budget, first=FIRST)
        orc = H.residency_plans(L["need"], bytes_, budget, oracle=True, first=FIRST)
        arrays: Dict[str, np.ndarray] = {"feedback": fb[FIRST:].reshape(n_views - FIRST, n_tex * MIPS),
                                         "oracle": orc[FIRST:].reshape(n_views - FIRST, n_tex * MIPS)}
        weights_index[key] = {}
        digests[key] = {}
        for s in MODEL_SEEDS:
            src = REPO / models[key]["models"][str(s)]["path"]
            dst = wdir / f"{safe(key)}_model{s}.bin"
            info = T.write_weights(dst, TG.load_model(src))
            if info["inputs"] != MODEL_INPUTS or info["outputs"] != n_tex * MIPS:
                raise fc.StepFailed(f"{key} model {s}: the weights are {info}, expected {MODEL_INPUTS} inputs and "
                                    f"{n_tex * MIPS} outputs")
            scores = T.hidden_forward(T.read_weights(dst), feats[FIRST:])  # float32, the tool's order
            learned = np.zeros((n_views - FIRST, n_tex * MIPS), bool)
            for i in range(scores.shape[0]):
                learned[i] = H.plan_greedy(scores[i].reshape(n_tex, MIPS), bytes_, budget).ravel()
            arrays[f"learned_seed{s}"] = learned
            weights_index[key][str(s)] = _rel(dst)
            digests[key][str(s)] = fc.sha256_file(dst)
        epath = edir / f"{safe(key)}.npz"
        np.savez_compressed(epath, shape=np.array([n_views - FIRST, n_tex * MIPS]),
                            **{name: np.packbits(arr, axis=1) for name, arr in arrays.items()})
        expected_index[key] = _rel(epath)
        print(f"  {key}: weights exported for {len(MODEL_SEEDS)} models; expected plans for {len(arrays)} arms", flush=True)
    return {"weights_index": weights_index, "expected_index": expected_index, "weight_digests": digests}


def body_schedule(ctx: Context) -> Dict[str, Any]:
    """Per combination: the plans-only run of the tool, checked against the expected plans (before any timing); the
    uploads CSV per arm (stall and prefetch rows from the expected plans); the degeneracy guard (count's reasons recomputed
    on the expected plans, and a learned plan equal to feedback's); the rounding sensitivity (float64 against float32 plans);
    the time estimate (coarse refused above its limit; fine marked skip_fine instead)."""
    core = core113()
    H = core187()
    bytes_ = H.mip_bytes(BASE, MIPS)
    rate = _rate(ctx)
    repeats = int(TIMING["repeats"]) if mode() == "full" else int(TIMING["quick_repeats"])
    rounds = WARM + repeats
    index: Dict[str, Any] = {}
    estimates: Dict[str, float] = {"coarse": 0.0, "fine": 0.0}
    for key in STATE["out"]["files"]:
        _, _, path = key.split("|")
        L = labels_of(key)
        n_views, n_tex = int(L["need"].shape[0]), int(L["need"].shape[1])
        tm = n_tex * MIPS
        budget = H.budget_bytes(n_tex, SHARE, bytes_)
        ex = np.load(REPO / STATE["out"]["expected_index"][key])
        full: Dict[str, np.ndarray] = {}
        for name in ex.files:
            if name == "shape":
                continue
            plan = np.zeros((n_views, tm), bool)
            plan[FIRST:] = _unpack(ex[name], tm)
            full[name] = plan.reshape(n_views, n_tex, MIPS)
        fb3 = full["feedback"]
        need3 = L["need"].astype(bool)
        feats = core.path_features(L["pos"], L["fwd"], L["rig"], float(L["radius"]))
        reasons_all: Dict[str, List[str]] = {}
        float_diff: Dict[str, int] = {}
        for s in MODEL_SEEDS:
            name = f"learned_seed{s}"
            w = T.read_weights(REPO / STATE["out"]["weights_index"][key][str(s)])
            sc32 = T.hidden_forward(w, feats[FIRST:]).reshape(n_views - FIRST, n_tex, MIPS).astype(np.float64)
            reasons = core.degenerate_reasons(sc32, full[name][FIRST:], fb3[FIRST:], need3[FIRST:])
            if reasons:
                reasons_all[str(s)] = reasons
            if np.array_equal(full[name][FIRST:], fb3[FIRST:]):
                reasons_all.setdefault(str(s), []).append("the learned plan equals feedback's on every scored view")
            sc64 = T.hidden_forward(w, feats[FIRST:], np.float64).reshape(n_views - FIRST, n_tex, MIPS)
            plan64 = np.zeros((n_views - FIRST, n_tex, MIPS), bool)
            for i in range(n_views - FIRST):
                plan64[i] = H.plan_greedy(sc64[i], bytes_, budget)
            float_diff[str(s)] = int(np.sum(plan64 != full[name][FIRST:]))
        if reasons_all:
            raise Incomplete(f"BLOCKED: degenerate learned arm on {key}: {reasons_all}")
        ids = scored_ids(n_views)
        sel = set(ids)
        arm_plans: Dict[str, np.ndarray] = {"baseline": fb3, "baseline_b": fb3, "oracle": full["oracle"]}
        for s in MODEL_SEEDS:
            arm_plans[f"learned_seed{s}"] = full[f"learned_seed{s}"]
        folder = STATE["dir"] / "schedule" / safe(key)
        folder.mkdir(parents=True, exist_ok=True)
        dec, rows_file, need_file = _write_decide_inputs(folder, L, ids)
        weights = STATE["out"]["weights_index"][key]
        args = ["--view-rows", str(rows_file), "--decide-inputs", str(dec), "--need-file", str(need_file),
                "--textures", str(n_tex), "--mips", str(MIPS), "--base-side", str(BASE), "--budget", repr(float(budget)),
                "--plans-only"]
        arms = _arms_of(key)
        for name, kind in arms:
            if name == "baseline_b":
                continue
            args += ["--arm", f"{name}={kind}"]
            if kind == "learned":
                args += ["--weights", f"{name}={REPO / weights[name.split('learned_seed')[1]]}"]
        plans_prefix = folder / "plans"
        _run_tool([*args, "--out", str(plans_prefix)], log=folder / "plans_only.log")
        _check_parity(Path(f"{plans_prefix}_plans.csv"), [a for a in arms if a[0] != "baseline_b"], ids, ex, tm, n_tex, key)
        uploads: Dict[str, str] = {}
        stats: Dict[str, Dict[str, float]] = {}
        est_ns = 0.0
        decide_ns = rate["decide_ns_per_entry"] * tm
        for arm, plan in arm_plans.items():
            rows = [r for r in T.upload_rows(plan, need3, FIRST, list(range(FIRST, n_views)), SIDES) if r[0] in sel]
            if arm == "baseline_b":
                csv_path = folder / "uploads_baseline.csv"  # the A/A twin replays the feedback list
            else:
                csv_path = folder / f"uploads_{arm}.csv"
                T.write_upload_csv(csv_path, rows)
            uploads[arm] = _rel(csv_path)
            stall_b = sum(r[3] * r[3] * 4 for r in rows if r[4] == "stall")
            pref_b = sum(r[3] * r[3] * 4 for r in rows if r[4] == "prefetch")
            stats[arm] = {"stall_uploads": float(sum(1 for r in rows if r[4] == "stall")),
                          "prefetch_uploads": float(sum(1 for r in rows if r[4] == "prefetch")),
                          "stall_bytes": float(stall_b), "prefetch_bytes": float(pref_b)}
            est_ns += T.timing_estimate_ns(stall_b + pref_b, decide_ns, rounds, INNER, rate["bytes_per_ns"], len(ids),
                                           DECIDE_INNER)
        estimates[path] += est_ns / 1e9
        index[key] = {"uploads": uploads, "stats": stats, "views": len(ids), "float_rounding_plan_entries": float_diff}
        print(f"  {key}: plans-only parity ok for {len(arms)} arms; {len(ids)} views; float32 vs float64 plan entries "
              f"differing {float_diff}", flush=True)
    limit_c = float(CFG["stage_limits"]["timing_coarse"]["estimate_s"])
    limit_f = float(CFG["stage_limits"]["timing_fine"]["estimate_s"])
    if mode() == "full" and estimates["coarse"] > limit_c:
        raise Incomplete(f"BLOCKED: the estimated coarse timing is {estimates['coarse'] / 60.0:.1f} min, above the "
                         f"{limit_c / 60.0:.0f} min limit of this stage")
    skip_fine = bool(estimates["fine"] > limit_f) or mode() == "quick"
    _dump(STATE["dir"] / "schedule_index.json", {"index": index, "estimates_s": estimates, "rate": rate,
                                                  "skip_fine": skip_fine})
    return {"schedule_index": index, "schedule_estimates_s": estimates, "schedule_rate": rate, "skip_fine": skip_fine}


def _timing(ctx: Context, path: str) -> Dict[str, Any]:
    """Every combination of one path: the tool times the arms in shared rounds, then the plan parity against the expected
    plans. The power plan is read before the first run and again after the last."""
    before = _power_check(ctx)
    repeats = int(TIMING["repeats"]) if mode() == "full" else int(TIMING["quick_repeats"])
    H = core187()
    bytes_ = H.mip_bytes(BASE, MIPS)
    keys = [k for k in STATE["out"]["files"] if k.endswith("|" + path)]
    if mode() == "quick":
        keys = keys[:1]
    index: Dict[str, Any] = {}
    timed_rows: List[Dict[str, str]] = []
    for key in keys:
        L = labels_of(key)
        n_views, n_tex = int(L["need"].shape[0]), int(L["need"].shape[1])
        tm = n_tex * MIPS
        budget = H.budget_bytes(n_tex, SHARE, bytes_)
        ids = scored_ids(n_views)
        folder = STATE["dir"] / path / safe(key)
        folder.mkdir(parents=True, exist_ok=True)
        dec, rows_file, need_file = _write_decide_inputs(folder, L, ids)
        sched = STATE["out"]["schedule_index"][key]["uploads"]
        weights = STATE["out"]["weights_index"][key]
        arms = _arms_of(key)
        args = ["--view-rows", str(rows_file), "--decide-inputs", str(dec), "--need-file", str(need_file),
                "--textures", str(n_tex), "--mips", str(MIPS), "--base-side", str(BASE), "--budget", repr(float(budget)),
                "--width", str(int(TIMING["width"])), "--height", str(int(TIMING["height"])),
                "--warmup", str(WARM), "--repeats", str(repeats), "--inner", str(INNER),
                "--decide-inner", str(DECIDE_INNER), "--order-seed", str(ORDER_SEED)]
        for name, kind in arms:
            args += ["--arm", f"{name}={kind}", "--uploads", f"{name}={REPO / sched[name]}"]
            if kind == "learned":
                args += ["--weights", f"{name}={REPO / weights[name.split('learned_seed')[1]]}"]
        if CFG["allow_battery"]:
            args.append("--allow-battery")
        prefix = folder / "run"
        _run_tool([*args, "--out", str(prefix)], log=folder / "tool.log")
        header, rows = read_tool_csv(Path(f"{prefix}_timing.csv"))
        if RENDERER not in header.get("renderer", ""):
            raise Incomplete(f"BLOCKED: the renderer is {header.get('renderer', 'unknown')!r}, not the {RENDERER}")
        if header.get("power_start") != "1" and not CFG["allow_battery"]:
            raise Incomplete("INCOMPLETE: the laptop was not on mains")
        if header.get("order_seed") != str(ORDER_SEED) or header.get("repeats") != str(repeats) or \
                header.get("inner") != str(INNER) or header.get("decide_inner") != str(DECIDE_INNER):
            raise fc.StepFailed(f"{key}: the timing header does not match the config")
        if len(rows) != len(ids) * len(arms):
            raise fc.StepFailed(f"{key}: {len(rows)} timing rows, expected {len(ids) * len(arms)}")
        _check_parity(Path(f"{prefix}_plans.csv"), arms, ids, np.load(REPO / STATE["out"]["expected_index"][key]), tm, n_tex, key)
        for r in rows:
            r["path"] = path
            r["key"] = key
        timed_rows += rows
        index[key] = {"timing": _rel(Path(f"{prefix}_timing.csv")), "arms": [name for name, _ in arms], "ids": ids}
        print(f"  {key}: {len(arms)} arms, {len(ids)} views, {repeats} timed rounds; plans equal the flow's", flush=True)
    after = power_guard.check(ctx.mode)
    if (bool(after["ok"]), bool(after.get("override")), str(after.get("plan", ""))) != \
            (bool(before["ok"]), bool(before.get("override")), str(before.get("plan", ""))):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"index": index, "rows": timed_rows, "power": {"before": _reading(before), "after": _reading(after)}}


def body_timing_coarse(ctx: Context) -> Dict[str, Any]:
    out = _timing(ctx, "coarse")
    if mode() == "quick":
        key = next(iter(out["index"]))
        n_tex = int(labels_of(key)["need"].shape[1])
        rate = _measured_rate(out["rows"], n_tex * MIPS)
        _dump(QUICK_RATE, {**rate, "measured_in": _rel(STATE["dir"])})
        print(f"  quick: measured {rate['bytes_per_ns']:.4f} bytes per ns and {rate['decide_ns_per_entry']:.4f} ns per entry",
              flush=True)
    return {"timing_coarse": out["index"], "power_coarse": out["power"]}


def body_timing_fine(ctx: Context) -> Dict[str, Any]:
    """The fine path: timed and reported only. It never changes the verdict: a failure or a skip is a note."""
    if mode() == "quick":
        return {"timing_fine": {}, "power_fine": {}, "fine_note": "quick run: coarse path only"}
    if ctx.out.get("skip_fine"):
        return {"timing_fine": {}, "power_fine": {}, "fine_note": "fine path skipped: its estimate is above its limit (reported only)"}
    try:
        out = _timing(ctx, "fine")
    except (Incomplete, fc.StepFailed) as exc:
        return {"timing_fine": {}, "power_fine": {}, "fine_note": f"fine path not reported: {exc}"}
    return {"timing_fine": out["index"], "power_fine": out["power"],
            "fine_note": "fine path timed; reported only, not gated"}


def _group_means(rows: List[Dict[str, str]], arm_names: List[str]) -> Dict[str, float]:
    """Per view, mean over the rows of the given arms: times in microseconds, uploads and bytes as counts."""
    fields = ("decide_ns", "feature_ns", "forward_ns", "score_ns", "plan_ns", "stall_ns", "prefetch_ns", "sum_ns")
    picked = [r for r in rows if r["arm"] in arm_names]
    n = max(len(picked), 1)
    out = {f: sum(float(r[f]) for r in picked) / n / 1000.0 for f in fields}
    for f in ("stall_uploads", "prefetch_uploads", "stall_bytes", "prefetch_bytes"):
        out[f] = sum(float(r[f]) for r in picked) / n
    return out


def body_score(ctx: Context) -> Dict[str, Any]:
    """Per path and tier. Each run: the A/A twin against the feedback arm, and the pooled ratio of the per-round sum
    (decide + stall) of each learned arm over feedback, with bootstrap draws over the 36 direction ids. A coarse run whose A/A
    fails is a problem; a tier with no runs or a NaN ratio is a problem. The fine path adds no problem. The breakdown is
    written before any stop."""
    counts = T.split_direction_draws(N_IDS, BOOT_N, BOOT_SEED)
    tier_of = {m["name"]: m["tier"] for m in ctx.out["meshes"]}
    tiers = list(CFG["tiers"]) if mode() == "full" else ["quick"]
    per_run: Dict[str, Dict[str, Any]] = {}
    for path in PATHS:
        index = ctx.out.get("timing_coarse" if path == "coarse" else "timing_fine", {})
        for key, info in index.items():
            mesh, seed_text, _ = key.split("|")
            L = labels_of(key)
            ids = [int(v) for v in info["ids"]]
            _, rows = read_tool_csv(REPO / info["timing"])
            dirs = np.asarray(L["direction_index"], np.int64)[ids]
            series: Dict[str, np.ndarray] = {}
            for arm in info["arms"]:
                arm_rows = {int(r["view"]): r for r in rows if r["arm"] == arm}
                series[arm] = np.array([float(arm_rows[v]["sum_ns"]) for v in ids])
            den = T.dir_sums(series["baseline"], dirs, N_IDS)
            aa_num = T.dir_sums(series["baseline_b"], dirs, N_IDS)
            aa_draws = T.ratio_draws(aa_num, den, counts)
            aa_lo, aa_hi = T.ci_bounds(aa_draws, LEVEL)
            learned = {}
            for name in LEARNED_ARMS:
                num = T.dir_sums(series[name], dirs, N_IDS)
                learned[name] = (T.pooled_ratio(num, den), T.ratio_draws(num, den, counts))
            oracle_num = T.dir_sums(series["oracle"], dirs, N_IDS)
            per_run[key] = {"path": path, "mesh": mesh, "tier": tier_of[mesh], "seed": seed_text,
                            "aa": (T.pooled_ratio(aa_num, den), aa_draws, aa_lo, aa_hi), "learned": learned,
                            "oracle": T.pooled_ratio(oracle_num, den),
                            "groups": {"feedback": _group_means(rows, ["baseline"]),
                                       "learned": _group_means(rows, LEARNED_ARMS),
                                       "oracle": _group_means(rows, ["oracle"])},
                            "views": len(ids)}
    stats: Dict[str, Dict[str, Any]] = {}
    problems: List[str] = []
    gate_rows: List[Dict[str, Any]] = []
    for path in PATHS:
        stats[path] = {}
        for key, r in per_run.items():
            if r["path"] == path and path == "coarse" and not T.aa_pass(r["aa"][0], (r["aa"][3] - r["aa"][2]) / 2.0):
                problems.append(f"{key}: the A/A control failed (ratio {r['aa'][0]:.4f}, half-width "
                                f"{(r['aa'][3] - r['aa'][2]) / 2.0:.4f}; limits 0.0025 from 1 and 0.005)")
        for tier in tiers:
            runs = [r for r in per_run.values() if r["path"] == path and r["tier"] == tier]
            if not runs:
                if path == "coarse" and mode() == "full":
                    problems.append(f"coarse {tier}: no runs")
                continue
            aa_points = [r["aa"][0] for r in runs]
            aa_half = [(r["aa"][3] - r["aa"][2]) / 2.0 for r in runs]
            aa_median = float(np.median(aa_points))
            aa_half_med = float(np.median(aa_half))
            aa_ok = T.aa_pass(aa_median, aa_half_med)
            mesh_names = sorted({r["mesh"] for r in runs})
            mesh_points: List[float] = []
            mesh_draws: List[np.ndarray] = []
            for m in mesh_names:
                mine = [r for r in runs if r["mesh"] == m]
                arm_pts = [v[0] for r in mine for v in r["learned"].values()]
                arm_dr = [v[1] for r in mine for v in r["learned"].values()]
                mesh_points.append(float(np.nanmax(arm_pts)) if arm_pts else float("nan"))
                mesh_draws.append(T.worst_draws(arm_dr))
            point = float(np.median(mesh_points))
            draws = T.median_draws(mesh_draws)
            lo, hi = T.ci_bounds(draws, LEVEL)
            oracle_med = float(np.median([r["oracle"] for r in runs]))
            fb = {f: float(np.mean([r["groups"]["feedback"][f] for r in runs])) for f in runs[0]["groups"]["feedback"]}
            ln = {f: float(np.mean([r["groups"]["learned"][f] for r in runs])) for f in runs[0]["groups"]["learned"]}
            orc = {f: float(np.mean([r["groups"]["oracle"][f] for r in runs])) for f in runs[0]["groups"]["oracle"]}
            stats[path][tier] = {"ratio_median": point, "ci_lower": lo, "ci_upper": hi, "mesh_points": mesh_points,
                                 "aa_median": aa_median, "aa_half_width": aa_half_med, "aa_pass": aa_ok,
                                 "oracle_median_ratio": oracle_med, "feedback": fb, "learned": ln, "oracle": orc,
                                 "meshes": mesh_names, "runs": len(runs)}
            if path == "coarse":
                gate_rows.append({"unit": tier, "ratio_median": point, "ci_upper": hi, "ci_lower": lo,
                                  "aa_median": aa_median, "aa_half_width": aa_half_med, "aa_pass": aa_ok})
                if not (math.isfinite(point) and math.isfinite(hi)):
                    problems.append(f"coarse {tier}: the ratio is NaN")
                STATE["metrics"][f"ratio_median_{tier}"] = round(point, 9) if math.isfinite(point) else float("nan")
                STATE["metrics"][f"ci_upper_{tier}"] = round(hi, 9) if math.isfinite(hi) else float("nan")
    sentences: Dict[str, Dict[str, str]] = {}
    for path in PATHS:
        for tier, s in stats[path].items():
            fb, ln = s["feedback"], s["learned"]
            dd = ln["decide_ns"] - fb["decide_ns"]
            ds = ln["stall_ns"] - fb["stall_ns"]
            part = "the decision" if abs(dd) >= abs(ds) else "the stall uploads"
            fb_up = fb["stall_bytes"] + fb["prefetch_bytes"]
            ln_up = ln["stall_bytes"] + ln["prefetch_bytes"]
            ratio_up = ln_up / fb_up if fb_up > 0 else float("nan")
            sentences.setdefault(path, {})[tier] = (
                f"In {tier} ({path} path) the part that decides the timed number is {part}: learned minus feedback is "
                f"{dd:+.2f} us in the decision and {ds:+.2f} us in the stall per view. Upload bytes are {ratio_up:.2f} times "
                f"feedback's (reported, does not decide).")
    fine_note = ctx.out.get("fine_note", "")
    breakdown = {"frame_us": FRAME_US, "stats": stats, "sentences": sentences, "problems": problems,
                 "fine_note": fine_note,
                 "power": {k: v for k, v in ctx.out.items() if k.startswith("power_")}}
    _dump(STATE["dir"] / "breakdown.json", breakdown)
    scores_path = STATE["dir"] / "scores.json"
    _dump(scores_path, {"gate_rows": gate_rows, "per_run": {k: {kk: vv for kk, vv in v.items() if kk not in ("learned", "aa")}
                                                             for k, v in per_run.items()}})
    provenance = []
    for m in CFG["meshes"]:
        if m not in tier_of:
            continue
        provenance.append({"unit": m, "texture_seeds": [int(s) for s in ctx.out["seeds"]], "model_seeds": MODEL_SEEDS,
                           "model_sha256": {f"{s}|model{ms}": sha for s in ctx.out["seeds"]
                                            for ms, sha in ctx.out["weight_digests"][f"{m}|{int(s)}|coarse"].items()}})
    if problems:
        raise Incomplete("INCOMPLETE: " + "; ".join(problems))
    return {"score_index": _rel(scores_path), "breakdown_file": _rel(STATE["dir"] / "breakdown.json"),
            "prediction_provenance": provenance}


def _share_cells(g: Dict[str, float]) -> Tuple[float, float, float, float, float, float, float]:
    """Shares of the total (decide, stall, prefetch) and shares of decide (feature, forward, score, plan), in percent."""
    total = g["decide_ns"] + g["stall_ns"] + g["prefetch_ns"]
    whole = T.part_shares({"decide": g["decide_ns"], "stall": g["stall_ns"], "prefetch": g["prefetch_ns"]})
    inside = T.part_shares({"feature": g["feature_ns"], "forward": g["forward_ns"], "score": g["score_ns"],
                            "plan": g["plan_ns"]})
    return (100.0 * whole["decide"], 100.0 * whole["stall"], 100.0 * whole["prefetch"],
            100.0 * inside["feature"], 100.0 * inside["forward"], 100.0 * inside["score"], 100.0 * inside["plan"])


def body_summary_timed(ctx: Context) -> Dict[str, Any]:
    out = STATE["out"]
    scores = json.loads((REPO / out["score_index"]).read_text(encoding="utf-8"))
    breakdown = json.loads((REPO / out["breakdown_file"]).read_text(encoding="utf-8"))
    costs = json.loads((REPO / out["costs_file"]).read_text(encoding="utf-8"))
    rows = scores["gate_rows"]
    lines = [f"# {IDEA.name} - step 2 timed retry ({mode()} run)", "", f"gate: {GATE_TIMED}", "", DECLARED_TIMED, "",
             "Coarse path, gated (per-round sum decide + stall, learned over feedback, worst of 9 per mesh, median over 3 "
             "meshes; A/A columns are the tier medians of the per-run controls):", "",
             "| tier | ratio (median) | CI lower | CI upper | A/A median | A/A half-width | A/A pass |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        lines.append(f"| {r['unit']} | {r['ratio_median']:.4f} | {r['ci_lower']:.4f} | {r['ci_upper']:.4f} | "
                     f"{r['aa_median']:.4f} | {r['aa_half_width']:.4f} | {'yes' if r['aa_pass'] else 'NO'} |")
    lines += ["", "## Breakdown per tier and arm (microseconds per view)", "",
              "Total = decide + stall + prefetch (the total is reported; only decide + stall is gated). Shares of the total are "
              "of decide, stall and prefetch; shares of decide are of its feature build, forward, score and plan parts. "
              f"The frame budget is {FRAME_US / 1000.0:.1f} ms per view.", "",
              "| path | tier | arm | decide | stall | prefetch | total | total as % of frame | decide % of total | stall % of "
              "total | prefetch % of total | feature % of decide | forward % of decide | score % of decide | plan % of decide "
              "| stall calls per view | prefetch calls per view | stall bytes per view | prefetch bytes per view |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for path in PATHS:
        label = " (reported, does not decide)" if path == "fine" else ""
        for tier, s in breakdown["stats"].get(path, {}).items():
            for group in ("feedback", "learned", "oracle"):
                g = s[group]
                total = g["decide_ns"] + g["stall_ns"] + g["prefetch_ns"]
                sd, ss, sp, fi, fo, sc, pl = _share_cells(g)
                lines.append(f"| {path}{label} | {tier} | {group} | {g['decide_ns']:.2f} | {g['stall_ns']:.2f} | "
                             f"{g['prefetch_ns']:.2f} | {total:.2f} | {100.0 * total / FRAME_US:.4f} | {sd:.1f} | {ss:.1f} | "
                             f"{sp:.1f} | {fi:.1f} | {fo:.1f} | {sc:.1f} | {pl:.1f} | {g['stall_uploads']:.2f} | "
                             f"{g['prefetch_uploads']:.2f} | {g['stall_bytes']:.0f} | {g['prefetch_bytes']:.0f} |")
    lines += ["", "Parts of the gated number, one sentence per tier (generated from the breakdown):", ""]
    for path in PATHS:
        for tier, sentence in breakdown["sentences"].get(path, {}).items():
            lines.append(f"- {sentence}" + (" (fine path: reported, does not decide)" if path == "fine" else ""))
    lines += ["", "Fine path (reported only, not gated):", "",
              "| tier | ratio (median) | CI upper | A/A median | A/A pass |", "|---|---:|---:|---:|---|"]
    for tier, s in breakdown["stats"].get("fine", {}).items():
        lines.append(f"| {tier} | {s['ratio_median']:.4f} | {s['ci_upper']:.4f} | {s['aa_median']:.4f} | "
                     f"{'yes' if s['aa_pass'] else 'NO'} |")
    lines += ["", f"Fine path note: {breakdown.get('fine_note', '')}", "",
              "Oracle (reported only, not gated): median ratio per tier, coarse path: " +
              ", ".join(f"{t} {s['oracle_median_ratio']:.4f}" for t, s in breakdown["stats"].get("coarse", {}).items()), "",
              "Step 1's decision cost table (count stage, measured on the GPU and the CPU, reused as the reference):", ""]
    for t, c in costs.get("per_tier", {}).items():
        lines.append(f"- {t}: network CPU batch 1 {c['cpu_batch1_us']['p50']:.2f} us, GPU batch 1 "
                     f"{c['gpu_batch1_us']['p50']:.2f} us, GPU batched {c['gpu_batched_per_view_us']['p50']:.2f} us per view "
                     f"(p50; power plan read: {costs.get('power_plan')})")
    lines += ["", "Power plan readings: " + json.dumps({k: v for k, v in out.items() if k.startswith("power_")}, default=str),
              "", "## What this does not say", "",
              "- The timed number is decision plus stall on one laptop, GL uploads replayed INNER times per round; it is not a "
              "frame time.",
              "- The distance rule is not timed. Upload totals and the fine path are reported and do not decide.",
              "- Synthetic textures; a centre-only visibility test, as in 113.", ""]
    report = STATE["dir"] / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    if mode() == "quick":
        raise Incomplete("quick run: one mesh, one texture seed, 36 views, coarse only: the score and the summary ran; "
                         "wiring only, never a verdict")
    bad = [t for t in CFG["tiers"] if not any(r["unit"] == t and math.isfinite(r["ratio_median"]) and
                                              math.isfinite(r["ci_upper"]) for r in rows)]
    if bad or len(rows) != 3:
        raise Incomplete("INCOMPLETE: a tier has no run or a NaN ratio: " + ", ".join(bad or ["row count"]))
    result = GATE_SPEC_TIMED.evaluate(rows, expected=3)
    return ctx.decide_gate(result, report=_rel(report), note=DECLARED_TIMED)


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


def _stage(name: str, body: Callable[..., Dict[str, Any]], doc: str, with_ctx: bool = False) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(dir=ctx.stage_dir, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics, ctx=ctx)
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        DEADLINE["t"] = time.time() + limit - 15.0  # the tool's process tree is killed before the stage timeout
        return run_timed(name, (lambda: body(ctx)) if with_ctx else body, limit)
    return Stage(name, fn, doc)


PARAMS = Params(
    full=dict(meshes=list(CFG["meshes"]), budget_share=SHARE, model_seeds=MODEL_SEEDS,
              fresh_seeds=list(CFG["fresh_seeds"])),
    quick=dict(meshes=["quick_pair"], budget_share=SHARE, model_seeds=MODEL_SEEDS,
               fresh_seeds=list(CFG["fresh_seeds"])[:1], train_steps=int(CFG["train"]["quick_max_steps"])),
)
COUNT_STAGES = [
    _stage("source", body_source, "pins, idea 113's setup values, fresh seeds vs banned ranges, direction ids, GPU"),
    _stage("labels", body_labels, "need masks on 3 fresh texture seeds, coarse and fine paths; fine end-point check; pairs"),
    _stage("train", body_train, "GPU only: per combination, 3 model seeds stacked, early stop on the held tail block"),
    _stage("count", body_count, "untimed: feedback, oracle, learned (3 seeds), distance, constant; bytes, calls, peak"),
    _stage("summary", body_summary, "step 1: tier rooms with joint bootstrap; validity rows; GateSpec; the build rule", True),
]
TIMED_EXTRA = dict(timing=dict(TIMING), order_seed=ORDER_SEED, renderer=RENDERER, tool_sha256=CFG["tool_sha256"],
                   cpp_sha256=fc.sha256_file(CPP_SRC))
PARAMS_TIMED = Params(full={**PARAMS.full, **TIMED_EXTRA}, quick={**PARAMS.quick, **TIMED_EXTRA}, common=PARAMS.common)
TIMED_TAIL = [
    _stage("tool", body_tool, "idea 192's tool at its pin, then its --self-check on the flow's feature values", True),
    _stage("export", body_export, "per combination: flat float32 weights per model; expected plans of both arms, packed", True),
    _stage("schedule", body_schedule, "plans-only parity before timing; uploads CSVs per arm; degeneracy; estimates", True),
    _stage("timing_coarse", body_timing_coarse, "timed arms on the coarse path (A/A twin, oracle, 3 model seeds); parity", True),
    _stage("timing_fine", body_timing_fine, "the same arms on the fine path (reported only; never changes the verdict)", True),
    _stage("score", body_score, "A/A first in every coarse run; per tier the worst-of-9 pooled ratio of the per-round sum", True),
    _stage("summary", body_summary_timed, "gate rows per tier; the breakdown table; GateSpec for every tier", True),
]
FULL_STAGES = COUNT_STAGES[:-1] + TIMED_TAIL  # the count's own summary is replaced by the timed summary
# --count-only runs step 1 exactly as before (its validity verdict); the default run is step 2 (timed), after the count.
COUNT_ONLY = "--count-only" in sys.argv
if COUNT_ONLY:
    sys.argv = [a for a in sys.argv if a != "--count-only"]
PIPE = Pipeline(IDEA, gate=(GATE if COUNT_ONLY else GATE_TIMED), params=(PARAMS if COUNT_ONLY else PARAMS_TIMED),
                stages=(COUNT_STAGES if COUNT_ONLY else FULL_STAGES), gate_spec=(GATE_SPEC if COUNT_ONLY else GATE_SPEC_TIMED),
                timed_stages=([] if COUNT_ONLY else ["timing_coarse", "timing_fine"]))

if __name__ == "__main__":
    PIPE.main()
