"""
Idea 187: untimed headroom count for loser 113. CPU only: nothing is timed, trained or built. It reads idea 113's stored
output (the 9 meshes' data.npz and the stored models) and counts how many needed texture bytes 113's previous-frame
feedback plan misses, against a plan that knows the current view (the oracle), at a 1 % byte budget.

The verdict is about the count only: PASS means the count is VALID (the need masks reproduce, the budget binds, on every
mesh). The room outcome goes into the detail and the key metrics and never into the verdict word.

    python scripts/run_flow.py --quick          the quick pair only; wiring; never a verdict (INCOMPLETE)
    python scripts/run_flow.py                  the full count (about 4 minutes)
    python scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import importlib.util
import json
import sys
import threading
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

import flow_common as fc  # noqa: E402  (_shared, read only)
import headroom_core as H  # noqa: E402  (this idea's pure helpers)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "mip_residency_headroom.json").read_text(encoding="utf-8"))
BASE, MIPS = int(CFG["base_side"]), int(CFG["mips"])
HEIGHT = int(CFG["height"])
FIRST = int(CFG["first_scored_view"])
N_IDS = int(CFG["direction_ids"])
SHARE = float(CFG["budget_share"])
THRESHOLD = float(CFG["room_threshold_pct"])
BOOT_N, BOOT_SEED = int(CFG["bootstrap"]["resamples"]), int(CFG["bootstrap"]["seed"])
LEVEL = float(CFG["bootstrap"]["level"])
KEYS = ("need", "views", "direction_index", "pos", "fwd", "rig", "radius", "fovy", "centres", "sizes")
STAGE_NAMES = ["source", "recheck", "count", "fresh", "score", "summary"]

GATE = ("idea 187: untimed headroom count for loser 113 (plan sections 4 and 5). Validity: for every mesh of idea 113's "
        "stored output (9 meshes), the need masks recomputed from the stored poses and patches equal the stored ones, and "
        "the 1 % byte budget binds on the scored views; the count is valid only then. The room (missed bytes of 113's "
        "feedback plan minus those of the oracle, in percent of the needed bytes; median over each tier's 3 meshes, with a "
        "95 % bootstrap interval) is reported in the detail and the key metrics and never decides the verdict.")
DECLARED = ("COUNT ONLY. PASS means the count is VALID, never that 113 or any method wins; a room result only permits a "
            "proposal.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("need_recheck_equal", "==", 1), Criterion("budget_binding", "==", 1)),
    quantifier_phrase="for every mesh",
    min_units=9,
    model_scored=False,
    baseline="none: a count",
    notes="validity of the count only; the room is reported, never gated",
)

STATE: Dict[str, Any] = {}  # set by each stage wrapper: dir, out, mode, metrics, ctx, c113


# -- helpers ----------------------------------------------------------------------------------------------------------
def core113() -> Any:
    """113's core module, loaded by path under a private name. Read only. No __pycache__ is written into 113's folder."""
    sys.dont_write_bytecode = True
    name = "idea113_core_for_idea187"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / CFG["core_113"])
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def pin_problems(pins: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """(unpinned, bad): an empty pin is unpinned (INCOMPLETE, not set up); a missing or changed file is bad (ERROR)."""
    unpinned: List[str] = []
    bad: List[str] = []
    for rel, want in pins.items():
        path = REPO / rel
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            bad.append(f"{rel} is missing")
        else:
            got = fc.sha256_file(path)
            if got != want:
                bad.append(f"{rel} is {got}, pinned {want}")
    return unpinned, bad


def mesh_specs(mode: str) -> List[Dict[str, str]]:
    if mode == "quick":
        return [{"name": "quick_pair", "tier": "quick", "path": CFG["quick_data"]}]
    return [{"name": m, "tier": m.split("_")[0], "path": CFG["data_template"].format(mesh=m)} for m in CFG["meshes"]]


def load_mesh(name: str) -> Dict[str, np.ndarray]:
    spec = next(s for s in mesh_specs(STATE["mode"]) if s["name"] == name)
    with np.load(REPO / spec["path"]) as z:
        return {k: np.array(z[k]) for k in KEYS}


def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def _dump(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def _shape_problems(name: str, d: Dict[str, np.ndarray]) -> List[str]:
    need = d["need"]
    if need.ndim != 3 or need.shape[2] != MIPS:
        return [f"{name}: need has shape {need.shape}, expected (views, textures, {MIPS})"]
    views, tex = need.shape[0], need.shape[1]
    problems: List[str] = []
    if d["views"].shape != (views,):
        problems.append(f"{name}: views has shape {d['views'].shape}")
    if d["pos"].shape != (views, 3) or d["fwd"].shape != (views, 3):
        problems.append(f"{name}: pos or fwd does not have shape ({views}, 3)")
    if d["direction_index"].shape != (views,):
        problems.append(f"{name}: direction_index has shape {d['direction_index'].shape}")
    elif views and (int(d["direction_index"].min()) < 0 or int(d["direction_index"].max()) >= N_IDS):
        problems.append(f"{name}: direction_index outside 0..{N_IDS - 1}")
    if d["centres"].shape != (tex, 3) or d["sizes"].shape != (tex,):
        problems.append(f"{name}: centres or sizes do not match {tex} textures")
    return problems


def reported_plans(name: str, d: Dict[str, np.ndarray], core: Any, bytes_: np.ndarray,
                   budget: float) -> Tuple[Dict[str, np.ndarray], List[int]]:
    """The reported arms (never decide): 113's constant plan, its distance rule, and the stored models if present."""
    need = d["need"].astype(bool)
    n_views, n_tex, n_mip = need.shape
    plans: Dict[str, np.ndarray] = {"constant": H.constant_plan(n_views, n_tex, n_mip, bytes_, budget, FIRST)}
    p_hat, f_hat = core.extrapolated_poses(d["pos"], d["fwd"])
    predicted = core.wanted_mips(p_hat, f_hat, d["centres"], d["sizes"], float(d["fovy"]), HEIGHT, BASE, MIPS)
    dist = np.zeros(need.shape, bool)
    for v in range(FIRST, n_views):
        dist[v] = H.plan_greedy(H.distance_score(predicted[v], n_mip), bytes_, budget)
    plans["distance_rule"] = dist
    missing: List[int] = []
    feats = core.path_features(d["pos"], d["fwd"], d["rig"], float(d["radius"]))
    for seed in CFG["seeds_learned"]:
        path = REPO / CFG["model_template"].format(mesh=name, seed=int(seed))
        if not path.is_file():
            missing.append(int(seed))
            continue
        with np.load(path) as z:
            model = {k: np.array(z[k]) for k in ("w1", "b1", "w2", "b2")}
        probs = np.array(core.predict(model, feats), np.float64).reshape(n_views, n_tex, n_mip)
        probs[:FIRST] = 0.0
        learned = np.zeros(need.shape, bool)
        for v in range(FIRST, n_views):
            learned[v] = H.plan_greedy(probs[v], bytes_, budget)
        plans[f"learned_seed{int(seed)}"] = learned
    return plans, missing


