"""
Idea 62 - CONFIRMATION of idea 56 on ray grids no label was computed on. Declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_passing_ideas_confirmations.md

Idea 56 passed its gate on the proxy Ct * boxTests + Ci * triTests: on its unseen-direction test split
(cap_holdout) the classifier's trees cost 0.9946-0.9977 x SAH and beat the best constant cell. But every
arm was scored on the label grid (jitter 0), the grid the training labels were chosen on, and the gain is
smaller than the per-view label regret under re-jitter (passing-ideas review 2026-11-07, issue 56-1). This
flow counts the same trees on four other grids of the same views and gates on those. It trains nothing:
idea 56's graphs, picks, splits and constant cell are read from its full run, and the graphs are run again
to prove the picks are theirs (idea 58's inputs and inference stages, adapted; idea 58 is untouched).

    inputs     idea 56's full PASS (integrity-checked), its dataset, gate views, constant cell and graphs
    inference  each graph's picks on the gate views, which must equal idea 56's picks.json
    score      rjr_scorer per seed: classifier / SAH / constant tree per view, counted on jitter 0 (must
               reproduce idea 56's arms.json) and on jitter seeds 1-4 (the gate's grids)
    summary    pooled cost per arm over the gate's grids, idea 56's direction-bootstrap CI, the GateSpec

Gate declared 2026-11-07 before any code or run (owner_decisions.md, 'Round 7 confirmation-idea gates'
item 4): idea 56's thresholds and quantifier, only the rays change.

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
# Last on the path: that folder has a run_flow.py of its own, which must never shadow this one.
if str(_playground / "51_cost_model_distillation" / "scripts") not in sys.path:
    sys.path.append(str(_playground / "51_cost_model_distillation" / "scripts"))

import flow_common as fc  # type: ignore # noqa: E402
import integrity  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rank_candidates as R  # type: ignore # noqa: E402  (idea 51's pick functions, pinned below)
import rejitter_core as J  # noqa: E402
import stages as S  # type: ignore # noqa: E402
from dataset_preprocessor import NormalizationStats, encode_pose_direction_logdist_rot6d, read_dataset  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "rejitter.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
IDEA56 = _playground / CFG["idea56"]
OUT56 = fc.OUTPUT / CFG["idea56"] / "full"
SPLIT: str = CFG["gate_split"]
SCORER = "rjr_scorer.exe"
SCORER_OWNER = "passing-ideas-review (playground/62_classifier_rejittered_rays/cpp; cmake --build build --target rjr_scorer)"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # the repository's frozen cost weights, as idea 56 required
JITTERS: List[int] = [int(CFG["label_jitter"])] + [int(j) for j in CFG["gate_jitters"]]

GATE = ("for every seed of idea 56's cap_holdout split, on ray grids with jitter seeds 1-4 pooled: pooled classifier "
        "cost / pooled SAH cost < 1, the upper bound of its 95 % bootstrap CI < 1, and the upper bound of the same CI on "
        "pooled classifier / pooled best-constant cost < 1")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_sah", "<", CFG["gate_max_ratio"]),
              Criterion("ratio_vs_sah_ci_upper", "<", CFG["gate_max_ci_upper"]),
              Criterion("ratio_vs_constant_ci_upper", "<", CFG["gate_max_vs_constant_ci_upper"])),
    quantifier_phrase="for every seed of idea 56's cap_holdout split",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # idea 56's rejected pick is the SAH tree, and the constant cell is a pick it can make
    baseline="the SAH tree and idea 56's best constant cell, counted by rjr_scorer on the same views and grids",
    notes="pooled counted proxy (Ct 1, Ci 1.2) over idea 56's cap_holdout views, each view summed over jitter seeds 1-4; "
          "CI: idea 56's percentile bootstrap over whole directions, the same draws for every arm; jitter 0 (the label "
          "grid) is counted only to prove the trees are idea 56's; declared 2026-11-07 before any code or run")

DECLARED = ("Gate declared 2026-11-07 under owner round 7 (owner_decisions.md, 'Round 7 confirmation-idea gates' "
            "item 4), before any code or run")

# What this flow runs of other ideas. import_scan does not follow another idea's folder, so nothing else ties a
# verdict here to these bytes. A change there refuses the run until this table is updated, which changes this
# file's hash and so stales the verdict. Idea 56 pins the same rank_candidates.py.
PINS = {"playground/56_classifier_vs_sah/scripts/classifier_core.py": "1a6034337ab47667a3757a9244d29889dcb44f7242671c8426b5e8f48e40edd9",
        "playground/51_cost_model_distillation/scripts/rank_candidates.py": "b8943376de5477caeabf018d3302e6c566dc73656afafcc12343ddf18b1be783"}
# Read, not pinned: a new run of idea 56 re-runs this flow through Params.
WATCHED = ("playground/56_classifier_vs_sah/configs/classifier.json",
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
        problems.append(f"its gate split is {cfg56.get('gate_split')!r}, this idea scores {SPLIT!r}")
    for key in ("ci_level", "bootstrap_seed"):
        if cfg56.get(key) != CFG[key]:
            problems.append(f"its {key} is {cfg56.get(key)!r}, this idea's is {CFG[key]!r}: the CI would not be idea 56's")
    for key in ("gate_max_ratio", "gate_max_ci_upper", "gate_max_vs_constant_ci_upper"):
        if key in cfg56 and cfg56[key] != CFG[key]:
            problems.append(f"its {key} is {cfg56[key]!r}, this idea's is {CFG[key]!r}: the gate would not be idea 56's")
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
            raise Incomplete(f"idea 56 has no full run at {OUT56.relative_to(fc.REPO).as_posix()}; there is no PASS to confirm")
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
            raise fc.StepFailed(f"idea 56 trained {sorted(outs['train']['models'])}; this idea scores seeds {CFG['seeds']} of {SPLIT}")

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
        count = int(ctx.p["views"])
        views = heldout if count >= len(heldout) else [heldout[int(i * len(heldout) / count)] for i in range(count)]
        if ctx.mode == "full" and views != heldout:
            raise fc.StepFailed(f"a full run scores every gate view: {len(views)} of {len(heldout)}")
        position = {v: i for i, v in enumerate(heldout)}
        picks56 = _json(Path(outs["picks"]["picks"]))
        chosen = {str(seed): [int(picks56[unit_name(seed)][position[v]]) for v in views] for seed in CFG["seeds"]}
        arms56 = _json(Path(outs["score"]["arms"]))
        try:
            for seed in CFG["seeds"]:
                J.reference_costs(arms56, SPLIT, seed, views)
        except KeyError as exc:
            raise fc.StepFailed(f"idea 56's arms.json has no measured cost for {exc}: the trees could not be checked")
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
        return {"picks": picks, "prediction_provenance": provenance}
    return Stage("inference", fn, "idea 56's graphs on the gate views; their picks must equal idea 56's")


def score() -> Stage:
    """rjr_scorer per seed on the label grid and the gate's grids. Refused unless the rows are the ones asked for,
    every count is the labeler scorer's, and the label grid reproduces idea 56's measured costs."""
    def fn(ctx: Context):
        exe = S.require_binary(SCORER, SCORER_OWNER)
        arms56 = _json(Path(ctx.out["arms56"]))
        scored = {}
        for seed in CFG["seeds"]:
            rows = J.arms_rows(ctx.out["views"], ctx.out["picks"][str(seed)], ctx.out["constant"])
            arms = ctx.stage_dir / f"arms_seed{seed}.csv"
            J.write_arms_csv(arms, rows)
            out = ctx.stage_dir / f"scorer_seed{seed}.csv"
            fc.run([exe, "--dataset", ctx.out["dataset"], "--arms", arms, "--out", out,
                    "--jitter-seeds", ",".join(str(j) for j in JITTERS)], cwd=fc.REPO, log=ctx.stage_dir / f"scorer_seed{seed}.log")
            header, got = J.read_scorer_csv(out)
            problems = J.scorer_problems(header, got, rows, JITTERS)
            problems += J.label_grid_problems(got, J.reference_costs(arms56, SPLIT, seed, ctx.out["views"]),
                                              float(CFG["proxy_parity_max_rel_error"]))
            if problems:
                raise fc.StepFailed(f"seed {seed}: {len(problems)} problem(s) in the counts, e.g. {problems[:3]}")
            scored[str(seed)] = str(out)
        return {"scored": scored}
    return Stage("score", fn, "rjr_scorer per seed: label grid (must reproduce idea 56) and jitter seeds 1-4")


def summary() -> Stage:
    def fn(ctx: Context):
        seeds, views = list(CFG["seeds"]), ctx.out["views"]
        gate_jitters = [int(j) for j in CFG["gate_jitters"]]
        draws = J.bootstrap_draws(views, ctx.out["directions"], int(ctx.p["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
        measured = {}
        for seed in seeds:
            _, rows = J.read_scorer_csv(Path(ctx.out["scored"][str(seed)]))
            measured[str(seed)] = J.measure_seed(rows, views, ctx.out["directions"], gate_jitters, draws=draws,
                                                 level=float(CFG["ci_level"]))
        result = GATE_SPEC.evaluate(J.gate_rows(measured, seeds), expected=len(seeds))
        notes, table = [], []
        for seed in seeds:
            m = measured[str(seed)]
            ctx.metrics[f"rejitter_vs_sah_seed{seed}"] = round(m["vs_sah"][0], 5)
            ctx.metrics[f"rejitter_vs_sah_ci_upper_seed{seed}"] = round(m["vs_sah"][2], 5)
            ctx.metrics[f"rejitter_vs_constant_seed{seed}"] = round(m["vs_constant"][0], 5)
            ctx.metrics[f"rejitter_vs_constant_ci_upper_seed{seed}"] = round(m["vs_constant"][2], 5)
            ctx.metrics[f"label_grid_vs_sah_seed{seed}"] = round(m["label_vs_sah"], 5)
            notes.append(f"{seed} {m['vs_sah'][0]:.5f}")
            table.append(f"| {seed} | {_ci_text(m['vs_sah'])} | {_ci_text(m['vs_constant'])} | {_ci_text(m['constant_vs_sah'])} | "
                         f"{m['label_vs_sah']:.5f} | {ctx.out['proxy56'].get(str(seed), float('nan')):.5f} | "
                         + " / ".join(f"{m['vs_sah_per_grid'][j]:.5f}" for j in gate_jitters)
                         + f" | {m['rejected_picks']} | {'no' if str(seed) in result.failing_units else 'yes'} |")
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ",
                 f"views: {len(views)} of idea 56's {SPLIT} over {ctx.out['directions']} directions; seeds {seeds}; "
                 f"constant cell {ctx.out['constant']}  ",
                 f"grids: jitter seeds {gate_jitters} pooled (gated); jitter 0 is idea 56's label grid (reported)  ",
                 f"CI: idea 56's percentile bootstrap over whole directions, {ctx.p['bootstrap_resamples']} resamples, seed "
                 f"{CFG['bootstrap_seed']}, the same draws for every seed and arm  ",
                 f"gate: {GATE}  ", f"{DECLARED}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | constant / SAH [95 % CI] | "
                 "classifier / SAH, label grid (these trees) | idea 56's verdict | classifier / SAH per grid | rejected picks | passes |",
                 "|---:|---:|---:|---:|---:|---:|---:|---:|---|", *table, "",
                 "The label-grid column is recomputed from the very trees counted here; the flow refused to go on unless every "
                 "tree's label-grid cost matched idea 56's arms.json, so it equals idea 56's number up to rounding.", "",
                 "## What this does not show", "",
                 "- **The proxy, not time.** Idea 58 already timed these trees and found no wall-clock gain.",
                 "- **One mesh, one region, idea 56's models.** The directions are the ones idea 56 held out, next to idea 51's.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                               note=f"re-jittered classifier / SAH: {'; '.join(notes)}. {DECLARED}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and what this flow reads are parameters, so that editing either re-runs the flow.
        common=dict(seeds=list(CFG["seeds"]), config=json.loads(CONFIG.read_text(encoding="utf-8")), watched_sha256=watched_sha256()),
        # Every one of idea 56's 972 gate views; idea 56's 10000 resamples.
        full=dict(views=int(CFG["expected_gate_views"]), bootstrap_resamples=int(CFG["bootstrap_resamples"])),
        quick=dict(views=12, bootstrap_resamples=200),
    ),
    stages=[inputs(), inference(), score(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
