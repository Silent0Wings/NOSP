"""
Idea 195, step 1 (plan_195 sections 3, 4, 6 and 8, revised 2026-11-26): mip residency with look-ahead prefetch, the untimed
count. A measurement only: PASS means the count is valid (every pin matches), never that an arm wins.

  python scripts/run_flow.py --quick           one mesh, one tune setting per arm: wiring only; ends INCOMPLETE
  python scripts/run_flow.py                   the full count
  python scripts/run_flow.py --describe-gate   the declarations as one JSON line; nothing runs

Stages: source (pins, idea 192's stored networks and index, weight pins), labels (coarse need masks on the three texture
seeds; the tuning path), tune (16 settings per look-ahead arm on the training path, one setting per tier and arm),
count (feedback, idea 192's learned arm, the approximation arms, the two look-ahead arms; parity against idea 192's stored
count on every seed first), gpu_infer (timed, reported only), summary (stop rules per arm, quality, breakdown, verdict).

No network is trained here. No random draws. Inference only, with idea 192's stored networks; the network is evaluated
once per path (one batched numpy forward) and its scores are reused by every arm and setting.
"""
from __future__ import annotations

import importlib.util
import itertools
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.dont_write_bytecode = True  # no __pycache__ in the other ideas' folders

import flow_common as fc  # noqa: E402  (_shared, read only)
import lookahead_core as LC  # noqa: E402  (this idea's pure helpers)
import power_guard  # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "lookahead.json").read_text(encoding="utf-8"))
BASE, MIPS, HEIGHT = int(CFG["base_side"]), int(CFG["mips"]), int(CFG["height"])
FIRST = int(CFG["first_scored_view"])
SHARE = float(CFG["budget_share"])
MODEL_SEEDS = [int(s) for s in CFG["model_seeds"]]
TUNE_MODEL = int(CFG["tune_model_seed"])
COUNT_SEEDS = [int(s) for s in CFG["count_seeds"]]
TUNE_SEED = int(CFG["tune_seed"])
TIERS = list(CFG["tiers"])
PARITY_TOL = float(CFG["parity_tolerance"])
HOLD_BOOST, VOTE_BOOST = float(CFG["hold_boost"]), float(CFG["vote_boost"])
KEEP_BOOST = float(CFG["keep_boost"])
GRID = CFG["tune_grid"]
KS = sorted({int(k) for k in GRID["K"]})
KMAX = max(KS)
APPROX = CFG["approx_arms"]
TUNED_ARMS = ("lookahead_boost", "lookahead_vote")

GATE = ("idea 195, step 1 (the untimed count) of plan_195, revised: validity of the count against idea 192's stored count. "
        "Scope: the count runs on idea 192's texture seeds 20280100, 20280200 and 20280300 (their stored networks); the test "
        "views of these texture seeds were already read by idea 192; this is a measurement, not a win claim; a timed step "
        "would use fresh seeds with newly trained networks. Validity, for every run (one per mesh and texture seed, coarse "
        "path): every pinned file matches its pin. PASS means only that the count is valid. It never means that any arm wins. "
        "The bytes, the stop rules, the quality losses and the timings are "
        "reported in the detail and the key metrics, never in the verdict.")
DECLARED = ("MEASUREMENT ONLY, step 1 of plan_195 (the untimed count) on idea 192's texture seeds, which idea 192 already read: "
            "not a win claim. PASS means the count is valid, never that an arm wins.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pins_match", "==", 1),),
    quantifier_phrase="for every run",
    min_units=1,
    model_scored=False,
    baseline="none: a validity count; idea 192's stored count on the three seeds is the parity check",
    notes="one row per mesh and texture seed on the coarse path: the pins match (the parity of the learned and feedback arms is checked before the count)",
)

STATE: Dict[str, Any] = {}
_CACHE: Dict[str, Any] = {}


# -- helpers ---------------------------------------------------------------------------------------------------------
def load_private(name: str, rel: str) -> Any:
    """A module of another idea, loaded by path under a private name. Read only; no bytecode is written."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        if spec is None or spec.loader is None:
            raise fc.StepFailed(f"cannot load {rel}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def core113() -> Any:
    return load_private("idea113_core_for_idea195", CFG["core_113"])


def core187() -> Any:
    return load_private("idea187_core_for_idea195", CFG["core_187"])


def timed() -> Any:
    """Idea 192's timed_retry_core: hidden_forward (the network, numpy) and the module's own helpers."""
    return load_private("idea192_timed_core_for_idea195", CFG["timed_core_192"])


def train() -> Any:
    """Idea 192's train_gpu: load_model reads its stored networks (npz)."""
    return load_private("idea192_train_gpu_for_idea195", CFG["train_gpu_192"])


def mode() -> str:
    return STATE["mode"]


def meshes_for(run_mode: str) -> List[str]:
    return list(CFG["quick_meshes"]) if run_mode == "quick" else list(CFG["meshes"])