def count_mesh(m: Dict[str, Any], d: Dict[str, np.ndarray], core: Any, bytes_: np.ndarray, budget: float) -> Dict[str, Any]:
    need = d["need"].astype(bool)
    n_views, n_tex, _ = need.shape
    dirs = d["direction_index"]
    fb = H.residency_plans(need, bytes_, budget, first=FIRST)
    orc = H.residency_plans(need, bytes_, budget, oracle=True, first=FIRST)
    main = H.mesh_sums(need, fb, orc, bytes_, dirs, N_IDS, FIRST)
    reported, missing = reported_plans(m["name"], d, core, bytes_, budget)
    needed, miss_fb = float(main["need"]), float(main["miss_feedback"])
    arms: Dict[str, Dict[str, Any]] = {}
    for arm, plan in {"feedback": fb, "oracle": orc, **reported}.items():
        miss = need[FIRST:] & ~plan[FIRST:]
        missed = float(H.bytes_per_view(miss, bytes_).sum())
        arms[arm] = {"missed_bytes": missed,
                     "missed_share": missed / needed if needed > 0 else float("nan"),
                     "room_reached_pct": H.room_percent(miss_fb, missed, needed),
                     "missed_by_mip": [int(x) for x in miss.sum(axis=(0, 1))],
                     "prefetch_bytes_per_view": H.prefetch_bytes_per_view(plan, bytes_, FIRST)}
    sweep: Dict[str, float] = {}
    for share in CFG["budget_sweep"]:
        b = H.budget_bytes(n_tex, float(share), bytes_)
        f2 = H.residency_plans(need, bytes_, b, first=FIRST)
        o2 = H.residency_plans(need, bytes_, b, oracle=True, first=FIRST)
        sweep[f"{float(share):.3f}"] = float(H.mesh_sums(need, f2, o2, bytes_, dirs, N_IDS, FIRST)["room"])
    return {"name": m["name"], "tier": m["tier"], "textures": int(n_tex), "views_scored": int(n_views - FIRST),
            "budget_bytes": float(budget), "need_bytes": needed, "miss_feedback_bytes": miss_fb,
            "miss_oracle_bytes": float(main["miss_oracle"]), "room_pct": float(main["room"]),
            "relative_room_pct": (100.0 * (1.0 - float(main["miss_oracle"]) / miss_fb)) if miss_fb > 0 else float("nan"),
            "diff_dir": main["diff_dir"], "need_dir": main["need_dir"], "arms": arms,
            "missing_models": missing, "sweep": sweep}


