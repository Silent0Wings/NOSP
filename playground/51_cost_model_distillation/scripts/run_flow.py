"""
Idea 51 - cost model distillation, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_cost_model_distillation.md

A small network learns each candidate's measured cost from the .nospds cost vectors, and is used only
to rank the root candidates of a held-out view: of the 153 cells, those measured on a training view.
Its output never leaves rank_candidates.py: what it picks is rebuilt and traced, and only that trace
is reported (rule 9). The arms, per seed x split, all scored by nosp_pred_eval root mode on the same
views and rays:

    surrogate   the cheapest candidate by the surrogate's ranking (the gate's arm)
    classifier  a direct classifier of about the same size (reported: the plan's control)
    constant    the best constant cell on the training views (the gate's eta 0)
    oracle      the view's measured cheapest cell (the gate's eta 1)

    eta_pooled = (sum C_constant - sum C_surrogate) / (sum C_constant - sum C_oracle)

Plan deviation: the plan names nosp_eval to re-measure a pick, but nosp_eval looks the cell up in the
dataset (src/tools/HeadroomEvaluator.cpp, HeadroomEvaluator::LookupCandidateCost). nosp_pred_eval is
the tool that rebuilds and traces, so it scores the arms.

The best constant can cost more than SAH, so eta here can be above 0 for a pick that loses to a
plain SAH tree. nosp_pred_eval traces SAH on every view, so each arm's cost against SAH and the tool's
own SAH-based eta are in the report and the verdict. The gate does not compare against SAH.

The speedup needs a quiet machine. The timing stage runs the hardware preflight itself; if it fails,
or load appears during the timing, the flow ends INCOMPLETE and keeps no number. That stage resumes
on its own: the next run re-does only the timing and the summary.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
  run_measured.bat 51_cost_model_distillation    the recorded run, with NOSP_MEASURED_ENFORCE=1
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import quiet_timing as Q  # noqa: E402
import rank_candidates as R  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_surrogate as T  # noqa: E402
from dataset_preprocessor import (compute_norm_stats, encode_pose_direction_logdist_rot6d, make_splits,  # type: ignore # noqa: E402
                                  read_dataset)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = T.load_config()
SPLITS: Tuple[str, ...] = tuple(CFG["splits"])
ARMS = ("surrogate", "classifier")
BASELINES = ("constant", "oracle")

GATE = ("for every seed x split: pooled eta of the surrogate's measured picks on the held-out views >= 0.5, "
        "and surrogate scoring is at least 100 times faster per candidate than build-and-trace")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("eta_pooled", ">=", CFG["gate_min_eta_pooled"]),
              Criterion("speedup", ">=", CFG["gate_min_speedup"])),
    quantifier_phrase="for every seed x split:",
    min_units=6, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # the best constant cell is one of the candidates the surrogate can pick on every view
    baseline="best constant cell on the training views (eta 0) and the per-view oracle (eta 1); direct classifier reported",
    notes="pooled nosp_pred_eval pred_cost over the held-out views; speedup is a quiet-machine wall time, one thread on each "
          "side; thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
PARITY_TOOL = "x38_family_tree.exe"  # idea 38's all-triangles check: BruteForceIndex has no ray API


def pinned_sha256() -> Dict[str, str]:
    root = _playground.parent
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in Q.PINNED}


# -- helpers --------------------------------------------------------------------------

def unit_name(seed: object, split: str) -> str:
    return f"{split}/{seed}"


def pooled_eta(picks: Mapping[int, float], constant: Mapping[int, float], oracle: Mapping[int, float]) -> float:
    """Best constant = 0, per-view oracle = 1, on the views they share. NaN (which no criterion accepts)
    when the oracle does not beat the constant: there is no range to place the pick in."""
    views = sorted(picks)
    room = sum(constant[v] for v in views) - sum(oracle[v] for v in views)
    if room <= 0.0:
        return float("nan")
    return (sum(constant[v] for v in views) - sum(picks[v] for v in views)) / room


def pooled_ratio(costs: Mapping[int, float], baseline: Mapping[int, float]) -> float:
    views = sorted(costs)
    return sum(costs[v] for v in views) / sum(baseline[v] for v in views)


def column(views: Mapping[str, Mapping[str, float]], key: str) -> Dict[int, float]:
    return {int(v): float(row[key]) for v, row in views.items()}


def _load_dataset(ctx: Context) -> np.ndarray:
    _, records = read_dataset(Path(ctx.out["dataset"]))
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
        raise fc.StepFailed("the dataset's view ids are not its row numbers; the candidates would go to the wrong views")
    return records


def _encoded(records: np.ndarray, stats_path: Path) -> np.ndarray:
    from dataset_preprocessor import NormalizationStats  # type: ignore

    return encode_pose_direction_logdist_rot6d(records, NormalizationStats.load(stats_path))


def _require_runtime() -> None:
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
    if T.torch is None:
        raise Incomplete("torch could not be imported by train_surrogate.py; nothing to train")


def _run_tool(ctx: Context, name: str, rows: Sequence[Sequence[float]], fingerprint: Optional[Tuple[str, str]]) -> Tuple[Path, Optional[Dict]]:
    """Fingerprinted root CSV -> nosp_pred_eval. The tool's own eta gate decides nothing here. `fingerprint`
    is (path, sha256) of what chose the rows; None for a baseline, which then has no provenance."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    path, model_sha = fingerprint if fingerprint else ("none", f"baseline:{name}")
    prov = po.write_predictions_csv(pred, "root", rows, onnx=Path(path), model_sha256=model_sha, train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--predictions", pred, "--out", prefix, "--split-name", name],
                  log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    return prefix, (prov.__dict__ if fingerprint else None)


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], fingerprint: Optional[Tuple[str, str]]) -> Tuple[Dict, float, Optional[Dict]]:
    """({view: its measured row}, the tool's SAH-based pooled eta, provenance)."""
    prefix, prov = _run_tool(ctx, name, rows, fingerprint)
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = {int(r["view_id"]): {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                     "degenerate": int(r["degenerate"])}
                 for r in csv.DictReader(f)}
    report = json.loads(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
    return views, float(report["etaPooled"]), prov


def _same_views(got: Mapping[int, object], views: Sequence[int], name: str) -> None:
    if set(got) != {int(v) for v in views}:
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ {int(v) for v in views})[:8]}")


