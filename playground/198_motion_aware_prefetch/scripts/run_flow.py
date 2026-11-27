"""
Idea 198 (motion-aware texture prefetch, plan_198): step 1, THE COUNT. Untimed, CPU, numpy only: no model, no network, no
training. Random draws only in motion_core.split_motion_path (seeded, the abrupt kinds). A measurement only: PASS means the
count is valid (every pin matches), never that an arm is ahead. The verdict line says, per motion kind, whether a second step
is worth building (GO to step 2 or NO second step), by the rule in configs/motion_prefetch.json (count_rule), read per size
tier and pooled over the speeds.

  python scripts/run_flow.py --quick           one mesh and one texture seed, all kinds and speeds: wiring only; ends INCOMPLETE
  python scripts/run_flow.py                   the full count (ends INCOMPLETE while the pins are empty)
  python scripts/run_flow.py --describe-gate   the declarations as one JSON line; nothing runs

Stages: source (pins; the new seeds against every seed an earlier idea used; idea 196's recorded times), labels (per mesh,
motion kind, speed and texture seed: the true need of each view, the need of its guessed pose, and the guess errors; per
mesh and kind the abrupt-change frames on the coarse walk), count (the four arms on every walk, with the stall and upload
bytes; a kind's tier with no binding walk has no rows and is NO), summary (per kind: the verdict line, the rule per tier and per
speed, the abrupt shares, guess error, bytes beside stalls, the gap to the oracle).
"""
from __future__ import annotations

import csv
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
sys.dont_write_bytecode = True  # no __pycache__ in the other ideas' folders

import flow_common as fc  # noqa: E402  (_shared, read only)
import motion_core as MC  # noqa: E402  (this idea's pure helpers)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CONFIG_PATH = IDEA / "configs" / "motion_prefetch.json"
CFG: Dict[str, Any] = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
CONFIG_SHA = fc.sha256_file(CONFIG_PATH)  # a config-only change is never resumed silently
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
KINDS = [str(k) for k in CFG["motion_kinds"]]
KIND_BASES = {str(k): int(v) for k, v in CFG["kind_seed_bases"].items()}
ABRUPT = dict(CFG["abrupt"])
WINDOW = int(CFG["abrupt_window_frames"])
ARMS = MC.ARMS
ARM_FIELDS = ["tier", "kind", "speed_k", "arm", "walks", "charged_MB", "stall_MB", "prefetch_MB", "needed_MB", "bytes_ratio",
              "stall_ratio", "oracle_gap_closed", "gap_share_of_needed", "gate_open_fraction"]
GUESS_FIELDS = ["tier", "mesh", "kind", "path_seed", "speed_k", "turn_deg_median", "move_pct_radius_median",
                "guess_err_deg_median", "guess_err_deg_p95", "guess_err_pos_pct_median"]
ABRUPT_FIELDS = ["tier", "mesh", "kind", "path_seed", "frames", "abrupt_events", "frames_within_window", "frames_within_1"]

GATE = ("idea 198, motion-aware texture prefetch (plan_198), step 1: the untimed count. Validity of the count, for every run "
        "(one per mesh, texture seed, motion kind and walk speed): every pinned file matches its pin. PASS means only that the "
        "count is valid, never that an arm is ahead. Scope: the scoring walks are new camera path seeds (kind_seed_bases plus "
        "the mesh index; never read by ideas 113, 187, 192, 195, 196 or 206). Four motion kinds: smooth (the first run's walk), "
        "sudden turns, stop and go, reversals (abrupt, added 2026-11-27). Each walk has five speeds (k = 1, 2, 4, 8, 16). "
        "The arms are feedback, the oracle (idea 187's rule on the true need), a constant-velocity guess, and the gated guess "
        "(the guess only where the guess for the previous view was within 2 degrees, else feedback). No model is used. The "
        "verdict line is reported beside the gate, not in it: per motion kind, GO to step 2 only when, in every size tier, "
        "pooled over the five speeds, the gated guess's gap to the oracle is at least 2 % of the needed bytes at upload bytes "
        "at most 1.0 times feedback's; otherwise NO second step.")
