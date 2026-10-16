"""
Idea 06 - multi-level mixed-family labels, declared on the shared pipeline engine
(rebuild: .ignore/implementation/plan_fake_data_idea_06.md).

Every number is measured. nosp_hier_datagen labels each view with a greedy depth
<= 3 tree in which every node picks the cheapest of all 5 split families
(node-local scoring, node-local PCA frame; owner decisions 2026-10-15). nosp_pred_eval's
tree mode resolves any family-parameterised tree node by node on the node's own
triangles, builds the WHOLE tree (BuildWithSplitTree) and traces every ray of the
view: that is C_opt for the label tree and C_pred for the model's own ONNX tree.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import csv
import json
import sys
from pathlib import Path
from statistics import mean, pstdev

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import family_root as F  # type: ignore # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import model as M  # noqa: E402
import stages as S  # type: ignore # noqa: E402
from dataset_preprocessor import make_splits, read_dataset  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

SPLITS = F.SPLITS
REQUIRED_ETA = 0.85
G1_MIN_HEADROOM_PCT = 1.0
ALL_FAMILIES = "axis,view_depth,camera_frame,free_oriented,pca"
FIXED_TREE_CANDIDATES = 16
CROSSCHECK_GAP_PTS = 0.5    # plan_fake_data_idea_06 stage 3: a larger gap at any depth is a caveat   # label trees of evenly spaced train views, each scored on all train views

GATE = ("hierarchical headroom >= 1 % over SAH (audit), then a trained multi-level predictor clearing mean "
        "eta >= 0.85 on all 3 seeds x 2 splits (finalized in stage 'summary')")

SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("meanEta", ">=", REQUIRED_ETA),),
    quantifier_phrase="on all 3 seeds x 2 splits",
    min_units=3 * len(SPLITS), model_scored=True,
    baseline="SAH (eta = 0), the per-view label tree (eta = 1), the best fixed tree chosen on train views "
             "and the label root alone",
    min_seeds_full=3,
    notes="meanEta = nosp_pred_eval tree-mode population (a) per-view mean; C_opt = the label tree's "
          "whole-tree cost, C_pred = the predicted tree's, both built and traced on every ray")


# -- helpers --------------------------------------------------------------------------

def _records(ctx: Context) -> np.ndarray:
    return read_dataset(Path(ctx.out["dataset"]))[1]


def _labels(ctx: Context):
    try:
        return M.load_tree_labels(Path(ctx.out["hier"]), len(_records(ctx)))
    except M.TreeLabelError as exc:
        raise Incomplete(f"no mixed-family tree labels: {exc}")


def _score(ctx: Context, name: str, rows, split_name: str):
    """Write a fingerprinted tree CSV of `rows` and score it; returns (json, views csv rows)."""
    import predict_onnx as po
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    po.write_predictions_csv(pred, "tree", rows, onnx=Path("none"), model_sha256=name,
                             train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", ctx.out["hier"], "--predictions", pred,
                   "--out", prefix, "--required-eta", str(REQUIRED_ETA), "--split-name", split_name],
                  log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    data = json.loads(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = list(csv.DictReader(f))
    return data, views


# -- stages -----------------------------------------------------------------------------

def hier_datagen() -> Stage:
    """Mixed-family label trees for exactly the dataset's views (pose parity checked by the tool)."""
    def fn(ctx: Context):
        exe = S.require_binary("nosp_hier_datagen.exe", "multi-level-mixed-family-labels")
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if prov.get("radius_mode", "fixed") != "fixed" or prov.get("orbit_path_kind", "scatter") != "scatter":
            raise Incomplete("nosp_hier_datagen labels the fixed-radius scatter orbit only; the dataset is "
                             f"{prov.get('radius_mode')}/{prov.get('orbit_path_kind')}")
        out = Path(str(ds) + f".d{ctx.p['max_depth']}_all.hier")
        stamp = Path(str(out) + ".sha256")
        key = fc.sha256_file(exe) + fc.sha256_file(ds)
        if out.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == key:
            print(f"label trees already generated by this build for this dataset, reusing: {out}")
        else:
            fc.run([exe, "--mesh", prov["mesh_path"], "--out", out, "--views", str(len(_records(ctx))),
                    "--rays", str(ctx.p["rays"]), "--seed", str(ctx.p["datagen_seed"]),
                    "--max-depth", str(ctx.p["max_depth"]), "--families", ALL_FAMILIES, "--dataset", ds],
                   log=ctx.stage_dir / "hier_datagen.log")
            stamp.write_text(key + "\n", encoding="utf-8")
        return {"hier": str(out)}
    return Stage("hier", fn, "nosp_hier_datagen --families (all 5) on the dataset's own poses (v2 label trees)")


