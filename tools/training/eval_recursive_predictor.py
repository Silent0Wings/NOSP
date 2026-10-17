"""
Recursive node-wise predictor gate evaluation
(tools/training/eval_recursive_predictor.py).

Contract: ``playground/09_recursive_node_wise_predictor/CONTRACT.md`` §3.6.

    python tools/training/eval_recursive_predictor.py \\
        --hier PATH.hier --mesh external/3d/bunny.obj.txt \\
        --runs out/recursive/seed1337,out/recursive/seed7 \\
        --out reports/recursive_gate_summary.md --levels 2 --baseline-levels 1

This script **never measures a cost itself**. It shells out to the C++ binary
``build/bin/nosp_recursive_eval.exe`` once per run directory, reads the
one-JSON-object-per-view output it prints, and aggregates those numbers. The
composite traversal cost ``C = ct * boxTests + ci * triTests`` is defined once,
in the engine (``RecursiveTreeCost``); a Python re-implementation would be a
second source of truth for the gate, which is exactly what the contract forbids.

Gate (contract §0): on held-out views, the depth-``levels`` recursive
prediction's composite traversal cost must be strictly lower than the
depth-``baseline-levels`` single-split root model's cost. The evaluator predicts
both trees autoregressively (one Run per level, each level's rows built from the
previous level's predicted splits -- contract §4.1).

Exit codes:
    0  the gate passed (mean ratio < 1.0)
    1  the gate failed (a measured FAIL, never re-worded)
    2  usage error
    3  the binary or its inputs are missing/unreadable -- NO verdict is emitted
       and no number is invented. Every such exit prints an actionable sentence.

THE C++ INTERFACE
-----------------
    nosp_recursive_eval --hier PATH.hier --mesh OBJ --onnx PATH
                        [--levels 2] [--baseline-levels 1]
                        [--rays 64] [--aspect 1.0] [--latency-repeats 200]

One JSON object per view on stdout (exact keys, no aliases):

    {"view": 0, "cost_depth1": ..., "cost_depth2": ..., "ratio": ...,
     "nodes_depth2": n, "nodes_depth1": n, "axis_matches_label": n,
     "nodes_compared": n, "cost_heuristic": ..., "cost_label": ...}

followed by exactly one latency line:

    LATENCY_JSON {"level": 4, "mean_us": f, "p50_us": f, "p99_us": f,
                  "samples": n, "runtime": "onnx"|"mock"}

``cost_heuristic`` (longest-axis median splits) and ``cost_label`` (the labeler's
own tree) are reference numbers reported beside the gate; they never decide it.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]  # tools/training/eval_recursive_predictor.py
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for _extra in (str(TRAINING_DIR), str(REPO_ROOT)):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

#: The C++ evaluator (contract §3.6).
EVAL_BINARY = REPO_ROOT / "build" / "bin" / "nosp_recursive_eval.exe"

#: Canonical mesh used when the flow passes no `--mesh` (the C++ CLIs use the
#: same default, so both sides describe the same scene).
DEFAULT_MESH = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"

#: Gate threshold (contract §0): strictly lower than the baseline.
GATE_REQUIRED_RATIO = 1.0

#: Latency metric of the `depth-latency-budget` sub-task.
LATENCY_KEY_D4 = "latencyP99_us_D4"

#: `--latency-repeats` default.
DEFAULT_LATENCY_REPEATS = 200

#: The evaluator's latency line prefix.
LATENCY_JSON_PREFIX = "LATENCY_JSON"

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_MISSING_INPUT = 3


_RUNNABLE_CACHE: Dict[str, bool] = {}


def evaluator_is_runnable(eval_binary: Path = None) -> bool:
    """
    Whether the evaluator can actually be SPAWNED right now.

    A binary that exists but cannot be started is a real state in this repository:
    while `cmake --build` is relinking, the file on disk is briefly unreadable and
    Windows fails process creation with ERROR_FILE_CORRUPT (WinError 1392).
    Callers use this to distinguish "not built" from "present but mid-rebuild" --
    and to SKIP rather than fail a cross-language test during a peer's build.
    """
    target = Path(eval_binary) if eval_binary is not None else EVAL_BINARY
    key = str(target)
    if key not in _RUNNABLE_CACHE:
        if not target.is_file():
            _RUNNABLE_CACHE[key] = False
        else:
            try:
                subprocess.run([str(target), "--help"], capture_output=True,
                               text=True, timeout=120, cwd=str(REPO_ROOT))
                _RUNNABLE_CACHE[key] = True
            except (OSError, subprocess.TimeoutExpired):
                _RUNNABLE_CACHE[key] = False
    return _RUNNABLE_CACHE[key]


def parse_view_records(text: str) -> List[Dict]:
    """
    Parse the binary's stdout into the per-view JSON objects.

    Accepts one-object-per-line and pretty-printed objects amid prose (a
    ``raw_decode`` scan, so a malformed object is skipped). Only objects carrying
    an integer ``view`` key are view records: the ``LATENCY_JSON`` payload and
    any other object are not.
    """
    decoder = json.JSONDecoder()
    records: List[Dict] = []
    index = 0
    length = len(text)
    while index < length:
        start = text.find("{", index)
        if start < 0:
            break
        try:
            payload, end = decoder.raw_decode(text, start)
        except ValueError:
            index = start + 1
            continue
        view = payload.get("view") if isinstance(payload, dict) else None
        if isinstance(view, int) and not isinstance(view, bool):
            records.append(payload)
        index = end
    return records


def parse_latency_line(text: str) -> Optional[Dict]:
    """The ``LATENCY_JSON {...}`` payload from the binary's stdout, or None."""
    decoder = json.JSONDecoder()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith(LATENCY_JSON_PREFIX):
            continue
        payload_text = stripped[len(LATENCY_JSON_PREFIX):].strip()
        try:
            payload, _end = decoder.raw_decode(payload_text)
        except ValueError:
            continue
        if isinstance(payload, dict):
            return payload
    return None


