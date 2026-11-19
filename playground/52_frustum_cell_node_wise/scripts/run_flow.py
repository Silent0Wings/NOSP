"""
Idea 52 - frustum cell node-wise, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_frustum_cell_node_wise.md

Idea 09's recursion over the frustum cells of ideas 12 and 25, so each cell chooses its own split
depth. A view's ladder is one whole-mesh tree per depth: depth d forces the top d levels of its
node-wise axis tree above SAH, and depth 0 is plain SAH. Every number is measured (rule 9), by one
tool on one view's rays, with the restart and duplicate overhead of ideas 12 and 25 charged:

    labels    greedy axis trees, x39_adaptive_tree label
    sweep     fcn_cell_depth_sweep on every configuration: each cell at each depth, on training views
    precheck  rule 4: can a perfect per-cell depth clear the overhead? Below 1 % on every
              configuration the flow ends FAIL "nothing to learn" before any training
    train     per seed: idea 09's plane model, then the per-cell depth model on the chosen configuration
    predict   per seed: both deployed graphs on the held-out views
    score     fcn_cell_depth_sweep score: the model's picks, the same tree whole-view, the same tree on SAH
    parity    every rung against a loop over all triangles and BruteForceIndex on a sample
    summary   the one deciding stage

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Sequence

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import numpy as np  # noqa: E402

import cell_tool as T  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_cell_model as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = T.load_config()

GATE = ("for every seed: pooled per-cell model net gain (restart and duplicate overhead charged) over the whole-view "
        "tree at equal node count on the held-out views >= 1 %")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("net_gain_pct", ">=", CFG.gate_min_net_gain_pct),),
    quantifier_phrase="for every seed:",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline="whole-view tree of equal node count over the same poses",
    notes=f"pooled measured cost over the held-out views; the whole-view tree is the plane model's own tree at depth "
          f"{CFG.levels}, and no cell's tree forces more nodes than it. Thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 5: the repository's frozen cost weights
WORKLOAD_LANE = {"W_ray": 0, "W_cull": 1}
SCORE_KEYS = {"W_ray": ("net_ray", "gross_ray", "whole_ray", "sah_ray"), "W_cull": ("net_cull", "gross_cull", "whole_cull", "sah_cull")}
TOOL_REL_TOL = 1e-6


# -- helpers --------------------------------------------------------------------------------

def _tool() -> Path:
    return S.require_binary(T.SWEEP_TOOL, "frustum-cell-node-wise")


def _x39() -> Path:
    return S.require_binary(T.TREE_TOOL, "recursive-node-wise-adaptive-depth")


def _threads(ctx: Context) -> str:
    return str(int(ctx.p.get("threads") or 0) or max(1, (os.cpu_count() or 2) - 2))


def _split(ctx: Context):
    return T.split_views(ctx.out["view_count"], ctx.p["views_holdout"], CFG.split_seed)


def _names(ctx: Context) -> Sequence[str]:
    return CFG.quick_names if ctx.p["configs"] == "quick" else CFG.names


def _views_file(path: Path, views: Sequence[int]) -> Path:
    path.write_text("".join(f"{int(v)}\n" for v in views), encoding="utf-8")
    return path


def _sweep(ctx: Context, rows_csv: Path, views: Sequence[int], names: Sequence[str], out_dir: Path, tag: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    configs = out_dir / "configs.txt"
    configs.write_text("".join(f"{n}\n" for n in names), encoding="utf-8")
    views_file = _views_file(out_dir / "views.txt", views)
    fc.run([_tool(), "sweep", "--dataset", ctx.out["dataset"], "--rows", rows_csv, "--views", views_file, "--levels", str(CFG.levels),
            "--configs", configs, "--out-dir", out_dir, "--threads", _threads(ctx)], log=ctx.stage_dir / f"{tag}.log")


# -- stages ---------------------------------------------------------------------------------

def labels() -> Stage:
    """The axis trees the pre-check's oracle stands on, from idea 39's tool on the dataset's own poses."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        out = ctx.stage_dir / "labels.csv"
        fc.run([_x39(), "label", "--dataset", ds, "--out", out, "--levels", str(CFG.levels), "--threads", _threads(ctx)],
               log=ctx.stage_dir / "labels.log")
        return {"label_rows": str(out), "view_count": int(prov["record_count"])}
    return Stage("labels", fn, f"x39_adaptive_tree label, {CFG.levels} levels")


