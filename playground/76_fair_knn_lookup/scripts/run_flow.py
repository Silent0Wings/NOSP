"""
Idea 76 - a fair cost-averaged kNN lookup over counted plane costs, on the shared pipeline engine.
Plan: .ignore/implementation/plan_enhance_top_ideas.md (sections 2, 3, 4 and 76_fair_knn_lookup).

The gated arm is the kNN lookup in scripts/knn_core.py. Its comparators, on the same cap-holdout views:
idea 70's winner vote (5 neighbours), idea 56's hard-label classifier (idea 69's calls, 3 seeds, worst reported),
the best constant plane and the oracle. Every number is counted cost. Nothing is timed; wall-clock time is read
only for the 2-hour skip projection.

    tune     per mesh, cheapest first: disk stop, time projection, bar_core.load_mesh, tune k, beta, lam on the inner cap
    score    per mesh, cheapest first: lookup, vote, classifier (3 seeds), constant, oracle, panel, head-to-head
    summary  the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: these folders hold other ideas' run_flow.py files, and this idea's own must win.
_bar_scripts = _playground / "73_direction_distance_table" / "scripts"
_idea56_scripts = _playground / "56_classifier_vs_sah" / "scripts"
_idea51_scripts = _playground / "51_cost_model_distillation" / "scripts"
for _other in (_bar_scripts, _idea56_scripts, _idea51_scripts):
    if str(_other) not in sys.path:
        sys.path.append(str(_other))

import bar_core as BAR  # type: ignore # noqa: E402
import classifier_core as K  # type: ignore # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import knn_core as KC  # type: ignore # noqa: E402
import rank_candidates as R  # type: ignore # noqa: E402
import train_surrogate as T  # type: ignore # noqa: E402
from dataset_preprocessor import (compute_norm_stats,  # type: ignore # noqa: E402
                                  encode_pose_direction_logdist_rot6d)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "knn.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
MAX_PROJECTED_SECONDS = float(CFG["max_projected_seconds"])
MIN_FREE_GB = float(CFG["min_free_gb"])

# The gate sentence of plan_enhance_top_ideas.md section 2, verbatim. bar_core.GATE must be the same text.
GATE = ("for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the "
        "held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its "
        "95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the "
        "measured panel members on that mesh, on the same views and rays.")
if BAR.GATE != GATE:
    raise RuntimeError("bar_core.GATE differs from the gate sentence of plan_enhance_top_ideas.md section 2")

GATE_SPEC = BAR.make_gate_spec()
DECLARED = ("Gate declared before any code or run (plan_enhance_top_ideas.md section 2, the same sentence for "
            "ideas 73 to 76)")

# What this flow runs of other ideas, pinned by sha256 (PLAYGROUND_RULES.md rule 8). The two idea 51 pins are the
# values idea 69 records for the same files. The bar_core pin is None until the orchestrator records it: this
# worker could not compute a sha256 (no shell). Until it is set, the flow refuses to run and prints the actual hash.
IDEA51_PINS = {"rank_candidates.py": "b8943376de5477caeabf018d3302e6c566dc73656afafcc12343ddf18b1be783",
               "train_surrogate.py": "dbd7fc84ff2f5ab4b33efd965fa67e4f4bd1665b06f48f6fb18cb6b9794ab011"}
BAR_CORE_SHA256: Optional[str] = "8bae8f06c89f9cb11f320501508cdf234009aac7bb68478759017126d75eabbc"


def pin_problems() -> Tuple[List[str], List[str]]:
    """(empty pins, mismatched pins). An empty pin ends the flow as INCOMPLETE; a mismatch is a StepFailed."""
    empty: List[str] = []
    bad: List[str] = []
    for name, sha in IDEA51_PINS.items():
        if hashlib.sha256((_idea51_scripts / name).read_bytes()).hexdigest() != sha:
            bad.append(f"idea 51 {name} no longer matches its pin")
    actual = hashlib.sha256((_bar_scripts / "bar_core.py").read_bytes()).hexdigest()
    if BAR_CORE_SHA256 is None:
        empty.append(f"bar_core.py has no pin yet (sha256 {actual}); record it in BAR_CORE_SHA256")
    elif actual != BAR_CORE_SHA256:
        bad.append(f"bar_core.py sha256 {actual} does not match its pin {BAR_CORE_SHA256}")
    return empty, bad


# -- pure helpers --------------------------------------------------------------------------------

def ordered_meshes(names: List[str]) -> List[str]:
    """Cheapest first, by the config's triangle counts (stable for ties)."""
    return sorted(names, key=lambda m: CFG["triangles"][m])


