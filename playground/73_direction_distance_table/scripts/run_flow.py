"""
Idea 73 - a direction-distance table over idea 72's measured datasets, on the shared pipeline engine.
Plan: .ignore/implementation/plan_enhance_top_ideas.md (sections 2-4 and 5, 73_direction_distance_table).

The table is keyed by (cube cell of the rig-target direction, band of the shell): 6 x 4 x 4 cells and the bands
shell 0, shell 1, shells 2-5. Each entry is the candidate with the lowest pooled cost over the training views of its
key, a rejected cell costing the default SAH tree on its view. An empty key takes the nearest filled cell of its band
or the best training constant, whichever is cheaper on the inner cap; the table is then refitted on all training
views. Every number is scored on the cap (held-out unseen directions) against the default SAH tree, the panel of
idea 72 and the reported arms. The interleaved split is reported beside the gate, never gated.

Reads idea 72's cached datasets and panel costs only. Nothing is generated, built or trained here.

    pins     the reused files (ideas 56, 65, 69) match their recorded sha256; the recipe matches the shared bar
    score    per mesh, cheapest first: disk check, time projection, load, the gated table and the reported arms
             (direction-only, six-band, best constant, oracle), the panel on the cap, the interleaved section
    summary  the gate (GateSpec) and gate_summary.md. A quick run is decided too, on the three cheapest meshes.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import dataclasses
import json
import math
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

import bar_core as B  # noqa: E402  (the shared bar of ideas 73-76)
import flow_common as fc  # type: ignore # noqa: E402
import table_core as T  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "table.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
PANEL_CONFIG = _playground / "72_baseline_panel" / "configs" / "panel.json"  # read only: triangle counts
TRIANGLES: Dict[str, int] = {k: int(v) for k, v in json.loads(PANEL_CONFIG.read_text(encoding="utf-8"))["triangles"].items()}
MESHES = B.MESHES
GATE = B.GATE
GATE_SPEC = B.make_gate_spec(model_scored=False, min_seeds_full=1)
DECLARED = "Gate declared before any code or run (plan_enhance_top_ideas.md, section 2; owner rounds 14 and 15)"
GATED_MODE = str(CFG["gated_mode"])
REPORTED_MODES = tuple(str(m) for m in CFG["reported_modes"])
MIN_FREE_GB = float(CFG["min_free_gb"])
MAX_PROJECTED_SECONDS = float(CFG["max_projected_seconds"])
ENTRY_BYTES = 8  # one int64 entry per key: the table's memory, reported as not charged

# -- pure rules -------------------------------------------------------------------------------------

def ordered_meshes(names) -> List[str]:
    """Cheapest first, by idea 72's triangle counts (stable for ties)."""
    return sorted(names, key=lambda m: TRIANGLES[m])


def check_free_space(free_bytes: float, min_free_gb: float, mesh: str) -> None:
    free_gb = free_bytes / float(1024 ** 3)
    if free_gb < min_free_gb:
        raise Incomplete(f"disk: {free_gb:.2f} GB free before {mesh}, below min_free_gb {min_free_gb:g}; stopped")


def project_seconds(previous: Optional[Dict[str, Any]], triangles: float) -> Optional[float]:
    """Linear scaling in triangles from the previous measured mesh's seconds. None without a previous mesh."""
    if previous is None or not previous.get("triangles") or float(previous["triangles"]) <= 0:
        return None
    return float(previous["seconds"]) * float(triangles) / float(previous["triangles"])


def skip_record(mesh: str, triangles: int, projected: float, previous: Dict[str, Any]) -> Dict[str, Any]:
    return {"mesh": mesh, "triangles": triangles, "projected_seconds": round(projected, 1),
            "max_projected_seconds": MAX_PROJECTED_SECONDS,
            "reason": f"projected {projected:.0f} s exceeds {MAX_PROJECTED_SECONDS:g} s: {previous['seconds']:.1f} s "
                      f"for {previous['mesh']} ({previous['triangles']} triangles), scaled linearly"}


def gate_row(mesh: str, gated: Dict[str, Any]) -> Dict[str, Any]:
    """The three criteria of the gate, for one mesh (keys as declared in the GateSpec)."""
    return {"unit": mesh, "ratio_vs_sah": gated["ratio_vs_sah"], "ci_upper": gated["ci_upper"],
            "panel_beaten_fraction": gated["panel_beaten_fraction"]}