def audit() -> Stage:
    """Label trees truncated at depth 1, 2, 3, each built and traced whole (tree mode)."""
    def fn(ctx: Context):
        present, family, params, info = _labels(ctx)
        views = list(range(len(present)))
        lines = [f"# {ctx.idea.name} - hierarchical headroom audit (G1, {ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"labels: `{ctx.out['hier']}`  ",
                 f"views: {len(views)}  ", "",
                 "| tree | views | mean C/C_SAH | mean headroom % | pooled headroom % |", "|---|---:|---:|---:|---:|"]
        g1 = None
        ladder = {}
        for d in (1, 2, 3):
            data, rows = _score(ctx, f"label_depth{d}", M.tree_rows(views, M.truncated(present, d), family, params),
                                f"label tree depth <= {d}")
            sah = np.array([float(r["sah_cost_dataset"]) for r in rows])
            cost = np.array([float(r["pred_cost"]) for r in rows])
            hr = (sah - cost) / sah * 100.0
            pooled = 100.0 * (1.0 - cost.sum() / sah.sum())
            ladder[d] = float(np.mean(cost / sah))
            lines.append(f"| label depth <= {d} | {len(rows)} | {ladder[d]:.5f} | {hr.mean():.3f} | {pooled:.3f} |")
            if d == 3:
                g1 = float(hr.mean())
                ctx.metrics["g1_pooled_headroom_pct"] = round(float(pooled), 4)
        wins = info["wins_by_depth"]
        names = ["axis", "view_depth", "camera_frame", "free_oriented", "pca"]
        lines += ["", f"**G1: mean per-view headroom of the full label tree over SAH = {g1:.3f} % "
                      f"(required >= {G1_MIN_HEADROOM_PCT} %)**", "",
                  "Per-depth family wins (internal nodes):", "",
                  "| depth | " + " | ".join(names) + " |", "|---:|" + "---:|" * len(names)]
        for d, row in enumerate(wins):
            if sum(row):
                lines.append(f"| {d} | " + " | ".join(str(x) for x in row) + " |")
        report = ctx.stage_dir / "hier_audit.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        ctx.metrics["g1_mean_headroom_pct"] = round(g1, 4)
        for d, r in ladder.items():
            ctx.metrics[f"label_meanRatio_d{d}"] = round(r, 5)
        return {"g1_mean_headroom_pct": g1, "label_ladder": ladder}
    return Stage("audit", fn, "label trees at depth 1/2/3 built and traced whole; per-depth family wins (G1)")


