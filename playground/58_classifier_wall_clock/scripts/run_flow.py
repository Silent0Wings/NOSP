"""
Idea 58 - does idea 56's proxy gain show up in wall-clock traversal time? Declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_classifier_wall_clock.md

Idea 56 passed its gate on the proxy Ct * boxTests + Ci * triTests: on its unseen-direction test split
(cap_holdout) the classifier's trees cost 0.9946-0.9977 x SAH and beat the best constant cell. This flow
times the same trees on the same views and rays with the cost-basis audit's uncounted kernel, and gates
the wall clock. It trains nothing: idea 56's trained graphs, picks, splits and constant cell are read from
its full run, and the graphs are run again to prove the picks are theirs.

    inputs     idea 56's full PASS (integrity-checked), its dataset, gate views, constant cell and graphs
    inference  each graph's picks on the gate views, which must equal idea 56's picks.json
    timing     preflight on AC, then cwc_arm_timer per seed: classifier / SAH / constant tree per view,
               20 warm-up + 50 timed passes, median, arms rotating per view; the counted proxy of every
               timed tree must reproduce idea 56's arms.json. Inference time per pick, reported only.
    summary    pooled wall clock per arm, idea 56's direction-bootstrap CI, the GateSpec decision

The owner declared the gate, the timing and the outcomes on 2026-11-06 before any code or run
(owner_decisions.md, 'Owner decisions, round 2' items 1-2 and 'round 4' item 3).

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Last on the path: those folders have a run_flow.py of their own, which must never shadow this one.
for _other in ("51_cost_model_distillation", "55_speed_quality_pareto_policy"):
    if str(_playground / _other / "scripts") not in sys.path:
        sys.path.append(str(_playground / _other / "scripts"))

import flow_common as fc  # type: ignore # noqa: E402
import integrity  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import quiet_timing as Q  # type: ignore # noqa: E402  (idea 55's preflight wrapper, pinned below)
import rank_candidates as R  # type: ignore # noqa: E402  (idea 51's pick functions, pinned below)
import stages as S  # type: ignore # noqa: E402
import wallclock_core as W  # noqa: E402
from dataset_preprocessor import NormalizationStats, encode_pose_direction_logdist_rot6d, read_dataset  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "wall_clock.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
IDEA56 = _playground / CFG["idea56"]
OUT56 = fc.OUTPUT / CFG["idea56"] / "full"
SPLIT: str = CFG["gate_split"]
TIMER = "cwc_arm_timer.exe"
TIMER_OWNER = "classifier-wall-clock-idea (playground/58_classifier_wall_clock/cpp; cmake --build build --target cwc_arm_timer)"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # the repository's frozen cost weights, as idea 56 required

# Verbatim, owner_decisions.md 'Owner decisions, round 2 (2026-11-06)' item 1.
GATE = ("idea 56's classifier, on every seed of idea 56's unseen-direction test split: pooled wall-clock classifier / "
        "pooled wall-clock SAH < 1, the upper bound of its 95 % CI < 1, and the upper bound of the same CI on pooled "
        "classifier / pooled best-constant-tree wall clock < 1.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_sah", "<", CFG["gate_max_ratio"]),
              Criterion("ratio_vs_sah_ci_upper", "<", CFG["gate_max_ci_upper"]),
              Criterion("ratio_vs_constant_ci_upper", "<", CFG["gate_max_vs_constant_ci_upper"])),
    quantifier_phrase="on every seed of idea 56's unseen-direction test split",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # idea 56's rejected pick is the SAH tree, and the constant cell is a pick it can make
    baseline="the SAH tree and idea 56's best constant cell, timed by cwc_arm_timer on the same views and rays, "
             "alternating with the classifier's tree per view",
    notes="pooled median wall-clock traversal (cost-basis audit kernel, uncounted, single thread, 20 warm-up + 50 timed "
          "passes per view and arm) over idea 56's cap_holdout views; CI: idea 56's percentile bootstrap over whole "
          "directions, paired across arms; inference time reported, not gated; declared by the owner 2026-11-06 before "
          "any code or run")

DECLARED = ("Gate, timing and outcomes declared by the owner on 2026-11-06 (owner_decisions.md, 'Owner decisions, "
            "round 2' items 1-2 and 'round 4' item 3), before any code or run")
OUTCOMES = {"PASS": "Owner's outcome for PASS: a new idea, gate declared first, measures the classifier inside the "
                    "runtime path including inference.",
            "FAIL": "Owner's outcome for FAIL: the classifier line closes; idea 56 stays a proxy-only PASS."}

# What this flow runs of other ideas. import_scan does not follow another idea's folder, so nothing else ties a
# verdict here to these bytes. A change there refuses the run until this table is updated, which changes this
# file's hash and so stales the verdict. Idea 56 pins the same rank_candidates.py.
PINS = {"playground/56_classifier_vs_sah/scripts/classifier_core.py": "1a6034337ab47667a3757a9244d29889dcb44f7242671c8426b5e8f48e40edd9",
        "playground/51_cost_model_distillation/scripts/rank_candidates.py": "b8943376de5477caeabf018d3302e6c566dc73656afafcc12343ddf18b1be783",
        "playground/55_speed_quality_pareto_policy/scripts/quiet_timing.py": "c91c7f66781c48c7145d590fe464d896120ba41a67b8fcd985347c2312cc74ae"}
# Read, not pinned: a new run of idea 56 or a preflight change re-runs this flow through Params.
WATCHED = ("tools/bench/preflight.py", "playground/56_classifier_vs_sah/configs/classifier.json",
           "playground/_output/56_classifier_vs_sah/full/state.json", "playground/_output/56_classifier_vs_sah/full/verdict.json",
           "playground/_output/56_classifier_vs_sah/full/04_picks/picks.json",
           "playground/_output/56_classifier_vs_sah/full/05_score/arms.json")


def _sha(path: Path) -> str:
    # Over LF bytes: a Windows CI checkout (core.autocrlf) gives the same files CRLF endings.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() if path.is_file() else "missing"


def pin_problems() -> List[str]:
    return [rel for rel, sha in PINS.items() if _sha(fc.REPO / rel) != sha]


def watched_sha256() -> Dict[str, str]:
    return {rel: _sha(fc.REPO / rel) for rel in WATCHED}


# -- helpers ------------------------------------------------------------------------------

def _json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def unit_name(seed: object) -> str:
    return f"{SPLIT}/{seed}"


def _ci_text(ci: Sequence[float]) -> str:
    return f"{ci[0]:.5f} [{ci[1]:.5f}, {ci[2]:.5f}]"


def _encoded(ctx: Context) -> np.ndarray:
    _, records = read_dataset(Path(ctx.out["dataset"]))
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
        raise fc.StepFailed("the dataset's view ids are not its row numbers; the picks would go to the wrong views")
    return encode_pose_direction_logdist_rot6d(records, NormalizationStats.load(Path(ctx.out["stats"])))


def _require_onnxruntime() -> None:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        raise Incomplete("onnxruntime is not installed in the flow interpreter; idea 56's graphs cannot be run "
                         "(rule 9: no stand-in picks)")


def idea56_problems(verdict: Mapping[str, Any], cfg56: Mapping[str, Any]) -> List[str]:
    """Reasons idea 56's full run is not the PASS this idea tests, or was not decided as this idea assumes."""
    problems = []
    if verdict.get("verdict") != "PASS" or verdict.get("mode") != "full":
        problems.append(f"its full verdict is {verdict.get('verdict')!r} in mode {verdict.get('mode')!r}, not a full PASS")
    if cfg56.get("gate_split") != SPLIT:
        problems.append(f"its gate split is {cfg56.get('gate_split')!r}, this idea times {SPLIT!r}")
    for key in ("ci_level", "bootstrap_seed"):
        if cfg56.get(key) != CFG[key]:
            problems.append(f"its {key} is {cfg56.get(key)!r}, this idea's is {CFG[key]!r}: the CI would not be idea 56's")
    return problems