def _ratio(cost: np.ndarray, base: np.ndarray) -> float:
    if not (np.isfinite(cost).all() and np.isfinite(base).all()) or base.sum() <= 0.0:
        return float("nan")
    return float(cost.sum() / base.sum())


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return [_plain(v) for v in value.tolist()]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value)
    if isinstance(value, Path):
        return value.as_posix()
    return value


def _arms(data: B.MeshData, train_rows: np.ndarray, cap: np.ndarray, modes: Tuple[str, ...]):
    """Fit every table of `modes` on `train_rows` (inner cap for the fill rule), score them and the best constant on
    `cap`. Returns (arms, tables, fill rules, constant). Only train_rows and the inner cap are read while fitting."""
    view = dataclasses.replace(data, train_rows=train_rows)
    fit_rows, inner_rows = B.inner_cap_rows(view, float(CFG["inner_cap_fraction"]))
    arms: Dict[str, np.ndarray] = {}
    tables: Dict[str, Dict[str, Any]] = {}
    rules: Dict[str, str] = {}
    for mode in modes:
        keys = T.key_of(data.key_direction, data.shell_id, mode)
        table, rule, pooled = T.fit_full(data.cost, data.sah, keys, fit_rows, inner_rows, mode, train_rows)
        arms[mode] = B.scored_cost(data, cap, T.picks_for(table, keys, cap))
        tables[mode] = {**T.table_stats(table), "fill_pooled_inner": pooled, "fill_inner_views": int(len(inner_rows))}
        rules[mode] = rule
    constant = T.best_constant(data.cost, train_rows, data.sah)
    if constant is None:
        raise fc.StepFailed(f"{data.dataset_path.name}: every candidate is rejected on every training view")
    arms["constant"] = B.scored_cost(data, cap, np.full(len(cap), constant, np.int64))
    return arms, tables, rules, int(constant)


def interleaved_section(data: B.MeshData) -> Dict[str, Any]:
    """Reported, not gated: the gated recipe fitted on the interleaved training rows, scored on its held-out rows."""
    train, held = B.interleaved_rows(data)
    arms, tables, rules, constant = _arms(data, train, held, (GATED_MODE,))
    base = data.sah[held]
    dirs = data.direction_id[held]
    draws = B.K.split_bootstrap_draws(len(np.unique(dirs)), B.CI_RESAMPLES, B.CI_SEED)

    def ci(cost: np.ndarray) -> Dict[str, float]:
        point, low, upper = B.K.ratio_ci(cost, base, dirs, draws, B.CI_LEVEL)
        return {"ratio_vs_sah": float(point), "ci_low": float(low), "ci_upper": float(upper)}

    return {"train_views": int(len(train)), "held_views": int(len(held)),
            "held_directions": int(len(np.unique(dirs))), "fill_rule": rules[GATED_MODE],
            "gated": ci(arms[GATED_MODE]), "best_constant": ci(arms["constant"]), "constant_cell": constant}


def score_mesh(mesh: str) -> Dict[str, Any]:
    """Everything of one mesh: the gated table, the reported arms, the panel, all on the cap views."""
    data = B.load_mesh(mesh)
    cap = data.cap_rows
    arms, tables, rules, constant = _arms(data, data.train_rows, cap, (GATED_MODE, *REPORTED_MODES))
    arms["oracle"] = T.oracle_costs(data.cost, data.sah, cap)
    panel = B.panel_on(mesh, cap)
    rows = {name: B.bar_row(mesh, cost, data, cap, panel) for name, cost in arms.items()}
    base = data.sah[cap]
    shells = data.shell_id[cap]
    shell_ratio = [_ratio(arms[GATED_MODE][shells == s], base[shells == s]) for s in range(B.SHELLS)]
    return {"mesh": mesh, "triangles": TRIANGLES[mesh], "cap_views": int(len(cap)),
            "cap_directions": int(rows[GATED_MODE]["directions"]), "fill_rule": rules[GATED_MODE],
            "constant_cell": constant, "gated": rows[GATED_MODE], "arms": rows, "tables": tables,
            "shell_ratio": shell_ratio, "interleaved": interleaved_section(data),
            "dataset": data.dataset_path.as_posix()}