def check_free_space(folder: Path, mesh: str) -> None:
    free_gb = shutil.disk_usage(folder).free / float(1024 ** 3)
    if free_gb < MIN_FREE_GB:
        raise Incomplete(f"disk: {free_gb:.2f} GB free before {mesh}, below min_free_gb {MIN_FREE_GB:g}; stopped")


def projected_seconds(previous: Optional[Dict[str, Any]], triangles: float) -> Optional[float]:
    """Linear in triangles from the previous measured mesh's seconds. None when there is no previous mesh."""
    if previous is None or previous["triangles"] <= 0:
        return None
    return float(previous["seconds"]) * float(triangles) / float(previous["triangles"])


def skip_record(mesh: str, triangles: float, projected: float, previous: Dict[str, Any]) -> Dict[str, Any]:
    return {"mesh": mesh, "triangles": triangles, "projected_seconds": round(projected, 1),
            "max_projected_seconds": MAX_PROJECTED_SECONDS, "previous_mesh": previous["mesh"],
            "previous_triangles": previous["triangles"], "previous_seconds": round(float(previous["seconds"]), 1),
            "reason": f"projected {projected:.0f} s exceeds {MAX_PROJECTED_SECONDS:g} s: "
                      f"{previous['seconds']:.1f} s for {previous['triangles']} triangles on {previous['mesh']}, "
                      f"scaled linearly to {triangles} triangles"}


def _fmt(v: float) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def pooled(cost: np.ndarray, sah: np.ndarray) -> float:
    return float(np.asarray(cost).sum() / np.asarray(sah).sum())


def per_shell(cost: np.ndarray, sah: np.ndarray, shell: np.ndarray) -> Dict[str, float]:
    out = {}
    for s in np.unique(shell):
        m = shell == s
        out[str(int(s))] = float(cost[m].sum() / sah[m].sum())
    return out


def _require_runtime() -> None:
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; the classifier cannot be trained")
    if T.torch is None:
        raise Incomplete("torch could not be imported by idea 51's trainer; the classifier cannot be trained")


# -- the arms ------------------------------------------------------------------------------------

def classifier_arms(ctx: Context, mesh: str, data: Any, fit: np.ndarray, cap: np.ndarray) -> List[Dict[str, Any]]:
    """Idea 56's hard-label classifier, trained on the fit rows by idea 51's trainer (idea 69's calls), one per seed.
    Its picks on the cap views are scored from the measured costVector. Not gated; the worst seed is reported."""
    _require_runtime()
    records = data.records
    stats = compute_norm_stats(records[fit])
    encoded = encode_pose_direction_logdist_rot6d(records, stats)
    arms = []
    for seed in ctx.p["seeds"]:
        got = T.train_classifier(encoded, data.cost, fit, seed=int(seed), epochs=int(ctx.p["epochs"]), cfg=CFG,
                                 out_dir=ctx.stage_dir / mesh / f"seed{seed}", dataset=Path(data.dataset_path))
        clf = R.open_classifier(Path(got["onnx"]))
        picks = np.asarray([R.pick_direct(encoded[v], clf) for v in cap], dtype=np.int64)
        arms.append({"seed": int(seed), "picks": picks, "cost": BAR.scored_cost(data, cap, picks),
                     "first_loss": float(got["first_loss"]), "final_loss": float(got["final_loss"])})
    return arms


