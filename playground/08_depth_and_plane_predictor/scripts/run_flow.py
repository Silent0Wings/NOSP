"""
Idea 08 — depth-and-plane-predictor ("Model 3"), declared on the shared pipeline engine.

Per camera view, predict the split DEPTH BUDGET D in {0..3} *and* the split plane at
every internal node of that budget, instead of one root plane with SAH below it.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]

Gate (fixed in README.md before the first full run, and it does not move):
  G1 (pre-training, from the C++ audit, exit 5 = NOTHING TO LEARN):
      per-view depth choice gains >= 1.0 % mean C/C_SAH over the best FIXED depth on
      >= 2 distance shells for some lambda in the grid.
  G2 (after training, held-out views):
      Model 3 beats (i) SAH, (ii) the best fixed (depth, planes) and (iii) Model 1
      root-only by >= 0.5 % mean C/C_SAH on the pooled shells, and its replayed
      per-frame cost including inference + rebuild time is below SAH's.

G1 runs BEFORE any training, by design (plan section 5): a depth head that cannot beat
a constant depth is not worth training, and the flow says so with numbers instead of
producing a model and discovering it later.

Contract: `.ignore/implementation/depthplane_frozen_contract.md`.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import RUN_UNIT, Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CACHE = fc.PLAYGROUND / "_cache" / "datasets"
GATE_GAIN_PCT = 1.0
GATE_PASSING_SHELLS = 2
REQUIRED_IMPROVEMENT_PCT = 0.5

# The exit codes nosp_headroom_audit --depthplane uses (same contract as the flat
# audit). 5 means "ran fine, and there is nothing to learn" -- a RESULT, not an error.
AUDIT_LEARNABLE = 0
AUDIT_NOTHING_TO_LEARN = 5

SPLITS = ["interleaved", "cap_holdout", "distance_holdout"]


# Bump whenever the LABELS change for the same parameters, so the cache can never
# hand back a dataset made by an older labeler. lv2: child slots mapped by side
# (lower -> 2s+1); lv1 datasets replayed every D >= 2 child plane on its sibling.
LABEL_VERSION = 2


def _datagen_tag(p) -> str:
    return ("depthplane_lv%d_v%d_r%d_seed%d_maxD%d_shells%s"
            % (LABEL_VERSION, p["views"], p["rays"], p["datagen_seed"], p["max_budget"],
               str(p["shells"]).replace(",", "-")))


def datagen_depthplane(name: str = "datagen") -> Stage:
    """Generate (or reuse) a `.nospdp` dataset with nosp_depthplane_datagen."""

    def fn(ctx):
        p = ctx.p
        out = CACHE / (_datagen_tag(p) + ".nospdp")
        tag = _datagen_tag(p)

        if ctx.dataset_override is not None:
            override = ctx.dataset_override.resolve()
            if not override.is_file():
                raise fc.StepFailed(f"--dataset not found: {override}")
            print(f"using existing dataset: {override}")
            return {"dataset": str(override), "dataset_tag": "override"}

        prov = Path(str(out) + ".provenance.json")
        # The generator writes 'complete': true LAST, so this substring is a real
        # completion marker and not merely "the file exists".
        if out.is_file() and prov.is_file() and '"complete": true' in prov.read_text(
                encoding="utf-8"):
            print(f"dataset already generated, reusing: {out}")
            return {"dataset": str(out), "dataset_tag": tag}

        CACHE.mkdir(parents=True, exist_ok=True)
        fc.run([fc.BIN / "nosp_depthplane_datagen.exe", "--out", str(out),
                "--views", str(p["views"]), "--rays", str(p["rays"]),
                "--seed", str(p["datagen_seed"]), "--radius-scales", str(p["shells"]),
                "--max-budget", str(p["max_budget"])],
               log=ctx.stage_dir / "datagen.log")
        return {"dataset": str(out), "dataset_tag": tag}

    return Stage(name, fn, "nosp_depthplane_datagen -> cached .nospdp (depth budgets + planes)")


def depthplane_audit(name: str = "audit", *, stop_if_nothing_to_learn: bool = True) -> Stage:
    """Gate 1: is the per-view depth choice worth anything over a fixed depth?

    Reads the `.json` sidecar the CLI writes, so the gate is decided from structured
    numbers rather than by scraping the markdown.
    """

    def fn(ctx):
        prefix = ctx.stage_dir / "depthplane_audit"
        proc = fc.run([fc.BIN / "nosp_headroom_audit.exe", "--depthplane",
                       "--dataset", ctx.out["dataset"], "--out", prefix,
                       "--group-by-radius", "--min-headroom-pct", str(GATE_GAIN_PCT)],
                      log=ctx.stage_dir / "audit.log",
                      ok_codes=(AUDIT_LEARNABLE, AUDIT_NOTHING_TO_LEARN))

        report = Path(str(prefix) + ".json")
        if not report.is_file():
            raise fc.StepFailed(
                f"audit produced no {report.name}; the gate cannot be decided from its stdout")
        data = json.loads(report.read_text(encoding="utf-8"))

        ctx.metrics["audit_pooled_gain_pct"] = float(data.get("bestGainPct", 0.0))
        ctx.metrics["audit_passing_shells"] = float(data.get("passingShells", 0))
        ctx.metrics["audit_best_lambda"] = float(data.get("bestLambda", 0.0))
        ctx.metrics["audit_best_fixed_depth"] = float(data.get("bestFixedDepthPooled", 0))

        learnable = bool(data.get("gatePassed")) and proc.returncode == AUDIT_LEARNABLE
        print(json.dumps(data, indent=2)[:4000])

        if not learnable and stop_if_nothing_to_learn:
            raise GateFailed(
                "G1 failed: per-view depth choice gains %.3f %% over the best fixed depth "
                "(D=%s) on only %s shell(s) (need %d) for any lambda; verdict: %s"
                % (float(data.get("bestGainPct", 0.0)), data.get("bestFixedDepthPooled"),
                   data.get("passingShells"), GATE_PASSING_SHELLS, data.get("verdict")),
                dict(ctx.metrics))

        return {"audit_json": str(report), "audit_md": str(prefix) + ".md",
                "learnable": learnable}

    return Stage(name, fn, f"G1: nosp_headroom_audit --depthplane (>= {GATE_GAIN_PCT} % on "
                           f">= {GATE_PASSING_SHELLS} shells)")


def _require(path: Path, stage: str) -> None:
    """Refuse to ERROR on a step that is simply not built yet.

    PLAYGROUND_RULES.md rule 8 draws the line: a step that does not exist is
    INCOMPLETE (exit 3, "no gate decision exists"), never ERROR (exit 1, "a step
    crashed"). Without this guard, a run that cleared G1 would crash in the trainer
    and be reported as a broken flow rather than as an unfinished one -- which
    would be a lie about what happened.
    """
    if not path.is_file():
        raise Incomplete(
            f"stage '{stage}' is not implemented yet: {path} does not exist. "
            f"Its interface is frozen in .ignore/implementation/"
            f"depthplane_frozen_contract.md")


def train_model3(name: str = "train") -> Stage:
    def fn(ctx):
        _require(fc.TRAINING / "train_model3.py", name)
        seeds = ",".join(str(s) for s in ctx.p["seeds"])
        runs = {}
        for split in SPLITS:
            cfg = IDEA / "configs" / "model3_depth_plane.yaml"
            proc = fc.run([fc.PY, fc.TRAINING / "train_model3.py",
                           "--config", cfg,
                           "--dataset", ctx.out["dataset"],
                           "--seeds", seeds,
                           "--strategy", split,
                           "--out-dir", ctx.stage_dir / split]
                          + (["--epochs", str(ctx.p["epochs"])] if ctx.p.get("epochs") else []),
                          cwd=fc.TRAINING, log=ctx.stage_dir / f"train_{split}.log")
            run_dirs = re.findall(r"\[model3\] run dir: (.+)", proc.stdout)
            if len(run_dirs) != len(ctx.p["seeds"]):
                raise fc.StepFailed(
                    f"{split}: expected {len(ctx.p['seeds'])} run dirs, found {len(run_dirs)}")
            runs[split] = [d.strip() for d in run_dirs]
        return {"run_dirs": runs}

    return Stage(name, fn, "train_model3.py (expected-cost depth loss, seeds x splits)")


def export_model3(name: str = "export") -> Stage:
    def fn(ctx):
        _require(fc.TRAINING / "export_model3_onnx.py", name)
        exports = {}
        for split, dirs in ctx.out["run_dirs"].items():
            for run in dirs:
                out = ctx.stage_dir / split / Path(run).name
                fc.run([fc.PY, fc.TRAINING / "export_model3_onnx.py",
                        "--run", run, "--out", out / "nosp_model3_depth_plane.onnx"],
                       cwd=fc.TRAINING, log=ctx.stage_dir / f"export_{split}.log")
                exports.setdefault(split, []).append(str(out))
        return {"onnx_exports": exports}

    return Stage(name, fn, "export_model3_onnx.py -> nosp_model3_depth_plane.onnx")


def tree_labels(name: str = "tree_labels") -> Stage:
    """A .nospds + axis-only .hier of THIS flow's views, the label pair
    `nosp_pred_eval --hier` scores tree predictions against. nosp_datagen collects
    the same orbit (same views / rays / shells; its relax seed is always 1337, the
    flow's datagen_seed), nosp_hier_datagen --dataset regenerates the dataset's own
    poses from its provenance (multi-shell supported 2026-10-16). The camera
    positions are checked against the .nospdp's, bit for bit (defence in depth)."""

    def fn(ctx):
        p = ctx.p
        if int(p["datagen_seed"]) != 1337:
            raise fc.StepFailed("tree labels need datagen_seed 1337: nosp_datagen's orbit relax seed is fixed "
                                "at 1337, so another seed would label different views")
        tag = _datagen_tag(p)
        ds = CACHE / (tag + ".nospds")
        hier = CACHE / (tag + ".d3_axis.hier")
        if not (ds.is_file() and Path(str(ds) + ".provenance.json").is_file()):
            fc.run([fc.BIN / "nosp_datagen.exe", "--out", str(ds), "--views", str(p["views"]),
                    "--rays", str(p["rays"]), "--seed", str(p["datagen_seed"]),
                    "--radius-scales", str(p["shells"])], log=ctx.stage_dir / "datagen.log")
        if not hier.is_file():
            fc.run([fc.BIN / "nosp_hier_datagen.exe", "--out", str(hier), "--rays", str(p["rays"]),
                    "--max-depth", "3", "--families", "axis", "--dataset", str(ds)],
                   log=ctx.stage_dir / "hier.log")
        sys.path.insert(0, str(fc.TRAINING))
        from nosp_schema import load_nosp_dataset  # noqa: E402
        from nosp_depthplane_schema import read_dataset  # noqa: E402
        _, recs = load_nosp_dataset(ds)
        dp = read_dataset(ctx.out["dataset"]).records
        a = np.stack([recs["pose"]["posX"], recs["pose"]["posY"], recs["pose"]["posZ"]], axis=1)
        b = np.stack([dp["posX"], dp["posY"], dp["posZ"]], axis=1)
        if a.shape != b.shape or not np.array_equal(a, b):
            raise fc.StepFailed("the .nospds views differ from the .nospdp views (camera positions not bit-identical)")
        return {"tree_labels": {"dataset": str(ds), "hier": str(hier)}}

    return Stage(name, fn, "nosp_datagen + nosp_hier_datagen --dataset: .nospds + .hier of the same views")


def predict_model3(name: str = "predict") -> Stage:
    """Run every exported Model 3 ONNX on its split's held-out views ->
    CSV v1 tree rows (tools/training/predict_model3.py)."""

    def fn(ctx):
        _require(fc.TRAINING / "predict_model3.py", name)
        preds = {}
        for split, dirs in ctx.out["onnx_exports"].items():
            for d in dirs:
                onnx_path = Path(d) / "nosp_model3_depth_plane.onnx"
                out = ctx.stage_dir / split / (Path(d).name + ".csv")
                fc.run([fc.PY, fc.TRAINING / "predict_model3.py", "--onnx", onnx_path,
                        "--dataset", ctx.out["dataset"], "--eval-dataset", ctx.out["tree_labels"]["dataset"],
                        "--strategy", split, "--out", out],
                       cwd=fc.TRAINING, log=ctx.stage_dir / f"predict_{split}_{Path(d).name}.log")
                preds.setdefault(split, []).append(str(out))
        return {"tree_predictions": preds}

    return Stage(name, fn, "predict_model3.py -> CSV v1 tree predictions per (split, run)")


def eval_model3(name: str = "eval") -> Stage:
    """Measured evaluation of Model 3 (depth-and-plane-predictor `eval-tool`).

    The measured evaluator for a predicted tree is `nosp_pred_eval --hier`
    (tree mode, CSV v1 tree rows; measured-prediction-evaluator). It scores the
    predicted node planes against the labeler's trees of the SAME views, so it
    needs (a) Model 3 tree predictions per split and (b) a `.nospds` + `.hier`
    label pair for this flow's views. This flow's labels are a depth-plane
    `.nospdp` dataset, and neither (a) nor (b) is produced yet, so the stage ends
    INCOMPLETE naming both, instead of calling a `nosp_eval --depthplane` mode that
    does not exist (it used to, 2026-10-16 fix)."""

    def fn(ctx):
        preds = ctx.out.get("tree_predictions")
        labels = ctx.out.get("tree_labels")
        missing = []
        if not preds:
            missing.append("Model 3 tree predictions per split (CSV v1 tree rows; needs train_model3.py + a "
                           "predict stage, not built)")
        if not labels:
            missing.append("a .nospds + .hier label pair of this flow's views (nosp_datagen + nosp_hier_datagen "
                           "--dataset, as idea 06 does; this flow collects a .nospdp)")
        if missing:
            raise Incomplete("eval needs nosp_pred_eval --hier (tree mode) with " + "; and ".join(missing))
        rows = []
        for split in SPLITS:
            for csv in preds.get(split, []):
                prefix = ctx.stage_dir / split / Path(csv).stem
                prefix.parent.mkdir(parents=True, exist_ok=True)
                # exit 6 = forensic: the model trained on the .nospdp, the labels are the
                # .nospds of the same views, so the fingerprint is not the training set's.
                proc = fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", labels["dataset"], "--hier",
                               labels["hier"], "--predictions", csv, "--out", prefix, "--split-name", split,
                               "--allow-unbound-forensics"],
                              log=ctx.stage_dir / f"eval_{split}_{Path(csv).stem}.log", ok_codes=(0, 1, 6))
                report = json.loads(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
                rows.append({"split": split, "run": Path(csv).stem, "report": report, "exit": proc.returncode})
        return {"eval_results": rows}

    return Stage(name, fn, "nosp_pred_eval --hier (tree mode): Model 3 vs the labeler's trees, SAH, fixed")


def summary(name: str = "summary") -> Stage:
    """Decide G2 through GATE_SPEC from the pooled G2 metrics the eval stage measures.

    G2 is declared over POOLED held-out views (README), with four conditions. The
    eval stage does not measure them yet (it calls a `nosp_eval --depthplane` mode
    that does not exist; the measured evaluator is `nosp_pred_eval --mode tree`,
    plan_playground_fake_data_purge.md), so this stage ends INCOMPLETE rather than
    deciding from per-run pass flags the gate never mentions."""

    def fn(ctx):
        g2 = ctx.out.get("g2_pooled")
        if not g2:
            raise Incomplete("G2 metrics (pooled gains vs SAH / best fixed / root-only, replayed "
                             "frame cost vs SAH) are not measured by the eval stage yet; needs "
                             "nosp_pred_eval --mode tree (measured-prediction-evaluator)")
        result = GATE_SPEC.evaluate([{"unit": "pooled", **g2}])
        rows = ctx.out.get("eval_results", [])
        lines = [f"# {ctx.idea.name} — G2 gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ",
                 f"seeds: {ctx.p['seeds']}  splits: {SPLITS}", "",
                 f"gate: {GATE_SPEC.describe()}", "",
                 f"**Verdict: {result.verdict}** — {result.detail}", "",
                 "| pooled metric | value |", "|---|---:|"]
        lines += [f"| {k} | {v} |" for k, v in g2.items()]
        lines += ["", "| split | seed | Model 3 mean C/C_SAH | SAH |", "|---|---:|---:|---:|"]
        lines += [f"| {r['split']} | {r['seed']} | {r['model']:.5f} | {r['sah']:.5f} |" for r in rows]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix())

    return Stage(name, fn, "gate_summary.md + G2 decision (GateSpec)")


