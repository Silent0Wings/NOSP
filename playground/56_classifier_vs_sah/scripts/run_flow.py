"""
Idea 56 - the plain classifier against SAH on unseen directions, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_classifier_vs_sah.md

Idea 51 reported its classifier arm and gated a surrogate, so nothing decided the classifier. This
flow gates that arm, unchanged, against SAH. Its trainer and pick functions are idea 51's, imported and
pinned by sha256. Per seed x split, all scored by nosp_pred_eval root mode on the same views and rays:

    classifier  its largest logit on a held-out view, rebuilt and traced (the gate's arm)
    constant    the best constant cell on the training views (reported)
    oracle      the view's measured cheapest cell (reported)
    SAH         traced by the tool on every view (the gate's baseline)

The gate reads cap_holdout: directions above y = 0.7, none of them in training. Interleaved is reported
only. Its held-out directions are unseen too, but they sit between training directions, so it tests
interpolation where the cap tests extrapolation.

The dataset is not idea 51's. Idea 51's cap views are what this arm was chosen on, so re-running them would
replay a known number, and --seed would not avoid that: across the cached datasets that differ only in
--seed, every SAH cost is identical. The direction count does move the views, so this flow collects a new
lattice and refuses one too close to idea 51's. Nosp_pred_eval needs the training and scoring dataset to
be one file, so training moves too.

No selection exists to leak: epochs are fixed, no validation view is read, and the constant cell, the
pose normalization and the weights come from the training views.

The owner confirmed the gate on 2026-11-06, before any full run, and added the classifier / constant
criterion so that a fixed plane cannot clear it.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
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
# Last on the path: that folder has a run_flow.py of its own, which must never shadow this one.
_idea51_scripts = _playground / "51_cost_model_distillation" / "scripts"
if str(_idea51_scripts) not in sys.path:
    sys.path.append(str(_idea51_scripts))

import classifier_core as C  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rank_candidates as R  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_surrogate as T  # type: ignore # noqa: E402
from dataset_preprocessor import (NormalizationStats, compute_norm_stats, compute_unit_directions,  # type: ignore # noqa: E402
                                  encode_pose_direction_logdist_rot6d, make_splits, read_dataset)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "classifier.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
GATE_SPLIT: str = CFG["gate_split"]
REPORTED_SPLITS: Tuple[str, ...] = tuple(CFG["reported_splits"])
SPLITS: Tuple[str, ...] = (GATE_SPLIT, *REPORTED_SPLITS)

GATE = ("for every seed: on the held-out unseen directions, pooled classifier cost / pooled SAH cost < 1, "
        "and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1, "
        "and the upper bound of the same CI on pooled classifier cost / pooled best-constant cost < 1")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_sah", "<", CFG["gate_max_ratio"]),
              Criterion("ratio_vs_sah_ci_upper", "<", CFG["gate_max_ci_upper"]),
              Criterion("ratio_vs_constant_ci_upper", "<", CFG["gate_max_vs_constant_ci_upper"])),
    quantifier_phrase="for every seed:",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # a rejected pick is scored as the SAH tree, so SAH is among the classifier's outcomes
    baseline="SAH, traced by nosp_pred_eval on the same views and rays; best constant cell and per-view oracle reported",
    notes="pooled nosp_pred_eval pred_cost / sah_cost_rebuilt over the cap_holdout held-out views of a direction lattice "
          "new to this idea; interleaved reported, not gated; owner confirmed 2026-11-06 with the classifier / constant "
          "criterion added, before any full run")

PROVISIONAL = "Gate confirmed by the owner on 2026-11-06, before any full run"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # the repository's frozen cost weights
PARITY_TOOL = "x38_family_tree.exe"  # idea 38's all-triangles check: BruteForceIndex has no ray API

# What this flow runs of idea 51. import_scan does not follow another idea's folder, so nothing else
# ties a verdict here to these bytes. A change there refuses the run until this table is updated,
# which changes this file's hash and so stales the verdict.
IDEA51_PINS = {"rank_candidates.py": "b8943376de5477caeabf018d3302e6c566dc73656afafcc12343ddf18b1be783",
               "train_surrogate.py": "dbd7fc84ff2f5ab4b33efd965fa67e4f4bd1665b06f48f6fb18cb6b9794ab011"}


def pin_problems(folder: Path = _idea51_scripts) -> List[str]:
    return [name for name, sha in IDEA51_PINS.items()
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != sha]


# -- helpers --------------------------------------------------------------------------

def unit_name(seed: object, split: str) -> str:
    return f"{split}/{seed}"


def _load_dataset(ctx: Context) -> np.ndarray:
    _, records = read_dataset(Path(ctx.out["dataset"]))
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
        raise fc.StepFailed("the dataset's view ids are not its row numbers; the candidates would go to the wrong views")
    return records


def _encoded(records: np.ndarray, stats_path: Path) -> np.ndarray:
    return encode_pose_direction_logdist_rot6d(records, NormalizationStats.load(stats_path))


def _require_runtime() -> None:
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
    if T.torch is None:
        raise Incomplete("torch could not be imported by idea 51's trainer; nothing to train")


def fold_constant(costs: np.ndarray, sah: np.ndarray, train_rows: np.ndarray) -> int:
    """The best constant cell. It sees the training rows and nothing else."""
    return T.best_constant(costs[train_rows], sah[train_rows])


def _root_rows(views: Sequence[int], candidates: Sequence[int]) -> List[List[float]]:
    return [R.root_row(v, c) for v, c in zip(views, candidates)]


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], fingerprint: Optional[Tuple[str, str]]) -> Tuple[Dict, Optional[Dict]]:
    """Fingerprinted root CSV -> nosp_pred_eval -> {view: its measured row}. The tool's own eta gate
    decides nothing here. `fingerprint` is (path, sha256) of what chose the rows; None for a baseline."""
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
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = {int(r["view_id"]): {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                     "degenerate": int(r["degenerate"])}
                 for r in csv.DictReader(f)}
    return views, (prov.__dict__ if fingerprint else None)


def _same_views(got: Mapping[int, object], views: Sequence[int], name: str) -> None:
    if set(got) != {int(v) for v in views}:
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ {int(v) for v in views})[:8]}")


# -- stages -----------------------------------------------------------------------------

def _check_lattice_is_new(ctx: Context, records: np.ndarray, heldout: np.ndarray) -> None:
    """Idea 51's directions, from the tool that made them. Geometry only: nothing here reads a cost."""
    exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
    count = int(CFG["idea51_views"])
    dump = ctx.stage_dir / "idea51_poses.csv"
    fc.run([exe, "--dump-poses", dump, "--views", str(count), "--radius-scales", ctx.p["shells"],
            "--seed", str(ctx.p["datagen_seed"])], log=ctx.stage_dir / "dump_idea51_poses.log")
    gate_directions = compute_unit_directions(records[heldout], compute_norm_stats(records))
    angles = C.nearest_angles_deg(gate_directions, C.read_dump_directions(dump, count))
    ctx.metrics["gate_direction_min_angle_to_idea51_deg"] = round(float(angles.min()), 3)
    ctx.metrics["gate_direction_median_angle_to_idea51_deg"] = round(float(np.median(angles)), 3)
    limit = float(CFG["min_angle_from_idea51_deg"])
    if ctx.mode == "full" and angles.min() < limit:
        raise fc.StepFailed(f"a gate direction is {angles.min():.3f} degrees from one of idea 51's, under {limit}: "
                            "these are not new views, so the run would replay a known number")


