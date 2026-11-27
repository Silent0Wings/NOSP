"""
Idea 206, texture level prefetch with the network run only when the camera has moved (plan_206): the untimed count.
A measurement only: PASS means the count is valid (every pin matches), never that an arm is ahead.

  python scripts/run_flow.py --quick           one mesh, one setting per grid and tier: wiring only; ends INCOMPLETE
  python scripts/run_flow.py                   the full count
  python scripts/run_flow.py --describe-gate   the declarations as one JSON line; nothing runs

Two path kinds: coarse (the new-seed walk as built) and slow (the same walk, each step cut into subdivide_k views). Stages:
source (pins; idea 192's stored networks and index; weight pins; idea 195's recorded hysteresis P; idea 196's recorded
per-part times), labels (scoring and tuning walks, both kinds), tune (each kind's grid on the tuning walks; one setting per
kind and tier), count (the arms on the scoring walks, both kinds; plan_changed and plan_needed counts; the coverage check),
gpu_infer (timed, reported only), summary (per path kind: run fraction, two decision costs, upload and stall ratios per arm,
the grids, the path motion, the verdict).

No network is trained here. No random draws. Inference only, with idea 192's stored networks.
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
import on_demand_core as ODC  # noqa: E402  (this idea's pure helpers)
import power_guard  # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "on_demand.json").read_text(encoding="utf-8"))
BASE, MIPS, HEIGHT = int(CFG["base_side"]), int(CFG["mips"]), int(CFG["height"])
FIRST = int(CFG["first_scored_view"])
SHARE = float(CFG["budget_share"])
MODEL_SEEDS = [int(s) for s in CFG["model_seeds"]]
TUNE_MODEL = int(CFG["tune_model_seed"])
COUNT_SEEDS = [int(s) for s in CFG["count_seeds"]]
TUNE_SEED = int(CFG["tune_seed"])
TIERS = list(CFG["tiers"])
KEEP_BOOST = float(CFG["keep_boost"])
KINDS = list(CFG["paths"]["kinds"])
SUBDIV = int(CFG["subdivide_k"])
SCORE_BASE = int(CFG["score_path_seed_base"])
SCORE_VIEWS = int(CFG["score_views"])
P_CHOICES = [int(p) for p in CFG["hysteresis_P_choices"]]
ARM_NAMES = ("feedback", "learned_192", "every_view_P", "on_demand", "on_demand_no_P", "on_demand_P_runs")
LOWER_BOUND_ARMS = ("every_view_P", "on_demand", "on_demand_P_runs")
MET = ("stall_bytes", "prefetch_bytes", "charged_bytes", "missed_bytes")
COUNT_FIELDS = ("run_views", "plan_needed", "plan_changed", "views", "violations")

GATE = ("idea 206, the untimed count of plan_206 (texture level prefetch with the network run only when the camera has "
        "moved): validity of the count. Scope: the scoring walks are new camera path seeds (score_path_seed_base plus the "
        "mesh index; never read by ideas 192, 195 or 196), each on two path kinds (coarse, and slow = each step cut into "
        "8 views), with idea 192's textures seeds 20280100, 20280200 and 20280300 and idea 192's stored networks; the tuning "
        "walks are idea 195's tuning walk, on both kinds. This is a measurement, not a win claim. Validity, for every run "
        "(one per mesh, texture seed and path kind, scoring walk): every pinned file matches its pin, and no view the rule "
        "marks as not needed has a changed plan. PASS means only that the count is valid. It never means that any arm is "
        "ahead. The bytes, the run fractions, the costs and the ratios are reported in the detail and the key metrics, never "
        "in the verdict.")
DECLARED = ("MEASUREMENT ONLY, plan_206 (the untimed count) on new camera path seeds, coarse and slow paths, with idea 192's "
            "stored networks: not a win claim. PASS means the count is valid, never that an arm is ahead.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pins_match", "==", 1),),
    quantifier_phrase="for every run",
    min_units=1,
    model_scored=False,
    baseline="none: a validity count; the feedback arm and the every-view arm are the references in the summary",
    notes="one row per mesh, texture seed and path kind on the scoring walk: the pins match and the coverage check holds",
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
    return load_private("idea113_core_for_idea206", CFG["core_113"])


def core187() -> Any:
    return load_private("idea187_core_for_idea206", CFG["core_187"])


def timed() -> Any:
    """Idea 192's timed_retry_core: hidden_forward (the network, numpy) and the module's own helpers."""
    return load_private("idea192_timed_core_for_idea206", CFG["timed_core_192"])


def train() -> Any:
    """Idea 192's train_gpu: load_model reads its stored networks (npz)."""
    return load_private("idea192_train_gpu_for_idea206", CFG["train_gpu_192"])


def lc() -> Any:
    """Idea 195's lookahead_core: the plan step, the level hysteresis, the accounting (read only)."""
    return load_private("idea195_lookahead_core_for_idea206", CFG["core_195"])


def mode() -> str:
    return STATE["mode"]


def meshes_for(run_mode: str) -> List[str]:
    return list(CFG["quick_meshes"]) if run_mode == "quick" else list(CFG["meshes"])