# G2 as declared in README.md: one pooled row, four conditions (G1 is the C++
# audit's own computed gate and ends the flow early via GateFailed).
GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("gain_vs_sah_pct", ">=", REQUIRED_IMPROVEMENT_PCT),
              Criterion("gain_vs_best_fixed_pct", ">=", REQUIRED_IMPROVEMENT_PCT),
              Criterion("gain_vs_root_only_pct", ">=", REQUIRED_IMPROVEMENT_PCT),
              Criterion("replay_frame_cost_vs_sah", "<", 1.0)),
    quantifier_phrase="pooled on held-out views",
    min_units=1, model_scored=True,
    baseline="SAH, the best fixed (depth, planes), Model 1 root-only")


PIPE = Pipeline(
    IDEA,
    gate=(f"G1: per-view depth choice gains >= {GATE_GAIN_PCT} % mean C/C_SAH over the best fixed "
          f"depth on >= {GATE_PASSING_SHELLS} shells for some lambda (nosp_headroom_audit "
          f"--depthplane, exit 5 = NOTHING TO LEARN). "
          f"G2: Model 3 beats SAH, the best fixed (depth, planes) and Model 1 root-only by "
          f">= {REQUIRED_IMPROVEMENT_PCT} % pooled on held-out views, with replayed frame time "
          f"below SAH."),
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, max_budget=3),
        # 1000 directions per shell: the plan's Stage 3 Item 4 scale (>= 1000
        # directions x >= 6 shells). 64x64 rays per view, as the flat pipeline uses.
        full=dict(views=1000, rays=64, seeds=[1337, 2024, 7], epochs=None),
        quick=dict(views=8, rays=16, seeds=[1337], epochs=2),
    ),
    stages=[
        datagen_depthplane(),
        depthplane_audit(),
        # Declared, so the flow shows its full shape and stops exactly where the
        # implementation ends (PLAYGROUND_RULES.md rule 8). The audit above is a
        # real gate and normally decides the run before these are reached.
        train_model3(),
        export_model3(),
        tree_labels(),
        predict_model3(),
        eval_model3(),
        summary(),
    ],
)

if __name__ == "__main__":
    PIPE.main()
