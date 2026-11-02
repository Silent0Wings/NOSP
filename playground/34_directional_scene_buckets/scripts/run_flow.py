"""
Idea 34 -- directional scene buckets (six face trees chosen once at scene start by Model D).
Plan: .ignore/implementation/plan_directional_scene_buckets.md (Stage 2 Item 11, Stage 3 Items 3-5, section 5).

  run_all.bat             full run: 119 train variants, S01-S10, P_L 256x3 M32, P_E 1024x3 M64, 3 seeds. LONG.
  run_all.bat --quick     smoke run: S01 + S03 and 2 variants each, held-out S08, 64 directions, M16, 1 seed.
                          Wiring only, never a verdict.
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_build_check ... 08_summary):

  build_check              dsb_collect.exe and dsb_bench.exe exist, configs present, torch / onnx importable
  collect_train_variants   dsb_collect gen-variants + collect --split train  -> train.nospdsb (never benchmark scenes S08-S10)
  collect_benchmark        dsb_collect collect --split benchmark: S01-S07 -> benchmark.nospdsb (with the "<id>@E" rows),
                           S08-S10 -> heldout.nospdsb (training never opens this file)
  gate0                    dsb_collect gate0 over the S01-S07 "@E" rows. NOTHING TO LEARN -> FAIL, exit 4, no training
  train                    train_dsb.py, 3 seeds (rows whose scene id ends in "@E" are ignored by the trainer)
  export                   export_dsb_onnx.py per seed (opset 17, parity vs torch, metadata stamps)
  bench                    dsb_bench on S01-S10 with the DEPLOYED ONNX files: E0 static, E1 direct-optimized,
                           E2 model-built (one per seed), E3 fixed heuristic; P_E workloads + scripted paths + oracle parity
  summary                  the declared gate (the one deciding stage) + reports/summary.md

Every number that reaches the gate is read from a binary's output (dsb_collect, dsb_bench running the deployed ONNX).
Python only pools those measured numbers (PLAYGROUND_RULES.md rule 9).
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # noqa: E402

COLLECT_EXE = "dsb_collect.exe"
BENCH_EXE = "dsb_bench.exe"
MODEL_DIR = IDEA / "scripts" / "model"
SCENES = IDEA / "configs" / "scenes.json"
EVIDENCE_DIR = fc.REPO / ".ignore" / "benchmark_results" / "directional_scene_buckets"

# ---- the gate, declared in code before any result exists (PLAYGROUND_RULES.md rule 4) ------------------
GATE0_MIN_IMPROVEMENT = 0.05       # Stage 2 Item 7: pooled direct-optimized vs static on S01-S07 P_E, else NOTHING TO LEARN
GATE_POOLED_RAY_REDUCTION = 0.05   # E2 vs E0, pooled over the held-out scenes
GATE_UNIT_WORSE_TOLERANCE = 0.01   # per held-out scene, ray and cull each
REVIEW_E2_VS_E3 = 0.01             # E2 within 1 % of E3 -> REVIEW note, not gated

GATE = (
    "PASS when, on the held-out scenes S08, S09 and S10, model-built directional buckets (E2, the mean over the "
    "three training seeds) reduce the mean composite ray cost versus static SAH (E0) by at least 5 % pooled over "
    "the three scenes, and on every held-out scene E2's mean composite ray cost and mean culling cost are each no "
    "more than 1 % worse than E0. Pre-check (Gate 0): if the direct-optimized buckets (E1) do not improve the "
    "pooled mean ray composite on S01-S07 by at least 5 % over static SAH, the flow ends FAIL 'NOTHING TO LEARN' "
    "(exit 4) and no model is trained."
)

GATE_SPEC = GateSpec(
    quantifier="every", unit="held-out scene",
    criteria=(Criterion("pooled_ray_reduction", ">=", GATE_POOLED_RAY_REDUCTION),
              Criterion("ray_worse_frac", "<=", GATE_UNIT_WORSE_TOLERANCE),
              Criterion("cull_worse_frac", "<=", GATE_UNIT_WORSE_TOLERANCE)),
    quantifier_phrase="on every held-out scene", min_units=3,
    baseline="E0 static SAH (BuildDefaultSAH, one tree for every face)",
    # Honest declaration: Model D can output {Sah, alpha 0, leaf 4}, which IS the static tree.
    baseline_nested=True, model_scored=True,
    notes="pooled_ray_reduction = 1 - sum(E2 C_ray) / sum(E0 C_ray) over the held-out scenes, repeated on every row; "
          "ray_worse_frac / cull_worse_frac = E2 / E0 - 1 per scene. E2 per scene = mean over seeds.")

HELD_OUT_FULL = "S08,S09,S10"
TRAIN_BENCH_FULL = "S01,S02,S03,S04,S05,S06,S07"


def _num(x: Optional[float]) -> Optional[float]:
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else float(x)


def _mean(values: Sequence[float]) -> float:
    vals = [float(v) for v in values if math.isfinite(float(v))]
    return sum(vals) / len(vals) if vals else float("nan")


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _collect_exe() -> Path:
    return fc.BIN / COLLECT_EXE


def _bench_exe() -> Path:
    return fc.BIN / BENCH_EXE


def _pose_args(p: Dict[str, Any]) -> List[Any]:
    return ["--directions", p["directions"], "--gridM", p["grid_m"],
            "--eval-directions", p["eval_directions"], "--eval-gridM", p["eval_grid_m"]]


# -- 01 build_check ---------------------------------------------------------------------------

def _require_fresh_tools(tools: List[Path]) -> None:
    """A tool older than the idea's C++ sources would silently measure the previous code."""
    sources = [p for d in ("src", "include") for p in (IDEA / "cpp" / d).rglob("*") if p.is_file()]
    newest = max(sources, key=lambda p: p.stat().st_mtime)
    stale = [t.name for t in tools if t.stat().st_mtime < newest.stat().st_mtime]
    if stale:
        raise Incomplete(f"{', '.join(stale)} older than {newest.relative_to(IDEA).as_posix()}: rebuild with "
                         "cmake --build build --config Release --target dsb_collect dsb_bench")