def tiers_for(run_mode: str) -> List[str]:
    return list(dict.fromkeys(tier_of(m) for m in meshes_for(run_mode)))


def tier_of(name: str) -> str:
    return name.split("_")[0]


def settings_for(kind: str, run_mode: str) -> List[Dict[str, float]]:
    grid = CFG["grid_coarse"] if kind == "coarse" else CFG["grid_slow"]
    rows = [{"theta_deg": float(t), "d_fraction": float(d)} for t, d in itertools.product(grid["theta_deg"], grid["d_fraction"])]
    return rows[:1] if run_mode == "quick" else rows


def net_key(name: str, seed: int) -> str:
    """The key of idea 192's stored network for a mesh and a texture seed (its models index)."""
    return f"{name}|{int(seed)}|coarse"


def score_key(name: str, seed: int, kind: str) -> str:
    return f"{name}|{int(seed)}|score|{kind}"


def tune_key(name: str, kind: str) -> str:
    return f"{name}|tune|{kind}"


def safe(key: str) -> str:
    return key.replace("|", "_")


def mesh_path(name: str) -> Path:
    return REPO / CFG["data_template"].format(mesh=name)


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


class NotBinding(Exception):
    """The byte budget does not bind on this path: every plan is the same, so the path carries no information."""


def prep(L: Dict[str, np.ndarray], name: str, strict: bool = True) -> Dict[str, Any]:
    """One path: need masks, the byte table, the budget. A non-binding budget raises NotBinding: a scoring path is then
    left out with a note and a tuning path is BLOCKED (the caller decides)."""
    H = core187()
    bytes_ = H.mip_bytes(BASE, MIPS)
    need = np.asarray(L["need"], bool)
    V, T, M = need.shape
    budget = H.budget_bytes(T, SHARE, bytes_)
    if not H.budget_binding(need[FIRST:], bytes_, budget):
        if strict:
            raise NotBinding(name)
    return {"name": name, "need": need, "need_flat": need.reshape(V, T * M), "V": V, "T": T, "M": M,
            "pos": np.asarray(L["pos"], np.float64), "fwd": np.asarray(L["fwd"], np.float64),
            "rig": np.asarray(L["rig"], np.float64), "radius": float(L["radius"]),
            "bytes": bytes_, "budget": budget, "tb": lc().build_tables(T, M, bytes_)}


def net_scores(p: Dict[str, Any], states: List[Dict[str, np.ndarray]]) -> List[np.ndarray]:
    """Idea 192's network scores on every view of the path, one (V, E) float32 array per model state; rows before the first
    scored view are zero. The inputs of view v are built from the two previous poses, on every path kind alike. CUDA
    predict_stacked when available (inference only), otherwise the numpy float32 forward. Recorded in STATE."""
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


def account(p: Dict[str, Any], plan: np.ndarray) -> Dict[str, Any]:
    return lc().account(p["need"], np.asarray(plan, bool).reshape(p["V"], p["T"], p["M"]), p["bytes"], FIRST, False)


def run_mask_of(p: Dict[str, Any], theta_deg: float, d_fraction: float) -> np.ndarray:
    """The run mask of one setting on one walk: the distance threshold is a fraction of this mesh's scene radius."""
    return ODC.run_mask(p["pos"], p["fwd"], float(theta_deg), float(d_fraction) * float(p["radius"]), FIRST)


def hysteresis_plan(p: Dict[str, Any], S: np.ndarray, DEC: np.ndarray, mask: np.ndarray, P: Optional[int]) -> np.ndarray:
    """The plan of an arm (plain on_demand, every_view_P, on_demand_no_P): the reused decision of each view (its source
    view's), then idea 195's level hysteresis P (or none)."""
    src = ODC.reuse_source(mask)
    return ODC.plans_reused(lc(), S, DEC, src, p["tb"], p["budget"], FIRST, P, KEEP_BOOST)


def runs_hysteresis_plan(p: Dict[str, Any], S: np.ndarray, DEC: np.ndarray, mask: np.ndarray, P: int) -> np.ndarray:
    """The on_demand_P_runs arm: the reused rows, with the streak advancing on run views only."""
    src = ODC.reuse_source(mask)
    S_od, DEC_od = ODC.reused_rows(S, DEC, src)
    return ODC.plans_hysteresis_runs(lc(), DEC_od, S_od, p["tb"], p["budget"], FIRST, int(P), KEEP_BOOST, mask)


def coverage_check(where: str, counts: Dict[str, Any]) -> None:
    """The coverage check: no view marked not needed may have a changed plan. Otherwise INCOMPLETE."""
    if counts["violations"]:
        raise Incomplete(f"INCOMPLETE: the coverage rule fails at {where}: {counts['violations']} view(s) marked not needed "
                         f"have a changed plan (first at view {counts['first_violation']}); the when-needed cost is not valid")


def times_of_tier(tier: str) -> Dict[str, float]:
    return STATE["out"]["times"][tier]