def prepare() -> Stage:
    """The splits, each one's pose normalization and best constant cell, from its training views only.
    The validation rows make_splits returns are never read."""
    def fn(ctx: Context):
        changed = pin_problems()
        if changed:
            raise fc.StepFailed(f"idea 51's {changed} no longer match IDEA51_PINS: this would not be the arm it reported")
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        directions = int(ctx.p["views"])
        records = _load_dataset(ctx)
        want = directions * len(ctx.p["shells"].split(","))
        if int(prov["orbit_view_count"]) != directions or len(records) != want:
            raise fc.StepFailed(f"{ds.name} has {prov['orbit_view_count']} directions and {len(records)} views; "
                                f"this flow needs {directions} and {want}")
        costs = np.asarray(records["costVector"], np.float64)
        sah = np.asarray(records["sahCost"], np.float64)
        if costs.shape[1] != R.CANDIDATE_COUNT:
            raise fc.StepFailed(f"the cost vector has {costs.shape[1]} cells, this flow's candidates are {R.CANDIDATE_COUNT}")
        splits: Dict[str, Dict] = {}
        for split in SPLITS:
            parts = make_splits(records, split, stats=compute_norm_stats(records))
            train_rows, heldout = np.asarray(parts.train, np.int64), np.asarray(parts.test, np.int64)
            if not len(train_rows) or not len(heldout):
                raise fc.StepFailed(f"{split}: {len(train_rows)} training and {len(heldout)} held-out views")
            shared = C.shared_directions(train_rows, heldout, directions)
            if shared:
                raise fc.StepFailed(f"{split}: {len(shared)} held-out directions are also in training, e.g. {shared[:8]}: "
                                    "these are not unseen directions")
            stats = ctx.stage_dir / f"norm_stats_{split}.json"
            compute_norm_stats(records[train_rows]).save(stats)
            constant = fold_constant(costs, sah, train_rows)
            splits[split] = {"train": train_rows.tolist(), "heldout": heldout.tolist(), "stats": str(stats), "constant": constant}
            ctx.metrics[f"heldout_views_{split}"] = float(len(heldout))
            ctx.metrics[f"constant_cell_{split}"] = float(constant)
        _check_lattice_is_new(ctx, records, np.asarray(splits[GATE_SPLIT]["heldout"], np.int64))
        return {"splits": splits}
    return Stage("prepare", fn, "splits, pose normalization and best constant cell from training views; refuses seen directions")