# -- stage bodies (no arguments; they read STATE and return the stage outputs) ----------------------------------------
def body_source() -> Dict[str, Any]:
    mode = STATE["mode"]
    pins = CFG["quick_pins"] if mode == "quick" else CFG["pins"]
    unpinned, bad = pin_problems(pins)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned))
    c113 = json.loads((REPO / CFG["config_113"]).read_text(encoding="utf-8"))
    for key in ("base_side", "mips", "width", "height"):
        if int(c113[key]) != int(CFG[key]):
            raise fc.StepFailed(f"{key}: 113 has {c113[key]}, this idea has {CFG[key]}")
    STATE["c113"] = c113
    meshes: List[Dict[str, Any]] = []
    ids: set = set()
    for spec in mesh_specs(mode):
        path = REPO / spec["path"]
        if not path.is_file():
            raise Incomplete(f"{spec['path']} is missing")
        d = load_mesh(spec["name"])
        problems = _shape_problems(spec["name"], d)
        if problems:
            raise fc.StepFailed("; ".join(problems))
        ids.update(int(x) for x in np.unique(d["direction_index"]))
        meshes.append({"name": spec["name"], "tier": spec["tier"], "textures": int(d["need"].shape[1]),
                       "views": int(d["need"].shape[0]), "data": spec["path"]})
    # The direction ids are checked against the data, not only against the config's count.
    if mode == "full" and ids != set(range(N_IDS)):
        raise fc.StepFailed(f"the stored meshes hold {len(ids)} distinct direction ids (max {max(ids)}); the config says "
                            f"{N_IDS} (0..{N_IDS - 1})")
    if mode == "quick" and not ids <= set(range(N_IDS)):
        raise fc.StepFailed(f"the quick pair holds direction ids outside 0..{N_IDS - 1}")
    if mode == "full":
        short = [f"{t} has {sum(1 for m in meshes if m['tier'] == t)} of 3 meshes" for t in CFG["tiers"]
                 if sum(1 for m in meshes if m["tier"] == t) != 3]
        if short:
            raise Incomplete("tier shortfall: " + "; ".join(short))
    print(f"  {len(meshes)} meshes read from idea 113's stored output; {len(ids)} direction ids in the data", flush=True)
    return {"meshes": meshes, "direction_ids_in_data": len(ids)}


def body_recheck() -> Dict[str, Any]:
    core = core113()
    equal: Dict[str, bool] = {}
    for m in STATE["out"]["meshes"]:
        d = load_mesh(m["name"])
        wanted = core.wanted_mips(d["pos"], d["fwd"], d["centres"], d["sizes"], float(d["fovy"]), HEIGHT, BASE, MIPS)
        same = bool(np.array_equal(core.need_masks(wanted, MIPS), d["need"].astype(bool)))
        equal[m["name"]] = same
        print(f"  {m['name']}: need masks {'equal to the stored ones' if same else 'DIFFER from the stored ones'}",
              flush=True)
    return {"recheck_equal": equal}