def tiers_for(run_mode: str) -> List[str]:
    return list(dict.fromkeys(tier_of(m) for m in meshes_for(run_mode)))


def tier_of(name: str) -> str:
    return name.split("_")[0]


def tune_settings(run_mode: str) -> List[Dict[str, Any]]:
    rows = [{"K": int(k), "N": int(n), "M": float(m), "H": int(h)}
            for k, n, m, h in itertools.product(GRID["K"], GRID["N"], GRID["M"], GRID["H"])]
    return rows[:1] if run_mode == "quick" else rows


def combo(mesh: str, seed: int) -> str:
    return f"{mesh}|{int(seed)}|coarse"


def safe(key: str) -> str:
    return key.replace("|", "_")


def mesh_path(name: str) -> Path:
    return REPO / CFG["data_template"].format(mesh=name)


def arm_bases() -> List[str]:
    """Every counted arm name (the summary and the gate use this list)."""
    names = ["learned_192"]
    names += [f"hold_H{h}" for h in APPROX["hold_H"]]
    names += [f"confident_t{t}" for t in APPROX["confident_t"]]
    names += [f"feedback_plus_t{t}" for t in APPROX["feedback_plus_t"]]
    names += [f"averaged_a{a}" for a in APPROX["averaged_alpha"]]
    names += [f"hysteresis_P{p}" for p in APPROX["hysteresis_P"]]
    names += ["nearest_level", "lookahead_boost", "lookahead_vote"]
    return names


def pin_problems(pins: Dict[str, str]) -> Tuple[List[str], List[str]]:
    unpinned: List[str] = []
    bad: List[str] = []
    for rel, want in pins.items():
        path = REPO / rel
        if not str(want).strip():
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            bad.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            bad.append(f"{rel} changed (pinned {want})")
    return unpinned, bad


def weight_problems(rels: List[str]) -> Tuple[List[str], List[str]]:
    manifest = json.loads((IDEA / CFG["weights_manifest"]).read_text(encoding="utf-8")).get("files", {})
    unpinned: List[str] = []
    bad: List[str] = []
    for rel in rels:
        want = str(manifest.get(rel, "")).strip()
        path = REPO / rel
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            bad.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            bad.append(f"{rel} changed")
    return unpinned, bad


def model_index() -> Dict[str, Any]:
    if "index" not in _CACHE:
        _CACHE["index"] = json.loads((REPO / CFG["models_index_192"]).read_text(encoding="utf-8"))
    return _CACHE["index"]


def stored_count() -> Dict[str, Any]:
    if "stored" not in _CACHE:
        _CACHE["stored"] = json.loads((REPO / CFG["results_192"]).read_text(encoding="utf-8"))
    return _CACHE["stored"]


def state_of(key: str, model_seed: int) -> Dict[str, np.ndarray]:
    """One stored network of idea 192 (numpy arrays keyed like the torch state dict), pinned before it is read."""
    ck = f"state|{key}|{model_seed}"
    if ck not in _CACHE:
        idx = model_index()
        if key not in idx:
            raise fc.StepFailed(f"{key} is not in idea 192's stored index")
        rel = idx[key]["models"][str(model_seed)]["path"]
        unpinned, bad = weight_problems([rel])
        if bad:
            raise fc.StepFailed("stored network problem: " + "; ".join(bad))
        if unpinned:
            raise Incomplete("the run is not set up: " + "; ".join(unpinned))
        _CACHE[ck] = train().load_model(REPO / rel)
    return _CACHE[ck]


def load_labels(key: str) -> Dict[str, np.ndarray]:
    rel = STATE["out"]["files"][key]
    with np.load(REPO / rel) as z:
        return {k: np.array(z[k]) for k in z.files}


def load_mesh(name: str) -> Dict[str, np.ndarray]:
    with np.load(mesh_path(name)) as z:
        return {k: np.array(z[k]) for k in ("need", "direction_index", "pos", "fwd", "rig", "radius", "fovy", "centres",
                                            "sizes")}


def prep(L: Dict[str, np.ndarray], name: str) -> Dict[str, Any]:
    """One path: need masks, the byte table, the budget (a non-binding budget is BLOCKED), the feedback-free tables."""
    H = core187()
    bytes_ = H.mip_bytes(BASE, MIPS)
    need = np.asarray(L["need"], bool)
    V, T, M = need.shape
    budget = H.budget_bytes(T, SHARE, bytes_)
    if not H.budget_binding(need[FIRST:], bytes_, budget):
        raise Incomplete(f"BLOCKED: the 1 % budget does not bind on {name}: no plan can differ (plan section 6)")
    return {"name": name, "need": need, "need_flat": need.reshape(V, T * M), "V": V, "T": T, "M": M,
            "pos": np.asarray(L["pos"], np.float64), "fwd": np.asarray(L["fwd"], np.float64),
            "rig": np.asarray(L["rig"], np.float64), "radius": float(L["radius"]),
            "dirs": np.asarray(L["direction_index"], np.int64), "bytes": bytes_, "budget": budget,
            "tb": LC.build_tables(T, M, bytes_)}