def build_check_stage(name: str = "build_check") -> Stage:
    def fn(ctx: Context):
        _require_fresh_tools([S.require_binary(COLLECT_EXE, "playground idea 34 (dsb_collect)"),
                              S.require_binary(BENCH_EXE, "playground idea 34 (dsb_bench)")])
        for f in (SCENES, MODEL_DIR / "train_dsb.py", MODEL_DIR / "export_dsb_onnx.py"):
            if not f.is_file():
                raise Incomplete(f"missing {f}")
        try:
            import onnx  # noqa: F401
            import onnxruntime  # noqa: F401
            import torch  # noqa: F401
        except ImportError as exc:
            raise Incomplete(f"{exc}: torch, onnx and onnxruntime are required in tools/training/.venv; "
                             "there is no stand-in model (rule 9)")
        return {"collect_exe": str(_collect_exe()), "bench_exe": str(_bench_exe())}
    return Stage(name, fn, "binaries present and not older than the sources, configs present, torch / onnx importable")


# -- 02 collect_train_variants ------------------------------------------------------------------

def collect_train_stage(name: str = "collect_train_variants") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        exe = Path(ctx.out["collect_exe"])
        variants = ctx.stage_dir / "variants.json"
        fc.run([exe, "gen-variants", "--scenes", SCENES, "--out", variants, "--repo-root", fc.REPO],
               cwd=fc.REPO, log=ctx.stage_dir / "gen_variants.log")
        out = ctx.stage_dir / "train.nospdsb"
        cmd: List[Any] = [exe, "--split", "train", "--variants", variants, "--out", out, "--repo-root", fc.REPO,
                          *_pose_args(p)]
        if p.get("train_ids"):
            cmd += ["--ids", p["train_ids"]]
        fc.run(cmd, cwd=fc.REPO, log=ctx.stage_dir / "collect_train.log")
        if not out.is_file():
            raise fc.StepFailed(f"{COLLECT_EXE} exited 0 but wrote no {out.name}")
        return {"train_dsb": str(out), "variants_json": str(variants), "dataset": str(out)}
    return Stage(name, fn, "dsb_collect gen-variants + collect --split train (P_L two-stage search)")