def body_count() -> Dict[str, Any]:
    core = core113()
    bytes_ = H.mip_bytes(BASE, MIPS)
    results: Dict[str, Dict[str, Any]] = {}
    for m in STATE["out"]["meshes"]:
        d = load_mesh(m["name"])
        need = d["need"].astype(bool)
        budget = H.budget_bytes(int(need.shape[1]), SHARE, bytes_)
        binding = bool(H.budget_binding(need[FIRST:], bytes_, budget))
        res = count_mesh(m, d, core, bytes_, budget)
        res["budget_binding"] = binding
        results[m["name"]] = res
        print(f"  {m['name']}: room {res['room_pct']:.3f} %, budget binds {binding}, models missing "
              f"{res['missing_models'] or 'none'}", flush=True)
    path = STATE["dir"] / "results.json"
    _dump(path, results)
    return {"count_file": _rel(path)}


def body_fresh() -> Dict[str, Any]:
    core = core113()
    bytes_ = H.mip_bytes(BASE, MIPS)
    lo, hi = STATE["c113"]["patch_size_range"]
    out: Dict[str, Dict[str, Any]] = {}
    for seed in CFG["fresh_seeds"]:
        per: Dict[str, Any] = {}
        for index, m in enumerate(STATE["out"]["meshes"]):
            d = load_mesh(m["name"])
            n_tex = int(d["need"].shape[1])
            rig, radius = d["rig"], float(d["radius"])
            tex = core.split_textures(int(seed) + index, n_tex, rig - radius, rig + radius, [lo * radius, hi * radius])
            wanted = core.wanted_mips(d["pos"], d["fwd"], tex["centres"], tex["sizes"], float(d["fovy"]), HEIGHT, BASE, MIPS)
            need = core.need_masks(wanted, MIPS)
            budget = H.budget_bytes(n_tex, SHARE, bytes_)
            fb = H.residency_plans(need, bytes_, budget, first=FIRST)
            orc = H.residency_plans(need, bytes_, budget, oracle=True, first=FIRST)
            sums = H.mesh_sums(need, fb, orc, bytes_, d["direction_index"], N_IDS, FIRST)
            per[m["name"]] = {"tier": m["tier"], "room_pct": float(sums["room"]), "diff_dir": sums["diff_dir"],
                              "need_dir": sums["need_dir"],
                              "budget_binding": bool(H.budget_binding(need[FIRST:], bytes_, budget))}
        out[str(int(seed))] = per
        print(f"  fresh seed {int(seed)}: " + ", ".join(f"{k} {v['room_pct']:.3f} %" for k, v in per.items()), flush=True)
    path = STATE["dir"] / "results.json"
    _dump(path, out)
    return {"fresh_file": _rel(path)}


