"""
Idea 42 - recursive node-wise beam search, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_recursive_node_wise_beam_search.md

Idea 09's model and its greedy tree, against a beam over its top-k splits per node at depth 2. All
arms come from one model per seed and are scored by nosp_pred_eval tree mode on the same held-out
views and rays:

    greedy   the model's own tree (the control, and the beam's first tree)
    B1       the beam's cheapest tree by traced cost (the gate's arm at k = 3): offline only
    B2       the beam's best tree by the model's own score: no candidate is traced

Every number is measured (rule 9). B1 picks among trees that include the greedy one, so it cannot
lose: the baseline is nested, GATE_SPEC says so, and the threshold has to be a real margin.

The gate is PROVISIONAL: its threshold is the plan's proposal and awaits owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import json
import pickle
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import beam_expand as B  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = B.load_config()

GATE = "for every seed: pooled B1 (beam, k = 3, chosen by measured cost) cost / pooled greedy model cost on the held-out views <= 0.98"

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_greedy", "<=", CFG.gate_max_ratio),),
    quantifier_phrase="for every seed:",
    min_units=3, baseline="idea 09's greedy tree from the same model", baseline_nested=True,
    model_scored=True, min_seeds_full=3,
    notes="pooled nosp_pred_eval pred_cost over the held-out views, arm B1 at k = 3 / the greedy tree; "
          "threshold proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's threshold awaits owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
MATCH_TOLERANCE = 1e-5  # relative: one tool, one tree, read from two reports


# -- helpers --------------------------------------------------------------------------

def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], graph: str):
    """Fingerprinted tree CSV -> nosp_pred_eval. Returns ({view: pred_cost}, degenerate views,
    provenance). The tool's own eta gate decides nothing here, so no --required-eta is passed."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(graph), model_sha256=po.sha256_file(Path(graph)),
                                    train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", ctx.out["hier"], "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = list(csv.DictReader(f))
    return ({int(r["view_id"]): float(r["pred_cost"]) for r in views}, sum(int(r["degenerate"]) > 0 for r in views), prov)


def _load_trees(ctx: Context) -> Dict[str, Dict[int, List[B.Tree]]]:
    with open(ctx.out["trees"], "rb") as f:
        return pickle.load(f)


def _same_views(got: Mapping[int, float], views: Sequence[int], name: str) -> None:
    if set(got) != set(views):
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ set(views))[:8]}")


def _choose(trees_by_view: Mapping[int, List[B.Tree]], costs: Mapping[str, List[float]],
            k: int) -> Tuple[Dict[int, B.Tree], Dict[int, float], Dict[int, B.Tree], int]:
    """(B1's trees, their traced costs, B2's trees, trees traced) for a beam of width k."""
    b1: Dict[int, B.Tree] = {}
    b1_costs: Dict[int, float] = {}
    b2: Dict[int, B.Tree] = {}
    traced = 0
    for view, trees in trees_by_view.items():
        cost_of = dict(zip(trees, costs[str(view)]))
        kept = B.within_width(trees, k)
        b1[view], b1_costs[view], count = B.best_by_measured_cost(kept, cost_of.__getitem__)
        b2[view] = B.best_by_model_score(kept)
        traced += count
    return b1, b1_costs, b2, traced


# -- stages -----------------------------------------------------------------------------

