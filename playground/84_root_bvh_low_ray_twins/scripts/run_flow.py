"""
Idea 84 - why does idea 75's gain against the default SAH vanish at 32 rays per side on single objects?
Plan: .ignore/implementation/plan_root_bvh_low_ray_twins.md.

In ideas 80 to 82 the default SAH tree is the only tree timed as two copies (the A/A control), so its branch pattern is
replayed twice per round and every other tree's once. This flow times every tree as two copies. If the gain returns at
32 rays, idea 82's three failures were the measurement's asymmetry; if not, the gain is really gone there.

    build          the pins, idea 80's tool and its --self-check
    picks          per mesh: idea 75's picks recomputed and checked against the recorded ratio
    time           the gated units (the symmetric design at 32 rays), cheapest first
    time_reported  the symmetric design at 16, 64 and 128 rays and idea 82's one-twin design at 32 rays
    score          every unit's ratios, CIs and A/A controls, then the A/A check on the gated units
    summary        the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
for _p in (_playground / "_shared", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
_sweep = _playground / "81_root_bvh_time_wider" / "scripts"
if str(_sweep) not in sys.path:
    sys.path.append(str(_sweep))

import twin_core as W  # noqa: E402
import sweep_core as S  # noqa: E402  (idea 81, pinned; it loads idea 80's and idea 78's flows by path)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

F80, T, R, K, BAR = S.F80, S.T, S.R, S.K, S.BAR

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "twins.json").read_text(encoding="utf-8"))
UNITS: List[str] = list(CFG["units"])
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
CONTROLS: Tuple[str, ...] = ("sah", "plain", "pick")

# Plan section 2, copied verbatim.
GATE = ("for every mesh (bunny, dragon_res4, dragon_res3), at 32 rays per side on the held-out unseen directions "
        "(cap_holdout), with the default SAH tree, plain bvh-index and the picked tree each timed as two separate "
        "copies: pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default "
        "SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with two arms of one tree "
        "never timed back to back. An A/A control of the two copies of each of the three trees must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is INCOMPLETE, "
        "recorded BLOCKED.")

ROW_KEYS = ("ratio_vs_sah", "ci_upper_vs_sah")
GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0), Criterion("ci_upper_vs_sah", "<", 1.0)),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=3,
    model_scored=False,
    baseline="default SAH tree, timed as two copies on the same cap views and rays in the same rounds",
    notes="idea 75's pick against the default SAH at 32 rays per side with every tree timed as two copies; the three A/A "
          "controls are checked before the gate; plain bvh-index, the other ray densities and idea 82's one-twin design "
          "are reported beside the gate, never gated")
DECLARED = "Gate declared before any code or run (plan_root_bvh_low_ray_twins.md section 2)"


# -- pure rules (tested without binaries) ------------------------------------------------------------------------

def is_gated(name: str) -> bool:
    return bool(CFG["units"][name]["gated"])


def ordered_units(names) -> List[str]:
    """Cheapest first: by the mesh's triangle count, then the ray density."""
    return sorted(names, key=lambda u: (CFG["meshes"][CFG["units"][u]["mesh"]]["triangles"], CFG["units"][u]["rays"],
                                        CFG["units"][u]["design"]))


def control_problems(name: str, score: Mapping[str, Any], half_width_max: float, ratio_max: float) -> List[str]:
    """What is wrong with a unit's A/A controls: every control it has must be narrow and within `ratio_max` of 1."""
    found: List[str] = []
    for tree, c in score["controls"].items():
        label = f"{name} ({tree} copies)"
        problem = T.aa_problem(label, c["ci_lower"], c["ci_upper"], half_width_max) or R.aa_ratio_problem(label, c["ratio"], ratio_max)
        if problem:
            found.append(problem)
    return found


def gate_row(mesh: str, score: Mapping[str, Any]) -> Dict[str, Any]:
    return {"unit": mesh, **{k: score[k] for k in ROW_KEYS}}


def parity_or_stop(name: str, arm: str, counted: np.ndarray, recorded: np.ndarray, tolerance: float) -> float:
    """Idea 80's parity check, raising Incomplete: the 64-ray units are reported, but this is the only check that the tool
    traces the trees idea 75 recorded, so a failure must stop the verdict rather than be flagged like a reported unit."""
    try:
        return F80.check_parity(name, arm, counted, recorded, tolerance)
    except fc.StepFailed as exc:
        raise Incomplete(f"counted parity failed, so no timing here can be trusted: {exc}") from exc


# -- stages ------------------------------------------------------------------------------------------------------