# -- 03 collect_benchmark ----------------------------------------------------------------------

def collect_benchmark_stage(name: str = "collect_benchmark") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        exe = Path(ctx.out["collect_exe"])
        bench = ctx.stage_dir / "benchmark.nospdsb"
        held = ctx.stage_dir / "heldout.nospdsb"
        common: List[Any] = ["--split", "benchmark", "--scenes", SCENES, "--repo-root", fc.REPO, *_pose_args(p)]
        fc.run([exe, *common, "--ids", p["bench_train_ids"], "--out", bench], cwd=fc.REPO,
               log=ctx.stage_dir / "collect_benchmark.log")
        # Held-out scenes are collected FOR EVALUATION ONLY; the training stage never opens this file.
        fc.run([exe, *common, "--ids", p["bench_held_out_ids"], "--out", held], cwd=fc.REPO,
               log=ctx.stage_dir / "collect_heldout.log")
        for f in (bench, held):
            if not f.is_file():
                raise fc.StepFailed(f"{COLLECT_EXE} exited 0 but wrote no {f.name}")
        return {"benchmark_dsb": str(bench), "heldout_dsb": str(held)}
    return Stage(name, fn, "dsb_collect --split benchmark: S01-S07 (+ @E rows) and held-out S08-S10 in separate files")


# -- 04 gate0 -----------------------------------------------------------------------------------

def gate0_stage(name: str = "gate0") -> Stage:
    def fn(ctx: Context):
        exe = Path(ctx.out["collect_exe"])
        out = ctx.stage_dir / "gate0.json"
        fc.run([exe, "gate0", "--in", ctx.out["benchmark_dsb"], "--out", out,
                "--threshold", GATE0_MIN_IMPROVEMENT], cwd=fc.REPO, log=ctx.stage_dir / "gate0.log", ok_codes=(0, 4))
        if not out.is_file():
            raise fc.StepFailed("dsb_collect gate0 wrote no gate0.json")
        g = json.loads(out.read_text(encoding="utf-8"))
        improvement = float(g["pooled_improvement"])
        ctx.metrics["gate0_pooled_improvement"] = improvement
        for scene, v in sorted(g.get("per_scene", {}).items()):
            ctx.metrics[f"gate0_improvement_{scene.removesuffix('@E')}"] = float(v)
        if g.get("verdict") != "PASS":
            raise GateFailed(f"Gate 0 NOTHING TO LEARN: direct-optimized buckets improve the pooled mean ray composite "
                             f"on S01-S07 P_E by {100 * improvement:.2f} % < {100 * GATE0_MIN_IMPROVEMENT:.0f} %; "
                             "no model is trained", {"gate0_pooled_improvement": improvement})
        return {"gate0_json": str(out), "gate0_pooled_improvement": improvement}
    return Stage(name, fn, "Gate 0: direct-optimized vs static on S01-S07 P_E (NOTHING TO LEARN -> exit 4)")


# -- 05 train -----------------------------------------------------------------------------------

def train_stage(name: str = "train") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        out_dir = ctx.stage_dir
        seeds = [int(s) for s in p["seeds"]]
        # Only the training file is passed: the held-out file is never opened here.
        cmd: List[Any] = [fc.PY, MODEL_DIR / "train_dsb.py", "--train", ctx.out["train_dsb"], "--out-dir", out_dir,
                          "--epochs", p["epochs"], "--seeds", *seeds]
        proc = fc.run(cmd, cwd=fc.TRAINING, log=out_dir / "train_stdout.log", ok_codes=(0, 2))
        if proc.returncode == 2:
            raise fc.StepFailed("train_dsb.py exit 2: bad or unreadable training dataset (see train_stdout.log)")
        metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
        for s in seeds:
            tie = metrics["seeds"][str(s)].get("train_tie_acc")
            if tie is not None:
                ctx.metrics[f"train_tie_acc_seed{s}"] = float(tie)
        return {"train_dir": str(out_dir), "train_seeds": seeds, "train_metrics": str(out_dir / "metrics.json"),
                "train_rows": int(metrics["train_rows"])}
    return Stage(name, fn, "train_dsb.py: Model D, tie-set loss, one seed per model (@E rows ignored)")