def body_score() -> Dict[str, Any]:
    res: Dict[str, Dict[str, Any]] = json.loads((REPO / STATE["out"]["count_file"]).read_text(encoding="utf-8"))
    fresh: Dict[str, Dict[str, Any]] = json.loads((REPO / STATE["out"]["fresh_file"]).read_text(encoding="utf-8"))
    counts = H.split_direction_draws(N_IDS, BOOT_N, BOOT_SEED)
    tiers = [t for t in list(CFG["tiers"]) + ["quick"] if any(r["tier"] == t for r in res.values())]
    main: Dict[str, Dict[str, Any]] = {}
    for t in tiers:
        names = [n for n, r in res.items() if r["tier"] == t]
        main[t] = {"meshes": names, **H.tier_statistic([res[n]["diff_dir"] for n in names],
                                                       [res[n]["need_dir"] for n in names], counts, LEVEL)}
    values = {t: main[t]["median"] for t in tiers}
    decision = H.every_tier_rule(values, THRESHOLD)
    fresh_out: Dict[str, Dict[str, Any]] = {}
    for seed, per in fresh.items():
        fresh_out[seed] = {}
        for t in tiers:
            names = [n for n, r in per.items() if r["tier"] == t]
            if names:
                fresh_out[seed][t] = H.tier_statistic([per[n]["diff_dir"] for n in names],
                                                      [per[n]["need_dir"] for n in names], counts, LEVEL)
    sweep: Dict[str, Dict[str, float]] = {}
    for share in CFG["budget_sweep"]:
        key = f"{float(share):.3f}"
        sweep[key] = {t: float(np.median([res[n]["sweep"][key] for n in main[t]["meshes"]])) for t in tiers}
    arm_names = list(next(iter(res.values()))["arms"])
    arms_by_tier = {t: {a: float(np.median([res[n]["arms"][a]["room_reached_pct"] for n in main[t]["meshes"]]))
                        for a in arm_names} for t in tiers}
    score = {"tiers": main, "values": values, "decision": decision, "fresh": fresh_out,
             "sweep_median_room_pct": sweep, "arms_room_reached_pct": arms_by_tier, "threshold_pct": THRESHOLD,
             "bootstrap": {"resamples": BOOT_N, "seed": BOOT_SEED, "level": LEVEL}}
    path = STATE["dir"] / "scores.json"
    _dump(path, score)
    for t in tiers:
        STATE["metrics"][f"room_pct_median_{t}"] = float(main[t]["median"])
        STATE["metrics"][f"room_pct_ci_lower_{t}"] = float(main[t]["ci_lower"])
        STATE["metrics"][f"room_pct_ci_upper_{t}"] = float(main[t]["ci_upper"])
        print(f"  {t}: median room {main[t]['median']:.3f} % (CI {main[t]['ci_lower']:.3f} to "
              f"{main[t]['ci_upper']:.3f}) over {len(main[t]['meshes'])} meshes", flush=True)
    print(f"  every-tier rule: {decision}", flush=True)
    return {"score_file": _rel(path), "decision": decision}


OUTCOME = {
    "room": "room above 2 % in every tier: a timed retry may be proposed; the owner decides; a room result is not a win",
    "rest": "under 2 % in every tier: recorded as no_headroom; 113 rests",
    "owner": "mixed tiers: the owner decides",
}