# -- stages -----------------------------------------------------------------------------

def prepare() -> Stage:
    """The splits, each split's pose normalization and best constant cell, from its training views only."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        records = _load_dataset(ctx)
        costs = np.asarray(records["costVector"], np.float64)
        if costs.shape[1] != R.CANDIDATE_COUNT:
            raise fc.StepFailed(f"the cost vector has {costs.shape[1]} cells, this flow's candidates are {R.CANDIDATE_COUNT}")
        splits: Dict[str, Dict] = {}
        for split in SPLITS:
            parts = make_splits(records, split, stats=compute_norm_stats(records))
            train_rows, heldout = np.asarray(parts.train, np.int64), np.asarray(parts.test, np.int64)
            if not len(train_rows) or not len(heldout):
                raise fc.StepFailed(f"{split}: {len(train_rows)} training and {len(heldout)} held-out views")
            stats = ctx.stage_dir / f"norm_stats_{split}.json"
            compute_norm_stats(records[train_rows]).save(stats)
            constant = T.best_constant(costs[train_rows], np.asarray(records["sahCost"], np.float64)[train_rows])
            candidates = T.measured_cells(costs[train_rows]).tolist()
            splits[split] = {"train": train_rows.tolist(), "heldout": heldout.tolist(), "stats": str(stats), "constant": constant,
                             "candidates": candidates}
            ctx.metrics[f"candidates_{split}"] = float(len(candidates))
            ctx.metrics[f"heldout_views_{split}"] = float(len(heldout))
            ctx.metrics[f"constant_cell_{split}"] = float(constant)
        return {"splits": splits}
    return Stage("prepare", fn, "splits, pose normalization and the best constant cell, from the training views")


def train() -> Stage:
    """Plan Stage 2 Items 1 and 3: both models per seed x split, on the training views only."""
    def fn(ctx: Context):
        _require_runtime()
        records = _load_dataset(ctx)
        costs = np.asarray(records["costVector"], np.float64)
        dataset = Path(ctx.out["dataset"])
        models: Dict[str, Dict] = {}
        for split in SPLITS:
            info = ctx.out["splits"][split]
            encoded = _encoded(records, Path(info["stats"]))
            rows = np.asarray(info["train"], np.int64)
            for seed in ctx.p["seeds"]:
                unit = unit_name(seed, split)
                where = ctx.stage_dir / split / f"seed{seed}"
                common = dict(seed=int(seed), epochs=ctx.p["epochs"], cfg=CFG, dataset=dataset)
                ranker = T.train_surrogate(encoded, costs, rows, out_dir=where / "surrogate", **common)
                control = T.train_classifier(encoded, costs, rows, out_dir=where / "classifier", **common)
                print(f"{unit}: surrogate loss {ranker['first_loss']:.4f} -> {ranker['final_loss']:.4f}, "
                      f"classifier loss {control['first_loss']:.4f} -> {control['final_loss']:.4f}", flush=True)
                models[unit] = {"surrogate": ranker["onnx"], "classifier": control["onnx"]}
                ctx.metrics["parameters_surrogate"] = float(ranker["parameters"])
                ctx.metrics["parameters_classifier"] = float(control["parameters"])
        return {"models": models}
    return Stage("train", fn, "surrogate and classifier per seed x split, on the training views")


def picks() -> Stage:
    """Plan Stage 2 Items 2 and 3: the deployed graphs' choices on the held-out views. Refused unless a
    graph is tied to the dataset. Only candidate ids leave this stage."""
    def fn(ctx: Context):
        _require_runtime()
        records = _load_dataset(ctx)
        sha = po.sha256_file(Path(ctx.out["dataset"]))
        chosen: Dict[str, Dict] = {}
        for split in SPLITS:
            info = ctx.out["splits"][split]
            encoded = _encoded(records, Path(info["stats"]))
            heldout = info["heldout"]
            for seed in ctx.p["seeds"]:
                unit = unit_name(seed, split)
                graphs = ctx.out["models"][unit]
                for arm in ARMS:
                    if po.train_dataset_sha(Path(graphs[arm])) != sha:
                        raise fc.StepFailed(f"{graphs[arm]} is not bound to {ctx.out['dataset']}")
                surrogate = R.open_surrogate(Path(graphs["surrogate"]))
                classifier = R.open_classifier(Path(graphs["classifier"]))
                chosen[unit] = {"surrogate": [R.pick(encoded[v], surrogate, info["candidates"]) for v in heldout],
                                "classifier": [R.pick_direct(encoded[v], classifier) for v in heldout]}
        path = ctx.stage_dir / "picks.json"
        path.write_text(json.dumps(chosen), encoding="utf-8")
        return {"picks": str(path)}
    return Stage("picks", fn, "the deployed graphs' candidate ids on the held-out views")


def _root_rows(views: Sequence[int], candidates: Sequence[int]) -> List[List[float]]:
    return [R.root_row(v, c) for v, c in zip(views, candidates)]


def score() -> Stage:
    """Plan Stage 2 Items 2 and 3 and Stage 3 Item 4: one tool, the same views and rays, Ct and Ci from
    the dataset, each candidate rebuilt and traced. Every arm must have traced the same SAH tree, and
    the oracle's trace must reproduce the dataset's best cost, which proves a candidate id reached the
    tool as the plane the collector measured."""
    def fn(ctx: Context):
        records = _load_dataset(ctx)
        costs = np.asarray(records["costVector"], np.float64)
        chosen = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        arms: Dict[str, Dict] = {}
        provenance = []
        for split in SPLITS:
            info = ctx.out["splits"][split]
            heldout = info["heldout"]
            winners = T.winners(costs[heldout]).tolist()
            baseline_rows = {"constant": _root_rows(heldout, [info["constant"]] * len(heldout)), "oracle": _root_rows(heldout, winners)}
            first = None
            for name in BASELINES:
                views, eta, _ = _score(ctx, f"{split}_{name}", baseline_rows[name], None)
                _same_views(views, heldout, f"{split} {name}")
                first = first or views
                if any(row["sah"] != first[view]["sah"] for view, row in views.items()):
                    raise fc.StepFailed(f"{split}: the baselines did not trace the same rays")
                arms[f"{split}_{name}"] = {"views": {str(v): row for v, row in views.items()}, "eta_vs_sah": eta}
            oracle = arms[f"{split}_oracle"]["views"]
            label = np.asarray(records["bestCost"], np.float64)
            worst = max(abs(oracle[str(v)]["cost"] - label[v]) / label[v] for v in heldout)
            ctx.metrics[f"oracle_trace_vs_label_max_rel_error_{split}"] = float(worst)
            if worst > CFG["label_parity_max_rel_error"]:
                raise fc.StepFailed(f"{split}: the oracle's trace differs from the dataset's best cost by {worst:.2e}: "
                                    "a candidate id did not reach the tool as the plane the collector measured")
            for seed in ctx.p["seeds"]:
                unit = unit_name(seed, split)
                for arm in ARMS:
                    graph = ctx.out["models"][unit][arm]
                    name = f"{split}_seed{seed}_{arm}"
                    views, eta, prov = _score(ctx, name, _root_rows(heldout, chosen[unit][arm]), (graph, po.sha256_file(Path(graph))))
                    _same_views(views, heldout, name)
                    provenance.append(prov)
                    for view, row in views.items():
                        if row["sah"] != first[view]["sah"]:
                            raise fc.StepFailed(f"{name} view {view}: SAH {row['sah']} but {first[view]['sah']} "
                                                "for the baselines: the arms did not trace the same rays")
                    arms[name] = {"views": {str(v): row for v, row in views.items()}, "eta_vs_sah": eta}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(arms), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "every arm and baseline: nosp_pred_eval root mode on the same views and rays")


def parity() -> Stage:
    """Plan Stage 3 Item 4: built trees against an all-triangles loop on a ray sample, by idea 38's tool
    (BruteForceIndex has no ray API). A mismatch means the tree loses triangles, so nothing measured on
    it counts: the tool exits non-zero and the flow ends ERROR."""
    def fn(ctx: Context):
        exe = S.require_binary(PARITY_TOOL, "recursive-node-wise-with-view-selection")
        chosen = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        rays = hits = mismatches = 0
        for unit, arms in chosen.items():
            split = unit.split("/")[0]
            heldout = ctx.out["splits"][split]["heldout"]
            for arm in ARMS:
                axis_rows = [[v, 0, *row[1:]] for v, row in zip(heldout, _root_rows(heldout, arms[arm]))]
                path = ctx.stage_dir / f"{unit.replace('/', '_')}_{arm}.csv"
                po.write_predictions_csv(path, "tree", axis_rows, onnx=Path("none"), model_sha256="parity", train_sha256="parity",
                                         eval_sha256="parity")
                proc = fc.run([exe, "parity", "--dataset", ctx.out["dataset"], "--rows", path, "--max-views", str(ctx.p["parity_views"]),
                               "--samples", str(ctx.p["parity_samples"])], log=path.with_suffix(".log"))
                fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
                rays += int(fields["rays"])
                hits += int(fields["hits"])
                mismatches += int(fields["mismatches"])
        if not hits:
            raise fc.StepFailed("the parity sample hit no triangle, so it checked nothing")
        ctx.metrics["parity_rays"] = float(rays)
        ctx.metrics["parity_hits"] = float(hits)
        ctx.metrics["parity_mismatches"] = float(mismatches)  # any mismatch has already ended the flow
        return {}
    return Stage("parity", fn, "picked trees vs an all-triangles loop on a ray sample")


def _cost_rows(ctx: Context, arms: Mapping[str, Mapping]) -> List[Dict[str, Any]]:
    """One row per seed x split: measured costs only. Stored in the order of the gate's units."""
    rows = []
    for split in SPLITS:
        constant = column(arms[f"{split}_constant"]["views"], "cost")
        oracle = column(arms[f"{split}_oracle"]["views"], "cost")
        sah = column(arms[f"{split}_constant"]["views"], "sah")
        for seed in ctx.p["seeds"]:
            one = {"unit": unit_name(seed, split), "split": split, "seed": seed}
            for arm in ARMS:
                measured = arms[f"{split}_seed{seed}_{arm}"]
                costs = column(measured["views"], "cost")
                one[f"{arm}_eta"] = pooled_eta(costs, constant, oracle)
                one[f"{arm}_vs_sah"] = pooled_ratio(costs, sah)
                one[f"{arm}_eta_vs_sah"] = measured["eta_vs_sah"]
                one[f"{arm}_degenerate"] = sum(row["degenerate"] > 0 for row in measured["views"].values())
            one["constant_vs_sah"] = pooled_ratio(constant, sah)
            one["oracle_vs_sah"] = pooled_ratio(oracle, sah)
            rows.append(one)
    return rows