# -- stages ---------------------------------------------------------------------------------

def inputs() -> Stage:
    """Idea 56's full run as it is on disk. Nothing is retrained and nothing is chosen here."""
    def fn(ctx: Context):
        if ctx.dataset_override is not None:
            raise fc.StepFailed("--dataset is not supported: the dataset is idea 56's")
        changed = pin_problems()
        if changed:
            raise fc.StepFailed(f"{changed} no longer match PINS: this would not be the code idea 56 and this idea were built on")
        if not (OUT56 / "verdict.json").is_file() or not (OUT56 / "state.json").is_file():
            raise Incomplete(f"idea 56 has no full run at {OUT56.relative_to(fc.REPO).as_posix()}; there is no proxy gain to time")
        verdict, cfg56 = _json(OUT56 / "verdict.json"), _json(IDEA56 / "configs" / "classifier.json")
        problems = idea56_problems(verdict, cfg56)
        legit = integrity.check_verdict_is_legitimate(IDEA56)
        if legit.status not in ("OK", "REVIEW"):
            problems.append(f"integrity says its verdict is {legit.status}: {legit.reason}")
        if problems:
            raise fc.StepFailed("idea 56: " + "; ".join(problems))
        outs = {name: rec["outputs"] for name, rec in _json(OUT56 / "state.json")["stages"].items()}
        split = outs["prepare"]["splits"][SPLIT]
        models = {seed: outs["train"]["models"][unit_name(seed)] for seed in CFG["seeds"] if unit_name(seed) in outs["train"]["models"]}
        if sorted(models) != sorted(CFG["seeds"]) or len([u for u in outs["train"]["models"] if u.startswith(f"{SPLIT}/")]) != len(CFG["seeds"]):
            raise fc.StepFailed(f"idea 56 trained {sorted(outs['train']['models'])}; this idea times seeds {CFG['seeds']} of {SPLIT}")

        dataset = Path(outs["dataset"]["dataset"])
        ledger = [b for b in verdict["provenance"]["binaries"] if b.get("kind") == "dataset"]
        if not dataset.is_file() or [b["sha256"] for b in ledger] != [fc.sha256_file(dataset)]:
            raise fc.StepFailed(f"{dataset} is not the dataset idea 56's verdict recorded")
        ds = fc.ensure_dataset(dataset, views=0, radius_scales=None, rays=0, seed=0, existing=dataset, log_dir=ctx.stage_dir)
        prov = _json(Path(str(ds) + ".provenance.json"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}, not {EXPECTED_CT}, {EXPECTED_CI}")
        ds_sha = fc.sha256_file(ds)
        recorded = {Path(p["onnx"]).resolve(): p["model_sha256"] for p in verdict["provenance"].get("predictions", [])}
        for seed, graph in models.items():
            path = Path(graph).resolve()
            if recorded.get(path) != fc.sha256_file(path) or po.train_dataset_sha(path) != ds_sha:
                raise fc.StepFailed(f"{graph} is not the graph idea 56's verdict scored on {ds.name}")

        heldout = [int(v) for v in split["heldout"]]
        if ctx.mode == "full" and len(heldout) != int(CFG["expected_gate_views"]):
            raise fc.StepFailed(f"idea 56's {SPLIT} has {len(heldout)} views, its verdict reported {CFG['expected_gate_views']}")
        views = W.spread(heldout, int(ctx.p["views"]))
        if ctx.mode == "full" and views != heldout:
            raise fc.StepFailed(f"a full run times every gate view: {len(views)} of {len(heldout)}")
        position = {v: i for i, v in enumerate(heldout)}
        picks56 = _json(Path(outs["picks"]["picks"]))
        chosen = {str(seed): [int(picks56[unit_name(seed)][position[v]]) for v in views] for seed in CFG["seeds"]}
        arms56 = _json(Path(outs["score"]["arms"]))
        try:
            for seed in CFG["seeds"]:
                W.reference_costs(arms56, SPLIT, seed, views)
        except KeyError as exc:
            raise fc.StepFailed(f"idea 56's arms.json has no measured cost for {exc}: the timed trees could not be checked")
        ctx.metrics["gate_views"] = float(len(views))
        ctx.metrics["directions"] = float(prov["orbit_view_count"])
        ctx.metrics["constant_cell"] = float(split["constant"])
        ctx.metrics["idea56_integrity_ok"] = 1.0 if legit.status == "OK" else 0.0
        proxy56 = {str(s): float(verdict["key_metrics"].get(f"classifier_vs_sah_{SPLIT}_seed{s}", float("nan"))) for s in CFG["seeds"]}
        return {"dataset": str(ds), "views": views, "directions": int(prov["orbit_view_count"]), "constant": int(split["constant"]),
                "stats": split["stats"], "models": {str(s): str(m) for s, m in models.items()}, "picks56": chosen,
                "arms56": outs["score"]["arms"], "proxy56": proxy56}
    return Stage("inputs", fn, "idea 56's full PASS, dataset, gate views, constant cell and graphs, checked; nothing retrained")


def inference() -> Stage:
    """Idea 56's graphs run again on the gate views. Their picks must be idea 56's: only candidate ids leave."""
    def fn(ctx: Context):
        _require_onnxruntime()
        encoded = _encoded(ctx)
        sha = fc.sha256_file(Path(ctx.out["dataset"]))
        views = ctx.out["views"]
        picks: Dict[str, List[int]] = {}
        provenance = []
        for seed in CFG["seeds"]:
            graph = Path(ctx.out["models"][str(seed)])
            classifier = R.open_classifier(graph)
            got = [R.pick_direct(encoded[v], classifier) for v in views]
            if got != ctx.out["picks56"][str(seed)]:
                bad = [v for v, a, b in zip(views, got, ctx.out["picks56"][str(seed)]) if a != b]
                raise fc.StepFailed(f"seed {seed}: the graph picks differently from idea 56 on {len(bad)} views, e.g. {bad[:8]}")
            path = ctx.stage_dir / f"{SPLIT}_seed{seed}_classifier.csv"
            prov = po.write_predictions_csv(path, "root", [R.root_row(v, c) for v, c in zip(views, got)], onnx=graph,
                                            model_sha256=po.sha256_file(graph), train_sha256=sha, eval_sha256=sha)
            provenance.append(prov.__dict__)
            picks[str(seed)] = got
            ctx.metrics[f"classifier_picks_constant_cell_seed{seed}"] = float(sum(c == ctx.out["constant"] for c in got))
        return {"picks": picks, "prediction_provenance": provenance}
    return Stage("inference", fn, "idea 56's graphs on the gate views; their picks must equal idea 56's")


def _timer_command(ctx: Context, arms: Path, out: Path, allow_battery: bool) -> List[Any]:
    exe = S.require_binary(TIMER, TIMER_OWNER)
    t = ctx.p["timing"]
    return [exe, "--dataset", ctx.out["dataset"], "--arms", arms, "--out", out, "--warmup", str(t["warmup"]),
            "--repeats", str(t["repeats"]), "--schedule", t["schedule"], *(["--allow-battery"] if allow_battery else [])]


def _time_seed(ctx: Context, seed: Any, *, allow_battery: bool, tag: str = "") -> Path:
    """One cwc_arm_timer run over every gate view of one seed, refused unless its rows are the ones asked
    for and every timed tree reproduces idea 56's measured proxy."""
    rows = W.arms_rows(ctx.out["views"], ctx.out["picks"][str(seed)], ctx.out["constant"], tuple(CFG["arms"]))
    arms = ctx.stage_dir / f"arms_seed{seed}{tag}.csv"
    W.write_arms_csv(arms, rows)
    out = ctx.stage_dir / f"timer_seed{seed}{tag}.csv"
    proc = fc.run(_timer_command(ctx, arms, out, allow_battery), cwd=fc.REPO, log=ctx.stage_dir / f"timer_seed{seed}{tag}.log",
                  ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{Q.INVALID}: cwc_arm_timer refused to time off AC power. Plug in and re-run: only the timing "
                         f"and what follows it run again. {DECLARED}")
    t = ctx.p["timing"]
    header, got = W.read_timer_csv(out)
    problems = W.timer_problems(header, got, rows, warmup=t["warmup"], repeats=t["repeats"], schedule=t["schedule"],
                                need_ac=not allow_battery)
    problems += W.proxy_problems(got, W.reference_costs(_json(Path(ctx.out["arms56"])), SPLIT, seed, ctx.out["views"]),
                                 float(CFG["proxy_parity_max_rel_error"]))
    if problems:
        raise fc.StepFailed(f"seed {seed}: {len(problems)} problem(s) in the timing, e.g. {problems[:3]}")
    return out


def _time_inference(ctx: Context) -> Dict[str, List[float]]:
    """Per gate view, the median wall time of one pick: idea 51's pick_direct on idea 56's graph, onnxruntime on
    one thread, called from Python. Reported, never gated."""
    _require_onnxruntime()
    encoded, views, cfg = _encoded(ctx), ctx.out["views"], ctx.p["inference"]
    out = {}
    for seed in CFG["seeds"]:
        classifier = R.open_classifier(Path(ctx.out["models"][str(seed)]))
        out[str(seed)] = W.median_call_ns(lambda i: R.pick_direct(encoded[views[i]], classifier), len(views),
                                          warmup=int(cfg["warmup"]), repeats=int(cfg["repeats"]))
    return out


def timing() -> Stage:
    """Refused unless the hardware preflight passes (P3 there is on battery: FAIL), and refused again by the tool
    off AC. Load appearing during the timing voids it. Either way the flow ends INCOMPLETE with no number kept.
    A quick run on a refused machine still drives the tool once, so the wiring is proved; that output is deleted."""
    def fn(ctx: Context):
        check = Q.hardware_check()
        (ctx.stage_dir / "preflight.json").write_text(json.dumps({"valid": check.valid, "reason": check.reason, **check.record},
                                                                 indent=2, default=str), encoding="utf-8")
        if not check.valid:
            ctx.metrics["timing_valid"] = 0.0
            if ctx.mode == "quick":
                for seed in CFG["seeds"]:
                    _time_seed(ctx, seed, allow_battery=True, tag="_wiring_not_kept").unlink(missing_ok=True)
            raise Incomplete(f"{Q.INVALID}: the hardware preflight refused it ({check.reason}). The wall clock decides the "
                             f"gate, so no verdict exists yet. Re-run on a quiet machine on AC: only the timing and what "
                             f"follows it run again. {DECLARED}")
        timers = {str(seed): str(_time_seed(ctx, seed, allow_battery=False)) for seed in CFG["seeds"]}
        inference_ns = _time_inference(ctx)
        after = Q.load_after(check)
        if not after.valid:
            ctx.metrics["timing_valid"] = 0.0
            for path in timers.values():
                Path(path).unlink(missing_ok=True)
            raise Incomplete(f"{Q.INVALID}: load appeared during the timing ({after.reason}). Re-run on a quiet machine: "
                             f"only the timing and what follows it run again. {DECLARED}")
        ctx.metrics["timing_valid"] = 1.0
        inference = ctx.stage_dir / "inference_ns.json"
        inference.write_text(json.dumps(inference_ns), encoding="utf-8")
        record = ctx.stage_dir / "timing.json"
        record.write_text(json.dumps({"preflight": check.record, "load_after": after.record, "timers": timers},
                                     indent=2, default=str), encoding="utf-8")
        return {"timers": timers, "inference_ns": str(inference), "timing": str(record)}
    return Stage("timing", fn, "preflight on AC, then cwc_arm_timer per seed and the inference time; refused off AC or under load")


def _seed_table(measured: Mapping[str, Any], seeds: Sequence[Any], failing: Sequence[str], proxy56: Mapping[str, float]) -> List[str]:
    lines = ["| seed | classifier / SAH, wall clock [95 % CI] | classifier / constant, wall clock [95 % CI] | "
             "constant / SAH, wall clock [95 % CI] | classifier / SAH, proxy (these trees) | idea 56's proxy | rejected picks | passes |",
             "|---:|---:|---:|---:|---:|---:|---:|---|"]
    for s in seeds:
        m = measured[str(s)]
        lines.append(f"| {s} | {_ci_text(m['vs_sah'])} | {_ci_text(m['vs_constant'])} | {_ci_text(m['constant_vs_sah'])} | "
                     f"{m['proxy_vs_sah']:.5f} | {proxy56.get(str(s), float('nan')):.5f} | {m['rejected_picks']} | "
                     f"{'no' if str(s) in failing else 'yes'} |")
    return lines


def _shell_table(measured: Mapping[str, Any], seeds: Sequence[Any]) -> List[str]:
    first = measured[str(seeds[0])]
    shells = [f"shell {s}" for s in first["shells"]]
    lines = ["| | " + " | ".join(shells) + " |", "|---|" + "---:|" * len(shells),
             "| share of pooled SAH time | " + " | ".join(f"{x:.3f}" for x in first["sah_share_per_shell"]) + " |",
             "| constant / SAH (seed " + str(seeds[0]) + "'s timing) | " + " | ".join(f"{x:.4f}" for x in first["constant_per_shell"]) + " |"]
    lines += [f"| classifier seed {s} / SAH | " + " | ".join(f"{x:.4f}" for x in measured[str(s)]["per_shell"]) + " |" for s in seeds]
    return lines


def _inference_lines(measured: Mapping[str, Any], inference_ns: Mapping[str, Sequence[float]], seeds: Sequence[Any]) -> List[str]:
    lines = ["| seed | median per pick (us) | pooled inference / pooled classifier traversal | "
             "(classifier traversal + inference) / SAH traversal |", "|---:|---:|---:|---:|"]
    for s in seeds:
        m, ns = measured[str(s)], np.asarray(inference_ns[str(s)], np.float64)
        infer_ms = float(ns.sum() / 1e6)
        lines.append(f"| {s} | {float(np.median(ns)) / 1e3:.2f} | {infer_ms / m['pooled_ms']['classifier']:.4f} | "
                     f"{(infer_ms + m['pooled_ms']['classifier']) / m['pooled_ms']['sah']:.5f} |")
    return lines


def summary() -> Stage:
    def fn(ctx: Context):
        seeds, views = list(CFG["seeds"]), ctx.out["views"]
        draws = W.bootstrap_draws(views, ctx.out["directions"], int(ctx.p["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
        measured = {}
        for seed in seeds:
            _, rows = W.read_timer_csv(Path(ctx.out["timers"][str(seed)]))
            measured[str(seed)] = W.measure_seed(rows, views, ctx.out["directions"], draws=draws, level=float(CFG["ci_level"]))
        result = GATE_SPEC.evaluate(W.gate_rows(measured, seeds), expected=len(seeds))
        inference_ns = _json(Path(ctx.out["inference_ns"]))
        proxy56 = ctx.out["proxy56"]
        notes = []
        for seed in seeds:
            m = measured[str(seed)]
            ctx.metrics[f"wall_vs_sah_seed{seed}"] = round(m["vs_sah"][0], 5)
            ctx.metrics[f"wall_vs_sah_ci_upper_seed{seed}"] = round(m["vs_sah"][2], 5)
            ctx.metrics[f"wall_vs_constant_seed{seed}"] = round(m["vs_constant"][0], 5)
            ctx.metrics[f"wall_vs_constant_ci_upper_seed{seed}"] = round(m["vs_constant"][2], 5)
            ctx.metrics[f"wall_constant_vs_sah_seed{seed}"] = round(m["constant_vs_sah"][0], 5)
            ctx.metrics[f"proxy_vs_sah_seed{seed}"] = round(m["proxy_vs_sah"], 5)
            ctx.metrics[f"inference_median_us_seed{seed}"] = round(float(np.median(inference_ns[str(seed)])) / 1e3, 3)
            notes.append(f"{seed} {m['vs_sah'][0]:.4f}")
        t = ctx.p["timing"]
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ",
                 f"views: {len(views)} of idea 56's {SPLIT} over {ctx.out['directions']} directions; seeds {seeds}; "
                 f"constant cell {ctx.out['constant']}  ",
                 f"timing: cwc_arm_timer, TraverseRay<false> (uncounted), one thread, {t['warmup']} warm-up + {t['repeats']} "
                 f"timed passes per view and arm, median; schedule `{t['schedule']}`, arm order rotating per view  ",
                 f"CI: idea 56's percentile bootstrap over whole directions, {ctx.p['bootstrap_resamples']} resamples, seed "
                 f"{CFG['bootstrap_seed']}, the same draws for every seed and arm  ",
                 f"gate: {GATE}  ", f"{DECLARED}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 OUTCOMES[result.verdict], "",
                 "## Gated: wall clock on idea 56's unseen-direction test split", "",
                 *_seed_table(measured, seeds, result.failing_units, proxy56), "",
                 "The proxy column is recomputed from the counted pass of the very trees timed here; the flow refused to go on "
                 "unless every tree's proxy matched idea 56's arms.json, so it equals idea 56's number up to rounding.", "",
                 "## Per shell, wall clock against SAH", "", *_shell_table(measured, seeds), "",
                 "## Timing order", "",
                 "Classifier / SAH over the views where the classifier ran first, second and third. A large spread means the "
                 "order, not the tree, moved the time.", "",
                 "| seed | first | second | third |", "|---:|---:|---:|---:|",
                 *[f"| {s} | " + " | ".join(f"{x:.5f}" for x in measured[str(s)]["vs_sah_by_position"]) + " |" for s in seeds], "",
                 "## Inference (reported, not gated)", "",
                 "One pick: idea 51's pick_direct on idea 56's graph, onnxruntime on one thread, called from Python, so the "
                 f"call overhead is in it. {ctx.p['inference']['warmup']} warm-up calls, then the median of "
                 f"{ctx.p['inference']['repeats']} calls per view.", "",
                 *_inference_lines(measured, inference_ns, seeds), "",
                 "## What this does not show", "",
                 "- **Traversal only.** Build time is not charged to any arm, and inference is not charged to the classifier: "
                 "the gate is the owner's traversal-only test.",
                 "- **One mesh, one ray grid per view, one machine.** The CI covers which directions were sampled, not machine "
                 "noise between runs; every arm's time is a median of the same number of passes.",
                 "- **The trees and views are idea 56's.** A pick idea 56 rejected is timed as the SAH tree, as idea 56 scored it.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                               note=f"wall-clock classifier / SAH: {'; '.join(notes)}. {OUTCOMES[result.verdict]} {DECLARED}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and what this flow reads are parameters, so that editing either re-runs the flow.
        common=dict(seeds=list(CFG["seeds"]), config=json.loads(CONFIG.read_text(encoding="utf-8")), watched_sha256=watched_sha256()),
        # Every one of idea 56's 972 gate views, at the owner's 20 + 50 passes; idea 56's 10000 resamples.
        full=dict(views=int(CFG["expected_gate_views"]), timing=dict(CFG["timing"]), inference=dict(CFG["inference"]),
                  bootstrap_resamples=int(CFG["bootstrap_resamples"])),
        quick=dict(views=12, timing=dict(CFG["timing"], warmup=2, repeats=5), inference=dict(warmup=2, repeats=5),
                   bootstrap_resamples=200),
    ),
    stages=[inputs(), inference(), timing(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