def sweep() -> Stage:
    """Every configuration on the label trees, training views only: the pre-check and the choice of
    configuration may not see a held-out view. The whole-view column has to equal idea 39's scorer,
    which is nosp_pred_eval's kernel, or nothing here means what it says."""
    def fn(ctx: Context):
        train, _ = _split(ctx)
        out_dir = ctx.stage_dir / "tables"
        rows_csv = Path(ctx.out["label_rows"])
        _sweep(ctx, rows_csv, train, _names(ctx), out_dir, "sweep")
        whole = T.read_whole(out_dir / "whole_view.csv", train, CFG.levels)
        kept = [r for r in T.read_tree_rows(rows_csv) if int(r[0]) in set(train)]
        kept_csv = ctx.stage_dir / "train_label_rows.csv"
        TR.write_rows(kept_csv, kept)
        scored = ctx.stage_dir / "x39_score.csv"
        fc.run([_x39(), "score", "--dataset", ctx.out["dataset"], "--rows", kept_csv, "--out", scored, "--threads", _threads(ctx)],
               log=ctx.stage_dir / "x39_score.log")
        checked = 0
        for view, row in T.read_score(scored).items():
            mine = whole.cost[whole.views.index(view), CFG.levels, 0]
            if abs(mine - row["cost"]) > TOOL_REL_TOL * row["cost"]:
                raise fc.StepFailed(f"view {view}: whole-view cost {mine}, x39_adaptive_tree score {row['cost']}")
            checked += 1
        if not checked:
            raise fc.StepFailed("the label trees hold no split on any training view, so the cross-check checked nothing")
        ctx.metrics["whole_view_checked_against_x39"] = float(checked)
        return {"sweep_dir": str(out_dir)}
    return Stage("sweep", fn, "fcn_cell_depth_sweep on every configuration, training views; whole view checked against x39_adaptive_tree score")


