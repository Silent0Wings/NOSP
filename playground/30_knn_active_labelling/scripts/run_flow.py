"""
Idea 30 - kNN active labelling (plan_knn_active_labelling.md, variant D), declared on the
shared pipeline engine (PLAYGROUND_RULES.md rule 8).

A master pool of measured poses stands in for a collection campaign. Replicates are DISJOINT
SEEDED SUBSETS of that one master pool (D6: nosp_datagen --seed never changes the poses; it is
provenance only, verified src/spatial/BatchDataCollector.cpp:192-204), so the units are pool
subsets, not independently generated pools. All five gate units are multi-shell (D7); the
fixed-radius master serves quick runs only (D5).

Each acquisition arm picks which pool-subset poses to label (acquire.py, index-only scores); the
labels of the chosen poses are then recomputed LIVE by nosp_knn_active_label with
--require-pool-match, the reveal-honesty proof (rule 9): stored master records and live labels
must agree bit for bit. Condensing (condense.py) shrinks a labelled set while keeping every
training pose served. One Model 1 arm per subset (knn-outcome and random) is trained with
train_model1.py and measured on the held-out test set (report, not gated).

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Stages (the engine numbers the output folders 01_dataset, 02_partition, ...):

  dataset           the master pool and the test set (shared cache); refuses test == master;
                    exact camera-position overlap check test vs master (must be 0)
  partition         seeded disjoint pool subsets of the master (split_partition_order), one
                    unit_<seed>_pool_ids.txt per unit; pairwise disjointness asserted
  acquire           acquire.py per unit (--pool master --pool-ids unit file)
  relabel_check     nosp_knn_active_label --require-pool-match on knn-outcome @ gate_budget;
                    any mismatch -> INCOMPLETE (reveal honesty fails, verdict void, plan §8)
  condense          condense.py per unit (--pool master --pool-ids unit file)
  train_model1_arm  train_model1.py on the knn-outcome and random subsets of the first unit
  predict           the exported ONNX models on the test set (CSV eval_dataset = the test set)
  model1_eval       nosp_pred_eval on the test set, --allow-unbound-forensics because the
                    model trains on a subset by design (report, not gated)
  gate              the ONE deciding stage: GATE_SPEC over the learning curves (GateSpec)

Quick runs (rule 5) write the summary and verdict.json as INCOMPLETE; they never decide.
Binaries: build/bin/nosp_knn_active_label.exe, nosp_pred_eval.exe (via S.require_binary).
"""
import csv
import json
import math
import re
import shutil
import sys
from pathlib import Path
from statistics import mean

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

ARMS = ["random", "fibonacci-uniform", "farthest-first", "knn-vote", "knn-outcome", "full-pool"]
RELABEL_BIN = "nosp_knn_active_label.exe"
ACQUIRE = IDEA / "scripts" / "acquire.py"
CONDENSE = IDEA / "scripts" / "condense.py"
TRAIN_MODEL1 = fc.TRAINING / "train_model1.py"

GATE = ("for at least 4 of 5 pool subsets, knn-outcome at B = 30 % keeps rho >= 0.97 on "
        "non-flat test views within 2 pp of full-pool and >= 5 pp above fibonacci-uniform at the same budget")

GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=4, unit="pool subset",
    criteria=(Criterion("gap_to_full_pp", "<=", 2.0), Criterion("lead_over_fib_pp", ">=", 5.0)),
    quantifier_phrase="for at least 4 of 5 pool subsets", min_units=5,
    baseline="fibonacci-uniform at equal budget (and full-pool as the upper reference)",
    min_seeds_full=3,
    notes=("gap_to_full_pp = 100 * (full-pool.serve_nonflat - knn-outcome@B.serve_nonflat); "
           "lead_over_fib_pp = 100 * (knn-outcome@B.serve_nonflat - fibonacci-uniform@B.serve_nonflat); "
           "serve_nonflat = fraction of non-flat test views served at rho >= 0.97 (learning_curve.csv). "
           "A NaN (no non-flat test views) fails the criterion. Units are disjoint seeded subsets of "
           "one master multi-shell pool (D6: nosp_datagen --seed does not change the poses; D7: all "
           "units multi-shell). Stage 0 freeze pending owner confirmation (configs/gate.yaml)."))