def crosscheck_08() -> Stage:
    """Axis-only depth ladder of THIS labeler (nosp_hier_datagen --families axis,
    trees truncated at depth 1/2/3, scored whole by nosp_pred_eval) against idea 08's
    budget ladder (nosp_depthplane_datagen costByBudget) on the same poses. A gap
    above CROSSCHECK_GAP_PTS points of mean C/C_SAH at any depth is a caveat printed
    before G1 (the two labelers would disagree on the same physics). Never a verdict."""
    def fn(ctx: Context):
        import nosp_depthplane_schema as dp  # type: ignore
        exe_h = S.require_binary("nosp_hier_datagen.exe", "multi-level-mixed-family-labels")
        exe_d = S.require_binary("nosp_depthplane_datagen.exe", "depth-and-plane-predictor")
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        recs = _records(ctx)
        n = len(recs)

        axis_hier = Path(str(ds) + f".d{ctx.p['max_depth']}_axis.hier")
        key = fc.sha256_file(exe_h) + fc.sha256_file(ds)
        stamp = Path(str(axis_hier) + ".sha256")
        if not (axis_hier.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == key):
            fc.run([exe_h, "--mesh", prov["mesh_path"], "--out", axis_hier, "--views", str(n),
                    "--rays", str(ctx.p["rays"]), "--seed", str(ctx.p["datagen_seed"]),
                    "--max-depth", str(ctx.p["max_depth"]), "--families", "axis", "--dataset", ds],
                   log=ctx.stage_dir / "hier_axis.log")
            stamp.write_text(key + "\n", encoding="utf-8")

        nospdp = Path(str(ds) + ".ladder08.nospdp")
        key_d = fc.sha256_file(exe_d) + f":{n}:{ctx.p['rays']}:{ctx.p['datagen_seed']}"
        stamp_d = Path(str(nospdp) + ".key")
        if not (nospdp.is_file() and stamp_d.is_file() and stamp_d.read_text(encoding="utf-8").strip() == key_d):
            fc.run([exe_d, "--out", nospdp, "--views", str(n), "--rays", str(ctx.p["rays"]),
                    "--seed", str(ctx.p["datagen_seed"]), "--radius-scales", "1", "--max-budget", "3"],
                   log=ctx.stage_dir / "depthplane.log")
            stamp_d.write_text(key_d + "\n", encoding="utf-8")
        ladder = dp.read_dataset(nospdp).records

        lines = [f"# {ctx.idea.name} - crosscheck_08 ({ctx.mode} run)", "",
                 f"this labeler (axis only): `{axis_hier.name}`; idea 08: `{nospdp.name}` "
                 f"(nosp_depthplane_datagen, one shell at scale 1)", ""]
        fields = ("posX", "posY", "posZ", "rotW", "rotX", "rotY", "rotZ")
        same = len(ladder) == n and all(
            np.array_equal(np.asarray(ladder[f], np.float32), np.asarray(recs["pose"][f], np.float32))
            for f in fields)
        if not same:
            lines.append(f"**Not comparable:** the two datasets do not hold the same poses ({len(ladder)} vs {n} "
                         f"views, or different values); no gap is computed.")
            (ctx.stage_dir / "crosscheck_08.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("\n".join(lines))
            return {"crosscheck_08": {"comparable": False}}
        sah = recs["sahCost"].astype(np.float64)
        sah08 = ladder["sahCost"].astype(np.float64)
        sah_rel = float(np.max(np.abs(sah08 - sah) / sah))
        present, family, params, _ = M.load_tree_labels(axis_hier, n)
        views = list(range(n))
        lines += [f"poses: {n} views, bit-identical in both files; SAH max rel diff {sah_rel:.3e}", "",
                  "| depth | this labeler (axis-only tree) mean C/C_SAH | idea 08 budget ladder mean C/C_SAH | gap (points) |",
                  "|---:|---:|---:|---:|"]
        out = {"comparable": True, "sah_max_rel_diff": sah_rel, "rows": []}
        worst = 0.0
        for d in (1, 2, 3):
            _, rows = _score(ctx, f"axis_depth{d}", M.tree_rows(views, M.truncated(present, d), family, params),
                             f"axis-only label tree depth <= {d}")
            ours = _mean_ratio(rows)
            theirs = float(np.mean(ladder["costByBudget"][:, d].astype(np.float64) / sah08))
            gap = 100.0 * (ours - theirs)
            worst = max(worst, abs(gap))
            out["rows"].append({"depth": d, "ours": ours, "idea08": theirs, "gap_pts": gap})
            lines.append(f"| {d} | {ours:.5f} | {theirs:.5f} | {gap:+.3f} |")
        lines.append("")
        if worst > CROSSCHECK_GAP_PTS:
            lines.append(f"**Caveat:** the labelers differ by up to {worst:.3f} points of C/C_SAH "
                         f"(> {CROSSCHECK_GAP_PTS}); read G1 with that in mind.")
        else:
            lines.append(f"Agreement within {CROSSCHECK_GAP_PTS} points at every depth (worst {worst:.3f}).")
        (ctx.stage_dir / "crosscheck_08.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        ctx.metrics["crosscheck_08_worst_gap_pts"] = round(worst, 4)
        return {"crosscheck_08": out}
    return Stage("crosscheck_08", fn, "axis-only ladder of this labeler vs idea 08's budget ladder, same poses")


def reaudit() -> Stage:
    def fn(ctx: Context):
        g1 = ctx.out["g1_mean_headroom_pct"]
        if not (g1 >= G1_MIN_HEADROOM_PCT):
            raise GateFailed(f"G1: mean hierarchical headroom {g1:.3f} % < {G1_MIN_HEADROOM_PCT} %; "
                             f"nothing to learn", {"g1_mean_headroom_pct": round(g1, 4)})
        return {"g1_passed": True}
    return Stage("reaudit", fn, f"G1 go/no-go: mean hierarchical headroom >= {G1_MIN_HEADROOM_PCT} %")


def train() -> Stage:
    def fn(ctx: Context):
        try:
            import torch  # noqa: F401
        except ImportError:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        recs = _records(ctx)
        present, family, params, _ = _labels(ctx)
        split_file = ctx.stage_dir / "split_indices.json"
        splits = {s: {k: [int(i) for i in v] for k, v in make_splits(recs, s).as_dict().items()} for s in SPLITS}
        split_file.write_text(json.dumps(splits), encoding="utf-8")
        exports = {}
        for split in SPLITS:
            for seed in ctx.p["seeds"]:
                info = M.train_one(recs, present, family, params, splits[split], seed=seed, epochs=ctx.p["epochs"],
                                   out_dir=ctx.stage_dir / split / f"seed{seed}", dataset=Path(ctx.out["dataset"]))
                print(f"{split} seed {seed}: train {info['train_views']} views, val present acc "
                      f"{info.get('val_present_acc')}, val family acc {info.get('val_family_acc_on_present')}")
                exports.setdefault(split, []).append(info)
        return {"onnx_exports": exports, "split_indices": str(split_file)}
    return Stage("train", fn, "one-shot MLP pose -> depth-3 mixed-family tree, per seed x split; ONNX")


def _split_indices(ctx: Context):
    return json.loads(Path(ctx.out["split_indices"]).read_text(encoding="utf-8"))


def _encode(ctx: Context, split: str, export: dict):
    test = _split_indices(ctx)[split]["test"]
    return M.encode(_records(ctx), test, Path(export["stats"])), test


def _mean_ratio(rows) -> float:
    return float(np.mean([float(r["pred_cost"]) / float(r["sah_cost_dataset"]) for r in rows]))


def baselines() -> Stage:
    """Best fixed tree: the label trees of FIXED_TREE_CANDIDATES evenly spaced train
    views, each applied to every train view and scored by nosp_pred_eval; the
    cheapest (mean C/C_SAH) is scored on the held-out views. Label root alone
    (per-view oracle depth 1) on the held-out views, for reference."""
    def fn(ctx: Context):
        present, family, params, _ = _labels(ctx)
        rows = []
        for split, sets in _split_indices(ctx).items():
            tr, te = sets["train"], sets["test"]
            picks = [tr[int(k)] for k in np.linspace(0, len(tr) - 1, min(FIXED_TREE_CANDIDATES, len(tr)))]
            scores = []
            for c in picks:
                n = len(tr)
                _, vrows = _score(ctx, f"fixed_{split}_v{c}", M.tree_rows(
                    tr, np.repeat(present[c:c + 1], n, 0), np.repeat(family[c:c + 1], n, 0),
                    np.repeat(params[c:c + 1], n, 0)), f"{split} fixed tree of view {c} on train")
                scores.append(_mean_ratio(vrows))
            best = picks[int(np.argmin(scores))]
            n = len(te)
            data, vrows = _score(ctx, f"fixed_{split}", M.tree_rows(
                te, np.repeat(present[best:best + 1], n, 0), np.repeat(family[best:best + 1], n, 0),
                np.repeat(params[best:best + 1], n, 0)), f"{split} best fixed tree")
            rows.append({**data, "split": split, "kind": f"fixed tree (view {best})", "meanRatio": _mean_ratio(vrows)})
            idx = np.asarray(te)
            data, vrows = _score(ctx, f"root_{split}", M.tree_rows(
                te, M.truncated(present[idx], 1), family[idx], params[idx]), f"{split} label root only")
            rows.append({**data, "split": split, "kind": "label root only", "meanRatio": _mean_ratio(vrows)})
        return {"baseline_results": rows}
    return Stage("baselines", fn, f"best fixed tree ({FIXED_TREE_CANDIDATES} candidates, chosen on train) and "
                                  f"the label root alone, both by nosp_pred_eval tree mode")


def summary() -> Stage:
    def fn(ctx: Context):
        rs = ctx.out["eval_results"]
        for r in rs:
            with open(r["views_csv"], newline="", encoding="utf-8") as f:
                r["meanRatio"] = _mean_ratio(list(csv.DictReader(f)))
        base = ctx.out["baseline_results"]
        result = SPEC.evaluate([{"unit": r["unit"], "meanEta": r["meanEta"]} for r in rs],
                               expected=len(ctx.p["seeds"]) * len(SPLITS))
        lines = [f"# {ctx.idea.name} — gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"labels: `{ctx.out['hier']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"gate: {SPEC.describe()}; G1 (audit): mean hierarchical headroom "
                 f"{ctx.out['g1_mean_headroom_pct']:.3f} % (required >= {G1_MIN_HEADROOM_PCT} %)", "",
                 f"**Verdict: {result.verdict} — {result.passed}/{result.total} runs pass**", "",
                 "| split | who | meanEta (GATE) | etaPooled | costRatio | mean C/C_SAH | oracleCostRatio | "
                 "regressions | degenerate |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]

        def row(split, who, r):
            return (f"| {split} | {who} | {r['meanEta']:.4f} | {r['etaPooled']:.4f} | {r['costRatio']:.5f} | "
                    f"{r['meanRatio']:.5f} | {r['oracleCostRatio']:.5f} | {r['regressionCount']} | "
                    f"{r['degenerateCount']} |")
        lines += [row(r["split"], f"seed {r['seed']}", r) for r in rs]
        lines += [row(b["split"], b["kind"], b) for b in base]
        lines.append("")
        if any(r["oracleCostRatio"] >= 1.0 for r in [*rs, *base]):
            lines += ["**Warning:** on some held-out sets the label trees are not cheaper than SAH "
                      "(oracleCostRatio >= 1); eta's denominator is then <= 0. Read costRatio there.", ""]
        learns = True
        for split in SPLITS:
            sr = [r for r in rs if r["split"] == split]
            fixed = [b for b in base if b["split"] == split and b["kind"].startswith("fixed")]
            if not sr or not fixed:
                continue
            gap = [r["costRatio"] - fixed[0]["costRatio"] for r in sr]
            if mean(gap) >= 0:
                learns = False
            lines.append(f"- **{split}**: meanEta {mean([r['meanEta'] for r in sr]):.4f} ± "
                         f"{pstdev([r['meanEta'] for r in sr]):.4f}; model - best fixed tree costRatio "
                         f"{mean(gap):+.5f} ± {pstdev(gap):.5f} (negative = model cheaper)")
            ctx.metrics[f"meanEta_{split}"] = round(mean([r["meanEta"] for r in sr]), 4)
            ctx.metrics[f"costRatio_{split}"] = round(mean([r["costRatio"] for r in sr]), 5)
            ctx.metrics[f"costRatio_fixed_{split}"] = round(fixed[0]["costRatio"], 5)
        if result.verdict == "PASS" and not learns:
            lines += ["", "**Passes the declared gate, learns nothing view-dependent** "
                          "(the model is not cheaper than the best fixed tree on every split)."]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                               note="" if learns else "model not cheaper than the best fixed tree")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(shells=None, datagen_seed=1337, max_depth=3),
        full=dict(views=1000, rays=64, seeds=[1337, 2024, 7], epochs=200),
        quick=dict(views=40, rays=16, seeds=[1337, 2024], epochs=5),
    ),
    stages=[
        S.datagen(),
        hier_datagen(),
        audit(),
        crosscheck_08(),
        reaudit(),
        train(),
        S.onnx_predictions("tree", SPLITS, _encode, M.decode),
        S.measured_eval(REQUIRED_ETA, label_key="dataset"),
        baselines(),
        summary(),
    ],
    gate_spec=SPEC,
)

if __name__ == "__main__":
    PIPE.main()