def net_scores(p: Dict[str, Any], states: List[Dict[str, np.ndarray]]) -> List[np.ndarray]:
    """Idea 192's network scores on every view of the path, one (V, E) float32 array per model state; rows before the first
    scored view are zero. As idea 192's count does it: predict_stacked with the device record of the shared gpu_train, when
    CUDA is available (inference only); otherwise the numpy float32 forward. The path used is recorded in STATE."""
    feats = core113().path_features(p["pos"], p["fwd"], p["rig"], p["radius"])
    rec = None
    try:
        import gpu_train as GT  # _shared, read only (idea 192 imports it the same way)
        rec = GT.resolve_device("cuda")
    except Exception:  # no CUDA here: the numpy forward below
        rec = None
    if rec is not None and rec.get("device") == "cuda" and not rec.get("cpu_fallback"):
        probs = train().predict_stacked(states, feats, rec)
        STATE["score_path"] = "CUDA, idea 192's predict_stacked (torch, inference only)"
    else:
        probs = np.stack([timed().hidden_forward(st, feats, np.float32) for st in states])
        STATE["score_path"] = "numpy float32 forward (CUDA not available)"
    outs: List[np.ndarray] = []
    for pr in probs:
        S = np.asarray(pr, np.float32).copy()
        S[:FIRST] = 0.0
        outs.append(S)
    return outs


def votes_of(p: Dict[str, Any], state: Dict[str, np.ndarray]) -> Dict[str, Any]:
    core = core113()
    rig, radius = p["rig"], p["radius"]
    return LC.vote_tables(p["pos"], p["fwd"], FIRST, KS, KMAX,
                          features_of=lambda wp, wf: core.path_features(wp, wf, rig, radius),
                          forward_of=lambda x: timed().hidden_forward(state, x, np.float32),
                          tb=p["tb"], budget=p["budget"])


def account(p: Dict[str, Any], plan: np.ndarray, serve: bool = False) -> Dict[str, Any]:
    return LC.account(p["need"], np.asarray(plan, bool).reshape(p["V"], p["T"], p["M"]), p["bytes"], FIRST, serve)


def lookahead_plan(arm: str, q: Dict[str, Any], st: Dict[str, Any]) -> np.ndarray:
    """A look-ahead arm under one setting (K, N, M, H) on prepared arrays q (scores S, decision DEC, votes vt)."""
    K, N = int(st["K"]), int(st["N"])
    thr = LC.threshold_count(float(st["M"]), K)
    src = LC.source_index(q["vt"]["valid"][K], FIRST, N)
    # the batch computed at view b uses poses up to b: it arrives at view b + 1, as the network and feedback see poses up to b-1
    src = np.concatenate(([-1], src[:-1]))
    votes = q["vt"]["votes"][K]
    if arm == "lookahead_boost":
        return LC.plans_boost(q["S"], q["p"]["tb"], q["p"]["budget"], FIRST, int(st["H"]), HOLD_BOOST, VOTE_BOOST,
                              votes, src, thr)
    return LC.plans_vote_strict(q["S"], q["DEC"], q["p"]["tb"], q["p"]["budget"], FIRST, int(st["H"]), votes, src, thr)


def locate_first_view(p: Dict[str, Any], state: Dict[str, np.ndarray], DEC: np.ndarray) -> str:
    """On a parity failure: the first view whose numpy decision differs from a CUDA (torch) decision, and the largest score
    difference there. Idea 192 stores totals only, so without CUDA the view cannot be located."""
    try:
        import torch  # inference only, used here on a parity failure only
    except ImportError:
        return "first view not located: torch is not importable (idea 192 stores totals only)"
    if not torch.cuda.is_available():
        return "first view not located: no CUDA (idea 192 stores totals only)"
    feats = core113().path_features(p["pos"], p["fwd"], p["rig"], p["radius"]).astype(np.float32)
    dev = "cuda"
    with torch.no_grad():
        x = torch.from_numpy(feats).to(dev)
        h = torch.relu(x @ torch.tensor(np.asarray(state["0.weight"], np.float32), device=dev).t()
                       + torch.tensor(np.asarray(state["0.bias"], np.float32), device=dev))
        y = torch.sigmoid(h @ torch.tensor(np.asarray(state["2.weight"], np.float32), device=dev).t()
                          + torch.tensor(np.asarray(state["2.bias"], np.float32), device=dev)).cpu().numpy()
    y[:FIRST] = 0.0
    for v in range(FIRST, p["V"]):
        torch_plan = LC.greedy(y[v], p["budget"], p["tb"])
        if not np.array_equal(torch_plan, DEC[v]):
            diff = float(np.max(np.abs(y[v] - np.asarray(timed().hidden_forward(state, feats[v:v + 1], np.float32))[0])))
            return f"first differing view {v} (largest score difference there {diff:.3g})"
    return "no differing view found in the decisions (the difference is in the totals only)"