def chosen_hysteresis_P() -> Dict[str, Any]:
    """Idea 195's recorded table: the P in hysteresis_P_choices that is below feedback on both the total uploaded bytes and
    the stall bytes in every tier; of those, the lowest mean upload ratio. None such: BLOCKED."""
    rec = json.loads((REPO / CFG["breakdown_195"]).read_text(encoding="utf-8"))
    table = rec["table"]
    fb = table["feedback"]
    recorded: Dict[str, Any] = {}
    best: Optional[Tuple[int, float]] = None
    for P in P_CHOICES:
        base = f"hysteresis_P{P}"
        if base not in table:
            raise fc.StepFailed(f"{base} is not in idea 195's recorded table")
        ups: List[float] = []
        sts: List[float] = []
        for t in TIERS:
            up = float(table[base][t]["charged_bytes"]) / float(fb[t]["charged_bytes"])
            st = float(table[base][t]["stall_bytes"]) / float(fb[t]["stall_bytes"])
            recorded[f"P{P}_{t}"] = {"upload_ratio": up, "stall_ratio": st}
            ups.append(up)
            sts.append(st)
        below = all(u < 1.0 for u in ups) and all(s < 1.0 for s in sts)
        mean_up = float(np.mean(ups))
        if below and (best is None or mean_up < best[1]):
            best = (P, mean_up)
    if best is None:
        raise Incomplete("BLOCKED: idea 195 recorded no hysteresis P below feedback on both the uploaded bytes and the stall "
                         "bytes in every tier; the on-demand arm has no level rule to reuse")
    return {"P": int(best[0]), "rule": "the P of idea 195 below feedback on uploaded and stall bytes in every tier, lowest "
                                        "mean upload ratio", "recorded": recorded}


def times_from_196() -> Dict[str, Dict[str, float]]:
    """Idea 196's recorded per-part times (its *_ns fields hold MICROSECONDS per view, see the config): t_net = feature +
    forward of the learned group; t_plan = decide - t_net of the learned group; t_plan_feedback = decide of feedback_fast
    (the bucket plan step). The learned plan step is the slow sort step: t_plan is conservative for every arm here."""
    rec = json.loads((REPO / CFG["times_196"]).read_text(encoding="utf-8"))
    out: Dict[str, Dict[str, float]] = {}
    for t in TIERS:
        g = rec["stats"][t]["groups"]
        ln = g["learned"]
        fb = g["feedback_fast"]
        t_net = float(ln["feature_ns"]) + float(ln["forward_ns"])
        t_dec = float(ln["decide_ns"])
        out[t] = {"t_net_us": t_net, "t_plan_us": t_dec - t_net, "t_plan_feedback_us": float(fb["decide_ns"]),
                  "learned_decide_us": t_dec, "learned_plan_step_us": float(ln["plan_ns"]),
                  "feedback_fast_plan_step_us": float(fb["plan_ns"])}
    return out


def median_motion(motions: List[Dict[str, float]]) -> Dict[str, float]:
    return {"median_turn_deg": float(np.median([m["median_turn_deg"] for m in motions])),
            "median_move_pct": float(np.median([m["median_move_pct"] for m in motions]))}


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
    for index in range(len(CFG["meshes"])):
        s = SCORE_BASE + index
        for lo, hi in CFG["path_seed_ranges_used_before"]:
            if int(lo) <= s <= int(hi):
                raise fc.StepFailed(f"scoring path seed {s} falls in a seed range an earlier idea read")
    idx = model_index()
    rels: List[str] = []
    for name in meshes:
        for seed in COUNT_SEEDS:
            key = net_key(name, seed)
            if key not in idx:
                raise fc.StepFailed(f"{key} is not in idea 192's stored index")
            rels += [idx[key]["models"][str(s)]["path"] for s in MODEL_SEEDS]
    unpinned, bad = weight_problems(rels)
    if bad:
        raise fc.StepFailed("stored network files: " + "; ".join(bad[:5]))
    if unpinned:
        raise Incomplete("the run is not set up: " + f"{len(unpinned)} stored network file(s) have no weight pin, "
                         "for example " + unpinned[0])
    chosen_p = chosen_hysteresis_P()
    times = times_from_196()
    print(f"  {len(meshes)} meshes; pins and {len(rels)} stored network files match; hysteresis P {chosen_p['P']} "
          "(idea 195's recorded table)", flush=True)
    return {"meshes": meshes, "P": chosen_p["P"], "P_rule": chosen_p, "times": times}