def train() -> Stage:
    def fn(ctx: Context):
        _require_runtime()
        records = _load_dataset(ctx)
        costs = np.asarray(records["costVector"], np.float64)
        models: Dict[str, str] = {}
        for split in SPLITS:
            info = ctx.out["splits"][split]
            encoded = _encoded(records, Path(info["stats"]))
            rows = np.asarray(info["train"], np.int64)
            for seed in ctx.p["seeds"]:
                unit = unit_name(seed, split)
                got = T.train_classifier(encoded, costs, rows, seed=int(seed), epochs=ctx.p["epochs"], cfg=CFG,
                                         out_dir=ctx.stage_dir / split / f"seed{seed}", dataset=Path(ctx.out["dataset"]))
                print(f"{unit}: classifier loss {got['first_loss']:.4f} -> {got['final_loss']:.4f}", flush=True)
                models[unit] = got["onnx"]
                ctx.metrics["parameters_classifier"] = float(got["parameters"])
        return {"models": models}
    return Stage("train", fn, "idea 51's classifier per seed x split, on the training views")


def picks() -> Stage:
    """The deployed graph's choices on the held-out views. Only candidate ids leave this stage."""
    def fn(ctx: Context):
        _require_runtime()
        records = _load_dataset(ctx)
        sha = po.sha256_file(Path(ctx.out["dataset"]))
        chosen: Dict[str, List[int]] = {}
        for split in SPLITS:
            info = ctx.out["splits"][split]
            encoded = _encoded(records, Path(info["stats"]))
            for seed in ctx.p["seeds"]:
                unit = unit_name(seed, split)
                graph = Path(ctx.out["models"][unit])
                if po.train_dataset_sha(graph) != sha:
                    raise fc.StepFailed(f"{graph} is not bound to {ctx.out['dataset']}")
                classifier = R.open_classifier(graph)
                chosen[unit] = [R.pick_direct(encoded[v], classifier) for v in info["heldout"]]
        path = ctx.stage_dir / "picks.json"
        path.write_text(json.dumps(chosen), encoding="utf-8")
        return {"picks": str(path)}
    return Stage("picks", fn, "the deployed graph's candidate ids on the held-out views")


