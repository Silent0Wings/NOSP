"""
Idea 75 - a root split over two bvh-index subtrees, picked per view by a fair kNN lookup, on the shared pipeline.
Plan: .ignore/implementation/plan_enhance_top_ideas.md (sections 2 to 4 and idea 75).

For each of the 153 axis-family planes the C++ tool partitions the mesh, builds each side with bvh-index, joins the two
subtrees under a root on the plane's axis (low side first), validates the tree and counts it on every view. The gated
arm picks one of the 153 joined trees per view with idea 76's kNN lookup; a rejected plane costs the plain bvh-index
tree. Counted cost only: nothing is timed, and sponza views are exterior only.

    build    cpp/build_tool.bat -> build-variants/x75/bin/nosp_x75_root_bvh.exe, then its --self-check
    measure  per mesh, cheapest first: disk check, time projection, the tool on idea 72's poses, the parity gate
    score    gated kNN arm, best static root, oracle over joined trees, ratios to plain bvh-index; the gate's rows
    summary  the gate (GateSpec from idea 73's bar_core) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import hashlib
import math
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: those folders hold a run_flow.py too, and this idea's own must win.
BAR_CORE_PATH = _playground / "73_direction_distance_table" / "scripts" / "bar_core.py"
KNN_CORE_PATH = _playground / "76_fair_knn_lookup" / "scripts" / "knn_core.py"
for _p in (BAR_CORE_PATH.parent, KNN_CORE_PATH.parent):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import root_core as R  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import bar_core as BAR  # type: ignore # noqa: E402  (idea 73, frozen interface)
import knn_core as KNN  # type: ignore # noqa: E402  (idea 76, frozen interface)

CONFIG = IDEA / "configs" / "root.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
TOOL = fc.REPO / "build-variants" / "x75" / "bin" / "nosp_x75_root_bvh.exe"
UPSTREAM_72 = fc.OUTPUT / CFG["upstream_72"]["idea"] / CFG["upstream_72"]["run"] / CFG["upstream_72"]["stage_dir"]
MIN_FREE_GB = float(CFG["min_free_gb"])
MAX_PROJECTED_SECONDS = float(CFG["max_projected_seconds"])
PARITY_TOLERANCE = float(CFG["parity_tolerance"])

# The same sentence for all four ideas (plan section 2), copied verbatim.
GATE = ("for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the "
        "held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % "
        "bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured "
        "panel members on that mesh, on the same views and rays.")

GATE_SPEC = BAR.make_gate_spec()
DECLARED = "Gate declared before any code or run (plan_enhance_top_ideas.md section 2)"


# -- pure rules (tested without binaries) -----------------------------------------------------

def mesh_args(mesh: str) -> List[Any]:
    """The bunny is the tools' own SHA-checked default. Any other mesh is checked here, and passed by path."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def mesh_missing_path(mesh: str) -> Optional[str]:
    entry = CFG["meshes"][mesh]
    if entry is None or (fc.REPO / entry["path"]).is_file():
        return None
    return str(entry["path"])


def ordered_meshes(names) -> List[str]:
    """Cheapest first, by the config's triangle counts (stable for ties)."""
    return sorted(names, key=lambda m: CFG["triangles"][m])


def check_free_space(free_bytes: float, min_free_gb: float, mesh: str) -> None:
    free_gb = free_bytes / float(1024 ** 3)
    if free_gb < min_free_gb:
        raise Incomplete(f"disk: {free_gb:.2f} GB free before {mesh}, below min_free_gb {min_free_gb:g}; stopped")


def parity_gate(mesh: str, plain: np.ndarray, panel: np.ndarray, tolerance: float = PARITY_TOLERANCE) -> float:
    """The plain bvh-index column must equal idea 72's within `tolerance` of the pooled cost, else StepFailed."""
    err = R.parity_error(plain, panel)
    if not R.parity_ok(err, tolerance):
        raise fc.StepFailed(f"{mesh}: plain bvh-index pooled differs from idea 72's by {err!r}, above {tolerance:g}; "
                            "the tool and the panel do not count the same tree")
    return err