def body_labels(ctx: Context) -> Dict[str, Any]:
    core = core113()
    lo, hi = CFG["patch_size_range"]
    folder = ctx.stage_dir / "labels"
    folder.mkdir(parents=True, exist_ok=True)
    files: Dict[str, str] = {}
    equal: Dict[str, bool] = {}

    def save(key: str, need: np.ndarray, pos: np.ndarray, fwd: np.ndarray, rig: Any, radius: float, fovy: float,
             centres: np.ndarray, sizes: np.ndarray) -> None:
        path = folder / f"{safe(key)}.npz"
        np.savez_compressed(path, need=need, pos=pos, fwd=fwd, direction_index=np.zeros(pos.shape[0], np.int64), rig=rig,
                            radius=np.float64(radius), fovy=np.float64(fovy), centres=centres, sizes=sizes)
        files[key] = path.relative_to(REPO).as_posix()

    for index, name in enumerate(STATE["out"]["meshes"]):
        d = load_mesh(name)
        fovy = float(d["fovy"])
        rig, radius = d["rig"], float(d["radius"])
        n_tex = int(d["centres"].shape[0])
        stored = core.wanted_mips(d["pos"], d["fwd"], d["centres"], d["sizes"], fovy, HEIGHT, BASE, MIPS)
        equal[name] = bool(np.array_equal(core.need_masks(stored, MIPS), d["need"].astype(bool)))
        if not equal[name]:
            raise fc.StepFailed(f"{name}: the stored need masks differ from the recomputed ones")
        # scoring walk: a new camera path seed per mesh index; the coarse walk and its slow subdivision
        sp, sf = core.split_camera_path(SCORE_BASE + index, SCORE_VIEWS, rig, radius)
        walks = {"coarse": (sp, sf), "slow": ODC.subdivide_path(sp, sf, SUBDIV)}
        for seed in COUNT_SEEDS:
            tex = core.split_textures(int(seed) + index, n_tex, rig - radius, rig + radius,
                                      [float(lo) * radius, float(hi) * radius])
            for kind, (wp, wf) in walks.items():
                need = core.need_masks(core.wanted_mips(wp, wf, tex["centres"], tex["sizes"], fovy, HEIGHT, BASE, MIPS), MIPS)
                save(score_key(name, seed, kind), need, wp, wf, rig, radius, fovy, tex["centres"], tex["sizes"])
        # tuning walk: idea 195's construction (train_path_seed_base + index; textures TUNE_SEED + index), both kinds
        train_seed = int(CFG["train_path_seed_base"]) + index
        tex = core.split_textures(TUNE_SEED + index, n_tex, rig - radius, rig + radius,
                                  [float(lo) * radius, float(hi) * radius])
        tp, tf = core.split_camera_path(train_seed, int(CFG["train_views"]), rig, radius)
        tune_walks = {"coarse": (tp, tf), "slow": ODC.subdivide_path(tp, tf, SUBDIV)}
        for kind, (wp, wf) in tune_walks.items():
            need_t = core.need_masks(core.wanted_mips(wp, wf, tex["centres"], tex["sizes"], fovy, HEIGHT, BASE, MIPS), MIPS)
            save(tune_key(name, kind), need_t, wp, wf, rig, radius, fovy, tex["centres"], tex["sizes"])
        print(f"  {name}: scoring and tuning walks written (coarse and slow)", flush=True)
    return {"labels_equal": equal, "files": files}


def body_tune(ctx: Context) -> Dict[str, Any]:
    """Per path kind and tier: the grid of the on-demand arm on the tuning walk, one setting, by the rule in the config.
    The reference row (every view runs, with the same hysteresis) is printed for comparison and is never chosen."""
    P = int(STATE["out"]["P"])
    times = STATE["out"]["times"]
    chosen: Dict[str, Dict[str, Dict[str, Any]]] = {}
    tables: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    motion: Dict[str, Dict[str, Dict[str, float]]] = {}
    for tier in tiers_for(mode()):
        names = [n for n in STATE["out"]["meshes"] if tier_of(n) == tier]
        t = times[tier]
        chosen[tier], tables[tier], motion[tier] = {}, {}, {}
        for kind in KINDS:
            preps: List[Dict[str, Any]] = []
            for name in names:
                key = tune_key(name, kind)
                try:
                    p = prep(load_labels(key), key)
                except NotBinding:
                    raise Incomplete(f"BLOCKED: the 1 % budget does not bind on the tuning path {key}: no plan can differ")
                state = state_of(net_key(name, TUNE_SEED), TUNE_MODEL)
                S = net_scores(p, [state])[0]
                DEC = lc().plans_decision(S, p["tb"], p["budget"], FIRST)
                F = lc().plans_feedback(p["need_flat"], p["tb"], p["budget"], FIRST)
                preps.append({"p": p, "S": S, "DEC": DEC, "F": F})
            motion[tier][kind] = median_motion([ODC.path_motion(q["p"]["pos"], q["p"]["fwd"], q["p"]["radius"])
                                                for q in preps])
            fb_ch = sum(account(q["p"], q["F"])["charged_bytes"] for q in preps)
            fb_sl = sum(account(q["p"], q["F"])["stall_bytes"] for q in preps)
            rows: List[Dict[str, Any]] = []
            settings = [{"theta_deg": 0.0, "d_fraction": 0.0, "reference": True}] + settings_for(kind, mode())
            for st in settings:
                ch = sl = 0.0
                run_v = views = needed = changed = 0
                for q in preps:
                    p = q["p"]
                    mask = run_mask_of(p, st["theta_deg"], st["d_fraction"])
                    plan = hysteresis_plan(p, q["S"], q["DEC"], mask, P)
                    a = account(p, plan)
                    c = ODC.plan_counts(plan, mask, FIRST, P)
                    coverage_check(f"tune {tier} {kind} {p['name']} theta {st['theta_deg']:g}", c)
                    ch += a["charged_bytes"]
                    sl += a["stall_bytes"]
                    run_v += c["run_views"]
                    views += c["views"]
                    needed += c["plan_needed"]
                    changed += c["plan_changed"]
                rf = run_v / max(views, 1)
                pnf = needed / max(views, 1)
                up = ch / fb_ch if fb_ch > 0 else float("nan")
                stl = sl / fb_sl if fb_sl > 0 else float("nan")
                row = {"theta_deg": st["theta_deg"], "d_fraction": st["d_fraction"], "reference": bool(st.get("reference", False)),
                       "run_fraction": rf, "plan_needed_fraction": pnf, "plan_changed_fraction": changed / max(views, 1),
                       "cost_plan_every_view": ODC.decision_cost(rf, t["t_net_us"], t["t_plan_us"], t["t_plan_feedback_us"]),
                       "cost_plan_when_needed": ODC.decision_cost_when_needed(rf, pnf, t["t_net_us"], t["t_plan_us"],
                                                                              t["t_plan_feedback_us"]),
                       "upload_ratio": up, "stall_ratio": stl, "feasible": bool(up < 1.0 and stl < 1.0)}
                rows.append(row)
                print(f"  {tier} {kind} theta {st['theta_deg']:g} d {st['d_fraction']:g}: runs {rf:.3f}, needed {pnf:.3f}, "
                      f"upload {up:.3f}, stall {stl:.3f}", flush=True)
            cands = [r for r in rows if not r["reference"]]
            feasible = [r for r in cands if r["feasible"]]
            pick = (min(feasible, key=lambda r: r["cost_plan_every_view"]) if feasible
                    else min(cands, key=lambda r: r["stall_ratio"]))
            chosen[tier][kind] = {"theta_deg": pick["theta_deg"], "d_fraction": pick["d_fraction"],
                                  "rule_met": bool(feasible), "run_fraction": pick["run_fraction"],
                                  "cost_plan_every_view": pick["cost_plan_every_view"],
                                  "cost_plan_when_needed": pick["cost_plan_when_needed"],
                                  "upload_ratio": pick["upload_ratio"], "stall_ratio": pick["stall_ratio"]}
            tables[tier][kind] = rows
    out = ctx.stage_dir / "tune.json"
    out.write_text(json.dumps({"chosen": chosen, "tables": tables, "motion": motion, "P": P, "rule": CFG["tune_rule"]},
                              indent=1, default=float), encoding="utf-8")
    return {"tune_file": out.relative_to(REPO).as_posix(), "chosen": chosen}