DECLARED = ("MEASUREMENT ONLY, plan_198 step 1 (the untimed count): a velocity guess and its gate against feedback and the "
            "oracle, on new camera path seeds, at five speeds and four motion kinds (smooth; sudden turns, stop and go and "
            "reversals added 2026-11-27 after the first full run). PASS means the count is valid, never that an arm is ahead.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pins_match", "==", 1),),
    quantifier_phrase="for every run",
    min_units=1,
    model_scored=False,
    baseline="none: a validity count; feedback and the oracle (187's rule) are the references in the summary",
    notes="one row per mesh, texture seed, motion kind and speed on the scoring walk: the pins match",
)

STATE: Dict[str, Any] = {}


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


def kind_path_seed(kind: str, index: int) -> int:
    """The path seed of one motion kind's walk for mesh index `index` (kind_seed_bases plus the mesh index)."""
    return KIND_BASES[kind] + int(index)


def walk_name(name: str, seed: int, kind: str) -> str:
    return f"{name}|{int(seed)}|{kind}"


def walk_key(name: str, seed: int, speed: int, kind: str) -> str:
    return f"{name}|{int(seed)}|{kind}|speed{int(speed)}"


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


def read_csv_rows(path: str) -> List[Dict[str, str]]:
    with (REPO / path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def stage_seconds_from_state(ctx: Context) -> Dict[str, float]:
    """The seconds of every earlier stage, from the run's state.json (a resumed stage keeps the seconds of its own run)."""
    path = ctx.root / "state.json"
    if not path.is_file():
        return {}
    stages = json.loads(path.read_text(encoding="utf-8")).get("stages", {})
    return {name: float(rec["seconds"]) for name, rec in stages.items() if "seconds" in rec and name != "summary"}


# -- stage bodies ----------------------------------------------------------------------------------------------------------
def body_source(ctx: Context) -> Dict[str, Any]:
    if FIRST < 2:
        raise fc.StepFailed(f"first_scored_view is {FIRST}: the velocity guess needs two earlier poses, so it must be at least 2")
    if KIND_BASES["smooth"] != SCORE_BASE:
        raise fc.StepFailed("kind_seed_bases smooth differs from score_path_seed_base")
    if tuple(KINDS[1:]) != tuple(MC.ABRUPT_KINDS) or KINDS[0] != MC.SMOOTH:
        raise fc.StepFailed("motion_kinds differs from motion_core's kinds")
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
    # every new seed (each kind's path seeds, and the texture seeds) against every seed an earlier idea used
    n = len(CFG["meshes"])
    path_seeds = [kind_path_seed(k, i) for k in KINDS for i in range(n)]
    _, tex_seeds = MC.new_seed_list(SCORE_BASE, COUNT_SEEDS, n)
    used = MC.used_seed_set(CFG["seeds_already_used"])
    clash = MC.seeds_in_used(path_seeds + tex_seeds, used)
    if clash:
        raise fc.StepFailed(f"new seeds that an earlier idea used: {clash[:10]}")
    times = times_from_196()
    print(f"  {len(meshes)} meshes, {len(KINDS)} motion kinds; pins match; {len(path_seeds)} new path seeds and {len(tex_seeds)} "
          f"new texture seeds clear of {len(used)} seeds used before", flush=True)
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
    abrupt_rows: List[Dict[str, Any]] = []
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
        for kind in KINDS:
            path_seed = kind_path_seed(kind, index)
            # the coarse walk of this kind (speed 1): idea 113's split_camera_path for smooth, the seeded walk otherwise
            if kind == MC.SMOOTH:
                sp1, sf1 = core.split_camera_path(path_seed, SCORE_VIEWS, rig, radius)
                events1 = MC.shell_switch_frames(sp1, rig, radius)  # counted, not changed
            else:
                sp1, sf1, events1 = MC.split_motion_path(kind, path_seed, SCORE_VIEWS, rig, radius, ABRUPT, speed_k=1)
            abrupt_rows.append({"tier": tier_of(name), "mesh": name, "kind": kind, "path_seed": path_seed,
                                "frames": int(sp1.shape[0]), "abrupt_events": int(events1.size),
                                "frames_within_window": MC.frames_near_events(sp1.shape[0], events1, WINDOW),
                                "frames_within_1": MC.frames_near_events(sp1.shape[0], events1, 1)})
            for speed in SPEEDS:
                if speed == 1:
                    wp, wf = sp1, sf1
                elif kind == MC.SMOOTH:
                    wp, wf = MC.curved_walk(sp1, sf1, speed)
                else:
                    # the abrupt walk is built at the fine step of this speed: its corners stay sharp
                    wp, wf, _ = MC.split_motion_path(kind, path_seed, SCORE_VIEWS, rig, radius, ABRUPT, speed_k=speed)
                p_hat, f_hat = MC.velocity_guess(wp, wf, LC.extrapolate_poses)
                err = MC.guess_errors(wp, wf, p_hat, f_hat, radius)
                mot = ODC.path_motion(wp, wf, radius)
                e_deg = err["deg"][FIRST:]
                guess_rows.append({
                    "tier": tier_of(name), "mesh": name, "kind": kind, "path_seed": path_seed, "speed_k": speed,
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
                    key = walk_key(name, seed, speed, kind)
                    path = folder / f"{safe(key)}.npz"
                    np.savez_compressed(path, need=need_t, need_hat=need_h, err_deg=err["deg"], err_pos_pct=err["pct"])
                    files[key] = path.relative_to(REPO).as_posix()
        print(f"  {name}: walks, guesses and need masks written for {len(KINDS)} kinds and {len(SPEEDS)} speeds", flush=True)
    csv_path = ctx.stage_dir / "guess_error.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=GUESS_FIELDS)
        writer.writeheader()
        writer.writerows(guess_rows)
    abrupt_path = ctx.stage_dir / "abrupt_frames.csv"
    with abrupt_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=ABRUPT_FIELDS)
        writer.writeheader()
        writer.writerows(abrupt_rows)
    return {"labels_equal": equal, "files": files, "guess_error_file": csv_path.relative_to(REPO).as_posix(),
            "abrupt_file": abrupt_path.relative_to(REPO).as_posix()}


def run_combo(name: str, seed: int, speed: int, kind: str, bytes_: np.ndarray, key: str) -> Dict[str, Any]:
    """One mesh, texture seed, motion kind and speed: the four arms on the walk, each accounted by idea 195's account."""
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
    return {"key": key, "mesh": name, "tier": tier_of(name), "kind": kind, "seed": int(seed), "speed": int(speed),
            "views": int(V), "textures": int(T), "mips": int(M), "budget_bytes": float(budget), "needed_bytes": needed,
            "gate_open_fraction": float(gate[FIRST:].mean()) if V > FIRST else 0.0,
            "arms": {arm: {"charged_bytes": a["charged_bytes"], "stall_bytes": a["stall_bytes"],
                           "prefetch_bytes": a["prefetch_bytes"]} for arm, a in arms.items()}}


def body_count(ctx: Context) -> Dict[str, Any]:
    bytes_ = core187().mip_bytes(BASE, MIPS)
    results: Dict[str, Any] = {}
    left_out: List[Dict[str, Any]] = []  # one entry per (walk, speed) left out for a non-binding budget
    for name in STATE["out"]["meshes"]:
        for seed in seeds_for(mode()):
            for kind in KINDS:
                for speed in SPEEDS:
                    key = walk_key(name, seed, speed, kind)
                    try:
                        res = run_combo(name, seed, speed, kind, bytes_, key)
                    except NotBinding:
                        left_out.append({"tier": tier_of(name), "speed": speed, "kind": kind,
                                         "walk": walk_name(name, seed, kind)})
                        print(f"  {key}: left out, the 1 % budget does not bind at this speed", flush=True)
                        continue
                    results[key] = res
                    print(f"  {key}: four arms, gate open on {res['gate_open_fraction']:.3f} of the views", flush=True)
    # a walk left out at any speed is dropped from every speed of its kind, so the speeds compare the same walks
    dropped = sorted({x["walk"] for x in left_out})
    dropped_set = set(dropped)
    kept = {k: r for k, r in results.items() if walk_name(r["mesh"], r["seed"], r["kind"]) not in dropped_set}
    # a kind's tier with no binding walk has no rows and is NO in the summary; the run goes on with the other kinds
    for kind in KINDS:
        for tier in tiers_for(mode()):
            if not any(r["tier"] == tier and r["kind"] == kind for r in kept.values()):
                print(f"  {kind} {tier}: no binding walk at any speed; no rows for this kind and tier", flush=True)
    rows = MC.arm_rows(kept, tiers_for(mode()), SPEEDS, ARMS, KINDS)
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


def body_summary(ctx: Context) -> Dict[str, Any]:
    res = json.loads((REPO / ctx.out["results_file"]).read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = res["arm_rows"]
    left_out: List[Dict[str, Any]] = ctx.out.get("left_out", [])
    guess_rows = read_csv_rows(ctx.out["guess_error_file"])
    abrupt_rows = read_csv_rows(ctx.out["abrupt_file"])
    times = STATE["out"]["times"]
    tiers = tiers_for(mode())
    rows_gate = [{"unit": k, "pins_match": 1.0} for k in res["results"]]
    result = GATE_SPEC.evaluate(rows_gate, expected=len(rows_gate))
    lines, verdicts = MC.summary_lines(
        head=f"{IDEA.name} - untimed count, step 1 ({mode()} run)", gate_text=GATE, declared=DECLARED, kinds=KINDS,
        tiers=tiers, speeds=SPEEDS, rows=rows, guess_rows=guess_rows, abrupt_rows=abrupt_rows, left_out=left_out,
        dropped=res["dropped_walks"], times=times, secs=stage_seconds_from_state(ctx), window=WINDOW, gap_min=GAP_MIN,
        upload_max=UP_MAX, arms=ARMS)
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    (ctx.stage_dir / "summary.json").write_text(json.dumps({"verdicts": verdicts, "arm_rows": rows, "times": times,
                                                            "left_out": left_out, "dropped_walks": res["dropped_walks"]},
                                                           indent=1, default=float), encoding="utf-8")
    summary_verdicts = {k: verdicts[k]["verdict"] for k in KINDS}
    for kind in KINDS:
        ctx.metrics[f"go_to_step_2_{kind}"] = 1.0 if verdicts[kind]["verdict"] == MC.GO else 0.0
    if mode() == "quick":
        raise Incomplete("quick run: one mesh and one texture seed: wiring only, never a verdict "
                         f"(the rule would read {summary_verdicts})")
    verdict_note = "; ".join(f"{k} {v}" for k, v in summary_verdicts.items())
    return ctx.decide_gate(result, report=report.relative_to(REPO).as_posix(),
                           note=f"{DECLARED} Verdict lines per kind: {verdict_note}.")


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
    full=dict(seeds=COUNT_SEEDS, config_sha256=CONFIG_SHA),
    quick=dict(seeds=COUNT_SEEDS[:1], config_sha256=CONFIG_SHA),
)
STAGES = [
    _stage("source", body_source, "pins; the new seeds of every kind against every seed an earlier idea used; idea 196's times"),
    _stage("labels", body_labels, "per mesh, kind, speed and texture seed: walks, true need, need of the guessed pose, guess errors"),
    _stage("count", body_count, "the four arms on every walk: feedback, oracle, guess, gated guess; bytes and stalls"),
    _stage("summary", body_summary, "per kind: verdict line, rule per tier and per speed, abrupt shares, guess error, bytes"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=[])

if __name__ == "__main__":
    PIPE.main()