def time_unit(ctx: Context, name: str) -> Dict[str, Any]:
    """Time one unit with idea 80's tool and check what it timed."""
    unit = CFG["units"][name]
    mesh, rays, seed, design = unit["mesh"], int(unit["rays"]), int(unit["seed"]), unit["design"]
    repeats = int(ctx.p["repeats"])
    F80.check_free_space(shutil.disk_usage(ctx.stage_dir).free, float(CFG["min_free_gb"]), name)
    info = ctx.out["picked"][mesh]
    z = np.load(ctx.root / info["dir"] / "picks.npz")
    cap, picks = np.asarray(z["cap"], np.int64), np.asarray(z["picks"], np.int64)
    rejected = np.asarray(z["rejected"], bool)
    folder = ctx.stage_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    if design == "sym":
        arms = W.twin_arm_rows(cap.tolist(), picks.tolist(), rejected.tolist())
    else:  # idea 82's design, by idea 77's own rule: the tool traces a rejected plane as a copy of plain
        arms = T.arm_rows(cap.tolist(), picks.tolist())
    T.write_arms(folder / "arms.csv", arms)
    out = folder / "timing.csv"
    t0 = time.time()
    proc = fc.run([S.TOOL, "--poses", info["poses"], "--arms", folder / "arms.csv", "--out", out,
                   *S.mesh_args(CFG["meshes"][mesh]), "--rays", rays, "--bucket", CFG["bucket"], "--bins", CFG["bins"],
                   "--ct", CFG["ct"], "--ci", CFG["ci"], "--warmup", CFG["warmup"], "--repeats", repeats,
                   "--order-seed", seed], log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{name}: not on AC power; plug in and re-run")
    seconds = time.time() - t0
    header = T.read_header(out)
    problems = R.header_problems(header, seed)
    if header.get("rays") != str(rays):
        problems.append(f"rays {header.get('rays')!r}, expected {rays}")
    if problems:
        raise fc.StepFailed(f"{name}: timing.csv header: " + "; ".join(problems))
    rows = T.read_timing(out)
    parity: Dict[str, float] = {}
    try:
        if design == "sym":
            if any(int(r["rejected"]) != 0 for r in rows):
                raise fc.StepFailed(f"{name}: the tool rejected a plane the record accepts")
            composite = W.twin_series(rows, cap.tolist(), picks.tolist(), rejected.tolist(), "composite")
        else:
            tool_rejected = T.by_arm(rows, cap.tolist(), "rejected")["pick"] > 0.5
            if not np.array_equal(tool_rejected, rejected):
                raise fc.StepFailed(f"{name}: the tool rejected {int(tool_rejected.sum())} picked planes, the record "
                                    f"{int(rejected.sum())}, or on different views")
            composite = T.by_arm(rows, cap.tolist(), "composite")
    except ValueError as exc:
        raise fc.StepFailed(f"{name}: timing.csv is not what arms.csv asked for: {exc}") from exc
    if rays == int(CFG["recorded_rays"]):  # costs are recorded at this density only
        f32, same = float(CFG["parity_float32_tolerance"]), float(CFG["parity_same_code_tolerance"])
        usable = ~rejected
        for arm, values in composite.items():
            if arm.startswith("sah"):
                parity[arm] = parity_or_stop(name, arm, values, np.asarray(z["sah_cap"]), f32)
            elif arm.startswith("plain"):
                parity[arm] = parity_or_stop(name, arm, values, np.asarray(z["plain_cap"]), f32)
            elif usable.any():  # a rejected view's pick is plain, covered by the branch above
                parity[arm] = parity_or_stop(name, arm, values[usable], np.asarray(z["pick_cost"])[usable], same)
    ctx.metrics[f"seconds_{name}"] = round(seconds, 1)
    print(f"  {name}: {seconds:.1f} s, {len(rows)} timed rows")
    return {"dir": folder.relative_to(ctx.root).as_posix(), "seconds": round(seconds, 1), "repeats": repeats,
            "parity": parity, "views": int(len(cap)), "rays": rays, "seed": seed, "design": design, "mesh": mesh}


def time_stage() -> Stage:
    def fn(ctx: Context):
        return {"measured": {u: time_unit(ctx, u) for u in ordered_units(ctx.p["units"]) if is_gated(u)}}
    return Stage("time", fn, "the gated units, cheapest first: disk check, idea 80's tool, every tree as two copies")


def time_reported_stage() -> Stage:
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        failed: Dict[str, str] = {}
        for u in ordered_units(ctx.p["units"]):
            if is_gated(u):
                continue
            try:
                measured[u] = time_unit(ctx, u)
            except fc.StepFailed as exc:  # a reported unit never blocks the verdict; disk and power (Incomplete) still stop
                failed[u] = str(exc)
                print(f"  {u}: NOT MEASURED: {exc}")
        return {"measured_reported": measured, "failed_reported": failed}
    return Stage("time_reported", fn, "the reported units: other ray densities and the one-twin design; a failure is flagged")


def score_unit(name: str, picks_info: Mapping[str, Any], timing: Mapping[str, Any], root: Path) -> Dict[str, Any]:
    z = np.load(root / picks_info["dir"] / "picks.npz")
    cap, picks = np.asarray(z["cap"], np.int64), np.asarray(z["picks"], np.int64)
    rejected = np.asarray(z["rejected"], bool)
    directions = np.asarray(z["direction_id"], np.int64)
    rows = T.read_timing(root / timing["dir"] / "timing.csv")

    def ci(num: np.ndarray, den: np.ndarray, keep: Optional[np.ndarray] = None) -> Dict[str, float]:
        d = directions if keep is None else directions[keep]
        a, b = (num, den) if keep is None else (num[keep], den[keep])
        draws = K.split_bootstrap_draws(len(np.unique(d)), BAR.CI_RESAMPLES, BAR.CI_SEED)
        point, lower, upper = K.ratio_ci(a, b, d, draws, BAR.CI_LEVEL)
        return {"ratio": float(point), "ci_lower": float(lower), "ci_upper": float(upper),
                "half_width": T.half_width(float(lower), float(upper))}

    if timing["design"] == "sym":
        ns = W.twin_series(rows, cap.tolist(), picks.tolist(), rejected.tolist(), "median_ns")
        counted = W.twin_series(rows, cap.tolist(), picks.tolist(), rejected.tolist(), "composite")
        sah, plain, pick = (W.pair_sum(ns, t) for t in ("sah", "plain", "pick"))
        controls = {"sah": ci(ns["sah_b"], ns["sah"]), "plain": ci(ns["plain_b"], ns["plain"])}
        if (~rejected).any():  # on a rejected view the pick's copies are plain's own
            controls["pick"] = ci(ns["pick_b"], ns["pick"], ~rejected)
    else:
        ns = T.by_arm(rows, cap.tolist(), "median_ns")
        counted = T.by_arm(rows, cap.tolist(), "composite")
        sah, plain, pick = ns["sah"], ns["plain"], ns["pick"]
        controls = {"sah": ci(ns["sah_b"], ns["sah"])}
    vs_sah, vs_plain, plain_vs_sah = ci(pick, sah), ci(pick, plain), ci(plain, sah)
    return {"mesh": timing["mesh"], "design": timing["design"], "rays": int(timing["rays"]),
            "ratio_vs_sah": vs_sah["ratio"], "ci_lower_vs_sah": vs_sah["ci_lower"], "ci_upper_vs_sah": vs_sah["ci_upper"],
            "ratio_vs_plain": vs_plain["ratio"], "ci_upper_vs_plain": vs_plain["ci_upper"],
            "plain_vs_sah": plain_vs_sah["ratio"], "plain_ci_lower_vs_sah": plain_vs_sah["ci_lower"],
            "plain_ci_upper_vs_sah": plain_vs_sah["ci_upper"],
            "counted_ratio_vs_sah": K.pooled_ratio(counted["pick"], counted["sah"]),
            "counted_plain_vs_sah": K.pooled_ratio(counted["plain"], counted["sah"]),
            "controls": controls, "rejected_picks": int(rejected.sum()), "views": int(len(cap)),
            "repeats": int(timing["repeats"]), "parity": timing["parity"]}


def score_stage() -> Stage:
    def fn(ctx: Context):
        S.check_pins(CFG["pins"])  # a resumed run skips `build`
        measured = {**ctx.out["measured"], **ctx.out["measured_reported"]}
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        scores: Dict[str, Any] = {}
        for name in ordered_units(measured):
            s = score_unit(name, ctx.out["picked"][measured[name]["mesh"]], measured[name], ctx.root)
            s["control_problems"] = control_problems(name, s, half, limit)
            scores[name] = s
            if is_gated(name):
                for key in ROW_KEYS:
                    ctx.metrics[f"{key}_{s['mesh']}"] = round(float(s[key]), 9)
                for tree, c in s["controls"].items():
                    ctx.metrics[f"aa_{tree}_ratio_{s['mesh']}"] = round(float(c["ratio"]), 9)
                    ctx.metrics[f"aa_{tree}_half_width_{s['mesh']}"] = round(float(c["half_width"]), 9)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # The figures above are kept either way; a control that fails says nothing about the arms. Only a gated unit
        # blocks, and it must have all three controls.
        problems: List[str] = []
        for name, s in scores.items():
            if is_gated(name):
                problems += s["control_problems"]
                problems += [f"{name}: no A/A control for the {t} copies" for t in CONTROLS if t not in s["controls"]]
        if problems:
            raise Incomplete("; ".join(problems))
        return {"scores": str(path)}
    return Stage("score", fn, "every unit's ratios, CIs and A/A controls, then the A/A check on the gated units")


def _pair(ratio: float, upper: float) -> str:
    return f"{ratio:.4f} ({upper:.4f})"


def _control(score: Mapping[str, Any], tree: str) -> str:
    c = score["controls"].get(tree)
    return f"{c['ratio']:.4f} +/- {100.0 * c['half_width']:.3f} %" if c else "n/a"


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        gated = [u for u in scores if is_gated(u)]
        result = GATE_SPEC.evaluate([gate_row(scores[u]["mesh"], scores[u]) for u in gated],
                                    expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"The gated units time every tree as two copies at {CFG['gated_rays']} rays per side. Below 1 is better. "
                 "A control reads the second copy over the first, with its CI half-width.", "",
                 "| mesh | pick/SAH | CI upper | A/A SAH | A/A plain | A/A pick | gate |", "|---|---:|---:|---:|---:|---:|---|"]
        for u in gated:
            s = scores[u]
            ok = "pass" if GATE_SPEC.unit_passes(gate_row(s["mesh"], s)) else "fail"
            lines.append(f"| {s['mesh']} | {s['ratio_vs_sah']:.4f} | {s['ci_upper_vs_sah']:.4f} | "
                         + " | ".join(_control(s, t) for t in CONTROLS) + f" | {ok} |")

        lines += ["", "## Every unit (reported, not gated)", "",
                  "`sym` times every tree as two copies; `onetwin` is idea 82's design, where only the default SAH tree has "
                  "a second copy. Time ratios carry the upper end of their 95 % CI in brackets.", "",
                  "| mesh | design | rays | pick/SAH | plain/SAH | pick/plain | counted pick/SAH | counted plain/SAH | "
                  "A/A SAH | A/A plain | A/A pick | controls |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for u in sorted(scores, key=lambda n: (MESHES.index(scores[n]["mesh"]), scores[n]["design"], scores[n]["rays"])):
            s = scores[u]
            lines.append(f"| {s['mesh']} | {s['design']} | {s['rays']} | {_pair(s['ratio_vs_sah'], s['ci_upper_vs_sah'])} | "
                         f"{_pair(s['plain_vs_sah'], s['plain_ci_upper_vs_sah'])} | "
                         f"{_pair(s['ratio_vs_plain'], s['ci_upper_vs_plain'])} | {s['counted_ratio_vs_sah']:.4f} | "
                         f"{s['counted_plain_vs_sah']:.4f} | " + " | ".join(_control(s, t) for t in CONTROLS)
                         + f" | {'ok' if not s['control_problems'] else 'FAILED'} |")
        for u, reason in ctx.out["failed_reported"].items():
            lines += ["", f"Not measured (reported unit): {reason}"]

        lines += ["", f"## The two designs at {CFG['gated_rays']} rays per side (reported, not gated)", "",
                  "If the one-twin design reads higher than the symmetric one, the second SAH copy is what moved idea 82's "
                  "figures. `one-twin / symmetric` divides the two point estimates and has no CI.", "",
                  "| mesh | one-twin pick/SAH | symmetric pick/SAH | one-twin / symmetric | one-twin plain/SAH | "
                  "symmetric plain/SAH |", "|---|---:|---:|---:|---:|---:|"]
        for mesh in MESHES:
            one = scores.get(W.unit_name(mesh, "onetwin", CFG["gated_rays"]))
            sym = scores.get(W.unit_name(mesh, "sym", CFG["gated_rays"]))
            if one and sym:
                lines.append(f"| {mesh} | {_pair(one['ratio_vs_sah'], one['ci_upper_vs_sah'])} | "
                             f"{_pair(sym['ratio_vs_sah'], sym['ci_upper_vs_sah'])} | "
                             f"{one['ratio_vs_sah'] / sym['ratio_vs_sah']:.4f} | "
                             f"{_pair(one['plain_vs_sah'], one['plain_ci_upper_vs_sah'])} | "
                             f"{_pair(sym['plain_vs_sah'], sym['plain_ci_upper_vs_sah'])} |")

        lines += ["", "## What this does not say", "",
                  "- A PASS shows the gain is there when every tree is replayed equally. It does not prove which part of "
                  "the processor causes the asymmetry.",
                  "- A renderer traces a tree once per frame, with no replay. Neither design is that case.",
                  "- Idea 82's verdict stands as FAIL 17/20.",
                  "- Traversal only, one thread, one laptop, three single-object meshes. Picks come from 64-ray costs.",
                  "- Quick runs time one unit with 5 rounds and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(units=UNITS, repeats=int(CFG["repeats"]), expected_units=sum(is_gated(u) for u in UNITS)),
    # Quick: one unit, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(units=list(CFG["quick_units"]), repeats=int(CFG["quick_repeats"]), expected_units=len(CFG["quick_units"])),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[S.build_stage(CFG), S.picks_stage(CFG), time_stage(), time_reported_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