def run_combo(name: str, seed: int, kind: str, c: Dict[str, Any], P: int) -> Dict[str, Any]:
    """One mesh, texture seed and path kind on the scoring walk: every arm for each model seed (feedback once)."""
    key = score_key(name, seed, kind)
    p = prep(load_labels(key), key)
    V = p["V"]
    arms: Dict[str, Dict[str, Any]] = {}
    counts: Dict[str, Dict[str, Any]] = {}
    F = lc().plans_feedback(p["need_flat"], p["tb"], p["budget"], FIRST)
    arms["feedback|-"] = account(p, F)
    # feedback is charged its full per-view plan (no skipping): plan_needed is every scored view
    counts["feedback|-"] = {"run_views": 0, "plan_needed": V - FIRST, "plan_changed": 0, "views": V - FIRST, "violations": 0,
                            "first_violation": -1}
    states = [state_of(net_key(name, seed), s) for s in MODEL_SEEDS]
    all_S = net_scores(p, states)
    mask_chosen = run_mask_of(p, c["theta_deg"], c["d_fraction"])
    mask_every = run_mask_of(p, 0.0, 0.0)  # every view runs: the reference
    for s, S in zip(MODEL_SEEDS, all_S):
        DEC = lc().plans_decision(S, p["tb"], p["budget"], FIRST)
        plans = {
            "learned_192": (DEC, mask_every, None),
            "every_view_P": (hysteresis_plan(p, S, DEC, mask_every, P), mask_every, P),
            "on_demand": (hysteresis_plan(p, S, DEC, mask_chosen, P), mask_chosen, P),
            "on_demand_no_P": (hysteresis_plan(p, S, DEC, mask_chosen, None), mask_chosen, None),
            "on_demand_P_runs": (runs_hysteresis_plan(p, S, DEC, mask_chosen, P), mask_chosen, P),
        }
        for arm, (plan, mask, P_arm) in plans.items():
            arms[f"{arm}|{s}"] = account(p, plan)
            cc = ODC.plan_counts(plan, mask, FIRST, P_arm)
            coverage_check(f"{key}, arm {arm}, model {s}", cc)
            counts[f"{arm}|{s}"] = cc
    return {"key": key, "mesh": name, "tier": tier_of(name), "kind": kind, "seed": int(seed), "views": V,
            "textures": p["T"], "mips": p["M"], "budget_bytes": float(p["budget"]), "run_views": int(V - FIRST),
            "setting": {"theta_deg": c["theta_deg"], "d_fraction": c["d_fraction"]}, "arms": arms, "counts": counts,
            "motion": ODC.path_motion(p["pos"], p["fwd"], p["radius"]), "scores": STATE.get("score_path", "")}