def normalize_latency(payload: Optional[Dict]) -> Optional[Dict]:
    """
    A ``LATENCY_JSON`` payload normalised to ``{'level', 'p99_us', 'mean_us',
    'p50_us', 'samples', 'runtime', 'runtime_source'}``, or None when the tool
    printed no latency line.

    A payload with no samples or a non-finite mean is not a measurement: it is
    returned with NaN figures and ``runtime: unmeasured`` rather than copied into
    the gate report. ``runtime`` is only ever the tool's own field.
    """
    if payload is None:
        return None
    nan = float("nan")
    samples = int(payload.get("samples") or 0)
    try:
        mean_us = float(payload.get("mean_us", nan))
    except (TypeError, ValueError):
        mean_us = nan
    level = int(payload.get("level", 0) or 0)
    if samples <= 0 or mean_us != mean_us:
        return {"level": level, "p99_us": nan, "mean_us": nan, "p50_us": nan,
                "samples": samples, "runtime": "unmeasured",
                "runtime_source": (f"NOT MEASURED: nosp_recursive_eval reported "
                                   f"samples={samples} and mean_us={mean_us}")}
    runtime = str(payload.get("runtime") or "").strip() or "unknown"
    return {"level": level,
            "p99_us": float(payload.get("p99_us", nan)),
            "mean_us": mean_us,
            "p50_us": float(payload.get("p50_us", nan)),
            "samples": samples,
            "runtime": runtime,
            "runtime_source": "reported by nosp_recursive_eval"}


class MissingInputError(RuntimeError):
    """A binary or input file needed for a REAL measurement is absent."""