def precheck() -> Stage:
    """Rule 4: is there anything to learn? A quick run reports the gain and continues, since it has
    to prove the stages after this one."""
    def fn(ctx: Context):
        train, _ = _split(ctx)
        directory = Path(ctx.out["sweep_dir"])
        whole = T.read_whole(directory / "whole_view.csv", train, CFG.levels)
        rows: List[T.PrecheckRow] = []
        for name in _names(ctx):
            rows += T.precheck_rows(name, T.read_cells(directory, name, train, CFG.levels), whole)
        rank = T.ranked(rows)
        best = max(rank, key=lambda r: r.net_gain_pct)
        passing = T.clears(rows, CFG.precheck_min_net_gain_pct)
        chosen = T.pick_configuration(rows, CFG.precheck_min_net_gain_pct)
        lines = [f"# {ctx.idea.name} - pre-check ({ctx.mode} run)", "", f"dataset: `{ctx.out['dataset']}`  ",
                 f"training views: {len(train)}, depths 0..{CFG.levels}, configurations: {len(_names(ctx))}  ", "",
                 f"Gains in %, pooled over the training views. Baseline: the whole-view label tree at depth {CFG.levels}. "
                 "`net` is the oracle per-cell depth with restarts and duplicates charged, `best shell` the same on the best single camera "
                 "distance (reported, the pre-check reads the pooled column), `gross` the same as `net` without the overhead, "
                 f"`top only` every cell at depth {CFG.levels} with them charged. `vs SAH` compares with the whole view on plain SAH "
                 "(reported, not gated). Depth share: oracle picks per depth, over cells where depth changes the cost.", "",
                 "| configuration | workload | net | best shell | gross | top only | net vs SAH | baseline vs SAH | depth share % | flag |",
                 "|---|---|---:|---:|---:|---:|---:|---:|---|---|", *(T.format_row(r) for r in rows), "",
                 f"**Best: {best.config} {best.workload}, oracle net gain {best.net_gain_pct:.3f} % (required >= "
                 f"{CFG.precheck_min_net_gain_pct} % on at least one configuration). {len(passing)} of {len(rank)} ranked rows clear it.**", "",
                 f"Configuration for the model stage, chosen on training views only: {chosen.config} ({chosen.workload}).", ""]
        (ctx.stage_dir / "precheck.md").write_text("\n".join(lines), encoding="utf-8")
        (ctx.stage_dir / "precheck_rows.json").write_text(json.dumps([asdict(r) for r in rows], indent=1), encoding="utf-8")
        print("\n".join(lines))
        for workload in T.WORKLOADS:
            pool = [r for r in rank if r.workload == workload]
            if pool:
                top = max(pool, key=lambda r: r.net_gain_pct)
                ctx.metrics[f"precheck_best_net_gain_pct_{workload}"] = round(top.net_gain_pct, 4)
                ctx.metrics[f"precheck_best_gross_gain_pct_{workload}"] = round(top.gross_gain_pct, 4)
                ctx.metrics[f"precheck_best_shell_gain_pct_{workload}"] = round(max(r.best_shell_gain_pct for r in pool), 4)
                ctx.metrics[f"precheck_oracle_vs_sah_pct_{workload}"] = round(top.oracle_vs_sah_pct, 4)
                ctx.metrics[f"precheck_whole_vs_sah_pct_{workload}"] = round(top.whole_vs_sah_pct, 4)
        if not passing and ctx.p["precheck_stops"]:
            raise GateFailed(f"nothing to learn: best oracle per-cell depth net gain {best.net_gain_pct:.3f} % ({best.config}, {best.workload}) "
                             f"< {CFG.precheck_min_net_gain_pct} % on every one of {len(rank)} ranked configuration x workload rows, on "
                             f"training views; that oracle against the whole view on plain SAH {best.oracle_vs_sah_pct:.3f} %, "
                             f"the baseline against SAH {best.whole_vs_sah_pct:.3f} %; {PROVISIONAL}",
                             {"precheck_best_net_gain_pct": round(best.net_gain_pct, 4),
                              "precheck_best_oracle_vs_sah_pct": round(best.oracle_vs_sah_pct, 4),
                              "precheck_rows_clearing": float(len(passing)),
                              "precheck_rows_ranked": float(len(rank))})
        ctx.metrics["precheck_rows_clearing"] = float(len(passing))
        return {"chosen_config": chosen.config, "chosen_workload": chosen.workload}
    return Stage("precheck", fn, f"oracle per-cell depth net gain >= {CFG.precheck_min_net_gain_pct} % on at least one configuration (rule 4)")