def parity_check(key: str, arm: str, got: Dict[str, Any], p: Dict[str, Any], state: Any, DEC: Any) -> None:
    ref = stored_count()[key]["arms"][arm]
    for field, here_key in (("charged", "charged_bytes"), ("missed", "missed_bytes")):
        a = float(got[here_key])
        b = float(ref[field])
        if abs(a - b) > PARITY_TOL * max(abs(b), 1.0):
            where = locate_first_view(p, state, DEC) if DEC is not None else "no decision array here"
            raise Incomplete(f"INCOMPLETE: parity with idea 192's stored count fails at {key}, arm {arm}, {field}: "
                             f"here {a:.9g} bytes, stored {b:.9g}, difference {a - b:+.6g} bytes "
                             f"(relative {(a - b) / max(abs(b), 1.0):+.3e}); {where}. The numpy float32 network "
                             "differs from idea 192's torch network; the count stops here.")


def run_combo(name: str, seed: int, chosen: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """One mesh and texture seed on the coarse path: every arm for each model seed (feedback once). Parity first."""
    key = combo(name, seed)
    p = prep(load_labels(key), key)
    tier = tier_of(name)
    V, T, M = p["V"], p["T"], p["M"]
    timers = {"votes_s": 0.0, "decision_s": 0.0, "arms_s": 0.0, "account_s": 0.0}
    arms: Dict[str, Dict[str, Any]] = {}
    t0 = time.perf_counter()
    F = LC.plans_feedback(p["need_flat"], p["tb"], p["budget"], FIRST)
    arms["feedback|-"] = account(p, F)
    timers["arms_s"] += time.perf_counter() - t0
    parity_check(key, "feedback", arms["feedback|-"], p, None, None)
    pose: Optional[np.ndarray] = None
    states = [state_of(key, s) for s in MODEL_SEEDS]
    all_S = net_scores(p, states)
    for s, state, S in zip(MODEL_SEEDS, states, all_S):
        t0 = time.perf_counter()
        DEC = LC.plans_decision(S, p["tb"], p["budget"], FIRST)
        timers["decision_s"] += time.perf_counter() - t0
        learned = account(p, DEC)
        parity_check(key, f"learned_seed{s}", learned, p, state, DEC)
        arms[f"learned_192|{s}"] = learned
        t0 = time.perf_counter()
        for h in APPROX["hold_H"]:
            arms[f"hold_H{h}|{s}"] = account(p, LC.plans_boost(S, p["tb"], p["budget"], FIRST, int(h), HOLD_BOOST, 0.0))
        for t in APPROX["confident_t"]:
            arms[f"confident_t{t}|{s}"] = account(p, LC.plans_confident(S, p["tb"], p["budget"], FIRST, float(t)))
        for t in APPROX["feedback_plus_t"]:
            arms[f"feedback_plus_t{t}|{s}"] = account(p, LC.plans_feedback_plus(F, S, p["tb"], p["budget"], FIRST, float(t)))
        for a in APPROX["averaged_alpha"]:
            arms[f"averaged_a{a}|{s}"] = account(p, LC.plans_averaged(S, p["tb"], p["budget"], FIRST, float(a)))
        for P in APPROX["hysteresis_P"]:
            arms[f"hysteresis_P{P}|{s}"] = account(p, LC.plans_hysteresis(DEC, S, p["tb"], p["budget"], FIRST, int(P),
                                                                          KEEP_BOOST))
        arms[f"nearest_level|{s}"] = account(p, DEC, serve=True)
        timers["arms_s"] += time.perf_counter() - t0
        t0 = time.perf_counter()
        vt = votes_of(p, state)
        timers["votes_s"] += time.perf_counter() - t0
        if pose is None:
            pose = vt["pose_err"]
        q = {"S": S, "DEC": DEC, "vt": vt, "p": p}
        for arm in TUNED_ARMS:
            t0 = time.perf_counter()
            arms[f"{arm}|{s}"] = account(p, lookahead_plan(arm, q, chosen[tier][arm]))
            timers["arms_s"] += time.perf_counter() - t0
    return {"key": key, "mesh": name, "tier": tier, "seed": int(seed), "views": V, "textures": T, "mips": M,
            "budget_bytes": float(p["budget"]), "arms": arms, "timers": timers, "scores": STATE.get("score_path", ""),
            "pose_err": [] if pose is None else pose.tolist()}


# -- stage bodies ----------------------------------------------------------------------------------------------------------
def body_source(ctx: Context) -> Dict[str, Any]:
    unpinned, bad = pin_problems(CFG["pins"])
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned))
    c113 = json.loads((REPO / CFG["config_113"]).read_text(encoding="utf-8"))
    for key in ("base_side", "mips", "height"):
        if int(c113[key]) != int(CFG[key]):
            raise fc.StepFailed(f"{key}: 113 has {c113[key]}, this idea has {CFG[key]}")
    if [float(x) for x in c113["patch_size_range"]] != [float(x) for x in CFG["patch_size_range"]]:
        raise fc.StepFailed("patch_size_range differs from idea 113")
    meshes = meshes_for(ctx.mode)
    for name in meshes:
        if not mesh_path(name).is_file():
            raise Incomplete(f"{mesh_path(name)} is missing (idea 113's full data)")
    idx = model_index()
    rels: List[str] = []
    for name in meshes:
        for seed in COUNT_SEEDS:
            key = combo(name, seed)
            if key not in idx:
                raise fc.StepFailed(f"{key} is not in idea 192's stored index")
            rels += [idx[key]["models"][str(s)]["path"] for s in MODEL_SEEDS]
    unpinned, bad = weight_problems(rels)
    if bad:
        raise fc.StepFailed("stored network files: " + "; ".join(bad[:5]))
    if unpinned:
        raise Incomplete("the run is not set up: " + f"{len(unpinned)} stored network file(s) have no weight pin, "
                         "for example " + unpinned[0])
    print(f"  {len(meshes)} meshes; pins and {len(rels)} stored network files match", flush=True)
    return {"meshes": meshes}


