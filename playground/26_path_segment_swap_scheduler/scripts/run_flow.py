"""
Idea 26 -- path segment swap scheduler: K = 5 cached path-weighted trees of one mesh,
a network (Model 5) predicts when the resident tree should be swapped and to which one.

Backlog entry: `path-segment-swap-scheduler` (todo.md section N)
Plan:          .ignore/implementation/plan_path_segment_swap_scheduler.md
Status:        NOT RUN YET -- implementation only (2026-10-16)

Every number comes from a tool's JSON/CSV output (rule 9). This file only drives the
tools, maps their exit codes, pools the eval CSVs for Gate 2 and decides through GateSpec.

Flow (PLAYGROUND_RULES.md rule 8: a Pipeline declaration, no hand-written loop):

    write_paths              nosp_swap_scheduler write-path: pose CSVs (headline + extra paths)
    build_great_circle       nosp_swap_scheduler build: K = 5 bucket + cross-cost matrix
    label_great_circle       nosp_swap_scheduler label: oracle schedules per lambda, R1 + R2
    gate1_great_circle       nosp_swap_scheduler gate1 (Gate 1). Exit 4 = NOTHING TO LEARN, and
                             no pass at the headline lambda (x1) also ends FAIL here: nothing
                             is trained (rule 4 pre-check)
    train_r1 / export_r1 / eval_r1     Model 5, seeds x regime R1 (same path, half-frame poses)
    train_r2 / export_r2 / eval_r2     Model 5, seeds x regime R2 (perturbed runs, held-out seeds)
    build_/label_/gate1_ front_arc, revisit   full mode only; reported, not gated
    summary                  the ONE deciding stage: Gate 2 through GATE_SPEC

Exit codes: 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment
(PLAYGROUND_RULES.md section 2); verdict.json via flow_common.write_verdict.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))  # _shared

import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402  (require_binary: INCOMPLETE while the tool is not built)
from gate_spec import RUN_UNIT, Criterion, GateSpec  # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # noqa: E402

BACKLOG = "path-segment-swap-scheduler"
SWAP_EXE = "nosp_swap_scheduler.exe"
TRAIN_SCRIPT = fc.TRAINING / "train_model5.py"
EXPORT_SCRIPT = fc.TRAINING / "export_model5_onnx.py"

MESH = "bunny"
HEADLINE = "great_circle"                  # headline path (bunny great circle, 720 frames)
EXTRA_PATHS = ("front_arc", "revisit")     # full mode only: reported, not gated
LAMBDAS = ("0", "0.25", "1", "4", "16")    # D2 sweep (label --lambda-sweep)
HEADLINE_LAMBDA = "1"                      # flow default for training / Gate 2 (see README D2)
REGIMES = ("r1", "r2")
GATE1_NOTHING_TO_LEARN = 4                 # nosp_swap_scheduler gate1 exit code
GATE1_REGIME_SHORT = {"R1HalfFrameTest": "r1", "R2Test": "r2"}  # gate1.json cell regime -> key part

# Column contract of nosp_swap_scheduler eval (eval_<regime>.csv, one row per run). These are
# the tool's header names: run,seed,policy,realized_J,oracle_J,lookup_J,lookup_dropped,greedy_J,
# best_single_J,whole_path_J,regret,stall_frames,frames,swaps,infer_p99_ms.
EVAL_RUN = "run"
EVAL_J = "realized_J"
EVAL_STALL = "stall_frames"
EVAL_FRAMES = "frames"
EVAL_P99_MS = "infer_p99_ms"

GATE_R2_GAIN_PCT = 0.5        # Gate 2: R2 network pooled realized J vs lookup, percent
GATE_STALL_PCT_MAX = 1.0      # Gate 2: stall frames, percent of frames
GATE_INFER_P99_MS_MAX = 0.1   # plan §5.3: inference p99 < 0.1 ms
MIN_SEEDS = 3                 # training seeds (plan §5.3: 3 seeds)

GATE = ("Gate 2 (headline path bunny great_circle, lambda 1): the R2 network's pooled realized J "
        "over 3 seeds x the held-out perturbed runs beats the nominal-path lookup replay by >= 0.5 %, "
        "with stall frames <= 1 % of frames and inference p99 <= 0.1 ms; R1 (same path) is reported "
        "either way. Gate 1 (oracle vs best single tree and whole-path tree, >= 1 % pooled J, per "
        "regime and lambda; training requires a pass at the headline lambda 1, a lambda 0 pass cannot "
        "authorize it) is decided by nosp_swap_scheduler gate1 before any training.")

# One aggregate row (the pooled R2 comparison). "every" over a single row = all criteria hold.
GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("r2_pooled_gain_pct", ">=", GATE_R2_GAIN_PCT),
              Criterion("r2_stall_pct", "<=", GATE_STALL_PCT_MAX),
              Criterion("r2_seeds", ">=", MIN_SEEDS),
              Criterion("r2_infer_p99_ms", "<=", GATE_INFER_P99_MS_MAX)),
    quantifier_phrase="the R2 network's pooled realized J",
    min_units=1, model_scored=True, min_seeds_full=MIN_SEEDS,
    baseline="nominal-path DP schedule replayed by arc position (lookup), same held-out runs")


# -- helpers ----------------------------------------------------------------------

def swap_exe() -> Path:
    """build/bin/nosp_swap_scheduler.exe, or INCOMPLETE naming the backlog entry."""
    return S.require_binary(SWAP_EXE, BACKLOG)


def need_file(path: Path, what: str) -> str:
    if not path.is_file():
        raise fc.StepFailed(f"{what} was not written: {path}")
    return str(path)


def need_script(script: Path) -> None:
    if not script.is_file():
        raise Incomplete(f"{script.relative_to(fc.REPO).as_posix()} does not exist yet "
                         f"(backlog {BACKLOG}, Stage 2 Item 6); the flow cannot train or export")


def skipped(ctx: Context, kind: str) -> bool:
    return kind not in ctx.p["paths"]


def _read_eval(path: Path, *, network: bool) -> List[Dict[str, str]]:
    need = [EVAL_RUN, EVAL_J, EVAL_STALL, EVAL_FRAMES] + ([EVAL_P99_MS] if network else [])
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in need if c not in (reader.fieldnames or [])]
        if missing:
            raise fc.StepFailed(f"{path}: columns {missing} missing; header = {reader.fieldnames}")
        return list(reader)


def pool_regime(ctx: Context, regime: str) -> Dict[str, Any]:
    """Pool the eval CSVs of one regime over seeds x held-out runs (pooling only; every
    value is the tool's own per-run number)."""
    sets = ctx.out[f"eval_{regime}"]
    look_rows = _read_eval(Path(sets["lookup"]), network=False)
    look = {r[EVAL_RUN]: float(r[EVAL_J]) for r in look_rows}
    net_j = look_j = stall = frames = p99 = 0.0
    seeds = 0
    for seed, path in sorted(sets["network"].items()):
        rows = _read_eval(Path(path), network=True)
        if {r[EVAL_RUN] for r in rows} != set(look):
            raise fc.StepFailed(f"{regime} seed {seed}: run ids differ from the lookup replay's")
        for r in rows:
            net_j += float(r[EVAL_J])
            look_j += look[r[EVAL_RUN]]
            stall += float(r[EVAL_STALL])
            frames += float(r[EVAL_FRAMES])
            p99 = max(p99, float(r[EVAL_P99_MS]))
        seeds += 1
    if look_j <= 0.0 or frames <= 0.0:
        raise fc.StepFailed(f"{regime}: lookup J or frame count is not positive; nothing to pool")
    return {"pooled_gain_pct": 100.0 * (1.0 - net_j / look_j),
            "stall_pct": 100.0 * stall / frames, "seeds": seeds, "runs": len(look),
            "infer_p99_ms": p99, "net_J": net_j, "lookup_J": look_j}


# -- stages -----------------------------------------------------------------------

def write_paths_stage() -> Stage:
    def fn(ctx: Context):
        exe = swap_exe()
        poses = {}
        for kind in ctx.p["paths"]:
            out = ctx.stage_dir / f"{kind}.csv"
            fc.run([exe, "write-path", "--kind", kind, "--mesh", MESH,
                    "--frames", ctx.p["frames"], "--out", out],
                   log=ctx.stage_dir / f"write_{kind}.log")
            poses[kind] = need_file(out, f"pose file {kind}")
        return {"poses": poses}
    return Stage("write_paths", fn, "nosp_swap_scheduler write-path: camera paths as pose CSVs")


def build_stage(kind: str) -> Stage:
    def fn(ctx: Context):
        if skipped(ctx, kind):
            return {f"skipped_{kind}": True}
        out = ctx.stage_dir / kind
        fc.run([swap_exe(), "build", "--poses", ctx.out["poses"][kind], "--mesh", MESH,
                "--out", out, "--segments", ctx.p["segments"], "--alpha", ctx.p["alpha"],
                "--rays", ctx.p["rays"]], log=ctx.stage_dir / f"build_{kind}.log")
        return {f"bucket_{kind}": need_file(out / "bucket.nospswb", "bucket"),
                f"matrix_{kind}": need_file(out / "cost_matrix.nospscm", "cost matrix")}
    return Stage(f"build_{kind}", fn, f"nosp_swap_scheduler build ({kind}): K = 5 bucket")


def label_stage(kind: str) -> Stage:
    def fn(ctx: Context):
        if skipped(ctx, kind):
            return {f"skipped_{kind}": True}
        out = ctx.stage_dir / kind
        args: List[Any] = ["label", "--bucket", ctx.out[f"bucket_{kind}"], "--poses",
                           ctx.out["poses"][kind], "--mesh", MESH, "--out", out,
                           "--runs", ctx.p["runs"], "--val", ctx.p["val"],
                           "--heldout", ctx.p["heldout"], "--lambda-sweep", "--store", "disk"]
        if ctx.mode == "quick":
            args.append("--quick")
        fc.run([swap_exe(), *args], log=ctx.stage_dir / f"label_{kind}.log")
        schedules = {lam: need_file(out / f"schedule_lambda{lam}.nospsws", f"schedule lambda {lam}")
                     for lam in LAMBDAS}
        return {f"schedules_{kind}": schedules,
                f"load_times_{kind}": need_file(out / "load_times.csv", "load_times.csv")}
    return Stage(f"label_{kind}", fn, f"nosp_swap_scheduler label ({kind}): oracle schedules per lambda")


def gate1_metrics(kind: str, doc: Dict[str, Any]) -> Dict[str, float]:
    """Flatten gate1.json's per-cell gains (percent, rounded 4) and skipped-run counts into
    key metrics, so a NOTHING TO LEARN verdict still carries the measured numbers.
    The tool reports gains as fractions; x100 gives the percent."""
    out: Dict[str, float] = {}
    for cell in doc["cells"]:
        regime = GATE1_REGIME_SHORT.get(cell.get("regime"))
        if regime is None:
            raise fc.StepFailed(f"gate1.json: unknown cell regime {cell.get('regime')!r}")
        stem = f"gate1_{kind}_{regime}_lam{float(cell['lambda_multiplier']):g}"
        out[f"{stem}_gain_vs_best_single_pct"] = round(100.0 * float(cell["gain_vs_best_single"]), 4)
        out[f"{stem}_gain_vs_whole_path_pct"] = round(100.0 * float(cell["gain_vs_whole_path"]), 4)
    for regime_name, skipped_value in (doc.get("skipped_runs") or {}).items():
        regime = GATE1_REGIME_SHORT.get(regime_name)
        if regime is None:
            raise fc.StepFailed(f"gate1.json: unknown skipped_runs regime {regime_name!r}")
        base = f"gate1_{kind}_skipped_runs_{regime}"
        if isinstance(skipped_value, dict):
            for field, value in skipped_value.items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    out[f"{base}_{field}"] = float(value)
        else:
            out[base] = float(skipped_value)
    return out


def gate1_stage(kind: str) -> Stage:
    def fn(ctx: Context):
        if skipped(ctx, kind):
            return {f"skipped_{kind}": True}
        out = ctx.stage_dir / kind
        datasets = [ctx.out[f"schedules_{kind}"][lam] for lam in LAMBDAS]
        proc = fc.run([swap_exe(), "gate1", "--dataset", *datasets, "--out", out],
                      log=ctx.stage_dir / f"gate1_{kind}.log",
                      ok_codes=(0, GATE1_NOTHING_TO_LEARN))
        doc = json.loads(Path(need_file(out / "gate1.json", "gate1.json")).read_text(encoding="utf-8"))
        for key in ("cells", "passing_lambdas"):
            if key not in doc:
                raise fc.StepFailed(f"gate1.json has no {key!r} field")
        # Every numeric top-level field of the tool's own report goes to key_metrics as is,
        # then every cell's gains and the skipped-run counts.
        ctx.metrics.update({f"gate1_{kind}_{k}": float(v) for k, v in doc.items()
                            if isinstance(v, (int, float)) and not isinstance(v, bool)})
        ctx.metrics.update(gate1_metrics(kind, doc))
        nothing = proc.returncode == GATE1_NOTHING_TO_LEARN
        passing = doc["passing_lambdas"]
        if nothing == bool(passing):
            raise fc.StepFailed(f"gate1 exit {proc.returncode} disagrees with passing_lambdas {passing}")
        headline_ok = any(float(m) == float(HEADLINE_LAMBDA) for m in passing)
        if kind == HEADLINE and not headline_ok:
            # Exit 0 can come from another lambda alone (e.g. the lambda 0 free-swap control);
            # training needs a pass at the headline lambda.
            if nothing:
                raise GateFailed(f"Gate 1 ({kind}): NOTHING TO LEARN -- the oracle schedule does not beat "
                                 f"the best single bucket tree and the whole-path tree by 1 % pooled J "
                                 f"(exit 4); no model is trained", {})
            raise GateFailed(f"Gate 1 does not pass at the headline lambda x{HEADLINE_LAMBDA}; "
                             f"passing lambdas: {passing}", {})
        return {f"gate1_{kind}_nothing": nothing, f"gate1_{kind}_passing_lambdas": passing,
                f"gate1_{kind}_json": str(out / "gate1.json")}
    return Stage(f"gate1_{kind}", fn, f"nosp_swap_scheduler gate1 ({kind}): Gate 1, NOTHING TO LEARN = exit 4")


def train_stage(regime: str) -> Stage:
    def fn(ctx: Context):
        need_script(TRAIN_SCRIPT)
        dataset = ctx.out[f"schedules_{HEADLINE}"][HEADLINE_LAMBDA]
        ckpts = {}
        for seed in ctx.p["seeds"]:
            out = ctx.stage_dir / f"seed{seed}"
            fc.run([fc.PY, TRAIN_SCRIPT, "--dataset", dataset, "--regime", regime, "--seed", seed,
                    "--epochs", ctx.p["epochs"], "--out", out], cwd=fc.REPO,
                   log=ctx.stage_dir / f"train_seed{seed}.log")
            ckpts[str(seed)] = need_file(out / "model5.pt", "trained checkpoint")
        return {f"checkpoints_{regime}": ckpts}
    return Stage(f"train_{regime}", fn, f"train_model5.py --regime {regime}, seeds x 1")


def export_stage(regime: str) -> Stage:
    def fn(ctx: Context):
        need_script(EXPORT_SCRIPT)
        dataset = ctx.out[f"schedules_{HEADLINE}"][HEADLINE_LAMBDA]
        onnx = {}
        for seed, ckpt in ctx.out[f"checkpoints_{regime}"].items():
            path = ctx.stage_dir / f"model5_{regime}_seed{seed}.onnx"
            fc.run([fc.PY, EXPORT_SCRIPT, "--checkpoint", ckpt, "--dataset", dataset, "--out", path],
                   cwd=fc.REPO, log=ctx.stage_dir / f"export_seed{seed}.log")
            onnx[seed] = {"onnx": need_file(path, "ONNX model"), "sha256": fc.sha256_file(path)}
        return {f"onnx_{regime}": onnx}
    return Stage(f"export_{regime}", fn, f"export_model5_onnx.py --regime {regime}")


def eval_stage(regime: str) -> Stage:
    def fn(ctx: Context):
        exe = swap_exe()
        dataset = ctx.out[f"schedules_{HEADLINE}"][HEADLINE_LAMBDA]
        bucket = ctx.out[f"bucket_{HEADLINE}"]
        poses = ctx.out["poses"][HEADLINE]
        common = ["--dataset", dataset, "--bucket", bucket, "--poses", poses, "--mesh", MESH]
        look = ctx.stage_dir / "lookup"
        fc.run([exe, "eval", *common, "--out", look, "--policy", "lookup"],
               log=ctx.stage_dir / "eval_lookup.log")
        network = {}
        for seed, rec in ctx.out[f"onnx_{regime}"].items():
            out = ctx.stage_dir / f"network_seed{seed}"
            fc.run([exe, "eval", *common, "--onnx", rec["onnx"], "--out", out, "--policy", "network"],
                   log=ctx.stage_dir / f"eval_network_seed{seed}.log")
            network[seed] = need_file(out / f"eval_{regime}.csv", f"eval_{regime}.csv seed {seed}")
        return {f"eval_{regime}": {
            "lookup": need_file(look / f"eval_{regime}.csv", f"lookup eval_{regime}.csv"),
            "network": network}}
    return Stage(f"eval_{regime}", fn, f"nosp_swap_scheduler eval: network vs lookup, {regime}")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        pooled = {r: pool_regime(ctx, r) for r in REGIMES}
        r2 = pooled["r2"]
        row = {"unit": RUN_UNIT, "r2_pooled_gain_pct": r2["pooled_gain_pct"],
               "r2_stall_pct": r2["stall_pct"], "r2_seeds": r2["seeds"],
               "r2_infer_p99_ms": r2["infer_p99_ms"]}
        result = GATE_SPEC.evaluate([row])

        for regime, p in pooled.items():
            ctx.metrics[f"{regime}_pooled_gain_pct"] = round(p["pooled_gain_pct"], 4)
            ctx.metrics[f"{regime}_stall_pct"] = round(p["stall_pct"], 4)
            ctx.metrics[f"{regime}_infer_p99_ms"] = round(p["infer_p99_ms"], 6)

        prov = []
        for regime in REGIMES:
            for seed, path in ctx.out[f"eval_{regime}"]["network"].items():
                rec = ctx.out[f"onnx_{regime}"][seed]
                prov.append({"regime": regime, "seed": int(seed), "policy": "network",
                             "model": rec["onnx"], "model_sha256": rec["sha256"],
                             "eval_csv": path, "dataset": ctx.out[f"schedules_{HEADLINE}"][HEADLINE_LAMBDA]})

        lines = [f"# {IDEA.name} -- Gate 2 summary ({ctx.mode} run)", "",
                 f"**Gate:** {GATE}", "",
                 f"headline: `{HEADLINE}` (bunny), lambda {HEADLINE_LAMBDA}, "
                 f"{ctx.p['segments']} segments, {ctx.p['rays']}x{ctx.p['rays']} rays, "
                 f"{ctx.p['runs']} R2 training runs, {ctx.p['heldout']} held-out runs, "
                 f"seeds {ctx.p['seeds']}", "",
                 f"**Verdict: {result.verdict}** -- {result.detail}", "",
                 "| regime | pooled realized J gain vs lookup % | stall frames % | seeds | runs | infer p99 ms |",
                 "|---|---:|---:|---:|---:|---:|"]
        for regime, p in pooled.items():
            lines.append(f"| {regime} ({'gate' if regime == 'r2' else 'reported'}) | "
                         f"{p['pooled_gain_pct']:.3f} | {p['stall_pct']:.3f} | {p['seeds']} | "
                         f"{p['runs']} | {p['infer_p99_ms']:.4f} |")
        extra = [f"- {kind}: Gate 1 {'NOTHING TO LEARN' if ctx.out.get(f'gate1_{kind}_nothing') else 'not NOTHING TO LEARN'}"
                 for kind in EXTRA_PATHS if f"gate1_{kind}_nothing" in ctx.out]
        if extra:
            lines += ["", "Extra paths (reported, not gated; Gate 1 only):", *extra]
        report = ctx.stage_dir / "gate2_summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines), flush=True)

        note = (f"R2 pooled gain {r2['pooled_gain_pct']:.3f} % (gate >= {GATE_R2_GAIN_PCT}), "
                f"stall {r2['stall_pct']:.3f} % (gate <= {GATE_STALL_PCT_MAX}), "
                f"R1 pooled gain {pooled['r1']['pooled_gain_pct']:.3f} % (reported)")
        return {"prediction_provenance": prov, "gate2_rows": [row],
                **ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)}
    return Stage("summary", fn, "Gate 2 summary (pooled R2 vs lookup) and the ONE deciding verdict")


def path_stages(kind: str) -> List[Stage]:
    return [build_stage(kind), label_stage(kind), gate1_stage(kind)]


# -- pipeline ---------------------------------------------------------------------

PARAMS = Params(
    common=dict(mesh=MESH, frames=720, seeds=[1337, 7, 42], segments=64, alpha=0.75, rays=64,
                runs=64, val=8, heldout=32, epochs=60),
    full=dict(paths=[HEADLINE, *EXTRA_PATHS]),
    quick=dict(paths=[HEADLINE], segments=16, rays=16, runs=8, val=2, heldout=4, epochs=2),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=PARAMS,
    stages=[
        write_paths_stage(),
        *path_stages(HEADLINE),
        train_stage("r1"), export_stage("r1"), eval_stage("r1"),
        train_stage("r2"), export_stage("r2"), eval_stage("r2"),
        *[s for kind in EXTRA_PATHS for s in path_stages(kind)],
        summary_stage(),
    ],
)

if __name__ == "__main__":
    PIPE.main()