def body_count(ctx: Context) -> Dict[str, Any]:
    chosen = STATE["out"]["chosen"]
    P = int(STATE["out"]["P"])
    results: Dict[str, Any] = {}
    skipped: List[str] = []
    for name in STATE["out"]["meshes"]:
        tier = tier_of(name)
        for seed in COUNT_SEEDS:
            for kind in KINDS:
                try:
                    res = run_combo(name, seed, kind, chosen[tier][kind], P)
                except NotBinding as nb:
                    skipped.append(str(nb))
                    print(f"  {nb}: left out, the 1 % budget does not bind on this path (every plan is the same)", flush=True)
                    continue
                results[res["key"]] = res
                print(f"  {res['key']}: {len(res['arms'])} arm runs, coverage holds", flush=True)
    out = ctx.stage_dir / "results.json"
    out.write_text(json.dumps(results, indent=1, default=float), encoding="utf-8")
    for tier in tiers_for(mode()):
        for kind in KINDS:
            if not any(r["tier"] == tier and r["kind"] == kind for r in results.values()):
                raise Incomplete(f"BLOCKED: the 1 % budget binds on no scoring path of tier {tier}, kind {kind}")
    return {"results_file": out.relative_to(REPO).as_posix(), "keys": list(results.keys()), "left_out_not_binding": skipped}


def read_plan_safely() -> Any:
    try:
        return power_guard.read_plan()
    except Exception as exc:  # read only: the run goes on whatever the reading gives
        return f"unread: {type(exc).__name__}"


def body_gpu_infer(ctx: Context) -> Dict[str, Any]:
    """Inference only, reported and never decides: one batch of K views on the CPU (numpy float32) and on CUDA (torch,
    transfers and read-back included, synchronized), at the batch sizes of the config. The power plan is recorded."""
    gcfg = CFG["gpu"]
    name = STATE["out"]["meshes"][0]
    key = score_key(name, COUNT_SEEDS[0], "coarse")
    p = prep(load_labels(key), key, strict=False)
    state = state_of(net_key(name, COUNT_SEEDS[0]), TUNE_MODEL)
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
           "note": "inference only; one hidden layer; one network call per run of the on-demand arm"}
    out = ctx.stage_dir / "gpu_infer.json"
    out.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return {"gpu_file": out.relative_to(REPO).as_posix()}


def aggregate(res: Dict[str, Any], arm: str, kind: str, tier: str) -> Dict[str, float]:
    """One arm's totals over a tier and a path kind: bytes and counts; a network arm as the mean over its model seeds,
    summed over the tier's combinations."""
    acc = {m: 0.0 for m in MET + COUNT_FIELDS}
    for r in res.values():
        if r["tier"] != tier or r["kind"] != kind:
            continue
        seeds = ["-"] if arm == "feedback" else [str(s) for s in MODEL_SEEDS]
        for s in seeds:
            a = r["arms"][f"{arm}|{s}"]
            c = r["counts"][f"{arm}|{s}"]
            for m in MET:
                acc[m] += float(a[m]) / len(seeds)
            for f in COUNT_FIELDS:
                acc[f] += float(c[f]) / len(seeds)
    return acc


def _ratio(x: float, y: float) -> float:
    return x / y if y > 0 else float("nan")


