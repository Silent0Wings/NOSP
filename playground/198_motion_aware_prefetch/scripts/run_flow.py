"""
Idea 198, motion-aware texture prefetch (plan_198): step 1, THE COUNT. Untimed, CPU, numpy only: no model, no network, no
training, no random draws. A measurement only: PASS means the count is valid (every pin matches), never that an arm is
ahead. The verdict line says whether a second step is worth building (GO to step 2 or NO second step), by the rule in
configs/motion_prefetch.json (count_rule), read per size tier and pooled over the speeds.

  python scripts/run_flow.py --quick           one mesh and one texture seed, all speeds: wiring only; ends INCOMPLETE
  python scripts/run_flow.py                   the full count (ends INCOMPLETE while the pins are empty)
  python scripts/run_flow.py --describe-gate   the declarations as one JSON line; nothing runs

Stages: source (pins; the new seeds against every seed an earlier idea used; idea 196's recorded times), labels (per mesh,
speed and texture seed: the true need of each view, the need of its guessed pose, and the guess errors), count (the four
arms on every walk, with the stall and upload bytes; walks left out for a non-binding budget are dropped at every speed),
summary (per tier and speed: guess error, bytes beside stalls, the gap to the oracle, the verdict line).
"""
from __future__ import annotations

import csv
import importlib.util
import json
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
sys.dont_write_bytecode = True  # no __pycache__ in the other ideas' folders

import flow_common as fc  # noqa: E402  (_shared, read only)
import motion_core as MC  # noqa: E402  (this idea's pure helpers)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "motion_prefetch.json").read_text(encoding="utf-8"))
BASE, MIPS, HEIGHT = int(CFG["base_side"]), int(CFG["mips"]), int(CFG["height"])
FIRST = int(CFG["first_scored_view"])
SHARE = float(CFG["budget_share"])
SPEEDS = [int(k) for k in CFG["speeds"]]
COUNT_SEEDS = [int(s) for s in CFG["count_seeds"]]
SCORE_BASE = int(CFG["score_path_seed_base"])
SCORE_VIEWS = int(CFG["score_views"])
TIERS = list(CFG["tiers"])
GATE_DEG = float(CFG["gate_threshold_deg"])
GAP_MIN = float(CFG["count_rule"]["gap_share_min"])
UP_MAX = float(CFG["count_rule"]["upload_ratio_max"])
ARMS = MC.ARMS
ARM_FIELDS = ["tier", "speed_k", "arm", "walks", "charged_MB", "stall_MB", "prefetch_MB", "needed_MB", "bytes_ratio",
              "stall_ratio", "oracle_gap_closed", "gap_share_of_needed", "gate_open_fraction"]
GUESS_FIELDS = ["tier", "mesh", "path_seed", "speed_k", "turn_deg_median", "move_pct_radius_median", "guess_err_deg_median",
                "guess_err_deg_p95", "guess_err_pos_pct_median"]

GATE = ("idea 198, motion-aware texture prefetch (plan_198), step 1: the untimed count. Validity of the count, for every run "
        "(one per mesh, texture seed and walk speed): every pinned file matches its pin. PASS means only that the count is "
        "valid, never that an arm is ahead. Scope: the scoring walks are new camera path seeds (score_path_seed_base plus the "
        "mesh index; never read by ideas 113, 187, 192, 195, 196 or 206). Each walk has five speeds (k = 1, 2, 4, 8, 16): "
        "speed 1 is the coarse walk, the others a smooth curve through its poses with k views per step. The arms are "
        "feedback, the oracle (idea 187's rule on the true need), a constant-velocity guess, and the gated guess (the guess "
        "only where the guess for the previous view was within 2 degrees, else feedback). No model is used. The verdict "
        "line is reported beside the gate, not in it: GO to step 2 only when, in every size tier, pooled over the five "
        "speeds, the gated guess's gap to the oracle is at least 2 % of the needed bytes at upload bytes at most 1.0 times "
        "feedback's; otherwise NO second step.")
DECLARED = ("MEASUREMENT ONLY, plan_198 step 1 (the untimed count): a velocity guess and its gate against feedback and the "
            "oracle, on new camera path seeds at five speeds (speed 1 the coarse walk, the others smooth curves). PASS means "
            "the count is valid, never that an arm is ahead.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pins_match", "==", 1),),
    quantifier_phrase="for every run",
    min_units=1,
    model_scored=False,
    baseline="none: a validity count; feedback and the oracle (187's rule) are the references in the summary",
    notes="one row per mesh, texture seed and speed on the scoring walk: the pins match",
)