def interleaved_arm(data: Any, grid: Dict[str, Any]) -> Dict[str, Any]:
    """Reported, not gated. The gated lookup tuned and fitted on interleaved_rows' training rows, scored on its
    held-out rows: ratio to SAH, the best constant (fit on the same training rows) and the oracle."""
    train, held = BAR.interleaved_rows(data)
    train = np.asarray(train, dtype=np.int64)
    held = np.asarray(held, dtype=np.int64)
    choice = KC.tune(data, data.cost, grid, rows=train)
    picks = KC.fit_predict(data, train, held, data.cost, choice["k"], choice["beta"], choice["lam"])
    const_plane = KC.constant_pick(data, data.cost, train)
    lookup_cost = BAR.scored_cost(data, held, picks)
    const_cost = BAR.scored_cost(data, held, np.full(len(held), const_plane, dtype=np.int64))
    sah_held = np.asarray(data.sah, dtype=np.float64)[held]
    return {"k": choice["k"], "beta": choice["beta"], "lam": choice["lam"], "train_views": int(len(train)),
            "held_views": int(len(held)), "ratio_vs_sah": pooled(lookup_cost, sah_held),
            "best_constant_plane": const_plane, "best_constant_ratio": pooled(const_cost, sah_held)}


def score_mesh(ctx: Context, mesh: str, tuned: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, np.ndarray]]:
    data = BAR.load_mesh(mesh)
    fit = np.asarray(data.train_rows, dtype=np.int64)
    cap = np.asarray(data.cap_rows, dtype=np.int64)
    cost, sah = data.cost, data.sah
    sah_cap = np.asarray(sah, dtype=np.float64)[cap]
    shell_cap = np.asarray(data.shell_id)[cap]

    lookup_picks = KC.fit_predict(data, fit, cap, cost, tuned["k"], tuned["beta"], tuned["lam"])
    vote_picks = KC.winner_vote(data, fit, cap, cost, CFG["vote_neighbours"])
    const_plane = KC.constant_pick(data, cost, fit)
    oracle_picks = KC.oracle_picks(cost, cap)
    lookup_cost = BAR.scored_cost(data, cap, lookup_picks)
    vote_cost = BAR.scored_cost(data, cap, vote_picks)
    const_cost = BAR.scored_cost(data, cap, np.full(len(cap), const_plane, dtype=np.int64))
    oracle_cost = BAR.scored_cost(data, cap, oracle_picks)

    arms = classifier_arms(ctx, mesh, data, fit, cap)
    worst = max(arms, key=lambda a: pooled(a["cost"], sah_cap))
    worst_cost = worst["cost"]

    panel = BAR.panel_on(mesh, cap)
    row = BAR.bar_row(mesh, lookup_cost, data, cap, panel)

    dirs = np.asarray(data.direction_id)[cap]
    draws = K.split_bootstrap_draws(len(np.unique(dirs)), int(ctx.p["resamples"]), int(CFG["bootstrap_seed"]))
    level = float(CFG["ci_level"])
    interleaved = interleaved_arm(data, ctx.p["grid"])
    lookup_ci = K.ratio_ci(lookup_cost, sah_cap, dirs, draws, level)
    head = K.ratio_ci(lookup_cost, worst_cost, dirs, draws, level)
    clf_ci = K.ratio_ci(worst_cost, sah_cap, dirs, draws, level)

    member_pooled = {m: pooled(v, sah_cap) for m, v in panel.items()}
    lookup_pooled = pooled(lookup_cost, sah_cap)
    rank = 1 + sum(1 for v in member_pooled.values() if v < lookup_pooled)
    fit_count = len(fit)

    rec: Dict[str, Any] = {
        "mesh": mesh, "k": tuned["k"], "beta": tuned["beta"], "lam": tuned["lam"],
        **{k_: row[k_] for k_ in ("ratio_vs_sah", "ci_upper", "panel_beaten", "panel_members",
                                  "panel_beaten_fraction", "best_member", "ratio_vs_best_member")},
        "ci_lower": float(lookup_ci[1]),
        "cap_views": int(len(cap)), "cap_directions": int(len(np.unique(dirs))),
        "interleaved": interleaved,
        "best_constant_plane": const_plane, "best_constant_ratio": pooled(const_cost, sah_cap),
        "oracle_ratio": pooled(oracle_cost, sah_cap),
        "vote_ratio": pooled(vote_cost, sah_cap),
        "classifier_worst_seed": worst["seed"],
        "classifier_ratio_worst": pooled(worst_cost, sah_cap),
        "classifier_ci": [float(x) for x in clf_ci],
        "classifier_seed_ratios": {str(a["seed"]): pooled(a["cost"], sah_cap) for a in arms},
        "lookup_vs_classifier": [float(x) for x in head],
        "member_ratios": {m: v for m, v in member_pooled.items()},
        "rank_among_panel_plus_lookup": f"{rank} of {len(member_pooled) + 1}",
        "per_shell": {"lookup": per_shell(lookup_cost, sah_cap, shell_cap),
                      "vote": per_shell(vote_cost, sah_cap, shell_cap),
                      "classifier_worst": per_shell(worst_cost, sah_cap, shell_cap),
                      "constant": per_shell(const_cost, sah_cap, shell_cap)},
        "not_charged": {"fit_views": fit_count, "stored_cost_bytes": int(fit_count * cost.shape[1] * 8),
                        "tree_rebuilds": 0, "inference": "not timed; the lookup reads stored counted costs",
                        "classifier_training": "not charged here; trained by idea 51's trainer, not timed"},
    }
    arrays = {"lookup_cost": lookup_cost, "vote_cost": vote_cost, "const_cost": const_cost,
              "oracle_cost": oracle_cost, "classifier_worst_cost": worst_cost, "sah_cap": sah_cap,
              "cap_direction": dirs, "cap_shell": shell_cap, "lookup_picks": lookup_picks}
    return rec, arrays