# -- stages -----------------------------------------------------------------------------------------

def pins_stage() -> Stage:
    def fn(ctx: Context):
        cell = T.cell_source_problem()
        problems = B.pin_problems() + ([cell] if cell else [])
        mismatch = [f"config {k}={CFG[k]} but the shared bar uses {v}" for k, v in (
            ("per_side", T.PER_SIDE), ("candidates", B.CANDIDATES), ("directions", B.DIRECTIONS),
            ("bootstrap_resamples", B.CI_RESAMPLES), ("bootstrap_seed", B.CI_SEED), ("ci_level", B.CI_LEVEL),
            ("inner_cap_fraction", B.INNER_CAP_FRACTION)) if CFG[k] != v]
        if mismatch:
            raise fc.StepFailed("; ".join(mismatch))
        if any("not recorded" in p or p.endswith("missing") for p in problems):
            raise Incomplete("reused files are not pinned yet (fill the pins from sha256sum): " + "; ".join(problems))
        if problems:
            raise fc.StepFailed("reused file changed since it was pinned: " + "; ".join(problems))
        return {"pins": "ok", "reused": list(B.PINNED) + [T.CELL_SOURCE.relative_to(_playground).as_posix()]}
    return Stage("pins", fn, "sha256 of the files reused from ideas 56, 65 and 69; config equals the shared bar")


def score_stage() -> Stage:
    def fn(ctx: Context):
        results: Dict[str, Dict[str, Any]] = {}
        skipped: List[Dict[str, Any]] = []
        previous: Optional[Dict[str, Any]] = None
        for mesh in ordered_meshes(ctx.p["mesh_names"]):
            check_free_space(shutil.disk_usage(ctx.root).free, MIN_FREE_GB, mesh)
            projected = project_seconds(previous, TRIANGLES[mesh])
            if projected is not None and projected > MAX_PROJECTED_SECONDS:
                skipped.append(skip_record(mesh, TRIANGLES[mesh], projected, previous))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            t0 = time.time()
            results[mesh] = score_mesh(mesh)
            seconds = time.time() - t0
            previous = {"mesh": mesh, "triangles": TRIANGLES[mesh], "seconds": seconds}
            print(f"  {mesh}: gated ratio {results[mesh]['gated']['ratio_vs_sah']:.4f}, "
                  f"ci upper {results[mesh]['gated']['ci_upper']:.4f}", flush=True)
            ctx.metrics[f"ratio_vs_sah_{mesh}"] = round(float(results[mesh]["gated"]["ratio_vs_sah"]), 6)
            ctx.metrics[f"ci_upper_{mesh}"] = round(float(results[mesh]["gated"]["ci_upper"]), 6)
            ctx.metrics[f"panel_beaten_fraction_{mesh}"] = round(float(results[mesh]["gated"]["panel_beaten_fraction"]), 6)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(_plain({"results": results, "skipped": skipped}), indent=1), encoding="utf-8")
        ctx.metrics["meshes_scored"] = len(results)
        ctx.metrics["meshes_skipped"] = len(skipped)
        return {"scores": path.as_posix(), "scored": list(results), "skipped": skipped}
    return Stage("score", fn, "per mesh, cheapest first: disk, projection, the gated table and arms, the panel on the cap")


COLUMNS = ["mesh", "triangles", "cap_views", "cap_directions", "gate", "ratio_vs_sah", "ci_upper",
           "panel_beaten", "panel_members", "panel_beaten_fraction", "rank_among_panel", "best_member",
           "ratio_vs_best_member", "constant_vs_sah", "constant_cell", "oracle_vs_sah", "direction_only_vs_sah",
           "direction_only_ci_upper", "six_band_vs_sah", "six_band_ci_upper", "fill_rule", "table_keys",
           "table_filled_keys", "table_distinct_trees", "shell_0", "shell_1", "shell_2", "shell_3", "shell_4",
           "shell_5", "panel_beaten_names"]