def _cost_table(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    lines = ["| split | seed | surrogate eta | classifier eta | surrogate / SAH | classifier / SAH | constant / SAH | oracle / SAH | "
             "surrogate eta, SAH = 0 | classifier eta, SAH = 0 | degenerate picks (surrogate / classifier) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    lines += [f"| {r['split']} | {r['seed']} | {r['surrogate_eta']:.4f} | {r['classifier_eta']:.4f} | {r['surrogate_vs_sah']:.5f} | "
              f"{r['classifier_vs_sah']:.5f} | {r['constant_vs_sah']:.5f} | {r['oracle_vs_sah']:.5f} | {r['surrogate_eta_vs_sah']:.4f} | "
              f"{r['classifier_eta_vs_sah']:.4f} | {r['surrogate_degenerate']} / {r['classifier_degenerate']} |" for r in rows]
    return lines


SAH_NOTE = ("**The gate does not compare against SAH.** Eta runs from the best constant cell to the oracle, and the best constant "
            "cell can cost more than SAH, so a PASS with surrogate / SAH above 1.0 means the surrogate beat a fixed cell and still "
            "cost more than a plain SAH tree. A degenerate pick is a rejected split: its cost is the SAH tree's, flagged by the tool.")


def cost_report() -> Stage:
    """Everything measured so far, written before the timing stage can stop the flow, so an INCOMPLETE
    run still shows its costs. It decides nothing."""
    def fn(ctx: Context):
        rows = _cost_rows(ctx, json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8")))
        for r in rows:
            tag = f"{r['split']}_seed{r['seed']}"
            for key in ("surrogate_eta", "classifier_eta", "surrogate_vs_sah", "classifier_vs_sah", "surrogate_eta_vs_sah"):
                ctx.metrics[f"{key}_{tag}"] = round(r[key], 5)
        for split in SPLITS:
            one = next(r for r in rows if r["split"] == split)
            ctx.metrics[f"constant_vs_sah_{split}"] = round(one["constant_vs_sah"], 5)
            ctx.metrics[f"oracle_vs_sah_{split}"] = round(one["oracle_vs_sah"], 5)
        report = ctx.stage_dir / "cost_report.md"
        report.write_text("\n".join([f"# {ctx.idea.name} - measured costs ({ctx.mode} run)", "", *_cost_table(rows), "", SAH_NOTE, ""]),
                          encoding="utf-8")
        return {"cost_report": str(report)}
    return Stage("cost_report", fn, "every arm's measured cost, against the baselines and SAH; decides nothing")


def _timing_rows(ctx: Context, unit: str, degenerate: Sequence[int]) -> Tuple[List[int], List[List[float]]]:
    split = unit.split("/")[0]
    heldout = ctx.out["splits"][split]["heldout"]
    chosen = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))[unit]["surrogate"]
    of_view = dict(zip(heldout, chosen))
    views = Q.sample_views(heldout, degenerate, int(ctx.p["timing_views"]))
    return views, [R.root_row(v, of_view[v]) for v in views]


