"""Idea 180, step 1: the rule simulation. Pure CPU arithmetic over recorded camera paths. No GPU, no timing, no network.

It replays, through the cache rule (two_layer_rule.py):
    own          winner 160's own path (idea 165's recorded eyes of the held-out views: out 4 degrees and back)
    s*_n*        idea 163's six recorded settings (constant turns of 0.125, 0.5 and 2 degrees per frame; jumps)
    mom_*        a walk with momentum (paths.split_momentum_walk), from the same views
    nomom        idea 126's kind of walk, a new random heading every frame, from the same views (worst case)
and, for the diagnosis, idea 126's own recorded paths through idea 126's predictor (`pred126`).

Arms: V2 (winner 160), V2_k2 and V2_k3 (the same with 2 and 3 lists and no prefetch: controls for the spare lists),
onion (winner 165's tuned setting), onion_k5 (control), two160 and two165 (this idea, the improved rule of 2026-11-25),
two160_v1 and two165_v1 (the first rule, kept), pf158 (idea 158's prefetch rule on winner 160's cache), and the
improved rule's switches one by one (VARIANTS) so each one's effect can be read.

Beside the network runs it counts the frames that run the network at all (several runs of one frame go in one pass;
the tool's cost mode measured that a pass has a fixed cost and a further run in it costs little), and the quality side
of a wider zone: the angle between the camera and the anchor that serves it, and the share of frames served by a
widened zone (wrongly hidden parts need the GPU tool; they are reported there, never a criterion).

Outputs (playground/_output/180_two_layer_prefetch_onion/step1_rule_sim/): rule_sim.json and rule_sim.md.
The early-stop checks of the plan are evaluated at the end and written into both files.

usage: python rule_sim.py [--meshes T100k_1,...] [--views N] [--no-sensitivity] [--out DIR]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import paths as PA  # noqa: E402
import predict_rule as P  # noqa: E402
import two_layer_rule as R  # noqa: E402

REPO = Path(HERE).resolve().parents[2]
CONFIG = Path(HERE).parent / "configs" / "two_layer.json"
OUT_DEFAULT = REPO / "playground" / "_output" / "180_two_layer_prefetch_onion" / "step1_rule_sim"

CUT_STOP_PCT = 10.0       # the plan: stop when the cut is under 10 % on BOTH gate paths
HIT_STOP_PCT = 80.0       # the plan: stop when the zone-prediction hit rate is under 80 % on constant turns
GATE_PATHS = ("own", "s0.5_nNone")
CONSTANT_TURNS = ("s0.125_nNone", "s0.5_nNone", "s2_nNone")


ARC2_KEYS = ("miss_ahead", "wide_steps", "zone_max_deg", "chain", "chain_frames", "same_frame", "retire_miss")

# The improved rule's switches, one by one and together, on winner 160's cache (name -> the arc2 fields it sets; every
# other arc2 field is off). "all" is the config's setting, the arm two160.
VARIANTS: Dict[str, Dict[str, Any]] = {
    "centred": {},
    "miss_ahead": {"miss_ahead": True},
    "wide1": {"miss_ahead": True, "wide_steps": 1},
    "wide2": {"miss_ahead": True, "wide_steps": 2},
    "same_frame": {"miss_ahead": True, "wide_steps": 1, "same_frame": True},
    "chain2": {"miss_ahead": True, "wide_steps": 1, "chain": 2},
    "chain2_same": {"miss_ahead": True, "wide_steps": 1, "chain": 2, "same_frame": True},
    "chain3_same": {"miss_ahead": True, "wide_steps": 1, "chain": 3, "same_frame": True},
    "chain4_same16": {"miss_ahead": True, "wide_steps": 1, "chain": 4, "chain_frames": 16, "same_frame": True},
}


def layer2_fields(l2: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(the fields both rules read, the improved rule's own fields) from the config's layer-2 block."""
    both = dict(lead=int(l2["lead"]), split=int(l2["split"]), share=float(l2["share"]), margin=float(l2["margin"]),
                use_accel=bool(l2["use_accel"]), keep_retired=bool(l2["keep_retired"]), window=int(l2["window"]),
                min_outcomes=int(l2["min_outcomes"]), sleep_frames=int(l2["sleep_frames"]))
    arc2 = dict(miss_ahead=bool(l2["miss_ahead"]), wide_steps=int(l2["wide_steps"]), zone_max_deg=float(l2["zone_max_deg"]),
                chain=int(l2["chain"]), chain_frames=int(l2["chain_frames"]), same_frame=bool(l2["same_frame"]),
                retire_miss=bool(l2["retire_miss"]))
    return both, arc2