def csv_row(res: Dict[str, Any], decision: str) -> List[Any]:
    g, a = res["gated"], res["arms"]
    t = res["tables"][GATED_MODE]
    shells = [round(v, 6) if math.isfinite(v) else "nan" for v in res["shell_ratio"]]
    return [res["mesh"], res["triangles"], res["cap_views"], res["cap_directions"], decision,
            g["ratio_vs_sah"], g["ci_upper"], g["panel_beaten"], g["panel_members"], g["panel_beaten_fraction"],
            g["rank_among_panel"], g["best_member"], g["ratio_vs_best_member"], a["constant"]["ratio_vs_sah"],
            res["constant_cell"], a["oracle"]["ratio_vs_sah"], a["cell"]["ratio_vs_sah"], a["cell"]["ci_upper"],
            a["cell_shell"]["ratio_vs_sah"], a["cell_shell"]["ci_upper"], res["fill_rule"], t["keys"],
            t["filled_keys"], t["distinct_trees"], *shells, ";".join(g["panel_beaten_names"])]


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scored = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        results, skipped = scored["results"], scored["skipped"]
        rows = [gate_row(mesh, res["gated"]) for mesh, res in results.items()]
        expected = int(ctx.p["expected_units"])
        result = GATE_SPEC.evaluate(rows, expected=expected)
        decision = {mesh: ("pass" if GATE_SPEC.unit_passes(gate_row(mesh, res["gated"])) else "fail")
                    for mesh, res in results.items()}
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"**Result: {result.verdict} - {result.passed}/{result.total} meshes pass** ({result.detail})", "",
                 "## Per mesh, every reported column", "",
                 "| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
        for mesh, res in results.items():
            lines.append("| " + " | ".join(_cell(v) for v in csv_row(res, decision[mesh])) + " |")
        lines += ["", "Gated arm: table keyed by (cube cell, band), bands shell 0 | shell 1 | shells 2-5. "
                  "`direction_only` is idea 57's form (cube cell only); `six_band` is keyed by cell and each of the six shells. "
                  "`constant` is the best training constant; `oracle` the cheapest finite candidate per view. "
                  "`shell_0` .. `shell_5` are the gated arm's pooled ratios per shell on the cap. Reported, never gated.",
                  "", "## Reported, not gated: interleaved split", "",
                  "The gated recipe refitted on the interleaved training rows (parts.train + parts.val) and scored on its "
                  "interleaved held-out rows (parts.test). Not gated.", "",
                  "| mesh | train views | held-out views | gated / SAH [95 % CI] | best constant / SAH [95 % CI] | fill rule |",
                  "|---|---:|---:|---:|---:|---|"]
        for mesh, res in results.items():
            inter = res["interleaved"]
            lines.append(f"| {mesh} | {inter['train_views']} | {inter['held_views']} | "
                         f"{_ci(inter['gated'])} | {_ci(inter['best_constant'])} | {inter['fill_rule']} |")
        lines += ["", "## Not charged", "",
                  f"- Lookup: one array index per view. Table: {T.key_count(GATED_MODE)} entries x {ENTRY_BYTES} bytes = "
                  f"{T.key_count(GATED_MODE) * ENTRY_BYTES} bytes. Fit: from training rows, not timed. No model, no tool, no inference.",
                  "", "## Skipped meshes", ""]
        lines += ([f"- {s['mesh']}: {s['reason']}" for s in skipped] or ["- none"])
        lines += ["", "## What this does not say", "",
                  "- Counted cost only (Ct 1.0, Ci 1.2); nothing is timed. Panel comparison is on jitter 0.",
                  "- Sponza views are exterior only.",
                  "- The table is fitted and filled on training views only; the cap is scored once per arm.",
                  "- Quick runs measure the three cheapest meshes; their result is a wiring check, not a result.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:6]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md (every reported column, interleaved section) and the GateSpec decision")


def _cell(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.6f}" if math.isfinite(value) else "n/a"
    return str(value)


def _ci(arm: Dict[str, float]) -> str:
    return f"{arm['ratio_vs_sah']:.4f} [{arm['ci_low']:.4f}, {arm['ci_upper']:.4f}]"


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(gated_mode=GATED_MODE, reported_modes=list(REPORTED_MODES), config=CFG),
        full=dict(mesh_names=list(MESHES), expected_units=len(MESHES)),
        # Quick: the three cheapest meshes, decided with expected=3. A wiring check on a subset, not a full result.
        quick=dict(mesh_names=ordered_meshes(MESHES)[:int(CFG["quick_meshes"])], expected_units=int(CFG["quick_meshes"])),
    ),
    stages=[pins_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