# -- stages --------------------------------------------------------------------------------------

def tune_stage() -> Stage:
    def fn(ctx: Context):
        empty, bad = pin_problems()
        if bad:
            raise fc.StepFailed("; ".join(bad))
        if empty:
            raise Incomplete("; ".join(empty))
        tuned: Dict[str, Any] = {}
        skipped: List[Dict[str, Any]] = []
        previous: Optional[Dict[str, Any]] = None
        for mesh in ordered_meshes(list(ctx.p["mesh_names"])):
            check_free_space(ctx.stage_dir, mesh)
            triangles = CFG["triangles"][mesh]
            projected = projected_seconds(previous, triangles)
            if projected is not None and projected > MAX_PROJECTED_SECONDS:
                skipped.append(skip_record(mesh, triangles, projected, previous))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            t0 = time.time()
            data = BAR.load_mesh(mesh)
            choice = KC.tune(data, data.cost, ctx.p["grid"])
            seconds = time.time() - t0
            tuned[mesh] = {"k": choice["k"], "beta": choice["beta"], "lam": choice["lam"],
                           "inner_pooled": choice["inner_pooled"], "grid_size": choice["grid_size"],
                           "tune_table": choice["table"], "triangles": triangles, "seconds": round(seconds, 1),
                           "dataset": str(data.dataset_path), "views": int(len(data.sah))}
            previous = {"mesh": mesh, "triangles": triangles, "seconds": seconds}
            print(f"  {mesh}: k={choice['k']} beta={choice['beta']} lam={choice['lam']}", flush=True)
        (ctx.stage_dir / "tuned.json").write_text(json.dumps(tuned, indent=1, default=str), encoding="utf-8")
        (ctx.stage_dir / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
        ctx.metrics["meshes_tuned"] = float(len(tuned))
        return {"tuned": tuned, "tune_skipped": skipped}
    return Stage("tune", fn, "per mesh, cheapest first: disk stop, time projection, k, beta, lam on the inner cap")


def score_stage() -> Stage:
    def fn(ctx: Context):
        scores: Dict[str, Dict[str, Any]] = {}
        skipped: List[Dict[str, Any]] = []
        previous: Optional[Dict[str, Any]] = None
        tuned = ctx.out["tuned"]
        for mesh in ordered_meshes(list(tuned.keys())):
            check_free_space(ctx.stage_dir, mesh)
            triangles = CFG["triangles"][mesh]
            projected = projected_seconds(previous, triangles)
            if projected is not None and projected > MAX_PROJECTED_SECONDS:
                skipped.append(skip_record(mesh, triangles, projected, previous))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            rec, arrays = score_mesh(ctx, mesh, tuned[mesh])
            seconds = time.time() - t0
            np.savez(folder / "arrays.npz", **arrays)
            rec["seconds"] = round(seconds, 1)
            scores[mesh] = rec
            previous = {"mesh": mesh, "triangles": triangles, "seconds": seconds}
            print(f"  {mesh}: ratio {_fmt(rec['ratio_vs_sah'])}, ci upper {_fmt(rec['ci_upper'])}", flush=True)
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        (ctx.stage_dir / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
        for mesh, rec in scores.items():
            ctx.metrics[f"ratio_vs_sah_{mesh}"] = float(rec["ratio_vs_sah"])
        return {"scores": scores, "score_skipped": skipped}
    return Stage("score", fn, "per mesh, cheapest first: lookup, vote, classifier (3 seeds), constant, oracle, panel")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores: Dict[str, Dict[str, Any]] = ctx.out["scores"]
        rows = [{"unit": mesh, **{c.metric: rec[c.metric] for c in GATE_SPEC.criteria}} for mesh, rec in scores.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        skipped = list(ctx.out.get("tune_skipped", [])) + list(ctx.out.get("score_skipped", []))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "## Gate (per mesh; the gated arm is deterministic, one row per mesh)", "",
                 "| mesh | k | beta | lam | pooled ratio vs SAH | CI lower | CI upper | panel beaten | gate |",
                 "|---|---:|---|---:|---:|---:|---:|---|---|"]
        for mesh, rec in scores.items():
            ok = "pass" if GATE_SPEC.unit_passes({"unit": mesh, **{c.metric: rec[c.metric] for c in GATE_SPEC.criteria}}) else "fail"
            lines.append(f"| {mesh} | {rec['k']} | {rec['beta']} | {rec['lam']} | {_fmt(rec['ratio_vs_sah'])} | "
                         f"{_fmt(rec['ci_lower'])} | {_fmt(rec['ci_upper'])} | "
                         f"{rec['panel_beaten']} of {rec['panel_members']} | {ok} |")
        lines += ["", "## Reported, never gated (cap holdout, same views and rays)", "",
                  "| mesh | best constant | oracle | winner vote (5) | classifier, worst of 3 seeds | "
                  "classifier CI | lookup vs classifier | lookup vs classifier CI | best panel member | "
                  "ratio vs best member | rank among panel + lookup |",
                  "|---|---:|---:|---:|---:|---|---:|---|---|---:|---|"]
        for mesh, rec in scores.items():
            ci = rec["classifier_ci"]
            hd = rec["lookup_vs_classifier"]
            lines.append(f"| {mesh} | {_fmt(rec['best_constant_ratio'])} | {_fmt(rec['oracle_ratio'])} | "
                         f"{_fmt(rec['vote_ratio'])} | {_fmt(rec['classifier_ratio_worst'])} (seed "
                         f"{rec['classifier_worst_seed']}) | [{_fmt(ci[1])}, {_fmt(ci[2])}] | {_fmt(hd[0])} | "
                         f"[{_fmt(hd[1])}, {_fmt(hd[2])}] | {rec['best_member'] or 'none'} | "
                         f"{_fmt(rec['ratio_vs_best_member'])} | {rec['rank_among_panel_plus_lookup']} |")
        lines += ["", "## Per-shell ratios (pooled cost / pooled SAH, cap holdout)", "",
                  "| mesh | arm | shell 0 | shell 1 | shells 2 to 5 (each) |", "|---|---|---|---|---|"]
        for mesh, rec in scores.items():
            for arm, shells in rec["per_shell"].items():
                cells = [_fmt(shells.get(s, float("nan"))) for s in ("0", "1")]
                rest = ", ".join(f"{s}: {_fmt(v)}" for s, v in shells.items() if s not in ("0", "1"))
                lines.append(f"| {mesh} | {arm} | {cells[0]} | {cells[1]} | {rest} |")
        lines += ["", "## Interleaved (reported, never gated; tuned and fitted on interleaved training rows)", "",
                  "| mesh | k | beta | lam | train views | held-out views | lookup ratio vs SAH | best constant | constant ratio |",
                  "|---|---:|---|---:|---:|---:|---:|---:|---:|"]
        for mesh, rec in scores.items():
            il = rec["interleaved"]
            lines.append(f"| {mesh} | {il['k']} | {il['beta']} | {il['lam']} | {il['train_views']} | {il['held_views']} | "
                         f"{_fmt(il['ratio_vs_sah'])} | plane {il['best_constant_plane']} | {_fmt(il['best_constant_ratio'])} |")
        lines += ["", "## Not charged", "", "| mesh | fit views | stored cost bytes | tree rebuilds | inference |",
                  "|---|---:|---:|---:|---|"]
        for mesh, rec in scores.items():
            nc = rec["not_charged"]
            lines.append(f"| {mesh} | {nc['fit_views']} | {nc['stored_cost_bytes']} | {nc['tree_rebuilds']} | "
                         f"{nc['inference']} |")
        lines += ["", "## Chosen settings (inner-cap tuning, 15 % of training directions)", ""]
        for mesh, t in ctx.out["tuned"].items():
            lines.append(f"- {mesh}: k={t['k']}, beta={t['beta']}, lam={t['lam']} (inner-cap pooled {_fmt(t['inner_pooled'])}, "
                         f"{t['grid_size']} settings tried)")
        lines += ["", "## Skipped meshes", ""]
        lines += ([f"- {s['mesh']}: {s['reason']}" for s in skipped] or ["- none"])
        lines += ["", "## What this does not say", "",
                  "- Counted cost only. Nothing is timed; wall-clock seconds in the stage outputs only drive the skip rule.",
                  "- Sponza views are exterior only. Panel comparison is on jitter 0.",
                  "- The idea 57 replay metric is not reproduced.",
                  "- Idea 15's nearest-anchor numbers are local-perturbation results; they are not this lookup.",
                  "- The classifier arm is reported from costVector on the cap views (worst seed), not from ONNX scoring.",
                  "- Quick runs measure the three cheapest meshes and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(grid=CFG["grid"], seeds=CFG["seeds"], epochs=CFG["epochs"], classifier=CFG["classifier"],
                    train=CFG["train"], vote_neighbours=CFG["vote_neighbours"], ci_level=CFG["ci_level"],
                    bootstrap_seed=CFG["bootstrap_seed"], config=CFG),
        full=dict(mesh_names=list(MESHES), expected_units=int(CFG["min_meshes"]),
                  resamples=int(CFG["bootstrap_resamples"])),
        # Quick: the three cheapest meshes, fewer epochs and resamples. It proves the wiring and is never a verdict.
        quick=dict(mesh_names=ordered_meshes(list(MESHES))[:int(CFG["quick_meshes"])],
                   expected_units=int(CFG["quick_meshes"]), epochs=int(CFG["quick"]["epochs"]),
                   resamples=int(CFG["quick"]["resamples"])),
    ),
    stages=[tune_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