def train_models() -> Stage:
    """Per seed, on training views only: the plane model on the label trees, its own rollout, the
    sweep of those trees on the chosen configuration, and the depth model on what that measured.
    The depth labels come from the trees the model will really stand on, not from the labels."""
    def fn(ctx: Context):
        if TR.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model cannot be run "
                             "(rule 9: no stand-in predictions)")
        dataset = Path(ctx.out["dataset"])
        train, _ = _split(ctx)
        name, workload = ctx.out["chosen_config"], ctx.out["chosen_workload"]
        tiles, slices, _, _ = T.parse_name(name)
        rows = [r for r in T.read_tree_rows(Path(ctx.out["label_rows"])) if int(r[0]) in set(train)]
        walk = TR.tree_walker(_x39(), dataset, ctx.stage_dir / "walks")
        batch = TR.plane_batch(walk(rows, train, "labels"), rows, CFG.levels)
        roots = walk([], train, "roots")
        inputs = TR.depth_inputs(np.stack([roots[v][0]["camera"] for v in train]), tiles, slices)
        models: Dict[str, Dict[str, str]] = {}
        for seed in ctx.p["seeds"]:
            seed_dir = ctx.stage_dir / f"seed{seed}"
            plane = TR.train_plane_model(batch, seed=seed, epochs=ctx.p["epochs"], out_dir=seed_dir, dataset=dataset)
            predicted = TR.predict_planes(train, TR.PlaneSession(Path(str(plane["onnx"]))), CFG.levels, walk, f"train_seed{seed}")
            rows_csv = seed_dir / "train_trees.csv"
            TR.write_rows(rows_csv, predicted)
            _sweep(ctx, rows_csv, train, [name], seed_dir / "tables", f"sweep_seed{seed}")
            table = T.read_cells(seed_dir / "tables", name, train, CFG.levels)
            cost = table.cost[:, :, :, WORKLOAD_LANE[workload]]
            useful = T.informative_cells(cost)
            depth = TR.train_depth_model(inputs[useful], T.oracle_depths(cost)[useful], levels=CFG.levels, seed=seed, epochs=ctx.p["epochs"],
                                         out_dir=seed_dir, dataset=dataset)
            print(f"seed {seed}: plane loss {plane['first_loss']:.4f} -> {plane['final_loss']:.4f}; depth loss "
                  f"{depth['first_loss']:.4f} -> {depth['final_loss']:.4f} on {depth['rows']} cells")
            models[str(seed)] = {"plane": str(plane["onnx"]), "depth": str(depth["onnx"])}
        return {"models": models}
    return Stage("train", fn, "per seed: plane model, then the per-cell depth model on the chosen configuration")


def predict() -> Stage:
    """The deployed graphs on the held-out views. Their own trees are swept too, for the per-cell
    oracle on them, a ceiling that is reported and never reaches training."""
    def fn(ctx: Context):
        dataset = Path(ctx.out["dataset"])
        _, heldout = _split(ctx)
        name = ctx.out["chosen_config"]
        tiles, slices, _, _ = T.parse_name(name)
        sha = po.sha256_file(dataset)
        walk = TR.tree_walker(_x39(), dataset, ctx.stage_dir / "walks")
        roots = walk([], heldout, "roots")
        inputs = TR.depth_inputs(np.stack([roots[v][0]["camera"] for v in heldout]), tiles, slices)
        lane = WORKLOAD_LANE[ctx.out["chosen_workload"]]
        files: Dict[str, Dict[str, str]] = {}
        provenance: List[Dict[str, Any]] = []
        for seed in ctx.p["seeds"]:
            model = ctx.out["models"][str(seed)]
            for path in model.values():
                if po.train_dataset_sha(Path(path)) != sha:
                    raise fc.StepFailed(f"{path} was not trained on {dataset}")
            seed_dir = ctx.stage_dir / f"seed{seed}"
            seed_dir.mkdir(parents=True, exist_ok=True)
            rows = TR.predict_planes(heldout, TR.PlaneSession(Path(model["plane"])), CFG.levels, walk, f"heldout_seed{seed}")
            rows_csv = seed_dir / "trees.csv"
            provenance.append(po.write_predictions_csv(rows_csv, "tree", rows, onnx=Path(model["plane"]), model_sha256=po.sha256_file(Path(model["plane"])),
                                                       train_sha256=sha, eval_sha256=sha).__dict__)
            depth_sha = po.sha256_file(Path(model["depth"]))
            picks = TR.predict_depths(Path(model["depth"]), inputs, CFG.levels)
            picks_csv = seed_dir / "picks.csv"
            count = T.write_picks(picks_csv, heldout, picks, {"nosp_cell_depth_picks": "v1", "model_sha256": depth_sha, "train_dataset_sha256": sha, "eval_dataset_sha256": sha})
            provenance.append(po.PredictionProvenance(csv=str(picks_csv), onnx=model["depth"], mode="cell_depth", rows=count, model_sha256=depth_sha,
                                                      train_dataset_sha256=sha, eval_dataset_sha256=sha).__dict__)
            _sweep(ctx, rows_csv, heldout, [name], seed_dir / "tables", f"sweep_seed{seed}")
            table = T.read_cells(seed_dir / "tables", name, heldout, CFG.levels)
            oracle_csv = seed_dir / "oracle_picks.csv"
            T.write_picks(oracle_csv, heldout, T.oracle_depths(table.cost[:, :, :, lane]), {"nosp_cell_depth_picks": "v1", "source": "oracle on these trees"})
            files[str(seed)] = {"rows": str(rows_csv), "picks": str(picks_csv), "oracle_picks": str(oracle_csv), "tables": str(seed_dir / "tables")}
        return {"predicted": files, "prediction_provenance": provenance}
    return Stage("predict", fn, "both deployed graphs on the held-out views, per seed")