def score() -> Stage:
    """One tool, the same views and rays. Every arm must trace the same SAH tree, and the oracle's trace
    must reproduce the dataset's best cost, which proves a candidate id reached the tool as the plane
    the collector measured."""
    def fn(ctx: Context):
        records = _load_dataset(ctx)
        costs = np.asarray(records["costVector"], np.float64)
        label = np.asarray(records["bestCost"], np.float64)
        chosen = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        arms: Dict[str, Dict] = {}
        provenance = []
        for split in SPLITS:
            info = ctx.out["splits"][split]
            heldout = info["heldout"]
            baseline_rows = {"constant": _root_rows(heldout, [info["constant"]] * len(heldout)),
                             "oracle": _root_rows(heldout, T.winners(costs[heldout]).tolist())}
            first = None
            for name in ("constant", "oracle"):
                views, _ = _score(ctx, f"{split}_{name}", baseline_rows[name], None)
                _same_views(views, heldout, f"{split} {name}")
                first = first or views
                if any(row["sah"] != first[view]["sah"] for view, row in views.items()):
                    raise fc.StepFailed(f"{split}: the baselines did not trace the same rays")
                arms[f"{split}_{name}"] = {"views": {str(v): row for v, row in views.items()}}
            oracle = arms[f"{split}_oracle"]["views"]
            worst = max(abs(oracle[str(v)]["cost"] - label[v]) / label[v] for v in heldout)
            ctx.metrics[f"oracle_trace_vs_label_max_rel_error_{split}"] = float(worst)
            if worst > CFG["label_parity_max_rel_error"]:
                raise fc.StepFailed(f"{split}: the oracle's trace differs from the dataset's best cost by {worst:.2e}: "
                                    "a candidate id did not reach the tool as the plane the collector measured")
            for seed in ctx.p["seeds"]:
                graph = ctx.out["models"][unit_name(seed, split)]
                name = f"{split}_seed{seed}_classifier"
                views, prov = _score(ctx, name, _root_rows(heldout, chosen[unit_name(seed, split)]), (graph, po.sha256_file(Path(graph))))
                _same_views(views, heldout, name)
                provenance.append(prov)
                for view, row in views.items():
                    if row["sah"] != first[view]["sah"]:
                        raise fc.StepFailed(f"{name} view {view}: SAH {row['sah']} but {first[view]['sah']} "
                                            "for the baselines: the arms did not trace the same rays")
                arms[name] = {"views": {str(v): row for v, row in views.items()}}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(arms), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "classifier and baselines: nosp_pred_eval root mode on the same views and rays")