def arm_configs(cfg: Dict[str, Any]) -> Dict[str, R.TwoLayerConfig]:
    """The arms of the simulation from the config: the two parents, their controls, the two-layer arms (the improved
    rule and the first rule) and the improved rule's switches one by one."""
    v2, on, l2 = cfg["v2_setting"], cfg["onion_setting"], cfg["layer2"]
    base160 = dict(K=int(v2["K"]), zone_deg=float(v2["zone_deg"]), shells_per_octave=float(v2["shells_per_octave"]))
    base165 = dict(K=int(on["K"]), zone_deg=float(on["zone_deg"]), shells_per_octave=float(on["shells_per_octave"]),
                   store=on["store"])
    layer2, arc2 = layer2_fields(l2)
    arc2_165 = {**arc2, "zone_max_deg": max(arc2["zone_max_deg"], base165["zone_deg"])}
    arms = {
        "V2": R.TwoLayerConfig(**base160),
        "V2_k2": R.TwoLayerConfig(**{**base160, "K": base160["K"] + 1}),
        "V2_k3": R.TwoLayerConfig(**{**base160, "K": base160["K"] + 2}),
        "onion": R.TwoLayerConfig(**base165),
        "onion_k5": R.TwoLayerConfig(**{**base165, "K": base165["K"] + 1}),
        "two160_v1": R.TwoLayerConfig(**base160, mode="arc", **layer2),
        "two160": R.TwoLayerConfig(**base160, mode="arc2", **layer2, **arc2),
        "two165_v1": R.TwoLayerConfig(**base165, mode="arc", **layer2),
        "two165": R.TwoLayerConfig(**base165, mode="arc2", **layer2, **arc2_165),
        "pf158": R.TwoLayerConfig(**base160, mode="pf158", ahead_158=int(cfg["pf158"]["ahead"]),
                                  window=layer2["window"], min_outcomes=layer2["min_outcomes"],
                                  sleep_frames=layer2["sleep_frames"]),
    }
    for name, fields in VARIANTS.items():
        arms[f"x_{name}"] = R.TwoLayerConfig(**base160, mode="arc2", **layer2, **fields)
    return arms


def _angle_deg(a, b, rig) -> float:
    da, _ = P.dir_logdist(a, rig)
    db, _ = P.dir_logdist(b, rig)
    return math.degrees(math.acos(min(1.0, max(-1.0, P.dot(da, db)))))


def replay_view(cfg: R.TwoLayerConfig, rig, unit: float, eyes: np.ndarray, passes: int = 2) -> Dict[str, float]:
    """One view (cache reset, cold pass then warm pass). Beside the cache's counts, every prefetch is judged against
    the real path: at the first later frame of the same pass where the camera is outside the zone that served it, is
    the camera inside the prefetched zone? (judged = the camera did leave; correct = it was inside.)"""
    cache = R.TwoLayerCache(cfg, rig, unit)
    ev = [tuple(float(v) for v in e) for e in eyes]
    n = len(ev)
    runs = work = started = spare_hits = retired_hits = judged = correct = 0.0
    reuse = reuse_max = wide = cap_broken = 0.0
    counter = 0
    shells = cfg.shells_per_octave
    cap = ((1 + cfg.chain) if cfg.same_frame else cfg.chain) if cfg.mode == "arc2" else 1   # network runs a frame may hold
    for _ in range(passes):
        for k in range(n):
            r = cache.step(ev[k], counter)
            counter += 1
            runs += r["runs"]
            work += r["prefetch_work"]
            spare_hits += int(r["spare_hit"])
            retired_hits += int(r["retired_hit"])
            g = _angle_deg(ev[k], r["serving"], cache.rig)
            reuse += g
            reuse_max = max(reuse_max, g)
            wide += int(r["zone"] > cfg.zone_deg)
            if cfg.mode == "arc2":
                cap_broken += int(r["runs"] + r["prefetch_started"] > cap or r["prefetch_started"] > cfg.chain
                                  or (r["runs"] and r["prefetch_started"] and not cfg.same_frame))
            else:
                cap_broken += int(r["runs"] + (1 if r["prefetch_work"] > 0 else 0) > 1)
            if r["prefetch_started"]:
                # judged against the real path: at the first later frame of the pass outside the serving zone, is the
                # camera inside the zone of the (first) prefetch of this frame?
                started += r["prefetch_started"]
                serving, zone, target = r["serving"], r["zone"], r["anchors"][0]
                tzone = zone if cfg.mode != "arc2" else next((sp["zone"] for sp in cache.sp if sp is not None and sp["eye"] == target), zone)
                for j in range(k + 1, n):
                    if not R.inside_ball64(ev[j], serving, cache.rig, zone, shells):
                        judged += 1
                        correct += int(R.inside_ball64(ev[j], target, cache.rig, tzone, shells))
                        break
    return dict(frames=float(passes * n), runs=runs, prefetch=started, work=work, spare_hits=spare_hits, retired_hits=retired_hits,
                judged=judged, correct=correct, used=float(cache.used_pf), wasted=float(cache.wasted),
                unresolved=float(cache.pending()), sleeps=float(cache.sleeps), work_frames=float(cache.work_frames),
                reuse_deg=reuse, reuse_max_deg=reuse_max, wide_frames=wide, cap_broken=cap_broken)