def body_summary() -> Dict[str, Any]:
    ctx: Context = STATE["ctx"]
    out = STATE["out"]
    res = json.loads((REPO / out["count_file"]).read_text(encoding="utf-8"))
    scores = json.loads((REPO / out["score_file"]).read_text(encoding="utf-8"))
    decision = out["decision"]
    names = [m["name"] for m in out["meshes"]]
    tiers = scores["tiers"]
    lines = [f"# {IDEA.name} - headroom count ({STATE['mode']} run)", "", f"gate: {GATE}", "", DECLARED, "",
             f"Every-tier rule on the tier medians: {decision}. Outcome: {OUTCOME.get(decision, 'no finite value')}.", "",
             "| tier | meshes | median room (%) | CI lower | CI upper | mean missed share, feedback (%) | "
             "mean missed share, oracle (%) |", "|---|---:|---:|---:|---:|---:|---:|"]
    for t, s in tiers.items():
        share_fb = float(np.mean([res[n]["arms"]["feedback"]["missed_share"] for n in s["meshes"]]))
        share_or = float(np.mean([res[n]["arms"]["oracle"]["missed_share"] for n in s["meshes"]]))
        lines.append(f"| {t} | {len(s['meshes'])} | {s['median']:.3f} | {s['ci_lower']:.3f} | {s['ci_upper']:.3f} | "
                     f"{100.0 * share_fb:.3f} | {100.0 * share_or:.3f} |")
    lines += ["", f"Validity per mesh (gate rows): " + ", ".join(
        f"{n} recheck {'yes' if out['recheck_equal'][n] else 'NO'}, budget binds "
        f"{'yes' if res[n]['budget_binding'] else 'NO'}" for n in names), "",
        f"CI: 95 % percentile bootstrap over the {N_IDS} direction ids, joint across the tier's meshes "
        f"({BOOT_N} resamples, seed {BOOT_SEED}). Budget {100.0 * SHARE:.1f} % of all mip bytes.", "",
        "## Reported, never decide", "", "Median room (%) by budget share (the 1 % row is the gate's budget):", "",
        "| budget share | " + " | ".join(tiers) + " |", "|---|" + "---:|" * len(tiers)]
    for share, per_tier in scores["sweep_median_room_pct"].items():
        lines.append(f"| {share} | " + " | ".join(f"{per_tier[t]:.3f}" for t in tiers) + " |")
    arm_names = list(next(iter(scores["arms_room_reached_pct"].values()), {}))
    lines += ["", "Room reached by each arm (%, median over the tier's meshes):", "",
              "| arm | " + " | ".join(tiers) + " |", "|---|" + "---:|" * len(tiers)]
    for a in arm_names:
        lines.append(f"| {a} | " + " | ".join(f"{scores['arms_room_reached_pct'][t][a]:.3f}" for t in tiers) + " |")
    lines += ["", "Fresh texture seeds (reported, the same rule applied per seed):", ""]
    for seed, per_tier in scores["fresh"].items():
        binds = ", ".join(f"{n} {'yes' if res_b else 'NO'}" for n, res_b in
                          ((n, json.loads((REPO / out['fresh_file']).read_text(encoding='utf-8'))[seed][n]["budget_binding"])
                           for n in names))
        medians = ", ".join(f"{t} median {s['median']:.3f} %" for t, s in per_tier.items())
        lines.append(f"- seed {seed}: {medians}; budget binds: {binds}")
    lines += ["", "## What this does not say", "",
              "- Room is a count of bytes, not a time. Upload cost per byte is not linear across mip sizes.",
              "- The oracle moves uploads into prefetch; prefetch bytes are not charged here.",
              "- Textures are synthetic and the visibility test is a centre test, as in 113.",
              "- The path is 113's coarse greedy walk (steps near 13.6 degrees), not a recorded camera path.",
              "- A room result is never a win. It only permits a proposal.", ""]
    report = STATE["dir"] / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    _dump(STATE["dir"] / "breakdown.json", {"decision": decision, "recheck_equal": out["recheck_equal"],
                                            "meshes": {n: {k: v for k, v in r.items() if k not in ("diff_dir", "need_dir")}
                                                       for n, r in res.items()}})
    if STATE["mode"] == "quick":
        raise Incomplete(f"quick run: one mesh, wiring only, never a verdict (the rule would read {decision})")
    rows = [{"unit": n, "need_recheck_equal": 1.0 if out["recheck_equal"][n] else 0.0,
             "budget_binding": 1.0 if res[n]["budget_binding"] else 0.0} for n in names]
    result = GATE_SPEC.evaluate(rows, expected=9)
    return ctx.decide_gate(result, report=_rel(report),
                           note=f"{DECLARED} Count outcome: {OUTCOME.get(decision, 'no finite value')}")


# -- stages: the timeout helper and the wrapper that hands each stage its state ------------------------------------
def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout (shared code has none). Past the timeout the stage
    is a step failure (ERROR); the abandoned thread ends with the process."""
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
    full=dict(meshes=list(CFG["meshes"]), budget_share=SHARE, seeds_learned=list(CFG["seeds_learned"]),
              fresh_seeds=list(CFG["fresh_seeds"])),
    quick=dict(meshes=["quick_pair"], budget_share=SHARE, seeds_learned=list(CFG["seeds_learned"]),
               fresh_seeds=list(CFG["fresh_seeds"])),
)
STAGES = [
    _stage("source", body_source, "pins, idea 113's setup values, data shapes and direction ids"),
    _stage("recheck", body_recheck, "need masks recomputed from the stored poses and patches, compared exactly"),
    _stage("count", body_count, "feedback, oracle and reported arms per mesh; the budget binding flag"),
    _stage("fresh", body_fresh, "5 fresh texture seeds on the stored poses; reported"),
    _stage("score", body_score, "tier medians with joint bootstrap intervals; the every-tier rule"),
    _stage("summary", body_summary, "gate_summary.md and the validity decision (GateSpec, one row per mesh)"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