def labels() -> Stage:
    """Idea 09's label trees, on the poses of the dataset nosp_pred_eval scores against. The tool
    is given that dataset and checks its poses against the orbit it labels."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        hier = ctx.stage_dir / "trees.hier"
        fc.run([S.require_binary(B.AXIS_LABELS, "recursive-node-wise-predictor"), "--mesh", prov["mesh_path"], "--out", hier,
                "--views", str(int(prov["record_count"])), "--rays", str(prov["ray_grid"]), "--seed", str(ctx.p["datagen_seed"]),
                "--max-depth", "3", "--dataset", ds], log=ctx.stage_dir / "hier_datagen.log")
        return {"hier": str(hier), "mesh": str(prov["mesh_path"])}
    return Stage("labels", fn, "nosp_hier_datagen: idea 09's depth-3 label trees, on the dataset's poses")


def train() -> Stage:
    """Plan Stage 2 Item 1: idea 09's recipe, unchanged, by its own script. The dataset's fingerprint
    is stamped afterwards, because this flow refuses to score a model not tied to its dataset."""
    def fn(ctx: Context):
        try:
            import onnx  # noqa: F401
            import onnxruntime  # noqa: F401
            import torch  # noqa: F401
        except ImportError as exc:
            raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
        from onnx_provenance import provenance_for_dataset, stamp_onnx

        models: Dict[str, str] = {}
        heldout = None
        hier_sha = po.sha256_file(Path(ctx.out["hier"]))
        for seed in ctx.p["seeds"]:
            out_dir = ctx.stage_dir / f"seed{seed}"
            fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", ctx.out["hier"], "--mesh", ctx.out["mesh"],
                    "--out-dir", out_dir, "--seed", str(seed), "--epochs", str(ctx.p["epochs"]),
                    "--views-holdout", str(ctx.p["views_holdout"]), "--device", "cpu"],
                   log=ctx.stage_dir / f"train_seed{seed}.log")
            run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
            if run["hier_sha256"] != hier_sha:
                raise fc.StepFailed(f"seed {seed} did not train on {ctx.out['hier']}")
            if int(run["split_seed"]) != CFG.split_seed:
                raise fc.StepFailed(f"the trainer's split seed is {run['split_seed']}; configs/beam.json records {CFG.split_seed}")
            if heldout is not None and run["holdout_view_indices"] != heldout:
                raise fc.StepFailed(f"seed {seed} held out other views than the seed before it")
            heldout = run["holdout_view_indices"]
            metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
            ctx.metrics[f"holdout_axis_accuracy_seed{seed}"] = round(float(metrics["best_holdout_axis_accuracy"]), 5)
            graph = out_dir / "model.onnx"
            stamp_onnx(graph, provenance_for_dataset(ctx.out["dataset"]))
            models[str(seed)] = str(graph)
        return {"models": models, "heldout": heldout}
    return Stage("train", fn, "train_recursive_predictor.py per seed: idea 09's recipe")


def expand() -> Stage:
    """Plan Stage 2 Item 2: the widest beam per seed on the held-out views. Narrower beams and the
    greedy tree are subsets of it, so every arm is read from one expansion."""
    def fn(ctx: Context):
        walk = B.tree_walker(S.require_binary(B.TREE_TOOL, "recursive-node-wise-with-view-selection"), Path(ctx.out["dataset"]),
                             ctx.stage_dir / "walks")
        dataset_sha = po.sha256_file(Path(ctx.out["dataset"]))
        out: Dict[str, Dict[int, List[B.Tree]]] = {}
        limit = B.candidate_count(CFG.gate_width, CFG.levels)
        for seed, graph in ctx.out["models"].items():
            if po.train_dataset_sha(Path(graph)) != dataset_sha:
                raise fc.StepFailed(f"{graph} is not bound to {ctx.out['dataset']}")
            out[seed] = B.beam_trees(ctx.out["heldout"], B.StepSession(Path(graph)), CFG.gate_width, CFG.levels, walk, f"seed{seed}")
            for view, trees in out[seed].items():
                if len(trees) > limit or trees[0].max_rank != 0:
                    raise fc.StepFailed(f"seed {seed} view {view}: {len(trees)} trees, first rank {trees[0].max_rank}: "
                                        f"the formula allows {limit}, and the first has to be the greedy tree")
        path = ctx.stage_dir / "trees.pkl"
        with open(path, "wb") as f:
            pickle.dump(out, f)
        return {"trees": str(path)}
    return Stage("expand", fn, "top-k splits per node at depth 2, the same rule for every view")


def trace() -> Stage:
    """The expensive half: nosp_pred_eval on every candidate. The tool holds one tree per view, so
    the i-th trees of all views share a run."""
    def fn(ctx: Context):
        costs: Dict[str, Dict[str, List[float]]] = {}
        provenance = []
        for seed, by_view in _load_trees(ctx).items():
            per_view: Dict[int, List[float]] = {view: [] for view in by_view}
            for i in range(max(len(trees) for trees in by_view.values())):
                batch = [trees[i] for trees in by_view.values() if i < len(trees)]
                got, _, prov = _score(ctx, f"seed{seed}_tree{i}", B.rows_of(batch), ctx.out["models"][seed])
                _same_views(got, [tree.view for tree in batch], f"seed {seed} tree {i}")
                provenance.append(prov.__dict__)
                for tree in batch:
                    per_view[tree.view].append(got[tree.view])
            costs[seed] = {str(view): values for view, values in per_view.items()}
        path = ctx.stage_dir / "candidate_costs.json"
        path.write_text(json.dumps(costs), encoding="utf-8")
        return {"candidate_costs": str(path), "prediction_provenance": provenance}
    return Stage("trace", fn, "nosp_pred_eval tree mode on every candidate tree")


def score_arms() -> Stage:
    """Plan Stage 2 Item 3: each arm's chosen trees, scored together by the one tool, one more time.
    A tree's cost here has to be the cost it was chosen on, or the choice read the wrong column."""
    def fn(ctx: Context):
        all_costs = json.loads(Path(ctx.out["candidate_costs"]).read_text(encoding="utf-8"))
        results: Dict[str, Dict] = {}
        provenance = list(ctx.out["prediction_provenance"])
        for seed, by_view in _load_trees(ctx).items():
            greedy = {view: trees[0] for view, trees in by_view.items()}
            arms: Dict[str, Dict[int, B.Tree]] = {"greedy": greedy}
            expected: Dict[str, Dict[int, float]] = {"greedy": {view: all_costs[seed][str(view)][0] for view in by_view}}
            traced: Dict[str, float] = {}
            for k in CFG.beam_widths:
                b1, b1_costs, b2, count = _choose(by_view, all_costs[seed], k)
                arms[f"b1_k{k}"], arms[f"b2_k{k}"] = b1, b2
                expected[f"b1_k{k}"] = b1_costs
                traced[f"k{k}"] = count / len(by_view)
            scored: Dict[str, Dict] = {}
            for name, chosen in arms.items():
                rows = B.rows_of(list(chosen.values()))
                costs, degenerate, prov = _score(ctx, f"seed{seed}_{name}", rows, ctx.out["models"][seed])
                _same_views(costs, ctx.out["heldout"], f"seed {seed} {name}")
                provenance.append(prov.__dict__)
                for view, cost in expected.get(name, {}).items():
                    if abs(costs[view] - cost) > MATCH_TOLERANCE * max(abs(cost), 1.0):
                        raise fc.StepFailed(f"seed {seed} {name} view {view}: scored {costs[view]}, chosen on {cost}")
                scored[name] = {"rows": rows, "degenerate": degenerate, "costs": {str(v): c for v, c in costs.items()},
                                "changed": sum(chosen[v] != greedy[v] for v in by_view)}
            results[seed] = {"traced_per_view": traced, "arms": scored}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(results), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score_arms", fn, "greedy, B1 and B2 per beam width: nosp_pred_eval tree mode on the same views and rays")