def _acc_max(total: Dict[str, float], part: Dict[str, float]) -> None:
    """_acc for a part that holds a maximum (reuse_max_deg)."""
    for k, v in part.items():
        total[k] = max(total.get(k, 0.0), v) if k == "reuse_max_deg" else total.get(k, 0.0) + v


def _acc(total: Dict[str, float], part: Dict[str, float]) -> None:
    _acc_max(total, part)


def summarise(tot: Dict[str, float]) -> Dict[str, Any]:
    f = tot["frames"]
    out = {"frames": int(f), "layer1_runs": int(tot["runs"]), "prefetch_runs": int(tot["prefetch"]),
           "runs_per_frame": (tot["runs"] + tot["prefetch"]) / f, "layer1_runs_per_frame": tot["runs"] / f,
           "spare_hits": int(tot["spare_hits"]), "retired_hits": int(tot["retired_hits"]), "used": int(tot["used"]), "wasted": int(tot["wasted"]),
           "unresolved": int(tot["unresolved"]), "sleeps": int(tot["sleeps"]), "judged": int(tot["judged"]),
           "correct": int(tot["correct"])}
    out["zone_prediction_hit_rate_pct"] = 100.0 * tot["correct"] / tot["judged"] if tot["judged"] else None
    out["work_frames_per_frame"] = tot["work_frames"] / f
    out["mean_reuse_deg"] = tot["reuse_deg"] / f
    out["max_reuse_deg"] = tot["reuse_max_deg"]
    out["wide_zone_share_pct"] = 100.0 * tot["wide_frames"] / f
    out["cap_broken_frames"] = int(tot["cap_broken"])
    done = tot["used"] + tot["wasted"] + tot["unresolved"]
    out["wasted_pct"] = 100.0 * (tot["wasted"] + tot["unresolved"]) / done if done else None
    return out


def cut_pct(arm: Dict[str, Any], base: Dict[str, Any]) -> float:
    """By how much the arm cuts the base arm's network runs, in % (prefetch runs counted)."""
    return 100.0 * (1.0 - arm["runs_per_frame"] / base["runs_per_frame"])


# ---- the diagnosis of idea 126's predictor --------------------------------------------------------------------