def score() -> Stage:
    """Fairness (plan Stage 3 Item 5): every arm by one tool on the same views and rays. The tool's
    oracle sum must equal this file's sum over the sweep's table, or the table's arithmetic is wrong."""
    def fn(ctx: Context):
        _, heldout = _split(ctx)
        name, workload = ctx.out["chosen_config"], ctx.out["chosen_workload"]
        views_file = _views_file(ctx.stage_dir / "views.txt", heldout)
        results: Dict[str, Dict[str, str]] = {}
        for seed, files in ctx.out["predicted"].items():
            results[seed] = {}
            for arm, picks in (("model", files["picks"]), ("oracle", files["oracle_picks"])):
                out = ctx.stage_dir / f"seed{seed}_{arm}.csv"
                fc.run([_tool(), "score", "--dataset", ctx.out["dataset"], "--rows", files["rows"], "--views", views_file, "--levels", str(CFG.levels),
                        "--config", name, "--picks", picks, "--out", out, "--threads", _threads(ctx)], log=ctx.stage_dir / f"seed{seed}_{arm}.log")
                results[seed][arm] = str(out)
            table = T.read_cells(Path(files["tables"]), name, heldout, CFG.levels)
            lane = WORKLOAD_LANE[workload]
            summed = float(table.cost[:, :, :, lane].min(axis=2).sum() + table.overhead[:, lane].sum())
            scored = T.pooled(T.read_score(Path(results[seed]["oracle"])), SCORE_KEYS[workload][0])
            if abs(summed - scored) > TOOL_REL_TOL * scored:
                raise fc.StepFailed(f"seed {seed}: the oracle sums to {summed} on the table and {scored} on the tool")
        return {"scores": results}
    return Stage("score", fn, "fcn_cell_depth_sweep score on every seed's picks, the whole view and SAH")


def parity() -> Stage:
    """Plan Stage 3 Item 5: every rung of the label trees and of every seed's trees against a loop
    over all triangles and against BruteForceIndex. A mismatch exits 1, which ends the flow: ERROR."""
    def fn(ctx: Context):
        _, heldout = _split(ctx)
        views_file = _views_file(ctx.stage_dir / "views.txt", heldout)
        sources = {"labels": ctx.out["label_rows"], **{f"seed{s}": f["rows"] for s, f in ctx.out["predicted"].items()}}
        totals = {"rays": 0, "hits": 0, "cull_queries": 0}
        for tag, rows_csv in sources.items():
            proc = fc.run([_tool(), "parity", "--dataset", ctx.out["dataset"], "--rows", rows_csv, "--views", views_file, "--levels", str(CFG.levels),
                           "--config", ctx.out["chosen_config"], "--max-views", str(ctx.p["parity_views"]), "--samples", str(ctx.p["parity_samples"])],
                          log=ctx.stage_dir / f"{tag}.log")
            fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
            for key in totals:
                totals[key] += int(fields[key])
        if not totals["hits"]:
            raise fc.StepFailed("the parity sample hit no triangle, so it checked nothing")
        for key, value in totals.items():
            ctx.metrics[f"parity_{key}"] = float(value)
        ctx.metrics["parity_mismatches"] = 0.0  # any mismatch has already ended the flow
        return {}
    return Stage("parity", fn, "every rung vs an all-triangles loop and BruteForceIndex, on a sample")