def read_holdout_views(run_dir: Path) -> List[int]:
    """Held-out view indices recorded by the trainer in ``<run_dir>/run.json``."""
    run_json = run_dir / "run.json"
    if not run_json.is_file():
        raise MissingInputError(
            f"run directory {run_dir} has no run.json -- it was not produced by "
            f"train_recursive_predictor.py, so its held-out views are unknown")
    try:
        record = json.loads(run_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MissingInputError(f"unreadable {run_json}: {exc}") from exc
    views = record.get("holdout_view_indices")
    if not isinstance(views, list) or not views:
        raise MissingInputError(
            f"{run_json} carries no holdout_view_indices; rerun the trainer so the "
            f"gate can be evaluated on held-out views only")
    return [int(v) for v in views]


def read_holdout_axis_accuracy(run_dir: Path) -> Optional[float]:
    """
    The run's held-out axis accuracy, read from the ``metrics.json`` the trainer
    wrote (never recomputed here: the report must quote the measuring tool).
    """
    metrics_path = run_dir / "metrics.json"
    if not metrics_path.is_file():
        return None
    try:
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = metrics.get("best_holdout_axis_accuracy")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def run_evaluator(run_dir: Path,
                  hier_path: Path,
                  mesh_path: Path,
                  levels: int,
                  baseline_levels: int,
                  latency_repeats: int = DEFAULT_LATENCY_REPEATS,
                  rays: Optional[int] = None,
                  aspect: Optional[float] = None,
                  eval_binary: Path = EVAL_BINARY,
                  timeout_s: float = 900.0) -> Tuple[List[Dict], Optional[Dict], str]:
    """
    Invoke ``nosp_recursive_eval`` ONCE for one run directory.

    Returns ``(records, latency, stderr)``: the parsed per-view JSON (every view
    of the file, one invocation) and the normalised ``LATENCY_JSON`` payload.
    No cost is computed here; every number comes out of the binary's output.
    """
    if not eval_binary.is_file():
        raise MissingInputError(
            f"the C++ evaluator {eval_binary} does not exist, so no cost can be "
            f"measured; build it with `cmake --build --preset release` (target "
            f"nosp_recursive_eval) -- refusing to emit a verdict without a "
            f"measurement")
    model_path = run_dir / "model.onnx"
    if not model_path.is_file():
        raise MissingInputError(
            f"run directory {run_dir} has no model.onnx; train it first with "
            f"train_recursive_predictor.py")

    command = [
        str(eval_binary),
        "--hier", str(hier_path),
        "--mesh", str(mesh_path),
        "--onnx", str(model_path),
        "--levels", str(int(levels)),
        "--baseline-levels", str(int(baseline_levels)),
        "--latency-repeats", str(max(1, int(latency_repeats))),
    ]
    if rays is not None:
        command += ["--rays", str(int(rays))]
    if aspect is not None:
        command += ["--aspect", str(float(aspect))]

    try:
        proc = subprocess.run(command, capture_output=True, text=True,
                              timeout=timeout_s, cwd=str(REPO_ROOT))
    except OSError as exc:
        raise MissingInputError(
            f"failed to run {eval_binary}: {exc} -- if a build is in progress the "
            f"executable is briefly unreadable; rebuild it with "
            f"`cmake --build --preset release` and retry") from exc
    except subprocess.TimeoutExpired as exc:
        raise MissingInputError(
            f"{eval_binary} timed out after {timeout_s:.0f}s for {run_dir}") from exc

    if proc.returncode != 0:
        raise MissingInputError(
            f"{eval_binary} exited {proc.returncode} for {run_dir}: "
            f"{proc.stderr.strip() or '(no stderr)'}")

    records = parse_view_records(proc.stdout)
    if not records:
        raise MissingInputError(
            f"{eval_binary} printed no JSON view object for {run_dir}; stdout was: "
            f"{proc.stdout.strip()[:400]!r}")
    latency = normalize_latency(parse_latency_line(proc.stdout))
    return records, latency, proc.stderr.strip()


def _cost(record: Dict, key: str, view: int) -> float:
    value = record.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MissingInputError(
            f"the evaluator output for view {view} carries no numeric `{key}`; keys "
            f"were {sorted(record.keys())}")
    return float(value)


def row_from_record(record: Dict, levels: int, baseline_levels: int) -> Dict[str, float]:
    """
    One gate row for one view, from the evaluator's exact keys: ``cost_depth2``
    always carries the ``--levels`` tree's cost and ``cost_depth1`` the
    ``--baseline-levels`` tree's (the C++ CLI's documented semantics, whatever
    the two depths are). ``ratio`` is the quotient of the two so it can never
    disagree with the two displayed cost columns.
    """
    del levels, baseline_levels  # the keys are fixed by the CLI, not by the depths
    view = record.get("view")
    if isinstance(view, bool) or not isinstance(view, int):
        raise MissingInputError(
            f"an evaluator JSON object carries no integer view index; keys were "
            f"{sorted(record.keys())}")
    cost_levels = _cost(record, "cost_depth2", view)
    cost_baseline = _cost(record, "cost_depth1", view)
    if cost_baseline <= 0.0:
        raise MissingInputError(
            f"the evaluator reported a non-positive baseline cost "
            f"({cost_baseline}) for view {view}; a ratio against it would be "
            f"meaningless")
    row = {
        "view": int(view),
        "cost_levels": cost_levels,
        "cost_baseline": cost_baseline,
        "ratio": cost_levels / cost_baseline,
    }
    for key in ("cost_heuristic", "cost_label"):
        value = record.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            row[key] = float(value)
    return row


def aggregate(rows: Sequence[Dict]) -> Dict[str, object]:
    """
    Aggregate per-(run, view) rows into the gate columns.

    ``mean_ratio`` is the MEAN OF THE PER-VIEW RATIOS (the contract's
    ``meanRatio``, and what the verdict line reports); ``ratio_of_sums`` is
    carried beside it so the two conventions are both visible. The reference
    means (model vs heuristic, model vs label tree) are reported when every row
    carries them; they never take part in the gate.
    """
    if not rows:
        raise MissingInputError("no measured view rows to aggregate")
    ratios = [float(row["ratio"]) for row in rows]
    improved = sum(1 for ratio in ratios if ratio < GATE_REQUIRED_RATIO)
    sum_levels = sum(float(row["cost_levels"]) for row in rows)
    sum_baseline = sum(float(row["cost_baseline"]) for row in rows)
    summary: Dict[str, object] = {
        "views_total": len(rows),
        "views_improved": improved,
        "mean_ratio": sum(ratios) / len(ratios),
        "min_ratio": min(ratios),
        "max_ratio": max(ratios),
        "ratio_of_sums": (sum_levels / sum_baseline) if sum_baseline > 0.0 else float("nan"),
        "sum_cost_levels": sum_levels,
        "sum_cost_baseline": sum_baseline,
    }
    for key, name in (("cost_heuristic", "mean_ratio_vs_heuristic"),
                      ("cost_label", "mean_ratio_vs_label")):
        if all(float(row.get(key, 0.0)) > 0.0 for row in rows):
            summary[name] = sum(float(row["cost_levels"]) / float(row[key])
                                for row in rows) / len(rows)
    return summary


def verdict_line(mean_ratio: float) -> str:
    """
    The frozen verdict sentence (contract §3.6), including the em dash:

        ``GATE: PASS|FAIL — mean ratio X.XXXX (< 1.0 required)``
    """
    status = "PASS" if mean_ratio < GATE_REQUIRED_RATIO else "FAIL"
    return f"GATE: {status} — mean ratio {mean_ratio:.4f} (< {GATE_REQUIRED_RATIO:.1f} required)"


def render_report(hier_path: Path,
                  mesh_path: Path,
                  run_dirs: Sequence[Path],
                  rows: Sequence[Dict],
                  summary: Dict[str, object],
                  levels: int,
                  baseline_levels: int,
                  dataset_path: Optional[Path],
                  axis_accuracy: Optional[float] = None,
                  latency: Optional[Dict] = None,
                  requested_holdout: Optional[int] = None,
                  binary_display: str = "build/bin/nosp_recursive_eval.exe") -> str:
    """Markdown gate report: per-view table, gate columns, verdict line.

    LAYOUT IS LOAD-BEARING. The six machine-readable tokens are emitted as plain
    ``key: value`` lines in a block placed **absolutely last**, the six spellings
    appear NOWHERE ELSE in the document, and the order within the block is chosen
    so no token can leak a neighbour's digits.

    Why: a consumer pattern such as ``key[^-\\d]*(-?[\\d.]+)`` lets ``[^-\\d]``
    match a NEWLINE, so a token whose value is not a number makes the pattern
    skip forward and capture the next digit anywhere later in the file --
    including the ``4`` inside the NAME ``latencyP99_us_D4``. The block ordering
    documented at its construction site makes every absent value un-leakable, and
    an absent ``latencyP99_us_D4`` is omitted rather than printed as ``nan``.
    """
    lines: List[str] = []
    lines.append("# Recursive node-wise predictor — depth gate report")
    lines.append("")
    lines.append("Gate: **depth-%d recursive cost < depth-%d single-split root cost "
                 "on held-out views** (mean ratio < %.1f required)."
                 % (levels, baseline_levels, GATE_REQUIRED_RATIO))
    lines.append("")
    lines.append(f"- hierarchical dataset: `{hier_path}`")
    lines.append(f"- mesh: `{mesh_path}`")
    if dataset_path is not None:
        lines.append(f"- flat dataset: `{dataset_path}`")
    lines.append(f"- run dirs: {', '.join('`%s`' % d for d in run_dirs)}")
    lines.append(f"- measurer: `{binary_display}` (the cost is measured by the C++ "
                 f"`RecursiveTreeCost` on autoregressively predicted trees; this "
                 f"report only aggregates)")
    if requested_holdout is not None and requested_holdout != len(rows):
        lines.append(f"- **held-out views requested: {requested_holdout}; measured and "
                     f"compared: {len(rows)}** (a view with no node records, or one "
                     f"the evaluator did not report, contributes no cost and is not "
                     f"silently averaged in)")
    lines.append("")

    has_refs = all("cost_heuristic" in row and "cost_label" in row for row in rows)
    lines.append("## Per-view measured costs")
    lines.append("")
    header = (f"| run | view | cost_depth{levels} | cost_depth{baseline_levels} "
              f"| ratio | improved |")
    divider = "|---|---|---|---|---|---|"
    if has_refs:
        header += " heuristic d%d (ref) | label d%d (ref) |" % (levels, levels)
        divider += "---|---|"
    lines.append(header)
    lines.append(divider)
    for row in rows:
        line = (f"| `{Path(str(row['run_dir'])).name}` | {row['view']} "
                f"| {row['cost_levels']:.6f} | {row['cost_baseline']:.6f} "
                f"| {row['ratio']:.6f} | {'yes' if row['ratio'] < GATE_REQUIRED_RATIO else 'no'} |")
        if has_refs:
            line += f" {row['cost_heuristic']:.6f} | {row['cost_label']:.6f} |"
        lines.append(line)
    lines.append("")

    lines.append("## Gate columns")
    lines.append("")
    lines.append(f"- `cost_depth{levels}` (sum): {summary['sum_cost_levels']:.6f}")
    lines.append(f"- `cost_depth{baseline_levels}` (sum): {summary['sum_cost_baseline']:.6f}")
    lines.append(f"- mean of the per-view ratios: {float(summary['mean_ratio']):.6f}")
    lines.append(f"- `ratioOfSums` (depth-{levels} sum / depth-{baseline_levels} sum): "
                 f"{summary['ratio_of_sums']:.6f}")
    lines.append(f"- views improved over the baseline: {summary['views_improved']}")
    lines.append(f"- views compared: {summary['views_total']}")
    lines.append(f"- per-view ratio range: {summary['min_ratio']:.6f} .. "
                 f"{summary['max_ratio']:.6f}")
    lines.append("")

    if "mean_ratio_vs_heuristic" in summary or "mean_ratio_vs_label" in summary:
        lines.append("## Reference comparisons (not part of the gate)")
        lines.append("")
        lines.append("A depth-2 tree beats a depth-1 tree for almost any non-degenerate "
                     "split, so the gate alone cannot tell a learned model from a "
                     "trivial rule. These ratios put the model's depth-"
                     f"{levels} cost against two references measured the same way:")
        lines.append("")
        if "mean_ratio_vs_heuristic" in summary:
            lines.append(f"- model / heuristic (longest axis, t = 0.5), mean per-view "
                         f"ratio: {float(summary['mean_ratio_vs_heuristic']):.6f}")
        if "mean_ratio_vs_label" in summary:
            lines.append(f"- model / label tree (the labeler's own splits), mean "
                         f"per-view ratio: {float(summary['mean_ratio_vs_label']):.6f}")
        lines.append("")

    # Held-out axis accuracy: quoted from the trainer's metrics.json (the tool
    # that measured it), never recomputed here. The KEY spelling is reserved for
    # the machine-readable block at the end of this document.
    lines.append("## Held-out accuracy")
    lines.append("")
    if axis_accuracy is None:
        lines.append("- held-out axis accuracy: not reported (no run directory "
                     "carried a metrics.json with a holdout axis accuracy)")
    else:
        lines.append(f"- held-out axis accuracy: {axis_accuracy:.6f}")
    lines.append("")

    lines.append("## Depth-latency budget")
    lines.append("")
    if latency is None:
        lines.append("- no latency was reported by the evaluator")
    else:
        measured_level = int(latency.get("level", 0))
        lines.append(f"- runtime: {latency.get('runtime')} "
                     f"({latency.get('runtime_source', 'unknown')})")
        if measured_level == 4:
            lines.append(f"- D=4 inference P99: "
                         f"{float(latency.get('p99_us', float('nan'))):.6f} us "
                         f"(mean {float(latency.get('mean_us', float('nan'))):.6f} us; "
                         f"four Runs, one per level)")
        else:
            lines.append(f"- the evaluator measured level {measured_level}, NOT 4, so "
                         f"the D=4 budget figure is deliberately not reported "
                         f"(level-{measured_level} P99: "
                         f"{float(latency.get('p99_us', float('nan'))):.6f} us)")
        lines.append(f"- latency samples: {int(latency.get('samples') or 0)}")
        lines.append("")
        lines.append("Budget reference: `P99 < 0.2 ms` (`200 us`) for `levels = 4` is the "
                     "measured target of the `depth-latency-budget` sub-task; the "
                     "measurement is taken at depth 4 regardless of the gate's depth.")
    lines.append("")

    lines.append("## Verdict")
    lines.append("")
    lines.append("```")
    lines.append(verdict_line(float(summary["mean_ratio"])))
    lines.append("```")
    lines.append("")

    # ------------------------------------------------------------------
    # MACHINE-READABLE BLOCK -- MUST STAY LAST, AND THE ORDER BELOW IS
    # load-bearing (see the docstring):
    #   1. `latencyP99_us_D4` FIRST and only when depth 4 was really measured:
    #      it is the only key whose NAME contains a digit.
    #   2. the three always-numeric keys.
    #   3. `axisAccuracy_holdout` and `latencyRuntime` LAST: digit-free names
    #      followed only by digit-free text, so a `nan` captures nothing.
    # ------------------------------------------------------------------
    p99 = float("nan")
    if latency is not None and int(latency.get("level", 0)) == 4:
        p99 = float(latency.get("p99_us", float("nan")))
    if latency is None:
        runtime_token = "unknown"
    elif p99 != p99:
        runtime_token = "unmeasured"
    else:
        runtime_token = str(latency.get("runtime", "unknown")).split()[0] or "unknown"
    lines.append("<!-- machine-readable; these six spellings appear nowhere else "
                 "in this file, and the order is leak-proof for a "
                 "newline-spanning numeric scan -->")
    if p99 == p99:
        lines.append(f"latencyP99_us_D4: {format(p99, '.4f')}")
    lines.append(f"meanRatio: {float(summary['mean_ratio']):.4f}")
    lines.append(f"viewsImproved: {int(summary['views_improved'])}")
    lines.append(f"viewsTotal: {int(summary['views_total'])}")
    lines.append(f"axisAccuracy_holdout: "
                 f"{'nan' if axis_accuracy is None else format(float(axis_accuracy), '.4f')}")
    lines.append(f"latencyRuntime: {runtime_token}")
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="eval_recursive_predictor",
        description="Aggregate measured depth-N vs depth-1 costs into the gate report.")
    parser.add_argument("--hier", required=True, help="NOSPHIE v1 dataset")
    parser.add_argument("--mesh", default=str(DEFAULT_MESH),
                        help=f"source OBJ (default: the canonical {DEFAULT_MESH.name})")
    parser.add_argument("--runs", required=True,
                        help="comma-separated run directories (each with model.onnx + run.json)")
    parser.add_argument("--out", required=True, help="markdown report path")
    parser.add_argument("--rows-json", default=None,
                        help="also write every held-out row (run_dir, view, costs) as JSON")
    parser.add_argument("--levels", type=int, default=2, help="predicted tree depth (default 2)")
    parser.add_argument("--baseline-levels", type=int, default=1,
                        help="baseline tree depth (default 1)")
    parser.add_argument("--dataset", default=None,
                        help="flat .nospds (accepted for the frozen CLI surface; the "
                             "evaluator uses the .hier's own poses)")
    parser.add_argument("--latency-repeats", type=int, default=DEFAULT_LATENCY_REPEATS,
                        help=f"timed depth-4 predictions for the latency figure "
                             f"(default {DEFAULT_LATENCY_REPEATS})")
    parser.add_argument("--rays", type=int, default=None,
                        help="ray-grid side; must match the .hier producer (the "
                             "binary's own default is 64)")
    parser.add_argument("--aspect", type=float, default=None,
                        help="viewport aspect ratio used for the ray grid")
    args = parser.parse_args(argv)

    hier_path = Path(args.hier)
    mesh_path = Path(args.mesh)
    out_path = Path(args.out)
    dataset_path = Path(args.dataset) if args.dataset else None
    run_dirs = [Path(chunk.strip()) for chunk in str(args.runs).split(",") if chunk.strip()]
    if not run_dirs:
        print("[recursive-eval] usage: --runs needs at least one directory", file=sys.stderr)
        return EXIT_USAGE

    missing = [str(p) for p in [hier_path, mesh_path] if not p.is_file()]
    if missing:
        print("[recursive-eval] MISSING INPUT: " + ", ".join(missing)
              + " -- build the dataset with nosp_hier_datagen before evaluating.",
              file=sys.stderr)
        return EXIT_MISSING_INPUT

    rows: List[Dict] = []
    latency: Optional[Dict] = None
    axis_accuracies: List[float] = []
    requested_holdout = 0
    try:
        for run_dir in run_dirs:
            if not run_dir.is_dir():
                raise MissingInputError(f"run directory {run_dir} does not exist")
            holdout_views = read_holdout_views(run_dir)
            requested_holdout += len(holdout_views)
            accuracy = read_holdout_axis_accuracy(run_dir)
            if accuracy is not None:
                axis_accuracies.append(accuracy)
            print(f"[recursive-eval] run {run_dir}: held-out views {holdout_views} "
                  f"axisAccuracy_holdout="
                  f"{'n/a' if accuracy is None else format(accuracy, '.4f')}")

            records, run_latency, _stderr = run_evaluator(
                run_dir, hier_path, mesh_path, int(args.levels),
                int(args.baseline_levels), latency_repeats=int(args.latency_repeats),
                rays=args.rays, aspect=args.aspect)
            if latency is None:
                latency = run_latency
            by_view = {int(record["view"]): record for record in records}
            print(f"[recursive-eval]   evaluator reported {len(by_view)} view(s)")
            missing_views = [v for v in holdout_views if v not in by_view]
            if missing_views:
                print(f"[recursive-eval]   WARNING: held-out view(s) {missing_views} "
                      f"have no measured cost and are NOT part of the gate mean",
                      file=sys.stderr)
            for view_index in holdout_views:
                if view_index not in by_view:
                    continue
                row = row_from_record(by_view[view_index], int(args.levels),
                                      int(args.baseline_levels))
                row["run_dir"] = str(run_dir)
                rows.append(row)
                print(f"[recursive-eval]   view {row['view']}: "
                      f"cost_depth{args.levels}={row['cost_levels']:.6f} "
                      f"cost_depth{args.baseline_levels}={row['cost_baseline']:.6f} "
                      f"ratio={row['ratio']:.6f}")
        print(f"[recursive-eval] latency (levels=4, --latency-repeats="
              f"{int(args.latency_repeats)}): {json.dumps(latency)}")

        if not rows:
            raise MissingInputError(
                "the evaluator produced no comparable held-out view: none of the "
                "held-out views carries both a depth-"
                f"{int(args.levels)} and a depth-{int(args.baseline_levels)} cost")
        summary = aggregate(rows)
    except MissingInputError as exc:
        print(f"[recursive-eval] {exc}", file=sys.stderr)
        print("[recursive-eval] no verdict written: the gate needs real measured "
              "costs from nosp_recursive_eval.", file=sys.stderr)
        return EXIT_MISSING_INPUT

    axis_accuracy = (sum(axis_accuracies) / len(axis_accuracies)
                     if axis_accuracies else None)
    report = render_report(hier_path, mesh_path, run_dirs, rows, summary,
                           int(args.levels), int(args.baseline_levels), dataset_path,
                           axis_accuracy=axis_accuracy, latency=latency,
                           requested_holdout=requested_holdout)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    if args.rows_json:
        Path(args.rows_json).write_text(json.dumps({"rows": rows}, indent=1) + "\n", encoding="utf-8")

    line = verdict_line(float(summary["mean_ratio"]))
    print(f"[recursive-eval] viewsImproved={summary['views_improved']}/"
          f"{summary['views_total']} meanRatio={summary['mean_ratio']:.6f} "
          f"ratioOfSums={summary['ratio_of_sums']:.6f}")
    for name in ("mean_ratio_vs_heuristic", "mean_ratio_vs_label"):
        if name in summary:
            print(f"[recursive-eval] {name}={float(summary[name]):.6f} (reference, not gating)")
    if axis_accuracy is not None:
        print(f"[recursive-eval] axisAccuracy_holdout={axis_accuracy:.6f} "
              f"(mean over {len(axis_accuracies)} run dir(s))")
    print(f"[recursive-eval] report: {out_path}")
    print(line)
    return EXIT_PASS if float(summary["mean_ratio"]) < GATE_REQUIRED_RATIO else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