STATE: Dict[str, Any] = {}
_CACHE: Dict[str, Any] = {}


# -- helpers ---------------------------------------------------------------------------------------------------------------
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
    return load_private("idea113_core_for_idea198", CFG["core_113"])


def core187() -> Any:
    return load_private("idea187_core_for_idea198", CFG["core_187"])


def lc() -> Any:
    """Idea 195's lookahead_core: extrapolate_poses (the guess), greedy (the plan step), build_tables, account (read only)."""
    return load_private("idea195_lookahead_core_for_idea198", CFG["core_195"])


def core206() -> Any:
    """Idea 206's on_demand_core: path_motion (read only). Its subdivide_path is NOT used: it cuts steps linearly."""
    return load_private("idea206_on_demand_core_for_idea198", CFG["core_206"])


def mode() -> str:
    return STATE["mode"]


def meshes_for(run_mode: str) -> List[str]:
    return list(CFG["quick_meshes"]) if run_mode == "quick" else list(CFG["meshes"])


def seeds_for(run_mode: str) -> List[int]:
    return COUNT_SEEDS[:1] if run_mode == "quick" else list(COUNT_SEEDS)


def tiers_for(run_mode: str) -> List[str]:
    return list(dict.fromkeys(tier_of(m) for m in meshes_for(run_mode)))


def tier_of(name: str) -> str:
    return name.split("_")[0]


def walk_name(name: str, seed: int) -> str:
    return f"{name}|{int(seed)}"


def walk_key(name: str, seed: int, speed: int) -> str:
    return f"{name}|{int(seed)}|speed{int(speed)}"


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


def load_labels(key: str) -> Dict[str, np.ndarray]:
    rel = STATE["out"]["files"][key]
    with np.load(REPO / rel) as z:
        return {k: np.array(z[k]) for k in z.files}


def load_mesh(name: str) -> Dict[str, np.ndarray]:
    with np.load(mesh_path(name)) as z:
        return {k: np.array(z[k]) for k in ("need", "direction_index", "pos", "fwd", "rig", "radius", "fovy", "centres",
                                            "sizes")}