def _measure_unit(ctx: Context, unit: str, arms: Mapping[str, Mapping]) -> Dict[str, float]:
    """One seed x split's two sides, on its own picks and graph."""
    split, seed = unit.split("/")
    measured = arms[f"{split}_seed{seed}_surrogate"]["views"]
    degenerate = [int(v) for v, row in measured.items() if row["degenerate"] > 0]
    views, rows = _timing_rows(ctx, unit, degenerate)
    if not views:
        raise Incomplete(f"{unit}: every pick was refused, so no candidate was built to time")
    no_planes = [[v, 0, Q.NO_PLANE_AXIS, 0.5, 0.0, 0.0] for v in views]
    tag = unit.replace("/", "_")

    def run_tool(kind: str) -> float:
        start = time.perf_counter()
        prefix, _ = _run_tool(ctx, f"{tag}_{kind}", rows if kind == "planes" else no_planes, None)
        elapsed = time.perf_counter() - start
        refused = int(json.loads(Path(str(prefix) + ".json").read_text(encoding="utf-8"))["degenerateCount"])
        if refused != (0 if kind == "planes" else len(views)):
            raise fc.StepFailed(f"{unit} {kind}: {refused} of {len(views)} rows had no plane; the difference would not be one build and trace")
        return elapsed

    build = Q.build_and_trace_us(run_tool, len(views), int(ctx.p["timing_repeats"]))
    records = _load_dataset(ctx)
    encoded = _encoded(records, Path(ctx.out["splits"][split]["stats"]))
    graphs = ctx.out["models"][unit]
    surrogate = R.open_surrogate(Path(graphs["surrogate"]))
    classifier = R.open_classifier(Path(graphs["classifier"]))
    candidates = ctx.out["splits"][split]["candidates"]
    per_view = Q.median_call_us(lambda i: R.pick(encoded[views[i]], surrogate, candidates), len(views), int(ctx.p["latency_repeats"]))
    direct = Q.median_call_us(lambda i: R.pick_direct(encoded[views[i]], classifier), len(views), int(ctx.p["latency_repeats"]))
    per_candidate = per_view / len(candidates)
    return {"views": float(len(views)), **build, "surrogate_view_us": per_view, "surrogate_candidate_us": per_candidate,
            "classifier_view_us": direct, "speedup": Q.speedup_of(build["per_candidate_us"], per_candidate)}