def diagnose_126(pos: np.ndarray, dirs: np.ndarray, unit: float, horizon: int, tol_pos: float, tol_deg: float) -> Dict[str, float]:
    """Idea 126's predictor on one path: for every frame t >= 2 with t + horizon inside the path, the pose predicted
    from frames t-2..t against the true pose at t + horizon. Also 'the camera stays put' (the pose at t), the
    one-frame-old pose, and how much the last step says about the next (cosine between successive steps)."""
    n = len(pos)
    hits = stay_hits = total = 0
    err, stay_err = [], []
    one_old_fail = one_old_total = 0
    cosines = []
    p = [tuple(float(v) for v in r) for r in pos]
    d = [tuple(float(v) for v in r) for r in dirs]
    for t in range(2, n - horizon):
        pp, pd = P.extrapolate_pose(p[t - 2:t + 1], d[t - 2:t + 1], horizon)
        tp, td = p[t + horizon], d[t + horizon]
        total += 1
        hits += int(P.within_tolerance(pp, pd, tp, td, unit, tol_pos, tol_deg))
        stay_hits += int(P.within_tolerance(p[t], d[t], tp, td, unit, tol_pos, tol_deg))
        err.append(P.norm(P.sub(pp, tp)) / unit)
        stay_err.append(P.norm(P.sub(p[t], tp)) / unit)
    for t in range(1, n):
        one_old_total += 1
        one_old_fail += int(P.norm(P.sub(p[t - 1], p[t])) / unit > tol_pos)
    for t in range(1, n - 1):
        a, b = P.sub(p[t], p[t - 1]), P.sub(p[t + 1], p[t])
        na, nb = P.norm(a), P.norm(b)
        if na > 0 and nb > 0:
            cosines.append(P.dot(a, b) / (na * nb))
    return dict(total=total, hits=hits, stay_hits=stay_hits, err=err, stay_err=stay_err, one_old_fail=one_old_fail,
                one_old_total=one_old_total, cosines=cosines,
                step=[P.norm(P.sub(p[t], p[t - 1])) / unit for t in range(1, n)])