def _fmt(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if v != v else f"{v:.{nd}f}"


class NotBinding(Exception):
    """The byte budget does not bind on this walk at this speed: every plan is the same, so the walk carries no information."""


def times_from_196() -> Dict[str, Dict[str, float]]:
    """Idea 196's recorded per-view times, in microseconds (its *_ns fields hold microseconds per view, see the config):
    the stall time of the feedback_fast group, and the network part (feature plus forward) of the learned group."""
    rec = json.loads((REPO / CFG["times_196"]).read_text(encoding="utf-8"))
    out: Dict[str, Dict[str, float]] = {}
    for t in TIERS:
        g = rec["stats"][t]["groups"]
        ln, fb = g["learned"], g["feedback_fast"]
        out[t] = {"stall_us": float(fb["stall_ns"]), "decide_feedback_fast_us": float(fb["decide_ns"]),
                  "net_us": float(ln["feature_ns"]) + float(ln["forward_ns"]), "decide_learned_us": float(ln["decide_ns"])}
    return out


# -- stage bodies ----------------------------------------------------------------------------------------------------------
def body_source(ctx: Context) -> Dict[str, Any]:
    if FIRST < 2:
        raise fc.StepFailed(f"first_scored_view is {FIRST}: the velocity guess needs two earlier poses, so it must be at least 2")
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
    # every new seed against every seed an earlier idea used (each base plus the mesh index)
    path_seeds, tex_seeds = MC.new_seed_list(SCORE_BASE, COUNT_SEEDS, len(CFG["meshes"]))
    used = MC.used_seed_set(CFG["seeds_already_used"])
    clash = MC.seeds_in_used(path_seeds + tex_seeds, used)
    if clash:
        raise fc.StepFailed(f"new seeds that an earlier idea used: {clash[:10]}")
    times = times_from_196()
    print(f"  {len(meshes)} meshes; pins match; {len(path_seeds)} new path seeds and {len(tex_seeds)} new texture seeds "
          f"clear of {len(used)} seeds used before", flush=True)
    return {"meshes": meshes, "times": times, "path_seeds": path_seeds, "texture_seeds": tex_seeds,
            "seeds_used_before": len(used)}


def body_labels(ctx: Context) -> Dict[str, Any]:
    core = core113()
    ODC = core206()
    LC = lc()
    lo, hi = CFG["patch_size_range"]
    folder = ctx.stage_dir / "labels"
    folder.mkdir(parents=True, exist_ok=True)
    files: Dict[str, str] = {}
    equal: Dict[str, bool] = {}
    guess_rows: List[Dict[str, Any]] = []
    for name in STATE["out"]["meshes"]:
        index = CFG["meshes"].index(name)  # the mesh index of the full run, also in a quick run
        d = load_mesh(name)
        fovy = float(d["fovy"])
        rig, radius = d["rig"], float(d["radius"])
        n_tex = int(d["centres"].shape[0])
        stored = core.wanted_mips(d["pos"], d["fwd"], d["centres"], d["sizes"], fovy, HEIGHT, BASE, MIPS)
        equal[name] = bool(np.array_equal(core.need_masks(stored, MIPS), d["need"].astype(bool)))
        if not equal[name]:
            raise fc.StepFailed(f"{name}: the stored need masks differ from the recomputed ones")
        # the coarse walk as split_camera_path builds it (idea 113; no step parameter, so the curved walks below are built
        # from its poses)
        sp, sf = core.split_camera_path(SCORE_BASE + index, SCORE_VIEWS, rig, radius)
        for speed in SPEEDS:
            if speed == 1:
                wp, wf = sp, sf  # exactly the coarse walk
            else:
                wp, wf = MC.curved_walk(sp, sf, speed)
            p_hat, f_hat = MC.velocity_guess(wp, wf, LC.extrapolate_poses)
            err = MC.guess_errors(wp, wf, p_hat, f_hat, radius)
            mot = ODC.path_motion(wp, wf, radius)
            e_deg = err["deg"][FIRST:]
            guess_rows.append({
                "tier": tier_of(name), "mesh": name, "path_seed": SCORE_BASE + index, "speed_k": speed,
                "turn_deg_median": f"{mot['median_turn_deg']:.4f}", "move_pct_radius_median": f"{mot['median_move_pct']:.4f}",
                "guess_err_deg_median": f"{float(np.median(e_deg)):.4f}",
                "guess_err_deg_p95": f"{float(np.percentile(e_deg, 95)):.4f}",
                "guess_err_pos_pct_median": f"{float(np.median(err['pct'][FIRST:])):.4f}"})
            for seed in seeds_for(ctx.mode):
                tex = core.split_textures(int(seed) + index, n_tex, rig - radius, rig + radius,
                                          [float(lo) * radius, float(hi) * radius])
                need_t = core.need_masks(core.wanted_mips(wp, wf, tex["centres"], tex["sizes"], fovy, HEIGHT, BASE, MIPS), MIPS)
                need_h = core.need_masks(core.wanted_mips(p_hat, f_hat, tex["centres"], tex["sizes"], fovy, HEIGHT, BASE, MIPS),
                                         MIPS)
                key = walk_key(name, seed, speed)
                path = folder / f"{safe(key)}.npz"
                np.savez_compressed(path, need=need_t, need_hat=need_h, err_deg=err["deg"], err_pos_pct=err["pct"])
                files[key] = path.relative_to(REPO).as_posix()
        print(f"  {name}: walks, guesses and need masks written for {len(SPEEDS)} speeds", flush=True)
    csv_path = ctx.stage_dir / "guess_error.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=GUESS_FIELDS)
        writer.writeheader()
        writer.writerows(guess_rows)
    return {"labels_equal": equal, "files": files, "guess_error_file": csv_path.relative_to(REPO).as_posix()}


def run_combo(name: str, seed: int, speed: int, bytes_: np.ndarray, key: str) -> Dict[str, Any]:
    """One mesh, texture seed and speed: the four arms on the walk, each accounted by idea 195's account."""
    H = core187()
    LC = lc()
    L = load_labels(key)
    need_t = np.asarray(L["need"], bool)
    need_h = np.asarray(L["need_hat"], bool)
    err = np.asarray(L["err_deg"], np.float64)
    V, T, M = need_t.shape
    budget = H.budget_bytes(T, SHARE, bytes_)
    if not H.budget_binding(need_t[FIRST:], bytes_, budget):
        raise NotBinding(key)
    tb = LC.build_tables(T, M, bytes_)
    nt = need_t.reshape(V, T * M)
    nh = need_h.reshape(V, T * M)
    gate = MC.gate_open(err, GATE_DEG)
    plans = {
        "feedback": LC.plans_feedback(nt, tb, budget, FIRST),
        "oracle": MC.plans_carry(nt, FIRST, budget, tb, LC.greedy),
        "guess": MC.plans_carry(nh, FIRST, budget, tb, LC.greedy),
        "gated_guess": MC.plans_gated(nt, nh, gate, FIRST, budget, tb, LC.greedy),
    }
    arms = {arm: LC.account(need_t, np.asarray(p, bool).reshape(V, T, M), bytes_, FIRST, False) for arm, p in plans.items()}
    needed = float((need_t[FIRST:] * np.asarray(bytes_, np.float64)[None, None, :]).sum())
    return {"key": key, "mesh": name, "tier": tier_of(name), "seed": int(seed), "speed": int(speed), "views": int(V),
            "textures": int(T), "mips": int(M), "budget_bytes": float(budget), "needed_bytes": needed,
            "gate_open_fraction": float(gate[FIRST:].mean()) if V > FIRST else 0.0,
            "arms": {arm: {"charged_bytes": a["charged_bytes"], "stall_bytes": a["stall_bytes"],
                           "prefetch_bytes": a["prefetch_bytes"]} for arm, a in arms.items()}}


def body_count(ctx: Context) -> Dict[str, Any]:
    bytes_ = core187().mip_bytes(BASE, MIPS)
    results: Dict[str, Any] = {}
    left_out: List[Dict[str, Any]] = []  # one entry per (walk, speed) left out for a non-binding budget
    for name in STATE["out"]["meshes"]:
        for seed in seeds_for(mode()):
            for speed in SPEEDS:
                key = walk_key(name, seed, speed)
                try:
                    res = run_combo(name, seed, speed, bytes_, key)
                except NotBinding:
                    left_out.append({"tier": tier_of(name), "speed": speed, "walk": walk_name(name, seed)})
                    print(f"  {key}: left out, the 1 % budget does not bind at this speed", flush=True)
                    continue
                results[key] = res
                print(f"  {key}: four arms, gate open on {res['gate_open_fraction']:.3f} of the views", flush=True)
    # a walk left out at any speed is dropped from every speed, so the speeds compare the same walks
    dropped = sorted({x["walk"] for x in left_out})
    kept = {k: r for k, r in results.items() if f"{r['mesh']}|{r['seed']}" not in set(dropped)}
    for tier in tiers_for(mode()):
        if not any(r["tier"] == tier for r in kept.values()):
            raise Incomplete(f"BLOCKED: the 1 % budget binds on no walk of tier {tier} at every speed")
    rows = MC.arm_rows(kept, tiers_for(mode()), SPEEDS, ARMS)
    arms_csv = ctx.stage_dir / "arms.csv"
    with arms_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=ARM_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    out = ctx.stage_dir / "results.json"
    out.write_text(json.dumps({"results": kept, "arm_rows": rows, "left_out": left_out, "dropped_walks": dropped},
                              indent=1, default=float), encoding="utf-8")
    return {"results_file": out.relative_to(REPO).as_posix(), "arms_file": arms_csv.relative_to(REPO).as_posix(),
            "keys": list(kept.keys()), "left_out": left_out, "dropped_walks": dropped}


def read_guess_rows(path: str) -> List[Dict[str, str]]:
    with (REPO / path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def stage_seconds_from_state(ctx: Context) -> Dict[str, float]:
    """The seconds of every earlier stage, from the run's state.json (a resumed stage keeps the seconds of its own run)."""
    path = ctx.root / "state.json"
    if not path.is_file():
        return {}
    stages = json.loads(path.read_text(encoding="utf-8")).get("stages", {})
    return {name: float(rec["seconds"]) for name, rec in stages.items() if "seconds" in rec and name != "summary"}


def body_summary(ctx: Context) -> Dict[str, Any]:
    res = json.loads((REPO / ctx.out["results_file"]).read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = res["arm_rows"]
    left_out: List[Dict[str, Any]] = ctx.out.get("left_out", [])
    guess_rows = read_guess_rows(ctx.out["guess_error_file"])
    times = STATE["out"]["times"]
    tiers = tiers_for(mode())
    verdict = MC.verdict_by_rule(rows, GAP_MIN, UP_MAX)
    rows_gate = [{"unit": k, "pins_match": 1.0} for k in res["results"]]
    result = GATE_SPEC.evaluate(rows_gate, expected=len(rows_gate))

    def pick(arm: str, tier: str, speed: int) -> Dict[str, Any]:
        return next(r for r in rows if r["arm"] == arm and r["tier"] == tier and r["speed_k"] == speed)

    def med(tier: str, speed: int, field: str) -> float:
        vals = [float(g[field]) for g in guess_rows if g["tier"] == tier and int(g["speed_k"]) == speed]
        return float(np.median(vals)) if vals else float("nan")

    lines: List[str] = [f"# {IDEA.name} - untimed count, step 1 ({mode()} run)", "", f"gate: {GATE}", "", DECLARED, "",
                        "## Verdict line", ""]
    lines.append(f"**{verdict['verdict']}**")
    lines.append("")
    lines.append(f"Rule (config count_rule, read per size tier and pooled over the speeds: bytes summed over the speeds "
                 f"first): in every tier, the gated guess's gap to the oracle is at least {100.0 * GAP_MIN:g} % of the needed "
                 f"bytes, and its upload bytes are at most {UP_MAX:g} times feedback's.")
    lines.append("")
    lines += ["| tier | pooled gap to oracle (% of needed bytes) | pooled upload / feedback | pass |", "|---|---:|---:|---|"]
    for t in tiers:
        tv = verdict["tiers"][t]
        lines.append(f"| {t} | {_fmt(100.0 * tv['pooled_gap_share'], 2)} | {_fmt(tv['pooled_upload_ratio'])} | "
                     f"{'yes' if tv['pass'] else 'no'} |")
    lines += ["", "Tiers that fail: " + (", ".join(verdict["failing"]) if verdict["failing"] else "none") + ".", ""]
    lines += ["## Walks left out for a non-binding budget", ""]
    dropped = res["dropped_walks"]
    lines.append("A walk left out at any speed is dropped from all five speeds, so every speed compares the same walks. "
                 f"Walks dropped in all: {len(dropped)}" + (": " + ", ".join(dropped) if dropped else "") + ".")
    lines += ["", "| tier | speed k | walks left out at this speed | names |", "|---|---:|---:|---|"]
    for t in tiers:
        for k in SPEEDS:
            names = [x["walk"] for x in left_out if x["tier"] == t and int(x["speed"]) == k]
            lines.append(f"| {t} | {k} | {len(names)} | {', '.join(names) if names else '-'} |")
    lines.append("")
    lines += ["## Guess error and the gate (median over meshes; views from the first scored view)", "",
              "The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open "
              "gate does not by itself keep a plan fixed.", "",
              "| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | "
              "guess error (deg, p95) | guess error (% of radius, median) | gate open share |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for t in tiers:
        for k in SPEEDS:
            lines.append(f"| {t} | {k} | {_fmt(med(t, k, 'turn_deg_median'))} | {_fmt(med(t, k, 'move_pct_radius_median'))} | "
                         f"{_fmt(med(t, k, 'guess_err_deg_median'))} | {_fmt(med(t, k, 'guess_err_deg_p95'))} | "
                         f"{_fmt(med(t, k, 'guess_err_pos_pct_median'))} | {_fmt(pick('gated_guess', t, k)['gate_open_fraction'])} |")
    lines += ["", "## Bytes beside stalls (ratio to feedback; the loss beside the gain)", "",
              "| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | "
              "oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | "
              "gap closed by gated (0 fb, 1 oracle) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for t in tiers:
        for k in SPEEDS:
            g, gu, o, f = pick("gated_guess", t, k), pick("guess", t, k), pick("oracle", t, k), pick("feedback", t, k)
            lines.append(f"| {t} | {k} | {_fmt(gu['bytes_ratio'])} | {_fmt(gu['stall_ratio'])} | {_fmt(g['bytes_ratio'])} | "
                         f"{_fmt(g['stall_ratio'])} | {_fmt(o['bytes_ratio'])} | {_fmt(o['stall_ratio'])} | "
                         f"{_fmt(100.0 * float(f['gap_share_of_needed']), 2)} | {_fmt(100.0 * float(g['gap_share_of_needed']), 2)} | "
                         f"{_fmt(g['oracle_gap_closed'])} |")
    lines += ["", "## Absolute bytes per arm (MB, summed over the walks of the tier and speed)", "",
              "| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |", "|---|---:|---|---:|---:|---:|---:|"]
    for t in tiers:
        for k in SPEEDS:
            for arm in ARMS:
                r = pick(arm, t, k)
                lines.append(f"| {t} | {k} | {arm} | {_fmt(r['charged_MB'], 2)} | {_fmt(r['stall_MB'], 2)} | "
                             f"{_fmt(r['prefetch_MB'], 2)} | {_fmt(r['needed_MB'], 2)} |")
    lines += ["", "## Room in time: idea 196's recorded per-view times (microseconds per view)", "",
              "| tier | stall time, feedback_fast | network part (feature + forward), learned | network part / stall |",
              "|---|---:|---:|---:|"]
    for t in tiers:
        tt = times[t]
        lines.append(f"| {t} | {_fmt(tt['stall_us'], 2)} | {_fmt(tt['net_us'], 2)} | "
                     f"{_fmt(tt['net_us'] / max(tt['stall_us'], 1e-12), 2)} |")
    lines.append("")
    for t in tiers:
        tt = times[t]
        ratio = tt["net_us"] / max(tt["stall_us"], 1e-12)
        lines.append(f"- {t}: the network part is {ratio:.2f} times the stall time per view "
                     f"({tt['net_us']:.2f} us against {tt['stall_us']:.2f} us, idea 196's recorded times). Time is shown, "
                     "not measured here.")
    lines += ["", "## Elapsed seconds per stage", "", "Read from the run's state.json (a resumed stage keeps the seconds of "
              "the run that made it):", ""]
    secs = stage_seconds_from_state(ctx)
    lines += [f"- {n}: {s} s" for n, s in secs.items()] or ["- none recorded"]
    lines += ["", "## What this does not say", "",
              "- Bytes, stalls and recorded per-view times only. No frame time is measured (the timed step is not built).",
              "- How the walks are made: speed 1 is the coarse walk from idea 113's split_camera_path (no step parameter, so the "
              "slower walks cannot come from it). Speeds 2, 4, 8 and 16 are a uniform Catmull-Rom curve through those coarse "
              "poses, k views per step, with the end poses repeated at the ends; positions follow the curve, forwards follow "
              "the same curve and are normalised. Each walk is smooth, so a constant-velocity guess is not exact on it, but "
              "the curves are not built from a random draw, and the budget rule is the same at every speed.",
              "- The velocity guess is one step ahead with constant velocity; no learned model is in this count.",
              "- The gate threshold (2 degrees) is a stand-in choice fixed before the count, not tuned.",
              "- The oracle is idea 187's oracle rule (true need, the same greedy step and budget), not an optimal plan, so a "
              "gap can be negative.",
              "- A valid count is never a win.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    (ctx.stage_dir / "summary.json").write_text(json.dumps({"verdict": verdict, "arm_rows": rows, "times": times,
                                                            "left_out": left_out, "dropped_walks": dropped,
                                                            "elapsed_s": secs}, indent=1, default=float), encoding="utf-8")
    ctx.metrics["go_to_step_2"] = 1.0 if verdict["verdict"] == MC.GO else 0.0
    if mode() == "quick":
        raise Incomplete("quick run: one mesh and one texture seed: wiring only, never a verdict "
                         f"(the rule would read '{verdict['verdict']}')")
    return ctx.decide_gate(result, report=report.relative_to(REPO).as_posix(),
                           note=f"{DECLARED} Verdict line: {verdict['verdict']}.")


# -- stage wrappers (timeouts as in idea 206) ------------------------------------------------------------------------------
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
    full=dict(seeds=COUNT_SEEDS),
    quick=dict(seeds=COUNT_SEEDS[:1]),
)
STAGES = [
    _stage("source", body_source, "pins; the new seeds against every seed an earlier idea used; idea 196's recorded times"),
    _stage("labels", body_labels, "per mesh, speed and texture seed: curved walks, true need, need of the guessed pose, guess errors"),
    _stage("count", body_count, "the four arms on every walk: feedback, oracle, guess, gated guess; bytes and stalls"),
    _stage("summary", body_summary, "per tier and speed: guess error, bytes beside stalls, gap to oracle, verdict per tier"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=[])

if __name__ == "__main__":
    PIPE.main()