def body_labels(ctx: Context) -> Dict[str, Any]:
    core = core113()
    lo, hi = CFG["patch_size_range"]
    folder = ctx.stage_dir / "labels"
    folder.mkdir(parents=True, exist_ok=True)
    files: Dict[str, str] = {}
    equal: Dict[str, bool] = {}
    for index, name in enumerate(STATE["out"]["meshes"]):
        d = load_mesh(name)
        fovy = float(d["fovy"])
        rig, radius = d["rig"], float(d["radius"])
        n_tex = int(d["centres"].shape[0])
        stored = core.wanted_mips(d["pos"], d["fwd"], d["centres"], d["sizes"], fovy, HEIGHT, BASE, MIPS)
        equal[name] = bool(np.array_equal(core.need_masks(stored, MIPS), d["need"].astype(bool)))
        if not equal[name]:
            raise fc.StepFailed(f"{name}: the stored need masks differ from the recomputed ones")
        for seed in COUNT_SEEDS:
            tex = core.split_textures(int(seed) + index, n_tex, rig - radius, rig + radius,
                                      [float(lo) * radius, float(hi) * radius])
            need = core.need_masks(core.wanted_mips(d["pos"], d["fwd"], tex["centres"], tex["sizes"], fovy, HEIGHT,
                                                    BASE, MIPS), MIPS)
            key = combo(name, seed)
            path = folder / f"{safe(key)}.npz"
            np.savez_compressed(path, need=need, pos=d["pos"], fwd=d["fwd"], direction_index=d["direction_index"],
                                rig=rig, radius=np.float64(radius), fovy=np.float64(fovy), centres=tex["centres"],
                                sizes=tex["sizes"])
            files[key] = path.relative_to(REPO).as_posix()
        # the tuning path: idea 192's training construction (train_path_seed_base + index), tune texture seed
        train_seed = int(CFG["train_path_seed_base"]) + index
        tex = core.split_textures(TUNE_SEED + index, n_tex, rig - radius, rig + radius,
                                  [float(lo) * radius, float(hi) * radius])
        tp, tf = core.split_camera_path(train_seed, int(CFG["train_views"]), rig, radius)
        need_t = core.need_masks(core.wanted_mips(tp, tf, tex["centres"], tex["sizes"], fovy, HEIGHT, BASE, MIPS), MIPS)
        key = f"{name}|tune"
        path = folder / f"{safe(key)}.npz"
        np.savez_compressed(path, need=need_t, pos=tp, fwd=tf, direction_index=np.zeros(tp.shape[0], np.int64), rig=rig,
                            radius=np.float64(radius), fovy=np.float64(fovy), centres=tex["centres"], sizes=tex["sizes"])
        files[key] = path.relative_to(REPO).as_posix()
        print(f"  {name}: count seeds and tuning path written", flush=True)
    return {"labels_equal": equal, "files": files}