# -- 06 export ----------------------------------------------------------------------------------

def export_stage(name: str = "export") -> Stage:
    def fn(ctx: Context):
        models: List[str] = []
        for s in ctx.out["train_seeds"]:
            ck = Path(ctx.out["train_dir"]) / f"model_seed{s}.pt"
            onnx_path = ctx.stage_dir / f"model_d_seed{s}.onnx"
            proc = fc.run([fc.PY, MODEL_DIR / "export_dsb_onnx.py", "--checkpoint", ck, "--dataset", ctx.out["train_dsb"],
                           "--out", onnx_path], cwd=fc.TRAINING, log=ctx.stage_dir / f"export_seed{s}.log",
                          ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete("export_dsb_onnx.py exit 3: onnx or onnxruntime is missing; the model cannot be "
                                 "deployed and so cannot be scored (rule 9)")
            if not onnx_path.is_file():
                raise fc.StepFailed(f"export wrote no {onnx_path.name}")
            models.append(str(onnx_path))
        return {"onnx_models": models, "onnx_sha256": [fc.sha256_file(Path(m)) for m in models]}
    return Stage(name, fn, "export_dsb_onnx.py per seed: opset 17, parity <= 1e-5, metadata stamps")


# -- 07 bench ------------------------------------------------------------------------------------

def bench_stage(name: str = "bench") -> Stage:
    def fn(ctx: Context):
        import predict_onnx as po  # _shared: the ONNX's bound training dataset

        p = ctx.p
        out = ctx.stage_dir / "bench"
        ids = f"{p['bench_train_ids']},{p['bench_held_out_ids']}"
        cmd: List[Any] = [_bench_exe(), "--scenes", SCENES, "--ids", ids,
                          "--dataset", f"{ctx.out['benchmark_dsb']},{ctx.out['heldout_dsb']}",
                          "--model", ",".join(ctx.out["onnx_models"]), "--out", out, "--repo-root", fc.REPO,
                          *_pose_args(p), "--path-frames", p["path_frames"], "--path-gridM", p["path_grid_m"],
                          "--parity-rays", p["parity_rays"], "--parity-frusta", p["parity_frusta"]]
        proc = fc.run(cmd, cwd=fc.REPO, log=ctx.stage_dir / "bench.log", ok_codes=(0, 2, 5))
        if proc.returncode == 2:
            raise fc.StepFailed("dsb_bench exit 2: an exported ONNX model is missing or unloadable (see bench.log)")
        if proc.returncode == 5:
            raise fc.StepFailed("dsb_bench exit 5: oracle parity below 100 % (closest hit or culled set differs "
                                "from brute force); the numbers are not trustworthy (see bench.md)")
        for f in ("bench.csv", "bench.json", "bench.md", "bench_paths.csv", "bench_timing.json"):
            if not (out / f).is_file():
                raise fc.StepFailed(f"dsb_bench wrote no {f}")
        eval_sha = fc.sha256_file(Path(ctx.out["heldout_dsb"]))
        prov = []
        for m in ctx.out["onnx_models"]:
            mp = Path(m)
            prov.append({"csv": str(out / "bench.csv"), "onnx": str(mp), "mode": "dsb_scene_start_v1",
                         "rows": len(_read_csv(out / "bench.csv")), "model_sha256": fc.sha256_file(mp),
                         "train_dataset_sha256": po.train_dataset_sha(mp), "eval_dataset_sha256": eval_sha})
        return {"bench_dir": str(out), "bench_csv": str(out / "bench.csv"), "bench_json": str(out / "bench.json"),
                "prediction_provenance": prov}
    return Stage(name, fn, "dsb_bench with the deployed ONNX files: E0-E3 on P_E, scripted paths, oracle parity")


# -- 08 summary (the deciding stage) ---------------------------------------------------------------

def _scene_table(bench_csv: Path) -> Dict[str, Dict[str, Any]]:
    """scene -> {split, E0/E1/E3: (ray, cull), E2: [(ray, cull) per seed]} from the 'all' rows."""
    scenes: Dict[str, Dict[str, Any]] = {}
    for r in _read_csv(bench_csv):
        if r["face"] != "all":
            continue
        s = scenes.setdefault(r["scene"], {"split": r["split"], "E2": [], "memory": {}})
        pair = (float(r["c_ray"]), float(r["c_cull"]))
        eid = r["entrant"]
        if eid.startswith("E2_s"):
            s["E2"].append(pair)
        else:
            s[eid] = pair
        s["memory"][eid] = int(r["memory_bytes"])
    return scenes


def _ratio(num: float, den: float) -> float:
    return num / den - 1.0 if den > 0 and math.isfinite(num) else float("nan")


def _pooled(scenes: Dict[str, Dict[str, Any]], ids: List[str], entrant: str, col: int) -> float:
    total = 0.0
    for sid in ids:
        v = scenes[sid]
        total += _mean([e[col] for e in v["E2"]]) if entrant == "E2" else v[entrant][col]
    return total


def _fmt_pct(v: float) -> str:
    return "n/a" if not math.isfinite(v) else f"{100.0 * v:+.2f} %"


def summary_stage(name: str = "summary") -> Stage:
    def fn(ctx: Context):
        bench_dir = Path(ctx.out["bench_dir"])
        scenes = _scene_table(Path(ctx.out["bench_csv"]))
        bj = json.loads(Path(ctx.out["bench_json"]).read_text(encoding="utf-8"))
        timing = json.loads((bench_dir / "bench_timing.json").read_text(encoding="utf-8"))
        par = bj["parity_total"]
        if not par["full"]:
            raise fc.StepFailed(f"oracle parity {par}: not 100 %")
        extra_onnx = sum(int(e["onnx"]["calls_after_start"]) for s in bj["scenes"] for e in s["entrants"] if "onnx" in e)
        if extra_onnx:
            raise fc.StepFailed(f"{extra_onnx} ONNX call(s) after scene start; the runtime must not infer (acceptance 4)")

        held_ids = [i for i in ctx.p["bench_held_out_ids"].split(",") if i]
        train_ids = [i for i in ctx.p["bench_train_ids"].split(",") if i]
        for sid in held_ids + train_ids:
            if sid not in scenes or not scenes[sid]["E2"]:
                raise fc.StepFailed(f"bench.csv has no E2 rows for {sid}")
        e0_ray = _pooled(scenes, held_ids, "E0", 0)
        e2_ray = _pooled(scenes, held_ids, "E2", 0)
        pooled_red = 1.0 - e2_ray / e0_ray
        rows = []
        for sid in held_ids:
            v = scenes[sid]
            rows.append({"unit": sid, "pooled_ray_reduction": pooled_red,
                         "ray_worse_frac": _ratio(_mean([e[0] for e in v["E2"]]), v["E0"][0]),
                         "cull_worse_frac": _ratio(_mean([e[1] for e in v["E2"]]), v["E0"][1])})
        result = GATE_SPEC.evaluate(rows, expected=len(held_ids))

        # ---- reported, not gated ----
        e1_ray = _pooled(scenes, held_ids, "E1", 0)
        e3_ray = _pooled(scenes, held_ids, "E3", 0)
        e1_vs_e0 = _ratio(e1_ray, e0_ray)
        e2_vs_e0 = _ratio(e2_ray, e0_ray)
        e2_vs_e3 = _ratio(e2_ray, e3_ray)
        recovered = (e0_ray - e2_ray) / (e0_ray - e1_ray) if e0_ray - e1_ray > 0 else float("nan")
        e0_cull = _pooled(scenes, held_ids, "E0", 1)
        cull_vs_e0 = {e: _ratio(_pooled(scenes, held_ids, e, 1), e0_cull) for e in ("E1", "E2", "E3")}
        train_pooled = {e: _ratio(_pooled(scenes, train_ids, e, 0), _pooled(scenes, train_ids, "E0", 0))
                        for e in ("E1", "E2", "E3")}
        review: List[str] = []
        if math.isfinite(e2_vs_e3) and abs(e2_vs_e3) <= REVIEW_E2_VS_E3:
            review.append("REVIEW: E2 is within 1 % of E3 (pooled held-out ray cost): the model adds nothing over "
                          "the fixed heuristic")
        seed_pooled = []
        n_seeds = len(scenes[held_ids[0]]["E2"])
        for k in range(n_seeds):
            seed_pooled.append(_ratio(sum(scenes[s]["E2"][k][0] for s in held_ids), e0_ray))

        def put(key: str, value: float) -> None:
            if math.isfinite(value):
                ctx.metrics[key] = float(value)

        put("e2_vs_e0_ray_pooled_heldout", e2_vs_e0)
        put("e1_vs_e0_ray_pooled_heldout", e1_vs_e0)
        put("e3_vs_e0_ray_pooled_heldout", _ratio(e3_ray, e0_ray))
        put("e2_vs_e3_ray_pooled_heldout", e2_vs_e3)
        put("pooled_ray_reduction_e2_vs_e0", pooled_red)
        for r in rows:
            put(f"ray_worse_frac_{r['unit']}", r["ray_worse_frac"])
            put(f"cull_worse_frac_{r['unit']}", r["cull_worse_frac"])

        e2_timing = []
        for s in timing["scenes"]:
            for e in s["entrants"]:
                if e["id"].startswith("E2_s"):
                    e2_timing.append((s["id"], e["id"], e["descriptor_ms"], e["inference_ms"], e["build_ms"]))

        report = ctx.root / "reports" / "summary.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        g0 = ctx.out.get("gate0_pooled_improvement")
        lines = [
            f"# Idea 34 summary ({ctx.mode} run): directional scene buckets", "",
            f"**Verdict (declared gate): {result.verdict}.** {result.detail}", "",
            f"Gate: {GATE}", "",
            f"Gate 0 (S01-S07, direct-optimized vs static, pooled P_E ray composite): "
            f"{'n/a' if g0 is None else f'{100 * float(g0):.2f} % improvement'} (threshold {100 * GATE0_MIN_IMPROVEMENT:.0f} %).", "",
            "## Held-out scenes (gated)", "",
            "| scene | E0 C_ray | E2 C_ray (seed mean) | E2 vs E0 ray | E2 vs E0 cull | pass |",
            "|---|---:|---:|---:|---:|---|"]
        for r in rows:
            v = scenes[r["unit"]]
            ok = r["unit"] not in result.failing_units
            lines.append(f"| {r['unit']} | {v['E0'][0]:.4f} | {_mean([e[0] for e in v['E2']]):.4f} | "
                         f"{_fmt_pct(r['ray_worse_frac'])} | {_fmt_pct(r['cull_worse_frac'])} | {'yes' if ok else 'no'} |")
        lines += ["", f"Pooled over the held-out scenes (ratio of sums): E2 vs E0 ray {_fmt_pct(e2_vs_e0)} "
                      f"(gate needs <= -{100 * GATE_POOLED_RAY_REDUCTION:.0f} %).", "",
                  "## Reported, not gated (held-out scenes, pooled)", "",
                  f"- E1 vs E0 ray (headroom): {_fmt_pct(e1_vs_e0)}",
                  f"- E2 recovers {'n/a' if not math.isfinite(recovered) else f'{100 * recovered:.1f} %'} of the E0-to-E1 headroom",
                  f"- E2 vs E3 ray (fixed heuristic): {_fmt_pct(e2_vs_e3)}",
                  f"- cull vs E0: E1 {_fmt_pct(cull_vs_e0['E1'])}, E2 {_fmt_pct(cull_vs_e0['E2'])}, E3 {_fmt_pct(cull_vs_e0['E3'])}",
                  f"- E2 per seed vs E0 ray: {', '.join(_fmt_pct(x) for x in seed_pooled)}",
                  f"- train scenes S01-S07 (ray vs E0, pooled): E1 {_fmt_pct(train_pooled['E1'])}, "
                  f"E2 {_fmt_pct(train_pooled['E2'])}, E3 {_fmt_pct(train_pooled['E3'])}",
                  "- E4 (per-frame NOSP runtime): not run, never estimated",
                  f"- oracle parity: ray {par['ray_ok']}/{par['ray_n']}, cull {par['cull_ok']}/{par['cull_n']}",
                  "- ONNX calls after scene start: 0 (checked by the stage)", ""]
        lines += [f"- {n}" for n in review] + ([""] if review else [])
        lines += ["## Scene start (E2, ms; wall clock, not deterministic)", "",
                  "| scene | entrant | descriptor | inference | builds |", "|---|---|---:|---:|---:|"]
        lines += [f"| {a} | {b} | {c:.2f} | {d:.2f} | {e:.2f} |" for a, b, c, d, e in e2_timing]
        lines += ["", "## Memory (bytes of resident trees; E0 = 1 tree, E1-E3 = 6 + static)", "",
                  "| scene | E0 | E1 | E2 (seed 0) | E3 |", "|---|---:|---:|---:|---:|"]
        for sid in held_ids + train_ids:
            m = scenes[sid]["memory"]
            lines.append(f"| {sid} | {m.get('E0', 0)} | {m.get('E1', 0)} | {m.get('E2_s0', 0)} | {m.get('E3', 0)} |")
        lines += ["", f"Full tables: {bench_dir / 'bench.md'} (per-face rows in bench.csv, paths in bench_paths.csv)."]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")

        if ctx.mode == "full":
            EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            for src in (report, bench_dir / "bench.md", bench_dir / "bench.csv", bench_dir / "bench_paths.csv",
                        Path(ctx.out["gate0_json"])):
                shutil.copyfile(src, EVIDENCE_DIR / src.name)
        note = "; ".join(["Gate 0 passed"] + review)
        return {**ctx.decide_gate(result, report="reports/summary.md", note=note),
                "summary_report": str(report), "heldout_rows": rows}
    return Stage(name, fn, "declared gate over the held-out scenes (GateSpec) + reports/summary.md")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(parity_rays=64, parity_frusta=16),
        full=dict(directions=256, grid_m=32, eval_directions=1024, eval_grid_m=64, epochs=200, seeds=[0, 1, 2],
                  train_ids="", bench_train_ids=TRAIN_BENCH_FULL, bench_held_out_ids=HELD_OUT_FULL,
                  path_frames=120, path_grid_m=32),
        quick=dict(directions=64, grid_m=16, eval_directions=64, eval_grid_m=16, epochs=3, seeds=[0],
                   train_ids="S01,V01_01,V01_02,S03,V03_01,V03_02", bench_train_ids="S01,S03",
                   bench_held_out_ids="S08", path_frames=36, path_grid_m=16, parity_rays=32, parity_frusta=8),
    ),
    stages=[build_check_stage(), collect_train_stage(), collect_benchmark_stage(), gate0_stage(), train_stage(),
            export_stage(), bench_stage(), summary_stage()],
)


def _main(argv: List[str]) -> int:
    introspect = "--list" in argv or "--describe-gate" in argv
    if not introspect and not (_collect_exe().is_file() and _bench_exe().is_file()):
        print(f"[playground] build not found: {_collect_exe()} / {_bench_exe()}", flush=True)
        print("[playground] build first:  cmake --build build --config Release --target dsb_collect dsb_bench",
              flush=True)
        return 2
    PIPE.main(argv)  # raises SystemExit with the verdict's exit code
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