def check_pins(pins: Dict[str, Optional[str]], digests: Dict[str, str]) -> None:
    """A non-null pin must equal the file's sha256 (else StepFailed). A null pin is unfixed: INCOMPLETE, naming the digest
    to pin, so an unpinned import never reaches a verdict."""
    for path, want in pins.items():
        if want is not None and digests.get(path) != want:
            raise fc.StepFailed(f"{path}: sha256 {digests.get(path)}, pinned {want}")
    unpinned = [f"{p} (sha256 {digests.get(p)})" for p, w in pins.items() if w is None]
    if unpinned:
        raise Incomplete("imported files are not pinned in configs/root.json: " + "; ".join(unpinned))


def gate_row(mesh: str, score: Dict[str, Any]) -> Dict[str, Any]:
    return {"unit": mesh, **{c.metric: score["bar"][c.metric] for c in GATE_SPEC.criteria}}


def _fmt(v: Any) -> str:
    return f"{v:.6f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"


def _rounded(v: float) -> float:
    return round(float(v), 9) if math.isfinite(v) else float("nan")


# -- stages -----------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        digests = {rel: fc.sha256_file(fc.REPO / rel) for rel in CFG["pins"] if (fc.REPO / rel).is_file()}
        missing = [rel for rel in CFG["pins"] if rel not in digests]
        if missing:
            raise Incomplete("imported files not present yet: " + ", ".join(missing))
        check_pins(CFG["pins"], digests)
        proc = fc.run([IDEA / "cpp" / "build_tool.bat"], log=ctx.stage_dir / "build_tool.log", ok_codes=(0, 2))
        if proc.returncode == 2:  # the bat's own code for a missing toolchain piece (vcvars64, cmake or ninja)
            tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} was not produced by cpp/build_tool.bat; the roots cannot be counted without it")
        # Rule 9: a real check of the join before anything is measured (built-in mesh, no data).
        fc.run([TOOL, "--self-check", "--bucket", CFG["bucket"], "--bins", CFG["bins"]],
               log=ctx.stage_dir / "self_check.log")
        return {"tool": TOOL.relative_to(fc.REPO).as_posix(), "pin_digests": digests}
    return Stage("build", fn, "cpp/build_tool.bat -> build-variants/x75/bin/nosp_x75_root_bvh.exe, then --self-check")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        threads = max(1, os.cpu_count() or 1)
        measured: Dict[str, Any] = {}
        skipped: List[Dict[str, Any]] = []
        previous: Optional[Dict[str, Any]] = None
        for mesh in ordered_meshes(ctx.p["mesh_names"]):
            check_free_space(shutil.disk_usage(ctx.stage_dir).free, MIN_FREE_GB, mesh)
            absent = mesh_missing_path(mesh)
            if absent is not None:
                skipped.append({"mesh": mesh, "triangles": CFG["triangles"][mesh], "missing_path": absent,
                                "reason": f"mesh file not present: {absent}"})
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            triangles = CFG["triangles"][mesh]
            projection = R.project_seconds(previous, triangles)
            if projection is not None and projection["total"] > MAX_PROJECTED_SECONDS:
                skipped.append(R.skip_record(mesh, triangles, projection, MAX_PROJECTED_SECONDS))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            poses = UPSTREAM_72 / mesh / CFG["upstream_72"]["poses"]
            panel_npz = UPSTREAM_72 / mesh / CFG["upstream_72"]["costs"]
            for needed in (poses, panel_npz):
                if not needed.is_file():
                    raise Incomplete(f"{mesh}: idea 72's output {needed} is missing; run idea 72 first")
            data = BAR.load_mesh(mesh)
            views = int(np.asarray(data.cost).shape[0])
            if R.PLANES != np.asarray(data.cost).shape[1]:
                raise fc.StepFailed(f"{mesh}: the dataset has {np.asarray(data.cost).shape[1]} cost columns, not {R.PLANES}")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            args = mesh_args(mesh)
            t0 = time.time()
            if triangles <= int(CFG["self_check_max_triangles"]):
                fc.run([TOOL, "--self-check", *args, "--bucket", CFG["bucket"], "--bins", CFG["bins"]],
                       log=folder / "self_check.log")
            prefix = folder / "x75"
            fc.run([TOOL, "--poses", poses, "--out", prefix, *args, "--rays", ctx.p["rays"], "--bucket", CFG["bucket"],
                    "--bins", CFG["bins"], "--ct", CFG["ct"], "--ci", CFG["ci"], "--threads", threads],
                   log=folder / "tool.log")
            costs = R.read_costs_bin(Path(f"{prefix}_costs.bin"), views)
            plain = R.read_plain_csv(Path(f"{prefix}_plain.csv"), views)
            panel = np.load(panel_npz)[CFG["upstream_72"]["member"]]
            if panel.shape != plain.shape:
                raise fc.StepFailed(f"{mesh}: idea 72 has {panel.size} views, the tool {plain.size}")
            err = parity_gate(mesh, plain, panel)
            joined = R.joined_matrix(costs)
            data_rejected = ~np.isfinite(np.asarray(data.cost, np.float64))
            mismatch = int(np.sum(data_rejected != R.rejected_mask(costs)))
            np.savez(folder / "joined.npz", joined=joined, plain=plain)
            seconds = time.time() - t0
            measured[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "triangles": triangles,
                              "views": views, "seconds": round(seconds, 1), "parity_error": err,
                              "rejected_cells": int(R.rejected_mask(costs).sum()),
                              "rejected_mismatch_vs_dataset": mismatch}
            ctx.metrics[f"parity_error_{mesh}"] = err
            print(f"  {mesh}: {seconds:.1f} s, parity {err:.2e}, rejected-cell mismatch vs dataset {mismatch}")
            previous = {"mesh": mesh, "triangles": triangles, "seconds": seconds}
        ctx.metrics["meshes_measured"] = len(measured)
        ctx.metrics["meshes_skipped"] = len(skipped)
        (ctx.stage_dir / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
        return {"measured": measured, "skipped": skipped}
    return Stage("measure", fn, "per mesh, cheapest first: disk check, time projection, the tool on idea 72's poses, parity")


def priced_matrix(joined: np.ndarray, plain: np.ndarray) -> np.ndarray:
    """The matrix tuning and prediction see: a rejected plane costs plain bvh-index, as in the gated arm's score."""
    return np.where(np.isfinite(joined), joined, np.asarray(plain, np.float64)[:, None])


def per_shell_ratios(data: Any, rows: np.ndarray, cost: np.ndarray) -> Dict[str, float]:
    """Pooled cost / pooled default SAH per distance shell, over `rows` (cost is aligned with rows)."""
    shell = np.asarray(data.shell_id)[rows]
    sah = np.asarray(data.sah, np.float64)[rows]
    return {str(int(s)): R.ratio(float(np.mean(cost[shell == s])), float(np.mean(sah[shell == s])))
            for s in np.unique(shell)}


def with_rows(data: Any, train: np.ndarray, held: np.ndarray) -> Any:
    """A copy of `data` whose train_rows and cap_rows are the given rows (so tuning's inner cap sees only `train`)."""
    import copy
    import dataclasses
    try:
        d = copy.copy(data)
        d.train_rows, d.cap_rows = train, held
        return d
    except (AttributeError, TypeError):
        return dataclasses.replace(data, train_rows=train, cap_rows=held)


def gated_picks(data: Any, priced: np.ndarray, train: np.ndarray, query: np.ndarray):
    params = KNN.tune(data, priced, CFG["knn_grid"])
    picks = np.asarray(KNN.fit_predict(data, train, query, priced, params["k"], params["beta"], params["lam"]), np.int64)
    return params, picks


def score_mesh(mesh: str, joined: np.ndarray, plain: np.ndarray) -> Dict[str, Any]:
    data = BAR.load_mesh(mesh)
    train = np.asarray(data.train_rows, np.int64)
    cap = np.asarray(data.cap_rows, np.int64)
    sah = np.asarray(data.sah, np.float64)
    priced = priced_matrix(joined, plain)
    params, picks = gated_picks(data, priced, train, cap)
    gated = R.pick_cost(joined, plain, cap, picks)
    panel = BAR.panel_on(mesh, cap)
    bar = BAR.bar_row(mesh, gated, data, cap, panel)
    static_plane = R.static_best_root(joined, plain, train)
    arms = R.arm_report(joined, plain, sah, cap, picks, static_plane)  # rejected_pick_fraction from the raw matrix
    # Interleaved: reported, never gated.
    i_train, i_held = (np.asarray(x, np.int64) for x in BAR.interleaved_rows(data))
    i_data = with_rows(data, i_train, i_held)
    i_params, i_picks = gated_picks(i_data, priced, i_train, i_held)
    i_cost = R.pick_cost(joined, plain, i_held, i_picks)
    i_plain = float(np.mean(np.asarray(plain, np.float64)[i_held]))
    interleaved = {"ratio_vs_sah": R.ratio(float(np.mean(i_cost)), float(np.mean(sah[i_held]))),
                   "ratio_vs_plain": R.ratio(float(np.mean(i_cost)), i_plain),
                   "knn": {k: i_params[k] for k in ("k", "beta", "lam")},
                   "rows": {"train": int(i_train.size), "held": int(i_held.size)}}
    return {"bar": bar, "arms": arms, "knn": {k: params[k] for k in ("k", "beta", "lam")},
            "per_shell": per_shell_ratios(data, cap, gated), "interleaved": interleaved,
            "rows": {"train": int(train.size), "cap": int(cap.size)}}


def score_stage() -> Stage:
    def fn(ctx: Context):
        scores: Dict[str, Any] = {}
        for mesh, info in ctx.out["measured"].items():
            z = np.load(ctx.root / info["dir"] / "joined.npz")
            scores[mesh] = score_mesh(mesh, z["joined"], z["plain"])
            scores[mesh]["measure"] = info
            for c in GATE_SPEC.criteria:
                ctx.metrics[f"{c.metric}_{mesh}"] = _rounded(scores[mesh]["bar"][c.metric])
            ctx.metrics[f"gated_vs_plain_{mesh}"] = _rounded(scores[mesh]["arms"]["ratio_vs_plain"]["gated-knn"])
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        return {"scores": str(path)}
    return Stage("score", fn, "gated kNN arm, best static root, oracle over joined trees; gate rows per mesh")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = [gate_row(mesh, s) for mesh, s in scores.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "Gated arm: a per-view root picked by idea 76's kNN on the joined-tree cost matrix; a rejected "
                 "plane costs the plain bvh-index tree. The gate's baseline is the default SAH.", "",
                 "| mesh | ratio vs SAH | CI upper | panel beaten | gate |", "|---|---:|---:|---:|---|"]
        for mesh, s in scores.items():
            b = s["bar"]
            ok = "pass" if GATE_SPEC.unit_passes(gate_row(mesh, s)) else "fail"
            lines.append(f"| {mesh} | {_fmt(b['ratio_vs_sah'])} | {_fmt(b['ci_upper'])} | "
                         f"{_fmt(b['panel_beaten_fraction'])} | {ok} |")
        lines += ["", "## Reported arms on cap_holdout (ratio to plain bvh-index; not gated)", "",
                  "| mesh | static root | plane | gated kNN | oracle over joined | plain vs SAH | kNN (k, beta, lam) | "
                  "rejected picks |", "|---|---:|---:|---:|---:|---:|---|---:|"]
        for mesh, s in scores.items():
            a = s["arms"]
            kn = s["knn"]
            lines.append(f"| {mesh} | {_fmt(a['ratio_vs_plain']['static-root'])} | {a['static_plane']} | "
                         f"{_fmt(a['ratio_vs_plain']['gated-knn'])} | {_fmt(a['ratio_vs_plain']['oracle-joined'])} | "
                         f"{_fmt(a['ratio_vs_sah']['plain-bvh-index'])} | ({kn['k']}, {kn['beta']}, {kn['lam']}) | "
                         f"{_fmt(a['rejected_pick_fraction'])} |")
        lines += ["", "## Gated arm against the panel (reported)", "",
                  "| mesh | rank among panel | panel members beaten | best member | gated vs best member |",
                  "|---|---:|---|---|---:|"]
        for mesh, s in scores.items():
            b = s["bar"]
            beaten = ", ".join(b.get("panel_beaten_names", [])) or "none"
            lines.append(f"| {mesh} | {b.get('rank_among_panel', 'n/a')} | {beaten} | {b.get('best_member', 'n/a')} | "
                         f"{_fmt(b.get('ratio_vs_best_member'))} |")
        shells = sorted({k for s in scores.values() for k in s["per_shell"]}, key=int)
        lines += ["", "## Per-shell ratio to the default SAH, gated arm on cap_holdout (reported)", "",
                  "| mesh | " + " | ".join(f"shell {k}" for k in shells) + " |", "|---|" + "---:|" * len(shells)]
        for mesh, s in scores.items():
            lines.append(f"| {mesh} | " + " | ".join(_fmt(s["per_shell"].get(k, math.nan)) for k in shells) + " |")
        lines += ["", "## Interleaved split (reported, not gated)", "",
                  "Tuned and fitted on the interleaved split's training rows, scored on its held-out rows.", "",
                  "| mesh | ratio vs SAH | ratio vs plain bvh-index | kNN (k, beta, lam) |", "|---|---:|---:|---|"]
        for mesh, s in scores.items():
            i = s["interleaved"]
            kn = i["knn"]
            lines.append(f"| {mesh} | {_fmt(i['ratio_vs_sah'])} | {_fmt(i['ratio_vs_plain'])} | "
                         f"({kn['k']}, {kn['beta']}, {kn['lam']}) |")
        lines += ["", "## Parity and rejected planes", "",
                  "| mesh | plain vs idea 72 (|ratio-1|) | rejected cells | rejected cells differing from the dataset |",
                  "|---|---:|---:|---:|"]
        for mesh, s in scores.items():
            m = s["measure"]
            lines.append(f"| {mesh} | {m['parity_error']:.3e} | {m['rejected_cells']} | {m['rejected_mismatch_vs_dataset']} |")
        lines += ["", "## Skipped meshes", ""]
        lines += ([f"- {s['mesh']}: {s['reason']}" for s in ctx.out["skipped"]] or ["- none"])
        lines += ["", "## Not charged", "",
                  "- Inference: the kNN lookup is not timed or counted.",
                  "- Rebuild: 153 joined trees per mesh are built once, offline; a deployed picker would hold them all.",
                  "- Memory: up to 153 trees of (2N-1) x 40 B each.", "",
                  "## What this does not say", "",
                  "- Counted cost only. Nothing is timed.",
                  "- Sponza views are exterior only.",
                  "- The panel comparison is on jitter 0, the same views and rays as idea 72.",
                  "- Quick runs measure a few small meshes and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(rays=int(CFG["rays"]), config=CFG),
        full=dict(mesh_names=list(MESHES), expected_units=int(CFG["min_meshes"])),
        # Quick: the cheapest meshes only. It proves the wiring and is never a verdict.
        quick=dict(mesh_names=ordered_meshes(MESHES)[:int(CFG["quick_meshes"])],
                   expected_units=int(CFG["quick_meshes"])),
    ),
    stages=[build_stage(), measure_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