def body_tune(ctx: Context) -> Dict[str, Any]:
    """The 16 settings of each tuned arm on the training path, one setting per tier and arm: the lowest total charged
    bytes among the settings whose total stall is at most feedback's (tier totals). With none feasible, the lowest stall
    is taken and flagged. Idea 192's networks were trained on this path: the settings are optimistic."""
    chosen: Dict[str, Dict[str, Any]] = {}
    tables: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for tier in tiers_for(mode()):
        names = [n for n in STATE["out"]["meshes"] if tier_of(n) == tier]
        preps: List[Dict[str, Any]] = []
        for name in names:
            key = f"{name}|tune"
            p = prep(load_labels(key), key)
            state = state_of(combo(name, TUNE_SEED), TUNE_MODEL)
            S = net_scores(p, [state])[0]
            DEC = LC.plans_decision(S, p["tb"], p["budget"], FIRST)
            F = LC.plans_feedback(p["need_flat"], p["tb"], p["budget"], FIRST)
            preps.append({"p": p, "S": S, "DEC": DEC, "F": F, "vt": votes_of(p, state)})
        fb_stall = sum(account(q["p"], q["F"])["stall_bytes"] for q in preps)
        tables[tier] = {}
        chosen[tier] = {}
        for arm in TUNED_ARMS:
            rows: List[Dict[str, Any]] = []
            for st in tune_settings(mode()):
                ch = 0.0
                sl = 0.0
                for q in preps:
                    a = account(q["p"], lookahead_plan(arm, q, st))
                    ch += a["charged_bytes"]
                    sl += a["stall_bytes"]
                rows.append({**st, "charged_bytes": ch, "stall_bytes": sl, "stall_at_most_feedback": bool(sl <= fb_stall),
                             "feedback_stall_bytes": fb_stall})
                print(f"  {tier} {arm} K{st['K']} N{st['N']} M{st['M']} H{st['H']}: charged {ch / 1e6:.3f} MB, stall "
                      f"{sl / 1e6:.3f} MB (feedback {fb_stall / 1e6:.3f} MB)", flush=True)
            feasible = [r for r in rows if r["stall_at_most_feedback"]]
            pick = min(feasible, key=lambda r: r["charged_bytes"]) if feasible else min(rows, key=lambda r: r["stall_bytes"])
            chosen[tier][arm] = {**{k: pick[k] for k in ("K", "N", "M", "H")}, "rule_met": bool(feasible),
                                 "charged_bytes": pick["charged_bytes"], "stall_bytes": pick["stall_bytes"]}
            tables[tier][arm] = rows
    out = ctx.stage_dir / "tune.json"
    out.write_text(json.dumps({"chosen": chosen, "tables": tables}, indent=1, default=float), encoding="utf-8")
    return {"tune_file": out.relative_to(REPO).as_posix(), "chosen": chosen}


def body_count(ctx: Context) -> Dict[str, Any]:
    chosen = STATE["out"]["chosen"]
    results: Dict[str, Any] = {}
    for name in STATE["out"]["meshes"]:
        for seed in COUNT_SEEDS:
            res = run_combo(name, seed, chosen)
            results[res["key"]] = res
            print(f"  {res['key']}: {len(res['arms'])} arm runs, parity holds", flush=True)
    out = ctx.stage_dir / "results.json"
    out.write_text(json.dumps(results, indent=1, default=float), encoding="utf-8")
    return {"results_file": out.relative_to(REPO).as_posix(), "keys": list(results.keys())}


def read_plan_safely() -> Any:
    try:
        return power_guard.read_plan()
    except Exception as exc:  # read only: the run goes on whatever the reading gives
        return f"unread: {type(exc).__name__}"


def body_gpu_infer(ctx: Context) -> Dict[str, Any]:
    """Inference only, reported and never decides: one batch of K views on the CPU (numpy float32) and on CUDA (torch,
    transfers and read-back included, synchronized), at the batch sizes of the config. The power plan is recorded."""
    gcfg = CFG["gpu"] if "gpu" in CFG else {"batch_sizes": [1, 2, 4, 8], "reps": 200, "warmup": 20}
    name = STATE["out"]["meshes"][0]
    key = combo(name, COUNT_SEEDS[0])
    p = prep(load_labels(key), key)
    state = state_of(key, TUNE_MODEL)
    feats = core113().path_features(p["pos"], p["fwd"], p["rig"], p["radius"])
    sizes = [int(b) for b in gcfg["batch_sizes"]]
    x_all = np.ascontiguousarray(feats[FIRST:FIRST + max(sizes)], np.float32)
    reps, warm = int(gcfg["reps"]), int(gcfg["warmup"])
    TC = timed()

    def p50_us(fn: Callable[[], Any], sync: Optional[Callable[[], None]] = None) -> float:
        for _ in range(warm):
            fn()
        vals: List[float] = []
        for _ in range(reps):
            if sync:
                sync()
            t0 = time.perf_counter()
            fn()
            if sync:
                sync()
            vals.append((time.perf_counter() - t0) * 1e6)
        return float(np.median(vals))

    cpu: Dict[str, Dict[str, float]] = {}
    for b in sizes:
        xb = np.ascontiguousarray(x_all[:b])
        us = p50_us(lambda: TC.hidden_forward(state, xb, np.float32))
        cpu[str(b)] = {"per_call_us": us, "per_view_us": us / b}
    gpu: Dict[str, Any] = {}
    try:
        import torch  # inference only
        if not torch.cuda.is_available():
            gpu = {"status": "not measured: CUDA is not visible to torch"}
        else:
            dev = "cuda"
            w0 = torch.tensor(np.asarray(state["0.weight"], np.float32), device=dev)
            b0 = torch.tensor(np.asarray(state["0.bias"], np.float32), device=dev)
            w1 = torch.tensor(np.asarray(state["2.weight"], np.float32), device=dev)
            b1 = torch.tensor(np.asarray(state["2.bias"], np.float32), device=dev)

            def gpu_call(xb: np.ndarray) -> np.ndarray:
                xt = torch.from_numpy(xb).to(dev)
                with torch.no_grad():
                    h = torch.relu(xt @ w0.t() + b0)
                    y = torch.sigmoid(h @ w1.t() + b1)
                return y.cpu().numpy()

            rec: Dict[str, Dict[str, float]] = {}
            for b in sizes:
                xb = np.ascontiguousarray(x_all[:b])
                us = p50_us(lambda: gpu_call(xb), sync=torch.cuda.synchronize)
                rec[str(b)] = {"per_call_us": us, "per_view_us": us / b}
            gpu = {"status": "measured", "device_name": torch.cuda.get_device_name(0), "torch": torch.__version__,
                   "batches": rec}
    except ImportError:
        gpu = {"status": "not measured: torch is not importable here"}
    plan = read_plan_safely()
    res = {"cpu_numpy_float32": cpu, "gpu_cuda": gpu, "power_plan": plan,
           "indicative": not (isinstance(plan, str) and "turbo" in plan.lower()),
           "note": "inference only; one hidden layer; a batch is the K views of one look-ahead batch"}
    out = ctx.stage_dir / "gpu_infer.json"
    out.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return {"gpu_file": out.relative_to(REPO).as_posix()}