def diagnosis_summary(parts: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    total = sum(x["total"] for x in parts)
    err = np.concatenate([np.asarray(x["err"]) for x in parts]) if total else np.zeros(1)
    stay = np.concatenate([np.asarray(x["stay_err"]) for x in parts]) if total else np.zeros(1)
    step = np.concatenate([np.asarray(x["step"]) for x in parts])
    cos = np.concatenate([np.asarray(x["cosines"]) for x in parts])
    one_total = sum(x["one_old_total"] for x in parts)
    return {"frames_judged": int(total),
            "pred126_within_tolerance_pct": 100.0 * sum(x["hits"] for x in parts) / max(total, 1),
            "stay_put_within_tolerance_pct": 100.0 * sum(x["stay_hits"] for x in parts) / max(total, 1),
            "pred126_median_position_error_radii": float(np.median(err)),
            "stay_put_median_position_error_radii": float(np.median(stay)),
            "median_step_radii": float(np.median(step)),
            "pred126_error_in_steps": float(np.median(err) / max(np.median(step), 1e-12)),
            "stay_put_error_in_steps": float(np.median(stay) / max(np.median(step), 1e-12)),
            "one_frame_old_pose_outside_tolerance_pct": 100.0 * sum(x["one_old_fail"] for x in parts) / max(one_total, 1),
            "mean_cosine_between_successive_steps": float(np.mean(cos))}


# ---- inputs -------------------------------------------------------------------------------------------------

def unique_views(read: Tuple[np.ndarray, float, List[Tuple[int, np.ndarray]]]):
    """A recorded eyes file lists its first view twice (the flow's priming copy): keep one copy of each view."""
    rig, unit, views = read
    seen: Dict[int, np.ndarray] = {}
    for v, e in views:
        seen[v] = e
    return rig, unit, list(seen.items())


def load_mesh_paths(cfg: Dict[str, Any], mesh: str, max_views: int) -> Tuple[np.ndarray, float, Dict[str, Dict[int, np.ndarray]]]:
    """(rig, unit, {path name: {view: eyes}}) of one mesh, from the recorded files named in the config."""
    s1 = cfg["step1"]
    rig, unit, views = unique_views(PA.read_eyes(REPO / s1["own_path_eyes"].format(mesh=mesh)))
    if max_views:
        views = views[:max_views]
    frames = int(cfg["frames"])
    out: Dict[str, Dict[int, np.ndarray]] = {"own": {v: e for v, e in views}}
    keep = {v for v, _ in views}
    for name in s1["settings_163"]:
        rec = PA.read_path_file(REPO / s1["paths_163"].format(mesh=mesh, setting=name, seed=int(s1["seed_163"])), frames)
        missing = keep - set(rec)
        if missing:
            raise ValueError(f"{mesh} {name}: idea 163's path file lacks views {sorted(missing)[:5]}")
        out[name] = {v: rec[v] for v, _ in views}
    mw = cfg["momentum_walk"]
    for speed in mw["speeds_deg"]:
        out[f"mom_s{float(speed):g}"] = {
            v: PA.split_momentum_walk(e[0], rig, float(speed), frames, (int(mw["seed"]), v, int(round(1000 * float(speed)))),
                                      turn_accel_deg=float(mw["turn_accel_deg"]),
                                      turn_rate_max_deg=float(mw["turn_rate_max_deg"]),
                                      logdist_accel=float(mw["logdist_accel"]),
                                      logdist_rate_max=float(mw["logdist_rate_max"])) for v, e in views}
    nm = cfg["no_momentum_walk"]
    out["nomom"] = {v: PA.split_no_momentum_walk(e[0], rig, float(nm["step_rad"]), frames, (int(nm["seed"]), v),
                                                 logdist_step=float(nm["logdist_step"])) for v, e in views}
    return rig, unit, out


def sensitivity(cfg: Dict[str, Any], arms: Dict[str, R.TwoLayerConfig]) -> List[Dict[str, Any]]:
    """two160's network runs on the TUNING views (idea 165's tuning views, never the held-out ones) for a small grid of
    lead, margin and confidence share: winner 160's own path and a constant turn of 0.5 degrees per frame."""
    s1 = cfg["step1"]
    J = PA.jumpy()
    frames = int(cfg["frames"])
    sets: List[Tuple[np.ndarray, float, Dict[str, List[np.ndarray]]]] = []
    for mesh in s1["tuning_meshes"]:
        rig, unit, views = unique_views(PA.read_eyes(REPO / s1["tuning_eyes"].format(mesh=mesh)))
        own = [e for _, e in views]
        turn = []
        for v, e in views:
            axis = J.camera_axis(e[0], rig, [0.0, 1.0, 0.0])
            turn.append(J.sweep_path(e[0], rig, axis, 0.5, frames, None, (0, v, 0)))
        sets.append((rig, unit, {"own": own, "s0.5_nNone": turn}))
    base = arms["two160_v1"].to_dict()   # the first rule's grid, kept as recorded on 2026-11-24
    rows = []
    g = s1["sensitivity_grid"]
    for lead in g["lead"]:
        for margin in g["margin"]:
            for share in g["share"]:
                c = R.TwoLayerConfig.from_dict({**base, "lead": int(lead), "margin": float(margin), "share": float(share)})
                row: Dict[str, Any] = {"lead": int(lead), "margin": float(margin), "share": float(share)}
                for name in ("own", "s0.5_nNone"):
                    tot: Dict[str, float] = {}
                    ref: Dict[str, float] = {}
                    for rig, unit, p in sets:
                        for e in p[name]:
                            _acc(tot, replay_view(c, rig, unit, e))
                            _acc(ref, replay_view(arms["V2"], rig, unit, e))
                    row[f"cut_pct_{name}"] = cut_pct(summarise(tot), summarise(ref))
                rows.append(row)
    return rows


# ---- the report ---------------------------------------------------------------------------------------------

def _fmt(v: Any, digits: int = 1) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def write_report(out_dir: Path, res: Dict[str, Any]) -> None:
    L: List[str] = []
    L.append("# Idea 180, step 1: rule simulation (no GPU, no timing)")
    L.append("")
    L.append(f"Meshes: {len(res['meshes'])}. Views per mesh: {res['views_per_mesh']}. Each view: cold pass then warm pass, "
             f"{res['frames']} frames each, cache reset per view. Counts only; nothing here is a time.")
    L.append("")
    L.append(f"Layer 2 settings: {json.dumps(res['layer2'], sort_keys=True)}")
    L.append("")
    L.append("## Network runs per frame (prefetch runs counted)")
    L.append("")
    arms = [a for a in res["arm_order"] if not a.startswith("x_")]
    L.append("| path | " + " | ".join(arms) + " | two160 cut vs V2 | two165 cut vs onion | V2_k2 cut vs V2 |")
    L.append("|---|" + "---|" * (len(arms) + 3))
    for name in res["path_order"]:
        p = res["paths"][name]
        L.append(f"| {name} | " + " | ".join(f"{p['arms'][a]['runs_per_frame']:.4f}" for a in arms) +
                 f" | {p['cut_two160_vs_v2_pct']:.1f} % | {p['cut_two165_vs_onion_pct']:.1f} % | {p['cut_v2k2_vs_v2_pct']:.1f} % |")
    L.append("")
    L.append("## Fast turns: before and after (network runs per frame, prefetch runs counted)")
    L.append("")
    L.append("two160_v1 is the first rule (2026-11-24); two160 is the improved rule (2026-11-25). 'Frames that run the "
             "network' counts a frame once however many runs it holds: the runs of one frame go in one pass.")
    L.append("")
    L.append("| path | V2 | two160_v1 | two160 | cut vs V2, before | cut vs V2, after | frames that run the network: V2 | two160_v1 | two160 | cut vs V2, after |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for name in res["path_order"]:
        a = res["paths"][name]["arms"]
        v2, old, new = a["V2"], a["two160_v1"], a["two160"]
        L.append(f"| {name} | {v2['runs_per_frame']:.4f} | {old['runs_per_frame']:.4f} | {new['runs_per_frame']:.4f} | "
                 f"{cut_pct(old, v2):.1f} % | {cut_pct(new, v2):.1f} % | {v2['work_frames_per_frame']:.4f} | "
                 f"{old['work_frames_per_frame']:.4f} | {new['work_frames_per_frame']:.4f} | "
                 f"{100.0 * (1.0 - new['work_frames_per_frame'] / v2['work_frames_per_frame']):.1f} % |")
    L.append("")
    L.append("## The improved rule's switches, one by one (winner 160's cache)")
    L.append("")
    L.append("centred: anchors centred on the frames they serve, no other switch. miss_ahead: + a confident miss computes the "
             "ahead-centred anchor. wide1 / wide2: + a new anchor's zone widens to hold 1 / 2 steps (never above "
             f"{res['layer2']['zone_max_deg']} degrees). same_frame: wide1 + layer 2 may run in a layer-1 frame. chain2: wide1 + "
             "two spare lists. chain2_same, chain3_same, chain4_same16: + zones after the next one in a frame that already "
             "runs the network (2, 3, 4 lists; 4 looks 16 frames further). two160 = chain2_same + a miss keeps the list it replaces.")
    L.append("")
    names = ["two160_v1"] + [f"x_{k}" for k in VARIANTS] + ["two160"]
    for title, key, digits in (("Network runs per frame", "runs_per_frame", 4), ("Frames that run the network, per frame", "work_frames_per_frame", 4),
                               ("Wasted share of prefetches, %", "wasted_pct", 1), ("Mean angle between the camera and its serving anchor, degrees", "mean_reuse_deg", 3),
                               ("Largest such angle, degrees", "max_reuse_deg", 3), ("Share of frames served by a widened zone, %", "wide_zone_share_pct", 1)):
        L.append(f"### {title}")
        L.append("")
        L.append("| path | V2 | " + " | ".join(n.replace("x_", "") for n in names) + " |")
        L.append("|---|" + "---|" * (len(names) + 1))
        for name in res["path_order"]:
            a = res["paths"][name]["arms"]
            L.append(f"| {name} | " + " | ".join(_fmt(a[n][key], digits) for n in ["V2"] + names) + " |")
        L.append("")
    L.append(f"Cap, checked on every frame of every arm and path: the first rule and the winners at most 1 network run per frame; "
             f"the improved rule at most `chain` prefetches per frame, none in a frame where layer 1 ran unless same_frame is on "
             f"(then at most 1 + chain runs). Frames over the cap: {res['cap_broken_frames']}.")
    L.append("")
    L.append("## Prefetches of two160")
    L.append("")
    L.append("| path | started | used | wasted | left at the end | wasted share | judged | zone-prediction hit rate | retired-anchor hits | sleeps |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for name in res["path_order"]:
        a = res["paths"][name]["arms"]["two160"]
        L.append(f"| {name} | {a['prefetch_runs']} | {a['used']} | {a['wasted']} | {a['unresolved']} | "
                 f"{_fmt(a['wasted_pct'])} % | {a['judged']} | {_fmt(a['zone_prediction_hit_rate_pct'])} % | {a['retired_hits']} | {a['sleeps']} |")
    L.append("")
    L.append("Zone-prediction hit rate: of the prefetches whose camera later left the serving zone in the same pass, the "
             "share where the camera was inside the prefetched zone at that frame. Wasted share: prefetches never used "
             "(overwritten, or left at the end of the view) over all prefetches. Retired-anchor hits: frames served, "
             "with no network run, by the list a promoted prefetch replaced (it stays in the spare slot).")
    L.append("")
    L.append("## Prefetches of pf158 (idea 158's rule) and two165")
    L.append("")
    L.append("| path | pf158 started | pf158 wasted share | pf158 cut vs V2 | two165 started | two165 wasted share | two165 hit rate |")
    L.append("|---|---|---|---|---|---|---|")
    for name in res["path_order"]:
        p = res["paths"][name]
        a, b = p["arms"]["pf158"], p["arms"]["two165"]
        L.append(f"| {name} | {a['prefetch_runs']} | {_fmt(a['wasted_pct'])} % | {p['cut_pf158_vs_v2_pct']:.1f} % | "
                 f"{b['prefetch_runs']} | {_fmt(b['wasted_pct'])} % | {_fmt(b['zone_prediction_hit_rate_pct'])} % |")
    L.append("")
    d = res["diagnosis_126"]
    L.append("## Why idea 126's predictor missed (replay of its recorded paths)")
    L.append("")
    for label, key in (("idea 126's recorded paths (no momentum)", "recorded_126"),
                       ("constant turn, 0.125 degrees per frame (idea 163)", "constant_turn_0.125"),
                       ("constant turn, 0.5 degrees per frame (idea 163)", "constant_turn_0.5")):
        x = d[key]
        L.append(f"- {label}: predicted pose within tolerance on {x['pred126_within_tolerance_pct']:.2f} % of "
                 f"{x['frames_judged']} frames; median position error {x['pred126_median_position_error_radii']:.3f} radii "
                 f"({x['pred126_error_in_steps']:.2f} steps) against {x['stay_put_median_position_error_radii']:.3f} radii "
                 f"({x['stay_put_error_in_steps']:.2f} steps) for 'the camera stays put'; a one-frame-old pose is outside "
                 f"the position tolerance on {x['one_frame_old_pose_outside_tolerance_pct']:.1f} % of frames; mean cosine "
                 f"between successive steps {x['mean_cosine_between_successive_steps']:.3f}.")
    L.append(f"- Tolerance: {d['tol_pos']} radii and {d['tol_deg']} degrees, horizon {d['horizon']} frames (idea 126's config).")
    L.append("")
    if res.get("sensitivity"):
        L.append("## Sensitivity on the tuning views (two160's cut of network runs vs V2)")
        L.append("")
        L.append("| lead | margin | share | own path | 0.5 degrees per frame |")
        L.append("|---|---|---|---|---|")
        for r in res["sensitivity"]:
            L.append(f"| {r['lead']} | {r['margin']} | {r['share']} | {r['cut_pct_own']:.1f} % | {r['cut_pct_s0.5_nNone']:.1f} % |")
        L.append("")
    e = res["early_stop"]
    L.append("## Early-stop checks of the plan")
    L.append("")
    L.append(f"- Cut of network runs, two160 vs V2: own path {e['cut_own_pct']:.1f} %, 0.5 degrees per frame "
             f"{e['cut_s0.5_pct']:.1f} %. Stop when both are under {CUT_STOP_PCT:.0f} %: {'STOP' if e['stop_cut'] else 'no stop'}.")
    L.append("- Zone-prediction hit rate on constant turns: " +
             ", ".join(f"{k} {_fmt(v)} %" for k, v in e["hit_rate_constant_turns_pct"].items()) +
             f". Stop when under {HIT_STOP_PCT:.0f} %: {'STOP' if e['stop_hit_rate'] else 'no stop'}.")
    L.append(f"- The same cuts with the first rule (two160_v1): own path {e['cut_own_v1_pct']:.1f} %, 0.5 degrees per frame "
             f"{e['cut_s0.5_v1_pct']:.1f} %.")
    L.append(f"- Result: {'STOP (early stop triggered)' if e['stop'] else 'CONTINUE to step 2'}.")
    L.append("")
    L.append(f"Wall time of this simulation: {res['seconds']:.0f} s on one CPU core.")
    (out_dir / "rule_sim.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--meshes", default="")
    ap.add_argument("--views", type=int, default=0, help="views per mesh (0 = all)")
    ap.add_argument("--no-sensitivity", action="store_true")
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    meshes = [m for m in a.meshes.split(",") if m] or list(cfg["meshes"])
    arms = arm_configs(cfg)
    arm_order = list(arms)
    totals: Dict[str, Dict[str, Dict[str, float]]] = {}
    path_order: List[str] = []
    views_per_mesh = 0
    d126: Dict[str, List[Dict[str, Any]]] = {"recorded_126": [], "constant_turn_0.125": [], "constant_turn_0.5": []}
    p126 = cfg["pred126"]
    for mesh in meshes:
        rig, unit, by_path = load_mesh_paths(cfg, mesh, a.views)
        views_per_mesh = len(by_path["own"])
        for name, views in by_path.items():
            if name not in totals:
                totals[name] = {arm: {} for arm in arm_order}
                path_order.append(name)
            for _, eyes in views.items():
                for arm, c in arms.items():
                    _acc(totals[name][arm], replay_view(c, rig, unit, eyes))
        # the diagnosis: idea 126's recorded paths, and constant turns with the view looking at the rig
        for _, (pos, dirs) in PA.read_126_paths(REPO / cfg["step1"]["paths_126"].format(mesh=mesh)).items():
            d126["recorded_126"].append(diagnose_126(pos, dirs, unit, int(p126["horizon"]), float(p126["tol_pos"]),
                                                     float(p126["tol_deg"])))
        for key, name in (("constant_turn_0.125", "s0.125_nNone"), ("constant_turn_0.5", "s0.5_nNone")):
            for _, eyes in by_path[name].items():
                look = rig[None, :] - eyes
                look /= np.linalg.norm(look, axis=1, keepdims=True)
                d126[key].append(diagnose_126(eyes, look, unit, int(p126["horizon"]), float(p126["tol_pos"]),
                                              float(p126["tol_deg"])))
        print(f"  {mesh}: {views_per_mesh} views, {len(by_path)} paths, {time.perf_counter() - t0:.0f} s", flush=True)

    res: Dict[str, Any] = {"meshes": meshes, "views_per_mesh": views_per_mesh, "frames": int(cfg["frames"]),
                           "arm_order": arm_order, "path_order": path_order, "paths": {},
                           "layer2": cfg["layer2"], "arms": {k: v.to_dict() for k, v in arms.items()}}
    for name in path_order:
        s = {arm: summarise(totals[name][arm]) for arm in arm_order}
        res["paths"][name] = {"arms": s,
                              "cut_two160_vs_v2_pct": cut_pct(s["two160"], s["V2"]),
                              "cut_two165_vs_onion_pct": cut_pct(s["two165"], s["onion"]),
                              "cut_v2k2_vs_v2_pct": cut_pct(s["V2_k2"], s["V2"]),
                              "cut_two160_vs_v2k2_pct": cut_pct(s["two160"], s["V2_k2"]),
                              "cut_pf158_vs_v2_pct": cut_pct(s["pf158"], s["V2"])}
    res["cap_broken_frames"] = sum(s_["cap_broken_frames"] for p_ in res["paths"].values() for s_ in p_["arms"].values())
    res["diagnosis_126"] = {k: diagnosis_summary(v) for k, v in d126.items()}
    res["diagnosis_126"].update(horizon=int(p126["horizon"]), tol_pos=float(p126["tol_pos"]), tol_deg=float(p126["tol_deg"]))
    if not a.no_sensitivity:
        res["sensitivity"] = sensitivity(cfg, arms)
    cut_own = res["paths"]["own"]["cut_two160_vs_v2_pct"]
    cut_05 = res["paths"]["s0.5_nNone"]["cut_two160_vs_v2_pct"]
    hit = {k: res["paths"][k]["arms"]["two160"]["zone_prediction_hit_rate_pct"] for k in CONSTANT_TURNS}
    stop_cut = cut_own < CUT_STOP_PCT and cut_05 < CUT_STOP_PCT
    stop_hit = any(v is not None and v < HIT_STOP_PCT for v in hit.values())
    res["early_stop"] = {"cut_own_pct": cut_own, "cut_s0.5_pct": cut_05, "hit_rate_constant_turns_pct": hit,
                         "cut_own_v1_pct": cut_pct(res["paths"]["own"]["arms"]["two160_v1"], res["paths"]["own"]["arms"]["V2"]),
                         "cut_s0.5_v1_pct": cut_pct(res["paths"]["s0.5_nNone"]["arms"]["two160_v1"], res["paths"]["s0.5_nNone"]["arms"]["V2"]),
                         "stop_cut": bool(stop_cut), "stop_hit_rate": bool(stop_hit), "stop": bool(stop_cut or stop_hit)}
    res["seconds"] = time.perf_counter() - t0
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "rule_sim.json").write_text(json.dumps(res, indent=1, sort_keys=True), encoding="utf-8")
    write_report(out_dir, res)
    print(json.dumps(res["early_stop"], indent=1, sort_keys=True))
    print(f"wrote {out_dir / 'rule_sim.md'} ({res['seconds']:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