def timing() -> Stage:
    """Plan Stage 2 Item 4: scoring per candidate against build-and-trace, one thread on each side. On a
    machine the preflight refuses, or where load appears during it, this stage ends the flow INCOMPLETE
    with no number kept. A quick run on such a machine still drives the code once, on one view, so the
    wiring is proved; it keeps nothing from that either."""
    def fn(ctx: Context):
        check = Q.hardware_check()
        (ctx.stage_dir / "preflight.json").write_text(json.dumps({"valid": check.valid, "reason": check.reason, **check.record}, indent=2, default=str),
                                                      encoding="utf-8")
        arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        units = [unit_name(seed, split) for split in SPLITS for seed in ctx.p["seeds"]]
        if not check.valid:
            ctx.metrics["timing_valid"] = 0.0
            if ctx.mode == "quick":
                _wiring_only(ctx, units[0], arms)
            raise Incomplete(f"{Q.INVALID}: the hardware preflight refused it ({check.reason}). The speedup is half of the gate, so "
                             f"no verdict exists yet. Re-run on a quiet machine: only the timing and the summary run again. {PROVISIONAL}")
        measured, samples = {}, []
        for unit in units:  # a sample after every unit: one 2 s preflight window can fall in a gap of another job
            measured[unit] = _measure_unit(ctx, unit, arms)
            after = Q.load_after(check)
            samples.append(after.record)
            if not after.valid:
                ctx.metrics["timing_valid"] = 0.0
                raise Incomplete(f"{Q.INVALID}: load appeared during the timing ({after.reason}). Re-run on a quiet machine: only the timing "
                                 f"and the summary run again. {PROVISIONAL}")
        unresolved = [unit for unit, got in measured.items() if got["speedup"] is None]
        if unresolved:
            ctx.metrics["timing_valid"] = 0.0
            raise Incomplete(f"{Q.INVALID}: the two tool runs did not resolve a candidate's cost on {unresolved}; raise timing_views. {PROVISIONAL}")
        ctx.metrics["timing_valid"] = 1.0
        path = ctx.stage_dir / "timing.json"
        path.write_text(json.dumps({"preflight": check.record.get("checks"), "load_after_each_unit": samples, "units": measured}, indent=2, default=str),
                        encoding="utf-8")
        return {"timing": str(path)}
    return Stage("timing", fn, "per-candidate scoring vs build-and-trace, refused unless the hardware preflight passes")