def body_summary(ctx: Context) -> Dict[str, Any]:
    res: Dict[str, Any] = json.loads((REPO / ctx.out["results_file"]).read_text(encoding="utf-8"))
    tune = json.loads((REPO / ctx.out["tune_file"]).read_text(encoding="utf-8"))
    gpu = json.loads((REPO / ctx.out["gpu_file"]).read_text(encoding="utf-8"))
    times = STATE["out"]["times"]
    P = int(STATE["out"]["P"])
    tiers = tiers_for(mode())
    metric: Dict[str, Dict[str, Dict[str, Dict[str, float]]]] = {}
    motion_scoring: Dict[str, Dict[str, Dict[str, float]]] = {}
    per_kind_lines: List[str] = []
    ahead_lines: List[str] = []
    for kind in KINDS:
        table = {arm: {t: aggregate(res, arm, kind, t) for t in tiers} for arm in ARM_NAMES}
        metric[kind] = {arm: {} for arm in ARM_NAMES}
        motion_scoring[kind] = {}
        per_kind_lines += [f"### Path kind: {kind}", ""]
        for t in tiers:
            combos = [r["motion"] for r in res.values() if r["tier"] == t and r["kind"] == kind]
            motion_scoring[kind][t] = median_motion(combos)
        per_kind_lines += ["Median per-view motion of the scoring walk (per tier): " + "; ".join(
            f"{t} {motion_scoring[kind][t]['median_turn_deg']:.2f} deg, {motion_scoring[kind][t]['median_move_pct']:.2f} % of "
            f"the radius" for t in tiers), ""]
        per_kind_lines += ["Tuning walk motion (per tier): " + "; ".join(
            f"{t} {tune['motion'][t][kind]['median_turn_deg']:.2f} deg, {tune['motion'][t][kind]['median_move_pct']:.2f} % of "
            f"the radius" for t in tiers), ""]
        per_kind_lines += ["| arm | tier | network runs (share of views) | plan needed (share of views) | plan changed "
                           "(share of non-run views) | cost_plan_every_view / feedback | cost_plan_when_needed / feedback "
                           "(my addition) | upload / feedback | stall / feedback | upload MB | stall MB | lower bound |",
                           "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for arm in ARM_NAMES:
            for t in tiers:
                a, fb = table[arm][t], table["feedback"][t]
                views = max(a["views"], 1.0)
                rf = a["run_views"] / views
                pnf = a["plan_needed"] / views
                nonrun = max(a["views"] - a["run_views"], 1.0)
                pcf = a["plan_changed"] / nonrun
                tt = times[t]
                plan_term = tt["t_plan_feedback_us"] if arm == "feedback" else tt["t_plan_us"]
                run_term = 0.0 if arm == "feedback" else rf
                need_term = 1.0 if arm == "feedback" else pnf
                cost_every = ODC.decision_cost(run_term, tt["t_net_us"], plan_term, tt["t_plan_feedback_us"])
                cost_when = ODC.decision_cost_when_needed(run_term, need_term, tt["t_net_us"], plan_term,
                                                          tt["t_plan_feedback_us"])
                up = _ratio(a["charged_bytes"], fb["charged_bytes"])
                stl = _ratio(a["stall_bytes"], fb["stall_bytes"])
                metric[kind][arm][t] = {"run_fraction": rf, "plan_needed_fraction": pnf, "plan_changed_fraction": pcf,
                                        "cost_plan_every_view": cost_every, "cost_plan_when_needed": cost_when,
                                        "upload_ratio": up, "stall_ratio": stl, "violations": a["violations"]}
                lb = "LOWER BOUND (no hysteresis step)" if arm in LOWER_BOUND_ARMS else ""
                per_kind_lines.append(
                    f"| {arm} | {t} | {rf:.3f} | {pnf:.3f} | {pcf:.3f} | {cost_every:.3f} | {cost_when:.3f} | {up:.3f} | "
                    f"{stl:.3f} | {a['charged_bytes'] / 1e6:.3f} | {a['stall_bytes'] / 1e6:.3f} | {lb} |")
        per_kind_lines.append("")
        for t in tiers:
            ch = tune["chosen"][t][kind]
            per_kind_lines.append(f"Tuning grid, tier {t}, {kind} path (reference row: every view, hysteresis P {P}):")
            per_kind_lines += ["| theta (deg) | d (% of radius) | run fraction | plan needed | cost every view / feedback | "
                               "cost when needed / feedback | upload / feedback | stall / feedback | rule |",
                               "|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
            for r in tune["tables"][t][kind]:
                mark = ""
                if r["reference"]:
                    mark = "reference"
                elif r["theta_deg"] == ch["theta_deg"] and r["d_fraction"] == ch["d_fraction"]:
                    mark = "CHOSEN (rule met)" if ch["rule_met"] else "CHOSEN (rule not met: lowest stall)"
                per_kind_lines.append(
                    f"| {r['theta_deg']:g} | {100.0 * r['d_fraction']:g} | {r['run_fraction']:.3f} | "
                    f"{r['plan_needed_fraction']:.3f} | {r['cost_plan_every_view']:.3f} | {r['cost_plan_when_needed']:.3f} | "
                    f"{r['upload_ratio']:.3f} | {r['stall_ratio']:.3f} | {mark} |")
            per_kind_lines.append("")
        ok = all(metric[kind]["on_demand"][t]["cost_plan_when_needed"] < 1.0
                 and metric[kind]["on_demand"][t]["upload_ratio"] < 1.0
                 and metric[kind]["on_demand"][t]["stall_ratio"] < 1.0 for t in tiers)
        ahead_lines.append(f"- {kind} path: ahead on all three in every tier: {'yes' if ok else 'no'} (on_demand arm; "
                           "cost_plan_when_needed (my addition), upload bytes and stall bytes all below feedback's in every tier; "
                           "a lower bound on cost, see the caveats).")
        metric[kind]["ahead"] = {"ok": ok}
    _left = list(ctx.out.get("left_out_not_binding", []))
    ahead_lines.append(f"- Scoring paths left out because the 1 % budget does not bind on them (every plan is the same): {len(_left)}"
                       + (": " + ", ".join(_left) if _left else "") + ". My setup choice, not in the plan.")
    chosen_lines = [f"- {t} {k}: theta {tune['chosen'][t][k]['theta_deg']:g} deg, d "
                    f"{100.0 * tune['chosen'][t][k]['d_fraction']:g} % of the radius; rule met: "
                    f"{'yes' if tune['chosen'][t][k]['rule_met'] else 'no (lowest stall ratio)'}"
                    for t in tiers for k in KINDS]
    time_lines = ["| tier | t_net (us per run) | t_plan (us per view) | t_plan_feedback (us per view) | learned plan step "
                  "recorded in 196 (us) | feedback_fast plan step recorded (us) | t_net share of learned decision |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
    for t in tiers:
        tt = times[t]
        share = tt["t_net_us"] / max(tt["learned_decide_us"], 1e-12)
        time_lines.append(f"| {t} | {tt['t_net_us']:.2f} | {tt['t_plan_us']:.2f} | {tt['t_plan_feedback_us']:.2f} | "
                          f"{tt['learned_plan_step_us']:.2f} | {tt['feedback_fast_plan_step_us']:.2f} | {100.0 * share:.1f} % |")
    rep = [f"# {IDEA.name} - untimed count ({mode()} run)", "", f"gate: {GATE}", "", DECLARED, "",
           "Scope: scoring walks are NEW camera path seeds (score_path_seed_base plus mesh index), never read by ideas 192, "
           "195 or 196; textures are idea 192's texture seeds with its stored networks. Tuning walks: idea 195's tuning walk, "
           "on which idea 192's networks were trained, so the chosen settings are optimistic.", "",
           f"Hysteresis P: {P}, read from idea 195's recorded table ({STATE['out']['P_rule']['rule']}).", "",
           "Times (microseconds per view) from idea 196's recorded breakdown. Idea 196 timed them in a separate pass: its own "
           "recorded plan step differs from the derived t_plan (see the last two columns). The learned plan step is the slow "
           "sort step; feedback_fast uses the bucket step, so t_plan is conservative against every arm here.", "",
           *time_lines, "",
           "Caveats, read before the tables:",
           "- slow steps (each step cut into 8 views) are OUTSIDE what the networks were trained on: the training walk has the "
           "coarse steps. The network's inputs on the slow path are built from the two previous poses, as on any path.",
           "- the hysteresis arms (every_view_P, on_demand, on_demand_P_runs) do not include the hysteresis step itself: their "
           "costs are LOWER BOUNDS.",
           "- on_demand (plain): a reused decision passes the hysteresis after P views with no new network evidence, because "
           "the streak advances on every view. on_demand_P_runs: the streak advances only on run views.",
           "- feedback is charged its full per-view plan (no skipping), so the feedback reference is generous to it.",
           "- cost_plan_when_needed is my addition (the main session's): it counts the plan step only on views the rule cannot "
           "skip; cost_plan_every_view is the original cost.",
           "- the setting is chosen by the unchanged rule (lowest cost_plan_every_view among those with upload and stall below "
           "feedback on the tuning walk).", "",
           f"Network scores: {json.dumps(sorted({str(r.get('scores', '')) for r in res.values()}))}.", "",
           *per_kind_lines,
           "Chosen setting per tier and path kind (tuning walks):", *chosen_lines, "",
           "Ahead on all three in every tier (one line per path kind):", *ahead_lines, "",
           "GPU batch (inference only, reported): " + json.dumps(gpu.get("gpu_cuda", {}), default=float)[:400] + ".", "",
           "## What this does not say", "",
           "- Bytes, counts and per-part times; no frame time is measured in this step (the timed step is not built).",
           "- The decision cost is a model of idea 196's recorded times, not a measurement here.",
           "- The scoring walks have no stored count to check parity against.",
           "- A valid count is never a win.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(rep), encoding="utf-8")
    (ctx.stage_dir / "summary.json").write_text(json.dumps({
        "P": P, "P_rule": STATE["out"]["P_rule"], "times": times, "metrics": metric, "motion_scoring": motion_scoring,
        "chosen": tune["chosen"], "tune_tables": tune["tables"], "tune_motion": tune["motion"], "gpu": gpu},
        indent=1, default=float), encoding="utf-8")
    all_ok = all(metric[k]["ahead"]["ok"] for k in KINDS)
    ctx.metrics["ahead_on_demand_all_kinds"] = 1.0 if all_ok else 0.0
    if mode() == "quick":
        raise Incomplete("quick run: one mesh, one tune setting per grid and tier: wiring only, never a verdict "
                         f"(ahead on all three in every tier, both kinds, would read {'yes' if all_ok else 'no'})")
    rows = [{"unit": r["key"], "pins_match": 1.0} for r in res.values()]
    result = GATE_SPEC.evaluate(rows, expected=len(rows))
    return ctx.decide_gate(result, report=report.relative_to(REPO).as_posix(),
                           note=f"{DECLARED} Ahead on all three in every tier, both kinds (on_demand, my addition): "
                                f"{'yes' if all_ok else 'no'}.")


# -- stage wrappers (timeouts as in idea 195) -------------------------------------------------------------------------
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
    _stage("source", body_source, "pins; idea 192's stored networks and index; weight pins; idea 195's hysteresis P; idea 196's times"),
    _stage("labels", body_labels, "scoring and tuning walks on the new seeds, coarse and slow (subdivided)"),
    _stage("tune", body_tune, "each kind's grid on the tuning walks; one setting per kind and tier by the rule in the config"),
    _stage("count", body_count, "the arms on the scoring walks, both kinds; plan_changed and plan_needed; coverage check"),
    _stage("gpu_infer", body_gpu_infer, "timed, reported only: one batch of K views on the CPU and on CUDA"),
    _stage("summary", body_summary, "per kind: run fraction, two decision costs, ratios per arm, grids, motion, verdict"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["gpu_infer"])

if __name__ == "__main__":
    PIPE.main()