_RELABEL_OK = re.compile(r"ms_per_label=([0-9.]+)")
NAN = float("nan")


# -- helpers --------------------------------------------------------------------------------

def _unit_list(ctx: Context):
    """(seed, shellset) per unit. One pool subset per unit seed, all of the mode's shellset."""
    return [(int(s), str(ctx.p["shellset"])) for s in ctx.p["unit_seeds"]]


def _name(seed: int, shellset: str) -> str:
    return f"{seed}/{shellset}"


def _tag(seed: int, shellset: str) -> str:
    return f"{seed}_{shellset}"


def _dataset_file(views: int, rays: int, seed: int, shells) -> str:
    """Same scheme as stages.datagen (cache by views/rays/seed/shells)."""
    return (f"bunny_v{views}_r{rays}_seed{seed}_"
            + (("shells" + shells.replace(",", "-")) if shells else "fixed") + ".nospds")


def _f(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return NAN


def _finite(values):
    return [v for v in values if isinstance(v, float) and math.isfinite(v)]


def _read_csv(path: Path):
    if not path.is_file():
        raise fc.StepFailed(f"missing {path}")
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _find(curve, arm: str, budget_pct: float):
    for row in curve:
        if row.get("arm") == arm and abs(_f(row.get("budget_pct")) - budget_pct) < 1e-9:
            return row
    return None


def _serve(row, key: str) -> float:
    return NAN if row is None else _f(row.get(key))


def _load_positions(path: Path):
    """(record count, exact camera positions as float tuples) of a .nospds file."""
    import dataset_preprocessor as dp  # tools/training, on sys.path via flow_common
    _, records = dp.read_dataset(path)
    pos = np.stack([records["pose"]["posX"], records["pose"]["posY"], records["pose"]["posZ"]], axis=1)
    return len(records), [tuple(float(x) for x in row) for row in pos]


# -- 01 dataset -----------------------------------------------------------------------------

def dataset_stage(name: str = "dataset") -> Stage:
    def fn(ctx: Context):
        if ctx.dataset_override is not None:
            raise Incomplete("idea 30 builds its own master pool and test set; --dataset is not supported")
        p = ctx.p
        shells = p["shells"]
        master_name = _dataset_file(p["master_views"], p["rays"], p["master_seed"], shells)
        master = fc.ensure_dataset(
            S.CACHE / master_name, views=p["master_views"], radius_scales=shells, rays=p["rays"],
            seed=p["master_seed"], log_dir=ctx.stage_dir / "logs" / Path(master_name).stem)
        test_name = _dataset_file(p["test_views"], p["rays"], p["test_seed"], shells)
        test = fc.ensure_dataset(
            S.CACHE / test_name, views=p["test_views"], radius_scales=shells, rays=p["rays"],
            seed=p["test_seed"], log_dir=ctx.stage_dir / "logs" / Path(test_name).stem)
        if master.resolve() == test.resolve():
            raise fc.StepFailed(f"master pool and test set are the same file ({master}); they must be disjoint")
        n_master, master_pos = _load_positions(master)
        n_test, test_pos = _load_positions(test)
        master_set = set(master_pos)
        overlap = sum(1 for q in test_pos if q in master_set)
        if overlap:
            raise fc.StepFailed(f"{overlap} of {n_test} test camera positions equal a master position; "
                                f"the test set must not overlap the pool")
        return {"master": str(master), "test": str(test), "dataset": str(master), "master_size": n_master,
                "overlap": {"test_positions": n_test, "master_positions": n_master, "matches": overlap}}
    return Stage(name, fn, "master pool and test set; exact test-vs-master camera-position overlap check")


# -- 02 partition ---------------------------------------------------------------------------

def split_partition_order(n: int, seed: int):
    """Seeded permutation of master ids 0..n-1. The name starts with split (rule 9: np.random
    calls are allowed only inside train*/split* functions)."""
    return np.random.default_rng(seed).permutation(n)


def partition_stage(name: str = "partition") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        n = int(ctx.out["master_size"])
        size = int(p["unit_size"])
        seeds = [int(s) for s in p["unit_seeds"]]
        if len(seeds) * size > n:
            raise fc.StepFailed(f"{len(seeds)} units of {size} poses do not fit in the master pool ({n})")
        perm = split_partition_order(n, int(p["partition_seed"]))
        units, subsets = {}, []
        for k, seed in enumerate(seeds):
            ids = sorted(int(i) for i in perm[k * size:(k + 1) * size])
            path = ctx.stage_dir / f"unit_{seed}_pool_ids.txt"
            header = [f"# idea 30 pool subset: unit seed {seed} of master pool {Path(ctx.out['master']).name}",
                      f"# partition_seed={p['partition_seed']} master_size={n} unit_size={size}"]
            path.write_text("\n".join(header + [str(i) for i in ids]) + "\n", encoding="utf-8")
            subsets.append(set(ids))
            units[_name(seed, str(p["shellset"]))] = {
                "pool": ctx.out["master"], "pool_ids": str(path), "test": ctx.out["test"],
                "seed": seed, "shellset": str(p["shellset"])}
        for i, a in enumerate(subsets):
            for b in subsets[i + 1:]:
                if a & b:
                    raise fc.StepFailed("pool subsets overlap; the partition must be disjoint")
        partition = {"master_size": n, "unit_size": size, "partition_seed": int(p["partition_seed"]),
                     "unit_seeds": seeds, "disjoint": True}
        return {"units": units, "partition": partition}
    return Stage(name, fn, "seeded disjoint pool subsets of the master pool (one id file per unit)")


# -- 03 acquire -----------------------------------------------------------------------------

def acquire_stage(name: str = "acquire") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        dirs = {}
        for seed, shellset in _unit_list(ctx):
            unit = _name(seed, shellset)
            info = ctx.out["units"][unit]
            tag = _tag(seed, shellset)
            out_dir = ctx.stage_dir / tag
            out_dir.mkdir(parents=True, exist_ok=True)
            fc.run([fc.PY, ACQUIRE, "--pool", info["pool"], "--pool-ids", info["pool_ids"],
                    "--test", info["test"], "--out-dir", out_dir, "--seed", str(seed),
                    "--budgets", ",".join(str(b) for b in p["budgets"]),
                    "--arms", ",".join(p["arms"]), "--k", str(p["k"]),
                    "--seed-frac", str(p["seed_frac"]), "--batch-frac", str(p["batch_frac"])],
                   log=ctx.stage_dir / f"acquire_{tag}.log")
            dirs[unit] = str(out_dir)
        return {"acquire_dirs": dirs}
    return Stage(name, fn, "acquire.py per unit: arms x budgets -> ids files and learning curves")


# -- 04 relabel check -----------------------------------------------------------------------

def _relabel_run(exe, pool, ids, out: Path, log: Path):
    """nosp_knn_active_label --require-pool-match, shared by relabel_check and the random
    Model 1 subset. Exit 0 = bit-equal; exit 1 = mismatch (returned, the caller turns it into
    the honesty verdict); exit 2 = mesh error -> INCOMPLETE; exit 3 = usage/I/O -> StepFailed."""
    proc = fc.run([exe, "--pool", pool, "--ids", ids, "--out", out, "--require-pool-match"],
                  log=log, ok_codes=(0, 1, 2))
    if proc.returncode == 2:
        raise Incomplete(f"nosp_knn_active_label reports a mesh error (exit 2) for {pool}; see {log}")
    side = Path(str(out) + ".active_label.json")
    if not side.is_file():
        raise fc.StepFailed(f"nosp_knn_active_label wrote no provenance sidecar {side.name}")
    meta = json.loads(side.read_text(encoding="utf-8"))
    return proc, meta, proc.returncode != 0 or int(meta["pool_mismatch_count"]) > 0


def _mismatch_text(unit: str, proc, meta) -> str:
    shown = (meta.get("pool_mismatch_ids") or [])[:5]
    return (f"{unit}: exit {proc.returncode}, {meta['pool_mismatch_count']} mismatches, "
            f"first field {meta.get('first_mismatch_field')!r}, ids {shown}")


def _honesty_incomplete(bad) -> Incomplete:
    return Incomplete("relabel mismatch -- " + "; ".join(bad) + " -- reveal honesty fails, verdict "
                      "void; switch to on-demand labelling (plan §8)")


def relabel_stage(name: str = "relabel_check") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(RELABEL_BIN, "knn-active-labelling")
        budget = int(ctx.p["gate_budget"])
        relabel, bad, ms_values = {}, [], []
        for seed, shellset in _unit_list(ctx):
            unit = _name(seed, shellset)
            tag = _tag(seed, shellset)
            info = ctx.out["units"][unit]
            ids = Path(ctx.out["acquire_dirs"][unit]) / f"ids_knn-outcome_{budget}.txt"
            if not ids.is_file():
                raise fc.StepFailed(f"missing {ids}")
            subset = ctx.stage_dir / f"relabel_{tag}.nospds"
            proc, meta, mismatch = _relabel_run(exe, info["pool"], ids, subset,
                                                ctx.stage_dir / f"relabel_{tag}.log")
            if mismatch:
                bad.append(_mismatch_text(unit, proc, meta))
                continue
            found = _RELABEL_OK.search(proc.stdout or "")
            if found is None:
                raise fc.StepFailed(f"no ms_per_label in the output of nosp_knn_active_label ({unit})")
            ms = float(found.group(1))
            ms_values.append(ms)
            relabel[unit] = {"subset": str(subset), "matches": int(meta["pool_match_count"]),
                             "ids": int(meta["id_count"]), "ms_per_label": ms}
        if bad:
            raise _honesty_incomplete(bad)
        ctx.metrics["mean_ms_per_label"] = mean(ms_values)
        return {"relabel": relabel}
    return Stage(name, fn, "nosp_knn_active_label --require-pool-match on knn-outcome @ gate_budget")


# -- 05 condense ----------------------------------------------------------------------------

def condense_stage(name: str = "condense") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        budget = int(p["gate_budget"])
        dirs = {}
        for seed, shellset in _unit_list(ctx):
            unit = _name(seed, shellset)
            tag = _tag(seed, shellset)
            info = ctx.out["units"][unit]
            ids = Path(ctx.out["acquire_dirs"][unit]) / f"ids_knn-outcome_{budget}.txt"
            out_dir = ctx.stage_dir / tag
            out_dir.mkdir(parents=True, exist_ok=True)
            fc.run([fc.PY, CONDENSE, "--pool", info["pool"], "--pool-ids", info["pool_ids"],
                    "--test", info["test"], "--out-dir", out_dir, "--seed", str(seed), "--k", str(p["k"]),
                    "--shuffles", str(p["shuffles"]), "--ids", f"knn-outcome={ids}"],
                   log=ctx.stage_dir / f"condense_{tag}.log")
            dirs[unit] = str(out_dir)
        return {"condense_dirs": dirs}
    return Stage(name, fn, "condense.py per unit (full pool subset and knn-outcome @ gate_budget)")


# -- 06 Model 1 arms --------------------------------------------------------------------------

def train_model1_arm_stage(name: str = "train_model1_arm") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        budget = int(p["gate_budget"])
        unit = _name(*_unit_list(ctx)[0])  # the model1 unit is the first unit (D6/D7 design)
        info = ctx.out["units"][unit]
        seed_, shellset = unit.split("/")
        tag = _tag(int(seed_), shellset)
        exe = S.require_binary(RELABEL_BIN, "knn-active-labelling")
        ids_random = Path(ctx.out["acquire_dirs"][unit]) / f"ids_random_{budget}.txt"
        random_subset = ctx.stage_dir / f"random_{budget}_{tag}.nospds"
        proc, meta, mismatch = _relabel_run(exe, info["pool"], ids_random, random_subset,
                                            ctx.stage_dir / f"relabel_random_{tag}.log")
        if mismatch:
            raise _honesty_incomplete([_mismatch_text(unit, proc, meta)])
        subsets = {"knn-outcome": Path(ctx.out["relabel"][unit]["subset"]), "random": random_subset}
        exports = {split: [] for split in subsets}
        for split, subset in subsets.items():
            for seed in p["model1_seeds"]:
                run_dir = ctx.stage_dir / f"{split}_seed{seed}"
                run_dir.mkdir(parents=True, exist_ok=True)
                onnx = run_dir / "model.onnx"
                cmd = [fc.PY, TRAIN_MODEL1, "--dataset", str(subset), "--seed", str(seed),
                       "--out-pt", str(run_dir / "model.pt"), "--out-onnx", str(onnx)]
                if p.get("epochs") is not None:
                    cmd += ["--epochs", str(p["epochs"])]
                fc.run(cmd, cwd=fc.TRAINING, log=run_dir / "train.log")
                exports[split].append({"onnx": str(onnx), "seed": int(seed), "train_dataset": str(subset)})
        return {"onnx_exports": exports, "model1_test": info["test"], "test_labels": info["test"],
                "model1_unit": unit}
    return Stage(name, fn, "train_model1.py on knn-outcome and random subsets (model1 unit, model1_seeds)")


# -- 07 predict (deployed ONNX on the test set) ------------------------------------------------

def _encode(ctx: Context, split: str, export: dict):
    import dataset_preprocessor as dp  # tools/training, on sys.path via flow_common
    from onnx_provenance import read_onnx_provenance

    _, records = dp.read_dataset(Path(ctx.out["model1_test"]))
    props = read_onnx_provenance(Path(export["onnx"]))
    try:
        center = np.array([float(x) for x in props["nosp.pose_norm_center"].split(",")], dtype=np.float64)
        radius = float(props["nosp.pose_norm_radius"])
    except KeyError as exc:
        raise fc.StepFailed(f"{export['onnx']} lacks {exc}; train_model1 must stamp the normalisation") from exc
    stats = dp.NormalizationStats(center=center, radius=radius)
    features = dp.normalize_poses(records, stats).astype(np.float32)
    view_ids = [int(v) for v in records["pose"]["viewpointId"]]
    if len(set(view_ids)) != len(view_ids):
        raise fc.StepFailed("test viewpointId values are not unique; the predictions CSV needs one row per view")
    return {"camera_pose": features}, view_ids


def _decode(outputs, view_ids):
    n = len(view_ids)
    axis = np.asarray(outputs["axis_logits"]).reshape(n, -1)
    offset = np.asarray(outputs["split_offset"]).reshape(n, -1)[:, 0]
    rows = []
    for i, vid in enumerate(view_ids):
        t_pred = min(max(float(offset[i]), 0.0), 1.0)
        rows.append([int(vid), 0, float(int(np.argmax(axis[i]))), t_pred, 0.0, 0.0])
    return rows


def predict_stage(splits, name: str = "predict") -> Stage:
    """Idea-local twin of S.onnx_predictions: the shared stage fingerprints the CSV's
    eval_dataset as ctx.out["dataset"] (the master pool here), but these rows are TEST views,
    so the CSV must name the test set. Same runner (predict_onnx.predict)."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed "
                             "model cannot be run (rule 9: no stand-in predictions)")
        import predict_onnx as po
        test = Path(ctx.out["model1_test"])
        by_split, provenance = {}, []
        for split in splits:
            for export in ctx.out["onnx_exports"].get(split, []):
                inputs, view_ids = _encode(ctx, split, export)
                out = ctx.stage_dir / f"pred_{split}_seed{export['seed']}.csv"
                prov = po.predict(Path(export["onnx"]), inputs, view_ids, _decode, mode="root",
                                  out=out, eval_dataset=test)
                by_split.setdefault(split, {})[str(export["seed"])] = prov.csv
                provenance.append(prov.__dict__)
        if not provenance:
            raise Incomplete(f"no exported ONNX for splits {splits}")
        return {"predictions": by_split, "prediction_provenance": provenance}
    return Stage(name, fn, "the exported ONNX on the test set -> CSV v1 (eval_dataset = test set)")


# -- 08 Model 1 measured eval (report, not gated) ------------------------------------------------

def model1_eval_stage(name: str = "model1_eval") -> Stage:
    """nosp_pred_eval rebuilds and traces every predicted plane on the real mesh. It binds
    train == eval == labels by default (held-out views of ONE dataset); this arm trains on a
    subset and scores on the disjoint test set BY DESIGN, so it runs with
    --allow-unbound-forensics (exit 6, report written). The binding it would check is
    checked here instead: eval sha == test set, train sha == that model's subset."""
    def fn(ctx: Context):
        exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
        test = Path(ctx.out["model1_test"])
        test_sha = fc.sha256_file(test)
        subset_sha = {split: {str(e["seed"]): fc.sha256_file(Path(e["train_dataset"])) for e in exports}
                      for split, exports in ctx.out["onnx_exports"].items()}
        by_csv = {Path(p["csv"]).resolve(): p for p in ctx.out["prediction_provenance"]}
        rows = []
        for split, by_seed in ctx.out["predictions"].items():
            for seed, csv_path in by_seed.items():
                prov = by_csv[Path(csv_path).resolve()]
                if prov["eval_dataset_sha256"] != test_sha:
                    raise fc.StepFailed(f"{csv_path}: eval sha is not the test set")
                if prov["train_dataset_sha256"] != subset_sha[split][seed]:
                    raise fc.StepFailed(f"{csv_path}: train sha is not the {split} subset")
                prefix = ctx.stage_dir / f"seed{seed}_{split}"
                proc = fc.run([exe, "--labels", test, "--predictions", csv_path, "--out", prefix,
                               "--split-name", f"{split} seed={seed} (trained on subset, scored on test)",
                               "--allow-unbound-forensics"],
                              log=ctx.stage_dir / f"eval_seed{seed}_{split}.log", ok_codes=(3, 6))
                if proc.returncode == 3:
                    tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
                    raise Incomplete(f"nosp_pred_eval could not score {split} seed {seed}: {tail}")
                report = Path(str(prefix) + ".json")
                if not report.is_file():
                    raise fc.StepFailed(f"nosp_pred_eval wrote no {report.name}")
                data = json.loads(report.read_text(encoding="utf-8"))
                rows.append({**data, "unit": f"{split}/{seed}", "split": split, "seed": int(seed),
                             "views_csv": str(prefix) + "_views.csv"})
        return {"eval_results": rows}
    return Stage(name, fn, "nosp_pred_eval on the test set (forensic binding: subset-trained, report only)")


# -- 09 gate (the only deciding stage) ---------------------------------------------------------

def _md_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return lines


def _fmt(value, digits: int = 4) -> str:
    return f"{value:.{digits}f}" if isinstance(value, float) and math.isfinite(value) else "nan"


def _summary(ctx: Context, rows, result, curves, condense_rows, relabel, eval_rows, n_exports) -> str:
    units = _unit_list(ctx)
    part, ov = ctx.out["partition"], ctx.out["overlap"]
    lines = [
        "# Idea 30 - kNN active labelling: gate summary", "",
        f"mode: `{ctx.mode}`  ",
        f"gate: {GATE}", "",
        f"**Verdict: {result.verdict}** ({result.passed}/{result.total} units pass). {result.detail}", "",
        "## Units (D6: disjoint seeded subsets of one master pool; D7: all multi-shell)", "",
    ]
    lines += _md_table(["item", "value"], [
        ["master pool poses", part["master_size"]],
        ["unit_size (poses per pool subset)", part["unit_size"]],
        ["partition_seed", part["partition_seed"]],
        ["unit seeds", ", ".join(str(s) for s in part["unit_seeds"])],
        ["disjointness of pool subsets", "OK" if part["disjoint"] else "FAILED"],
        ["test / master exact-position overlap",
         f"{ov['matches']} (of {ov['test_positions']} test positions vs {ov['master_positions']} master)"],
    ])
    lines += ["", "## Per unit", ""]
    lines += _md_table(["unit", "gap_to_full_pp (<= 2)", "lead_over_fib_pp (>= 5)", "unit passes"],
                       [[r["unit"], _fmt(r["gap_to_full_pp"], 2), _fmt(r["lead_over_fib_pp"], 2),
                         "yes" if r["unit"] not in result.failing_units else "no"] for r in rows])
    lines += ["", "## Learning curves (all arms; serve_nonflat and serve_all per budget)", ""]
    for seed, shellset in units:
        unit = _name(seed, shellset)
        lines += [f"### {unit}", ""]
        lines += _md_table(["arm", "budget_pct", "labels", "serve_all", "serve_nonflat", "n_test", "n_test_nonflat"],
                           [[r.get("arm"), r.get("budget_pct"), r.get("labels"), r.get("serve_all"),
                             r.get("serve_nonflat"), r.get("n_test"), r.get("n_test_nonflat")]
                            for r in curves[unit]])
        lines.append("")
    lines += [f"## Condensing (Hart CNN + reduced NN, {ctx.p['shuffles']} shuffles)", "",
              "lossless = every servable training pose stays served; kept_frac = kept / n_train; "
              "the denominator of the lossless claim is n_servable.", ""]
    sets = sorted({r["set"] for r in condense_rows})
    cond_table = []
    for s in sets:
        sel = [r for r in condense_rows if r["set"] == s]

        def _stat(key, reduce):
            vals = _finite([_f(r[key]) for r in sel])
            return _fmt(reduce(vals) if vals else NAN)

        cond_table.append([s, len(sel), _stat("n_train", mean), _stat("n_servable", mean),
                           _stat("kept_frac", mean), _stat("kept_frac", min), _stat("kept_frac", max),
                           _stat("test_serve_nonflat", mean)])
    lines += _md_table(["set", "runs", "mean n_train", "mean n_servable", "mean kept_frac",
                        "min kept_frac", "max kept_frac", "mean test serve_nonflat"], cond_table)
    lines += ["", "## Relabel check (reveal honesty)", ""]
    lines += _md_table(["unit", "matches / ids", "ms_per_label"],
                       [[u, f"{v['matches']} / {v['ids']}", _fmt(v["ms_per_label"], 3)] for u, v in relabel.items()])
    lines += ["", f"## Model 1 arms (report, not gated; nosp_pred_eval exit 6 = forensic, binding checked "
                  f"by the flow; ONNX exports: {n_exports})", ""]
    lines += _md_table(["subset", "seed", "meanEta", "etaPooled", "costRatio"],
                       [[r.get("split"), r.get("seed"), _fmt(_f(r.get("meanEta"))),
                         _fmt(_f(r.get("etaPooled"))), _fmt(_f(r.get("costRatio")), 5)] for r in eval_rows])
    lines.append("")
    return "\n".join(lines)


def gate_stage(name: str = "gate") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        budget = float(p["gate_budget"])
        units = _unit_list(ctx)
        rows, curves = [], {}
        for seed, shellset in units:
            unit = _name(seed, shellset)
            curve = _read_csv(Path(ctx.out["acquire_dirs"][unit]) / "learning_curve.csv")
            curves[unit] = curve
            full = _find(curve, "full-pool", 100.0)
            knn = _find(curve, "knn-outcome", budget)
            fib = _find(curve, "fibonacci-uniform", budget)
            rows.append({
                "unit": unit,
                "gap_to_full_pp": 100 * (_serve(full, "serve_nonflat") - _serve(knn, "serve_nonflat")),
                "lead_over_fib_pp": 100 * (_serve(knn, "serve_nonflat") - _serve(fib, "serve_nonflat")),
            })
        condense_rows = []
        for seed, shellset in units:
            condense_rows += _read_csv(Path(ctx.out["condense_dirs"][_name(seed, shellset)]) / "condense.csv")
        result = GATE_SPEC.evaluate(rows, expected=len(units))

        gaps = _finite([r["gap_to_full_pp"] for r in rows])
        leads = _finite([r["lead_over_fib_pp"] for r in rows])
        kept = _finite([_f(r["kept_frac"]) for r in condense_rows])
        ctx.metrics["mean_gap_to_full_pp"] = mean(gaps) if gaps else NAN
        ctx.metrics["mean_lead_over_fib_pp"] = mean(leads) if leads else NAN
        ctx.metrics["mean_kept_frac"] = mean(kept) if kept else NAN

        eval_rows = ctx.out.get("eval_results", [])
        n_exports = sum(len(v) for v in ctx.out["onnx_exports"].values())
        md = _summary(ctx, rows, result, curves, condense_rows, ctx.out["relabel"], eval_rows, n_exports)
        summary = ctx.stage_dir / "active_labelling_summary.md"
        summary.write_text(md, encoding="utf-8")

        if ctx.mode != "full":
            raise Incomplete(f"quick run: wiring only, no gate decision (rule 5); summary at {summary}. "
                             f"Quick verdict would have been {result.verdict}")
        dest = fc.REPO / ".ignore" / "benchmark_results" / "knn_active_labelling"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(summary, dest / summary.name)
        return ctx.decide_gate(result, report=summary.relative_to(ctx.root).as_posix())
    return Stage(name, fn, "GateSpec over the learning curves -> PASS/FAIL (the only decision)")


# -- pipeline --------------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA, gate=GATE,
    params=Params(
        common={"partition_seed": 20261016, "test_seed": 4242, "k": 5,
                "seed_frac": 0.02, "batch_frac": 0.01, "arms": ARMS, "gate_budget": 30},
        full={"rays": 64, "shellset": "multi", "shells": "0.4,1,4",
              "master_seed": 1337, "master_views": 6670, "unit_size": 4002,
              "unit_seeds": [1337, 7331, 9101, 2024, 7],
              "test_views": 200, "budgets": [5, 10, 20, 30, 50], "shuffles": 5,
              "model1_seeds": [1337, 2024, 7], "epochs": None},
        quick={"rays": 16, "shellset": "fixed", "shells": None,
               "master_seed": 1337, "master_views": 240, "unit_size": 120, "unit_seeds": [1337],
               "test_views": 60, "budgets": [10, 30], "shuffles": 2,
               "model1_seeds": [1337], "epochs": 2},
    ),
    stages=[
        dataset_stage(),
        partition_stage(),
        acquire_stage(),
        relabel_stage(),
        condense_stage(),
        train_model1_arm_stage(),
        predict_stage(["knn-outcome", "random"]),
        model1_eval_stage(),
        gate_stage(),
    ],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