def gain_row(seed: str, model: Dict[int, Dict[str, float]], oracle: Dict[int, Dict[str, float]], workload: str) -> Dict[str, float]:
    """One seed's numbers, all from the tool's score tables. Only `net_gain_pct` is gated."""
    net, gross, whole, sah = SCORE_KEYS[workload]
    return {
        "unit": f"seed {seed}",
        "net_gain_pct": T.net_gain_pct(T.pooled(model, net), T.pooled(model, whole)),
        "gross_gain_pct": T.net_gain_pct(T.pooled(model, gross), T.pooled(model, whole)),
        "oracle_net_gain_pct": T.net_gain_pct(T.pooled(oracle, net), T.pooled(oracle, whole)),
        "arm_vs_sah_pct": T.net_gain_pct(T.pooled(model, net), T.pooled(model, sah)),
        "whole_vs_sah_pct": T.net_gain_pct(T.pooled(model, whole), T.pooled(model, sah)),
        "pick_nodes_ratio": T.pooled(model, "pick_bvh_nodes") / T.pooled(model, "whole_bvh_nodes"),
        "stored_nodes_ratio": T.pooled(model, "stored_bvh_nodes") / T.pooled(model, "whole_bvh_nodes"),
        "refused": T.pooled(model, "refused"),
    }


def summary() -> Stage:
    def fn(ctx: Context):
        _, heldout = _split(ctx)
        workload = ctx.out["chosen_workload"]
        rows: List[Dict[str, float]] = []
        for seed in (str(s) for s in ctx.p["seeds"]):
            model = T.read_score(Path(ctx.out["scores"][seed]["model"]))
            oracle = T.read_score(Path(ctx.out["scores"][seed]["oracle"]))
            if set(model) != set(heldout) or set(oracle) != set(heldout):
                raise fc.StepFailed(f"seed {seed} was not scored on exactly the held-out views")
            rows.append(gain_row(seed, model, oracle, workload))
        for row in rows:
            seed = row["unit"].split()[-1]
            for key in ("net_gain_pct", "gross_gain_pct", "oracle_net_gain_pct", "arm_vs_sah_pct", "whole_vs_sah_pct", "pick_nodes_ratio", "stored_nodes_ratio"):
                ctx.metrics[f"{key}_seed{seed}"] = round(float(row[key]), 5)
        result = GATE_SPEC.evaluate([{"unit": r["unit"], "net_gain_pct": r["net_gain_pct"]} for r in rows], expected=len(ctx.p["seeds"]))
        versus = ", ".join(f"{r['unit']} {r['arm_vs_sah_pct']:.3f} %" for r in rows)
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"configuration: {ctx.out['chosen_config']}, chosen on training views; workload: {workload}  ",
                 f"held-out views: {len(heldout)}, depths 0..{CFG.levels}  ", f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | net gain % (GATE) | gross gain % | oracle net gain % on these trees | arm vs whole-view SAH % | "
                 "baseline vs whole-view SAH % | cell's tree nodes / whole | stored nodes / whole | refused splits |",
                 "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
                 *(f"| {r['unit'].split()[-1]} | {r['net_gain_pct']:.3f} | {r['gross_gain_pct']:.3f} | {r['oracle_net_gain_pct']:.3f} | "
                   f"{r['arm_vs_sah_pct']:.3f} | {r['whole_vs_sah_pct']:.3f} | {r['pick_nodes_ratio']:.4f} | {r['stored_nodes_ratio']:.4f} | "
                   f"{int(r['refused'])} |" for r in rows), "",
                 "Only the gate column decides. A positive gain means a lower cost than the baseline. Equal node count here: no cell's tree "
                 "forces more nodes than the whole-view tree, and the node column measures the built BVHs traversed. A view that "
                 "uses several depths stores several trees, which the stored column measures; that storage is not charged to the gate.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                               note=f"arm vs whole-view SAH cost (reported, not gated): {versus}; {PROVISIONAL}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow. Views, rays, epochs,
        # held-out views and shells are the control's (idea 09).
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42], threads=0,
                    config=json.loads(T.CONFIG.read_text(encoding="utf-8"))),
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, configs="all", precheck_stops=True, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=2, views_holdout=6, configs="quick", precheck_stops=False,
                   parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), sweep(), precheck(), train_models(), predict(), score(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
