"""
Idea-local stages for 09_recursive_node_wise_predictor.

These wrap the three shared-pipeline entry points this idea adds (the C++
`nosp_hier_datagen` / `nosp_recursive_eval` CLIs and the Python
`train_recursive_predictor.py` / `eval_recursive_predictor.py` scripts) in the
shared `pipeline.Stage` shape, so `scripts/run_flow.py` stays a declaration
(PLAYGROUND_RULES.md rule 8). Anything reusable across ideas belongs in
`_shared/stages.py` instead.

Evidence contract: every number these stages put into `ctx.metrics` is parsed
back out of the artifact the tool itself wrote. Nothing here estimates,
interpolates or fills in a plausible value.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

import flow_common as fc
from gate_spec import GateSpec
from pipeline import Context, Incomplete, Stage

MeshArg = Optional[str]


def _require_binary(name: str) -> None:
    """Fail with the actionable message (INCOMPLETE, not ERROR) when a binary
    this idea adds has not been built yet: a missing tool means the flow's shape
    is declared but its implementation is not there, which is exactly what
    PLAYGROUND_RULES.md exit 3 is for."""
    exe = fc.BIN / f"{name}.exe"
    if not exe.is_file():
        raise Incomplete(
            f"{exe} not built: this idea's C++ tool is not in the canonical "
            f"build yet. Build it with `cmake --preset release` then "
            f"`cmake --build --preset release`.")


def _mesh_args(mesh: MeshArg) -> List[str]:
    """`--mesh PATH` only when the flow was given one; the C++ CLIs then use the
    canonical Stanford Bunny, exactly like `nosp_datagen`."""
    return ["--mesh", mesh] if mesh else []


# -- data ----------------------------------------------------------------------


def hier_datagen(name: str = "hier-datagen", *, max_depth: int = 3) -> Stage:
    """Write the `NOSPHIE` v1 hierarchical ground-truth trees for the same orbit
    the flat dataset used (sub-task data path: `nosp_hier_datagen`)."""

    def fn(ctx: Context):
        _require_binary("nosp_hier_datagen")
        out = ctx.stage_dir / "trees.hier"
        cmd = [fc.BIN / "nosp_hier_datagen.exe", "--out", out,
               "--views", str(ctx.p["views"]), "--rays", str(ctx.p["rays"]),
               "--seed", str(ctx.p["datagen_seed"]), "--max-depth", str(max_depth),
               *_mesh_args(ctx.p.get("mesh"))]
        if ctx.dataset_override is not None:
            # Keep the trees and the flat records describing one orbit.
            cmd += ["--dataset", str(ctx.dataset_override)]
        proc = fc.run(cmd, log=ctx.stage_dir / "hier_datagen.log")
        m = re.search(r"views=(\d+) nodes=(\d+) maxDepth=(\d+) bytes=(\d+)", proc.stdout)
        if not m:
            raise fc.StepFailed("nosp_hier_datagen did not print its summary line "
                                "(views=.. nodes=.. maxDepth=.. bytes=..)")
        ctx.metrics["hier_views"] = int(m.group(1))
        ctx.metrics["hier_nodes"] = int(m.group(2))
        ctx.metrics["hier_max_depth"] = int(m.group(3))
        ctx.metrics["hier_bytes"] = int(m.group(4))

        # Independent format audit before anything is measured on this file:
        # `scripts/verify_hier_format.py` re-derives the NOSPHIE layout from the
        # C++ header instead of importing the Python reader, so a mistake shared
        # by the writer and its own reader still shows up here.
        checker = ctx.idea / "scripts" / "verify_hier_format.py"
        fc.run([fc.PY, checker, out], log=ctx.stage_dir / "verify_hier.log")
        return {"hier": str(out)}

    return Stage(name, fn, "nosp_hier_datagen: NOSPHIE v1 label trees for the orbit")


# -- training ------------------------------------------------------------------


def _missing_module(module: str) -> Optional[str]:
    """Name of the first training dependency the shared PIPELINE interpreter
    cannot import (the C++ side builds its own venv, the flow runs on
    flow_common.PY), or None when everything is importable."""
    import subprocess
    probe = ("import importlib, sys\n"
             "for m in ('torch', 'onnx', 'numpy'):\n"
             "    try:\n"
             "        importlib.import_module(m)\n"
             "    except Exception:\n"
             "        print(m)\n"
             "        sys.exit(0)\n")
    proc = subprocess.run([str(fc.PY), "-c", probe], capture_output=True, text=True)
    return (proc.stdout or "").strip().splitlines()[0] if (proc.stdout or "").strip() else None


def train_recursive(name: str = "train") -> Stage:
    """Supervised imitation of the hierarchical labeler's per-node (axis, t),
    one run dir per seed (sub-tasks `node-feature-schema`,
    `recurrent-hidden-state`)."""

    def fn(ctx: Context):
        missing = _missing_module("torch")
        if missing:
            raise Incomplete(
                f"training needs '{missing}' in the flow's interpreter "
                f"({fc.PY}); the shared training venv has no torch/onnx. "
                f"Install it there, or run this flow with "
                f"--dataset/--from to reuse an existing run instead.")
        run_dirs: Dict[str, str] = {}
        for seed in ctx.p["seeds"]:
            out_dir = ctx.stage_dir / f"seed{seed}"
            proc = fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py",
                           "--hier", ctx.out["hier"],
                           "--out-dir", out_dir, "--seed", str(seed),
                           "--epochs", str(ctx.p["epochs"]),
                           "--views-holdout", str(ctx.p["views_holdout"]),
                           "--device", "cpu",
                           *_mesh_args(ctx.p.get("mesh"))],
                          log=ctx.stage_dir / f"train_seed{seed}.log")
            m = re.findall(r"\[recursive\] run dir: (.+)", proc.stdout)
            if len(m) != 1:
                raise fc.StepFailed(f"seed {seed}: expected one '[recursive] run dir:' "
                                    f"line, found {len(m)}")
            run_dirs[str(seed)] = m[0].strip()
            metrics = {}
            for candidate in (out_dir / "metrics.json", Path(m[0].strip()) / "metrics.json"):
                if candidate.is_file():
                    metrics = json.loads(candidate.read_text(encoding="utf-8"))
                    break
            for key in ("best_holdout_axis_accuracy", "final_loss"):
                if key in metrics:
                    ctx.metrics[f"{key}_seed{seed}"] = float(metrics[key])
        return {"run_dirs": run_dirs}

    return Stage(name, fn, "train_recursive_predictor.py, one run dir per seed")


# -- evaluation and gate -------------------------------------------------------


def recursive_eval(name: str = "eval") -> Stage:
    """Measure the depth-2 vs depth-1 cost on held-out views with the C++ cost
    kernel (never re-implemented in Python) and write the gate report."""

    def fn(ctx: Context):
        _require_binary("nosp_recursive_eval")
        runs = ",".join(str(v) for v in ctx.out["run_dirs"].values())
        report = ctx.stage_dir / "recursive_gate_summary.md"
        rows_json = ctx.stage_dir / "rows.json"
        cmd = [fc.PY, fc.TRAINING / "eval_recursive_predictor.py",
               "--hier", ctx.out["hier"], "--runs", runs, "--out", report, "--rows-json", rows_json,
               "--levels", str(ctx.p["levels"]),
               "--baseline-levels", str(ctx.p["baseline_levels"]),
               "--latency-repeats", str(ctx.p.get("latency_repeats", 200)),
               # The evaluator regenerates each view's ray grid; it must be the
               # grid the .hier was labelled with (quick runs use 8, not 64).
               "--rays", str(ctx.p["rays"]),
               *_mesh_args(ctx.p.get("mesh"))]
        # The child script runs this binary itself (eval_recursive_predictor.EVAL_BINARY),
        # so fc.run cannot see it: record it here (integrity-ledger-bypass-09-11).
        fc._record_binary(str(fc.BIN / "nosp_recursive_eval.exe"))
        # Exit 1 is a MEASURED gate failure, not a crash: parse the report either way.
        fc.run(cmd, log=ctx.stage_dir / "eval.log", ok_codes=(0, 1))
        if not report.is_file():
            raise fc.StepFailed("eval_recursive_predictor.py wrote no report")
        text = report.read_text(encoding="utf-8")
        if not rows_json.is_file():
            raise fc.StepFailed("eval_recursive_predictor.py wrote no rows.json")
        # The scored models: each seed's model.onnx, run by nosp_recursive_eval on the
        # held-out views of the .hier (integrity: model-scored gates need a model_sha256).
        hier_sha = fc.sha256_file(Path(ctx.out["hier"]))
        provenance = [{"csv": str(rows_json), "onnx": str(Path(d) / "model.onnx"), "mode": "tree",
                       "rows": None, "model_sha256": fc.sha256_file(Path(d) / "model.onnx"),
                       "train_dataset_sha256": hier_sha, "eval_dataset_sha256": hier_sha}
                      for d in ctx.out["run_dirs"].values()]
        return {"eval_report": str(report), "eval_text": text, "eval_rows": str(rows_json),
                "prediction_provenance": provenance}

    return Stage(name, fn, "eval_recursive_predictor.py: per-view cost gate report")


_NUM = r"(-?[\d.]+(?:e[-+]?\d+)?)"


def _grab(text: str, pattern: str) -> float:
    m = re.search(pattern, text, re.IGNORECASE)
    return float(m.group(1)) if m else float("nan")


def gate_summary(spec: GateSpec, required_ratio: float = 1.0, name: str = "summary") -> Stage:
    """The ONE deciding stage: decides through `spec` (meanRatio < required_ratio on
    the held-out views, one pooled row)."""

    def fn(ctx: Context):
        text = ctx.out["eval_text"]
        # SAME-LINE patterns, deliberately. A cross-line pattern such as
        # `key[^-\d]*(-?[\d.]+)` looks equivalent but `[^-\d]` matches NEWLINES,
        # so a token whose value is not numeric scans FORWARD into the next line
        # and adopts the first digit it finds -- including a digit inside a later
        # key's NAME. Measured on a real report (`axisAccuracy_holdout: nan`
        # followed by `latencyP99_us_D4: 12.5`) that pattern reads the accuracy as
        # 99.0: a fabricated metric in verdict.json, from a file that said `nan`.
        # `[ \t]*` cannot cross a line boundary, so an absent or `nan` value
        # correctly stays NaN and the key is omitted rather than invented.
        mean_ratio = _grab(text, r"meanRatio[ \t]*:[ \t]*" + _NUM)
        views_improved = _grab(text, r"viewsImproved[ \t]*:[ \t]*" + _NUM)
        views_total = _grab(text, r"viewsTotal[ \t]*:[ \t]*" + _NUM)
        axis_acc = _grab(text, r"axisAccuracy(?:_holdout)?[ \t]*:[ \t]*" + _NUM)
        p99 = _grab(text, r"latencyP99_us_D4[ \t]*:[ \t]*" + _NUM)
        runtime_match = re.search(r"latencyRuntime[ \t]*:[ \t]*([A-Za-z]+)", text)
        runtime = runtime_match.group(1) if runtime_match else "not reported"

        ctx.metrics.update({"meanCostRatio_d2_d1": round(mean_ratio, 5),
                            "viewsImproved": views_improved, "viewsTotal": views_total,
                            "axisAccuracy_holdout": round(axis_acc, 4)})
        # An unmeasured latency must be OMITTED, never written as NaN: json.dumps
        # emits a bare `NaN`, which is not valid JSON and breaks any strict
        # consumer of verdict.json (compare_all.bat, json.loads). A missing key
        # reads as "not measured"; a NaN key reads as a corrupt file.
        if p99 == p99:
            ctx.metrics["latencyP99_us_D4"] = round(p99, 4)
        # idea09-latency-over-budget (owner decision 2026-10-17): the D=4 latency is a
        # REPORTED metric, never a gate; record the power state it was measured under.
        try:
            import ctypes

            class _SPS(ctypes.Structure):
                _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                            ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                            ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

            sps = _SPS()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
                ctx.metrics["latency_measured_on_ac"] = 1.0 if sps.ACLineStatus == 1 else 0.0
        except (AttributeError, OSError):
            pass
        if not (mean_ratio == mean_ratio):
            raise fc.StepFailed("the eval report carries no meanRatio line: nothing to decide on")

        # Gate re-declared 2026-10-16 (owner, rule 4): per seed, the POOLED depth-2
        # cost of the model over the depth-2 heuristic tree (longest axis, t = 0.5)
        # on the held-out views must be < required_ratio. depth-2 vs depth-1 (the old
        # gate, nested and near-unfailable) and the label-tree ratio stay reported.
        import json as _json
        rows = _json.loads(Path(ctx.out["eval_rows"]).read_text(encoding="utf-8"))["rows"]
        seed_of = {str(v): k for k, v in ctx.out["run_dirs"].items()}
        per_seed = {}
        for r in rows:
            if "cost_heuristic" not in r:
                raise fc.StepFailed("a held-out row carries no cost_heuristic: the depth-2 baseline is unmeasured")
            acc = per_seed.setdefault(seed_of.get(r["run_dir"], r["run_dir"]), [0.0, 0.0, 0.0, 0])
            acc[0] += float(r["cost_levels"])
            acc[1] += float(r["cost_heuristic"])
            acc[2] += float(r.get("cost_label", float("nan")))
            acc[3] += 1
        units = []
        for seed, (model_sum, heur_sum, label_sum, n) in sorted(per_seed.items(), key=lambda kv: str(kv[0])):
            ratio = model_sum / heur_sum
            ctx.metrics[f"ratio_vs_heuristic_seed{seed}"] = round(ratio, 5)
            ctx.metrics[f"ratio_vs_label_seed{seed}"] = round(model_sum / label_sum, 5)
            ctx.metrics[f"heldout_views_seed{seed}"] = float(n)
            units.append({"unit": f"seed {seed}", "ratio_vs_heuristic": ratio})
        result = spec.evaluate(units)
        passed = result.verdict == "PASS"
        lines = [
            f"# {ctx.idea.name} — recursive gate summary ({ctx.mode} run)", "",
            f"hier trees: `{ctx.out['hier']}`  ",
            f"dataset: `{ctx.out.get('dataset', 'n/a')}`  ",
            f"seeds: {ctx.p['seeds']}  levels: {ctx.p['levels']} "
            f"(baseline {ctx.p['baseline_levels']})  held-out views: {int(views_total) if views_total == views_total else '?'}", "",
            f"**Verdict: {'PASS' if passed else 'FAIL'} — every seed's pooled model / heuristic depth-2 cost "
            f"must be < {required_ratio}**", "",
            *[f"- {u['unit']}: model / heuristic {u['ratio_vs_heuristic']:.4f}, model / label tree "
              f"{ctx.metrics.get('ratio_vs_label_seed' + u['unit'].split()[-1], float('nan')):.4f}" for u in units],
            "",
            f"- (reported, not gated) mean depth-2 / depth-1 ratio {mean_ratio:.4f}; "
            f"views improved over the single-split root model: "
            f"{int(views_improved) if views_improved == views_improved else '?'}"
            f"/{int(views_total) if views_total == views_total else '?'}",
            f"- held-out axis accuracy: {axis_acc:.4f}",
            f"- D=4 inference P99: {p99:.4f} us ({runtime} runtime; budget 200 us)", "",
            "## Per-view measurement (written by the evaluator)", "",
            text.strip(), "",
        ]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines[:9]))
        return ctx.decide_gate(result, report="gate_summary.md",
                               note="model / heuristic depth-2 cost per seed: " + ", ".join(
                                   f"{u['unit']} {u['ratio_vs_heuristic']:.4f}" for u in units)
                                    + f" (reported, not gated: depth-2 / depth-1 {mean_ratio:.4f})")

    return Stage(name, fn, "gate_summary.md + PASS/FAIL decision on the cost ratio (GateSpec)")