def _wiring_only(ctx: Context, unit: str, arms: Mapping[str, Mapping]) -> None:
    """The refused quick run's check that the timing code works. Its numbers are checked and dropped."""
    wiring = dict(ctx.p, timing_views=1, timing_repeats=1, latency_repeats=2)
    saved, ctx.p = ctx.p, wiring
    try:
        got = _measure_unit(ctx, unit, arms)
    finally:
        ctx.p = saved
    if not all(math.isfinite(got[key]) and got[key] > 0.0 for key in ("surrogate_view_us", "classifier_view_us", "tool_s_planes", "tool_s_no_planes")):
        raise fc.StepFailed(f"the timing wiring returned no time for {unit}")
    print("timing wiring works; its numbers were taken under load and are not kept", flush=True)


def summary() -> Stage:
    def fn(ctx: Context):
        arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        times = json.loads(Path(ctx.out["timing"]).read_text(encoding="utf-8"))["units"]
        costs = _cost_rows(ctx, arms)
        rows, sah_notes = [], []
        speed_table = []
        for r in costs:
            unit, seconds = r["unit"], times[r["unit"]]
            speedup = seconds["speedup"]
            rows.append({"unit": unit, "eta_pooled": r["surrogate_eta"], "speedup": speedup})
            tag = f"{r['split']}_seed{r['seed']}"
            if speedup is not None:
                ctx.metrics[f"speedup_{tag}"] = round(speedup, 1)
            ctx.metrics[f"build_and_trace_us_{tag}"] = round(seconds["per_candidate_us"], 1)
            ctx.metrics[f"surrogate_candidate_us_{tag}"] = round(seconds["surrogate_candidate_us"], 3)
            sah_notes.append(f"{unit} surrogate {r['surrogate_vs_sah']:.4f}, classifier {r['classifier_vs_sah']:.4f}")
            speed_table.append(f"| {r['split']} | {r['seed']} | {'n/a' if speedup is None else f'{speedup:.0f}'} | {seconds['per_candidate_us']:.0f} | "
                               f"{seconds['surrogate_candidate_us']:.3f} | {seconds['surrogate_view_us']:.0f} | {seconds['classifier_view_us']:.0f} | {seconds['views']:.0f} |")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]) * len(SPLITS))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}, splits: {list(SPLITS)}, epochs: {ctx.p['epochs']}  ",
                 f"parameters: surrogate {ctx.metrics.get('parameters_surrogate', 0):.0f}, classifier {ctx.metrics.get('parameters_classifier', 0):.0f}  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seed x split units pass**", "",
                 "## Measured costs on the held-out views", "",
                 "The surrogate's eta is the gate's. Its best constant is 0 and its oracle is 1. The classifier is reported and decides nothing.", "",
                 *_cost_table(costs), "", SAH_NOTE, "",
                 "## Speedup (gated), on a machine that passed the preflight", "",
                 "| split | seed | speedup (GATE) | build and trace, us per candidate | surrogate, us per candidate | surrogate, us per view (all candidates) | "
                 "classifier, us per view | views timed |", "|---|---:|---:|---:|---:|---:|---:|---:|", *speed_table, "",
                 "One thread each. Build and trace is the difference between two nosp_pred_eval runs, with and without the planes, so it holds one "
                 "candidate's build and trace and none of the tool's load time. The surrogate's side is one view's pick() in Python and ONNX Runtime, "
                 "divided by the candidates. The speedup says scoring is cheaper; it says nothing about whether the scores are good. That is the eta.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = f"cost / SAH (reported, not gated): {'; '.join(sah_notes)}; {PROVISIONAL}"
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned file are parameters so that editing either re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42], config=T.load_config(), pinned_sha256=pinned_sha256()),
        # Views, rays and shells are idea 01's, the direct-model control; epochs are idea 46's.
        full=dict(views=1000, rays=64, epochs=60, parity_views=8, parity_samples=1024, timing_views=32, timing_repeats=3, latency_repeats=200),
        quick=dict(views=30, rays=16, seeds=[1337, 7], epochs=2, parity_views=2, parity_samples=64, timing_views=4, timing_repeats=2, latency_repeats=20),
    ),
    stages=[S.datagen(), prepare(), train(), picks(), score(), parity(), cost_report(), timing(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