def parity() -> Stage:
    """Plan Stage 3 Item 4: the built trees against an all-triangles loop on a ray sample, by idea
    38's tool. A mismatch means the tree loses triangles, so nothing measured on it counts: ERROR."""
    def fn(ctx: Context):
        exe = S.require_binary(B.TREE_TOOL, "recursive-node-wise-with-view-selection")
        rays = hits = mismatches = 0
        for seed, scored in json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8")).items():
            for name, arm in scored["arms"].items():
                csv_path = ctx.stage_dir / f"seed{seed}_{name}.csv"
                B.write_rows(csv_path, arm["rows"])
                proc = fc.run([exe, "parity", "--dataset", ctx.out["dataset"], "--rows", csv_path,
                               "--max-views", str(ctx.p["parity_views"]), "--samples", str(ctx.p["parity_samples"])],
                              log=ctx.stage_dir / f"seed{seed}_{name}.log")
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
    return Stage("parity", fn, "every arm's built trees vs an all-triangles loop on a ray sample")


def summary() -> Stage:
    def fn(ctx: Context):
        scored = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        gate_arm = f"b1_k{CFG.gate_width}"
        names = [f"{arm}_k{k}" for k in CFG.beam_widths for arm in ("b1", "b2")]
        rows, table = [], []
        for seed in (str(s) for s in ctx.p["seeds"]):
            arms = scored[seed]["arms"]
            control = {int(v): c for v, c in arms["greedy"]["costs"].items()}
            ratios = {n: B.pooled_ratio({int(v): c for v, c in arms[n]["costs"].items()}, control) for n in names}
            traced = scored[seed]["traced_per_view"]
            rows.append({"unit": f"seed {seed}", "ratio_vs_greedy": ratios[gate_arm]})
            ctx.metrics[f"ratio_vs_greedy_seed{seed}"] = round(ratios[gate_arm], 5)
            for name in names:
                if name != gate_arm:
                    ctx.metrics[f"{name}_vs_greedy_seed{seed}"] = round(ratios[name], 5)
            for key, value in traced.items():
                ctx.metrics[f"trees_traced_per_view_{key}_seed{seed}"] = round(value, 3)
            cells = " | ".join(f"{ratios[n]:.5f}" for n in names)
            widths = " / ".join(f"{traced[f'k{k}']:.2f}" for k in CFG.beam_widths)
            changed = " / ".join(str(arms[n]["changed"]) for n in names)
            degenerate = " / ".join(str(arms[n]["degenerate"]) for n in ["greedy", *names])
            table.append(f"| {seed} | {cells} | {widths} | {changed} | {degenerate} |")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]))
        header = " | ".join(f"{n} / greedy" + (" (GATE)" if n == gate_arm else "") for n in names)
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"held-out views: {len(ctx.out['heldout'])}, tree levels: {CFG.levels}  ", f"gate: {GATE}  ",
                 f"{PROVISIONAL}.", "", f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 f"| seed | {header} | trees traced per view ({' / '.join(f'k={k}' for k in CFG.beam_widths)}) | "
                 f"views changed from greedy ({' / '.join(names)}) | degenerate views (greedy / {' / '.join(names)}) |",
                 "|---:|" + "---:|" * (len(names) + 3), *table, "",
                 "Only b1_k3 decides. B1 traces every candidate on the rays it is scored on, so it is an offline method "
                 "and contains the greedy tree: it cannot lose, and the gate asks for a margin. A view is degenerate when "
                 "at least one of its splits was refused, or it had none: SAH from that node down.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=PROVISIONAL)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(shells=None, datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(B.CONFIG.read_text(encoding="utf-8"))),
        # Views, rays, epochs and held-out views are the control's (idea 09).
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=4, views_holdout=6, parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), train(), expand(), trace(), score_arms(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