MET = ("stall_bytes", "prefetch_bytes", "charged_bytes", "missed_bytes", "stall_calls", "prefetch_calls", "views", "pairs",
       "off_coarser_pairs", "off_finer_pairs", "served_one_level_off_bytes")


def aggregate(res: Dict[str, Any], base: str, tier: str) -> Dict[str, Any]:
    """One arm's totals over a tier: the feedback arm as is; a network arm as the mean over its model seeds, summed over
    the tier's combinations. Longest run: the maximum over the combinations."""
    acc = {m: 0.0 for m in MET}
    longest = 0
    for k, r in res.items():
        if r["tier"] != tier:
            continue
        seeds = ["-"] if base == "feedback" else [str(s) for s in MODEL_SEEDS]
        for s in seeds:
            a = r["arms"][f"{base}|{s}"]
            for m in MET:
                acc[m] += float(a[m]) / len(seeds)
            longest = max(longest, int(a["longest_run_views"]))
    acc["longest_run_views"] = longest
    return acc


def body_summary(ctx: Context) -> Dict[str, Any]:
    res: Dict[str, Any] = json.loads((REPO / ctx.out["results_file"]).read_text(encoding="utf-8"))
    tune = json.loads((REPO / ctx.out["tune_file"]).read_text(encoding="utf-8"))
    gpu = json.loads((REPO / ctx.out["gpu_file"]).read_text(encoding="utf-8"))
    tiers = tiers_for(mode())
    bases = arm_bases()
    table: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for base in ["feedback"] + bases:
        table[base] = {t: aggregate(res, base, t) for t in tiers}
    stop: Dict[str, str] = {}
    at_feedback: Dict[str, str] = {}
    lines: List[str] = []
    for base in bases:
        go = True
        under_fb = True
        for t in tiers:
            a, fb, le = table[base][t], table["feedback"][t], table["learned_192"][t]
            if not (a["charged_bytes"] < le["charged_bytes"] and a["stall_bytes"] <= fb["stall_bytes"]):
                go = False
            if not (a["charged_bytes"] <= fb["charged_bytes"]):
                under_fb = False
        stop[base] = "go" if go else "stop"
        at_feedback[base] = "yes" if under_fb else "no"
    lines += ["| arm | tier | stall MB | prefetch MB | charged MB | charged / feedback | charged / learned_192 | "
              "stall / feedback | stall / learned_192 | missed MB | uploads per view | off coarser (share of pairs) | "
              "off finer (share of pairs) | longest run (views) | served one level off MB |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for base in ["feedback"] + bases:
        for t in tiers:
            a, fb, le = table[base][t], table["feedback"][t], table["learned_192"][t]
            pairs = max(a["pairs"], 1.0)
            ratio = lambda x, y: x / y if y > 0 else float("nan")  # noqa: E731
            lines.append(
                f"| {base} | {t} | {a['stall_bytes'] / 1e6:.3f} | {a['prefetch_bytes'] / 1e6:.3f} | "
                f"{a['charged_bytes'] / 1e6:.3f} | {ratio(a['charged_bytes'], fb['charged_bytes']):.3f} | "
                f"{ratio(a['charged_bytes'], le['charged_bytes']):.3f} | {ratio(a['stall_bytes'], fb['stall_bytes']):.3f} | "
                f"{ratio(a['stall_bytes'], le['stall_bytes']):.3f} | {a['missed_bytes'] / 1e6:.3f} | "
                f"{(a['stall_calls'] + a['prefetch_calls']) / max(a['views'], 1.0):.2f} | "
                f"{a['off_coarser_pairs'] / pairs:.4f} | {a['off_finer_pairs'] / pairs:.4f} | "
                f"{a['longest_run_views']} | {a['served_one_level_off_bytes'] / 1e6:.3f} |")
    stop_lines = []
    for b in bases:
        note = ""
        if b.startswith("hysteresis"):
            note = ("; would-be loss (stalls are still charged for this arm): see the table (off coarser / off finer / "
                    "longest run)")
        elif b == "nearest_level":
            note = "; quality loss beside the bytes: see the table (off coarser / off finer / longest run)"
        stop_lines.append(f"- {b}: stop rule **{stop[b]}**; total charged bytes at or below feedback's in every tier: "
                          f"{at_feedback[b]}{note}")
    shares = {"feature build, batch forward and plan steps (counts, not timed)": sum(
        float(r["timers"]["votes_s"] + r["timers"]["decision_s"] + r["timers"]["arms_s"]) for r in res.values())}
    score_path = "; ".join(sorted({str(r.get("scores", "")) for r in res.values()}))
    pose_all = [x for r in res.values() for x in r["pose_err"]]
    med = float(np.median(pose_all)) if pose_all else float("nan")
    p95 = float(np.percentile(pose_all, 95)) if pose_all else float("nan")
    rep = [f"# {IDEA.name} - step 1 count ({mode()} run)", "", f"gate: {GATE}", "", DECLARED, "",
           "Scope: idea 192's texture seeds 20280100, 20280200, 20280300. Their test views were already read by idea 192; "
           "this is a measurement, not a win claim; a timed step would use fresh seeds with newly trained networks. Idea "
           "192's networks were trained on the tuning path, so the tuned settings are optimistic.", "",
           "Stop rule per arm (the plan's addition): go only if its total charged bytes are below learned_192 in every tier AND "
           "its stall bytes are at most feedback's in every tier.", "",
           "The look-ahead batch arrives one view late: it is computed from the poses up to view b and used from view b + 1, "
           "as idea 192's network and feedback use them.", "",
           f"Network scores of the parity arms and the arms: {score_path}. The look-ahead votes use the numpy copy in both cases.",
           "", *lines, "",
           "Stop rule read-out per arm:", *stop_lines, "",
           "Tuned settings (tier totals on the training path): " + json.dumps(tune["chosen"], default=float), "",
           f"Pose error of the extrapolated views (degrees): median {med:.2f}, 95th percentile {p95:.2f}.", "",
           "GPU batch (inference only, reported): " + json.dumps(gpu.get("gpu_cuda", {}), default=float)[:400] + ".", "",
           "## What this does not say", "",
           "- Bytes and calls, not time; the timed step is not built.",
           "- The network is idea 192's numpy copy; the look-ahead batch uses the same weights.",
           "- A valid count is never a win.", ""]
    report = ctx.stage_dir / "gate_summary.md"
    report.write_text("\n".join(rep), encoding="utf-8")
    _dump_json(ctx.stage_dir / "breakdown.json", {"table": table, "stop": stop, "at_feedback": at_feedback,
                                                  "pose_median": med, "pose_p95": p95, "time_s": shares})
    for base in bases:
        ctx.metrics[f"stop_go_{base}"] = 1.0 if stop[base] == "go" else 0.0
    if mode() == "quick":
        raise Incomplete("quick run: one mesh, one tune setting per arm: wiring only, never a verdict "
                         f"(the stop rules would read {stop})")
    rows = [{"unit": r["key"], "pins_match": 1.0} for r in res.values()]
    result = GATE_SPEC.evaluate(rows, expected=len(rows))
    return ctx.decide_gate(result, report=report.relative_to(REPO).as_posix(),
                           note=f"{DECLARED} Stop rules: " + ", ".join(f"{b} {stop[b]}" for b in bases) + ".")


def _dump_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


# -- stage wrappers (timeouts as in idea 193) -------------------------------------------------------------------------
def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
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


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(dir=ctx.stage_dir, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics, ctx=ctx)
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        return with_timeout(name, lambda: body(ctx), limit)
    return Stage(name, fn, doc)


PARAMS = Params(
    full=dict(seeds=COUNT_SEEDS, tune_seed=TUNE_SEED),
    quick=dict(seeds=COUNT_SEEDS[:1], tune_seed=TUNE_SEED),
)
STAGES = [
    _stage("source", body_source, "pins; idea 192's stored networks and index; weight pins; the three texture seeds"),
    _stage("labels", body_labels, "coarse need masks on the three texture seeds; the tuning path"),
    _stage("tune", body_tune, "16 settings per tuned arm on the training path; one setting per tier and arm"),
    _stage("count", body_count, "parity against 192's stored count on every seed; every arm, every model seed"),
    _stage("gpu_infer", body_gpu_infer, "timed, reported only: one batch of K views on the CPU and on CUDA"),
    _stage("summary", body_summary, "stop rules per arm, quality, breakdown, GateSpec verdict"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["gpu_infer"])

if __name__ == "__main__":
    PIPE.main()