def parity() -> Stage:
    """Built trees against an all-triangles loop on a ray sample. A mismatch means the tree loses
    triangles, so nothing measured on it counts: the tool exits non-zero and the flow ends ERROR."""
    def fn(ctx: Context):
        exe = S.require_binary(PARITY_TOOL, "recursive-node-wise-with-view-selection")
        chosen = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        rays = hits = mismatches = 0
        for unit, candidates in chosen.items():
            heldout = ctx.out["splits"][unit.split("/")[0]]["heldout"]
            tree_rows = [[v, 0, *row[1:]] for v, row in zip(heldout, _root_rows(heldout, candidates))]
            path = ctx.stage_dir / f"{unit.replace('/', '_')}.csv"
            po.write_predictions_csv(path, "tree", tree_rows, onnx=Path("none"), model_sha256="parity", train_sha256="parity",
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


def _ci_text(ci: Sequence[float]) -> str:
    return f"{ci[0]:.5f} [{ci[1]:.5f}, {ci[2]:.5f}]"


def _split_tables(split: str, measured: Mapping[str, Any], seeds: Sequence[Any]) -> List[str]:
    shells = [f"shell {s}" for s in measured["shells"]]
    lines = [f"{measured['views']} views over {measured['directions']} directions. Oracle / SAH {_ci_text(measured['oracle_vs_sah'])}. "
             f"Best constant cell / SAH {_ci_text(measured['constant_vs_sah'])}.", "",
             "| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | rejected picks |", "|---:|---:|---:|---:|"]
    lines += [f"| {s} | {_ci_text(measured['seeds'][str(s)]['vs_sah'])} | {_ci_text(measured['seeds'][str(s)]['vs_constant'])} | "
              f"{measured['seeds'][str(s)]['rejected_picks']} |" for s in seeds]
    lines += ["", f"Per shell, against SAH ({split}). Shell 0 is the nearest. The pooled ratio is mostly the near shells: see the SAH share.", "",
              "| | " + " | ".join(shells) + " |", "|---|" + "---:|" * len(shells),
              "| share of pooled SAH cost | " + " | ".join(f"{x:.3f}" for x in measured["sah_share_per_shell"]) + " |",
              "| constant / SAH | " + " | ".join(f"{x:.4f}" for x in measured["constant_vs_sah_per_shell"]) + " |"]
    lines += [f"| classifier seed {s} / SAH | " + " | ".join(f"{x:.4f}" for x in measured["seeds"][str(s)]["per_shell"]) + " |" for s in seeds]
    return lines


def constant_note(measured: Mapping[str, Any]) -> str:
    """Says whether a fixed plane clears the SAH criteria; the classifier / constant criterion is what rules it out."""
    point, _, upper = measured["constant_vs_sah"]
    if point < CFG["gate_max_ratio"] and upper < CFG["gate_max_ci_upper"]:
        return ("A fixed plane clears the same test here: best constant cell / SAH is below 1 and so is its CI's upper bound. "
                "So the gate also requires classifier / constant below 1 at its CI's upper bound.")
    return "The best constant cell does not clear the same test here."


def summary() -> Stage:
    def fn(ctx: Context):
        arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        seeds = list(ctx.p["seeds"])
        measured = {split: C.measure_split(arms, split, seeds, int(ctx.p["views"]), resamples=int(ctx.p["bootstrap_resamples"]),
                                           seed=int(CFG["bootstrap_seed"]), level=float(CFG["ci_level"]))
                    for split in SPLITS}
        result = GATE_SPEC.evaluate(C.gate_rows(measured[GATE_SPLIT], seeds), expected=len(seeds))
        notes = []
        for split, one in measured.items():
            ctx.metrics[f"oracle_vs_sah_{split}"] = round(one["oracle_vs_sah"][0], 5)
            ctx.metrics[f"constant_vs_sah_{split}"] = round(one["constant_vs_sah"][0], 5)
            ctx.metrics[f"constant_vs_sah_ci_upper_{split}"] = round(one["constant_vs_sah"][2], 5)
            for seed in seeds:
                got = one["seeds"][str(seed)]
                ctx.metrics[f"classifier_vs_sah_{split}_seed{seed}"] = round(got["vs_sah"][0], 5)
                ctx.metrics[f"classifier_vs_sah_ci_upper_{split}_seed{seed}"] = round(got["vs_sah"][2], 5)
                ctx.metrics[f"classifier_vs_constant_ci_upper_{split}_seed{seed}"] = round(got["vs_constant"][2], 5)
                notes.append(f"{split}/{seed} {got['vs_sah'][0]:.4f}")
        caveat = constant_note(measured[GATE_SPLIT])
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {seeds}, epochs: {ctx.p['epochs']}, resamples: {ctx.p['bootstrap_resamples']}  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 f"{caveat}", "",
                 f"## Gated: {GATE_SPLIT}, unseen directions outside the training region", "",
                 *_split_tables(GATE_SPLIT, measured[GATE_SPLIT], seeds), ""]
        for split in REPORTED_SPLITS:
            lines += [f"## Reported, not gated: {split}, unseen directions between training directions", "",
                      *_split_tables(split, measured[split], seeds), ""]
        lines += ["## What this does not show", "",
                  "A CI here covers which directions were sampled, on one mesh, one cap, fixed rays and one trained model per seed. "
                  "Cost is the frozen Ct * box + Ci * tri proxy, not wall time. Inference is not charged. A rejected pick costs the SAH tree's.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = f"classifier / SAH: {'; '.join(notes)}; {caveat} {PROVISIONAL}"
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(CONFIG.read_text(encoding="utf-8"))),
        # 1080 directions: see the plan's section 1.1. Everything else is idea 51's full run.
        full=dict(views=1080, rays=64, epochs=60, parity_views=8, parity_samples=1024, bootstrap_resamples=10000),
        quick=dict(views=30, rays=16, seeds=[1337, 7], epochs=2, parity_views=2, parity_samples=64, bootstrap_resamples=200),
    ),
    stages=[S.datagen(), prepare(), train(), picks(), score(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
