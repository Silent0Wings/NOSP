"""
Idea 228 - an untimed re-score of idea 209's recorded raw rows. Plan: none (the brief is in the README).

Fixes two of idea 209's known defects: its summary's per-path win count against the live culling line prints 0 (the live arm's
name never matched the table's key), and the tables arm's hole count is missing. Re-scores the timing CSVs and holes CSVs that idea
209 recorded (read by path, pinned by sha256). Nothing is timed, trained, picked or re-run here.

Stages: source (pins, selection of the recorded runs), rescore (per-path medians, win counts, ratios, holes), consistency (the
re-scored median ratios must reproduce idea 209's recorded ones, tolerance 0.0001, before anything is printed), summary (the gate,
summary.md).

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run, after the pins are filled
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

IDEA = Path(__file__).resolve().parents[1]
_scripts = Path(__file__).resolve().parent
_playground = IDEA.parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import fixes_core as CORE  # type: ignore # noqa: E402  (this idea's pure rules)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "summary_fixes.json").read_text(encoding="utf-8"))
REPO = fc.REPO
S = CFG["settings"]
GATE = CFG["gate_text"]
TOL = float(S["consistency_tolerance"])
STAGE_END: Dict[str, float] = {"end": float("inf")}   # the end of the running stage (a progress check, not a parallel timer)
DECLARED = ("Untimed re-score of idea 209's recorded raw rows (defects 1 and 4 of its README); not a win, nothing is timed or "
            "re-run; PASS means only that the re-score reproduces idea 209's recorded medians.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=tuple(Criterion(metric=k, op="==", threshold=1) for k in CFG["gate_criteria"]),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=len(CFG["sizes"]),
    baseline="idea 209's recorded per-seed median ratios (a consistency check, not a win)",
    notes="one row per scene size; a row holds when every recorded comparison of that size reproduces within the tolerance",
)


# -- helpers ----------------------------------------------------------------------------------------------------------------

def _full(ctx: Context) -> bool:
    return ctx.mode != "quick"


def _sizes(ctx: Context) -> List[str]:
    """The scene sizes of this run: both in a full run, the quick set in a quick run."""
    return list(CFG["sizes"]) if _full(ctx) else list(CFG["quick"]["sizes"])


def _limit(ctx: Context) -> Any:
    """Paths per size: all in a full run, the quick count in a quick run."""
    return None if _full(ctx) else int(CFG["quick"]["paths"])


def _check_deadline() -> None:
    """Stops the stage when its limit has passed (checked once per recorded file)."""
    if time.time() > STAGE_END["end"]:
        raise fc.StepFailed("timeout: the re-score passed its stage limit")


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _read(ctx: Context, key: str) -> Dict[str, Any]:
    return _json(ctx.root / ctx.out[key])


def _rel(ctx: Context, path: Path) -> str:
    return path.relative_to(ctx.root).as_posix()


def _fmt(v: float) -> str:
    """A ratio with four decimals; n/a when it is not a number."""
    return f"{v:.4f}" if isinstance(v, float) and v == v else "n/a"


def _runs(ctx: Context) -> List[Dict[str, Any]]:
    """The recorded timing runs this run reads (non-cold, the sizes and paths of this run), from idea 209's state file."""
    state = _json(REPO / CFG["state"])
    runs = state["stages"]["timing"]["outputs"]["timing"]["runs"]
    return CORE.selected_runs(runs, _sizes(ctx), _limit(ctx))


# -- stages -----------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins: every pin is filled and matches its file (the flow, the state file, the record, the holes CSVs, every timing CSV it
    reads). An empty pin stops the run INCOMPLETE; a mismatch is a failed step. The runs read are named by idea 209's state file."""
    limit_problems = CORE.stage_limit_problems(CFG["stage_limits"])
    if limit_problems:
        raise fc.StepFailed("stage limits: " + "; ".join(limit_problems))
    runs = _runs(ctx)
    if not runs:
        raise fc.StepFailed("idea 209's state file names no non-cold timing run of this run's sizes")
    raw_keys = [f"{CFG['source_root']}/{r['csv']}" for r in runs]
    empty = CORE.empty_pins(CFG["pins"]) + [k for k in raw_keys if not str(CFG["raw_pins"].get(k, "")).strip()]
    if empty:
        raise Incomplete(f"INCOMPLETE: {len(empty)} pin(s) empty, first: {empty[0]}")
    if not all(s in CFG["holes"] for s in _sizes(ctx)):
        raise fc.StepFailed("the holes CSV of a size of this run is not named in the config")
    checks = {**CFG["pins"], **{k: CFG["raw_pins"][k] for k in raw_keys}}
    bad: List[str] = []
    for rel, want in checks.items():
        path = REPO / rel
        if not path.is_file():
            bad.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            bad.append(f"{rel} does not match its pin")
    if bad:
        raise fc.StepFailed("pins: " + "; ".join(bad[:5]) + (f" (and {len(bad) - 5} more)" if len(bad) > 5 else ""))
    out = {"runs": [{"size": r["size"], "path": r["path"], "seed": int(r["seed"]), "csv": r["csv"]} for r in runs],
           "pins_checked": len(checks), "sizes": _sizes(ctx)}
    (ctx.stage_dir / "source.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"  {len(runs)} recorded timing runs, {len(checks)} pins checked")
    return {"source": _rel(ctx, ctx.stage_dir / "source.json")}


def body_rescore(ctx: Context) -> Dict[str, Any]:
    """Re-scores the recorded rows: per run the median frame time of each arm over the timed rounds; per path the median over the
    seed models; the shared arm's win counts against each baseline; the per-seed median ratios; the holes of each size from the
    parity holes CSV (the tables arm only where the CSV holds it)."""
    sizes = _sizes(ctx)
    entries = []
    missing: List[str] = []
    for r in _runs(ctx):
        _check_deadline()
        lines = (REPO / CFG["source_root"] / r["csv"]).read_text(encoding="utf-8").splitlines()
        med = CORE.run_medians(CORE.timed_rows(lines))
        if CORE.GATED_ARM not in med:
            raise fc.StepFailed(f"{r['csv']}: no timed rows of the shared arm")
        for b in CORE.WIN_BASES:
            if b not in med:
                missing.append(f"{r['size']} {r['path']} seed {r['seed']}: {b}")
        entries.append((r["size"], int(r["seed"]), r["path"], med))
    if missing and ctx.mode != "quick":
        # Main session's guard (2026-11-29): a full run with a baseline arm missing in a recorded run stops here, so a
        # win count can never be printed over fewer paths without a word.
        raise fc.StepFailed(f"{len(missing)} recorded run(s) lack a baseline arm, first: {missing[0]}")
    frame = CORE.frame_table(entries)
    ratios: Dict[str, Dict[str, Dict[str, float]]] = {}
    wins: Dict[str, Dict[str, Dict[str, Any]]] = {}
    paths: Dict[str, int] = {}
    for size in sizes:
        fs = frame.get(size)
        if not fs:
            raise fc.StepFailed(f"no recorded run of size {size}")
        ratios[size] = {b: CORE.seed_median_ratios(fs, b) for b in CORE.RATIO_BASES}
        wins[size] = {b: CORE.wins(fs, b) for b in CORE.WIN_BASES}
        paths[size] = len(CORE.path_medians(fs, CORE.GATED_ARM))
        if ctx.mode != "quick":
            # Main session's guard (2026-11-29): where idea 209 printed a correct count (whole, per_copy), the re-count
            # must print the same; a different count means the counting rule here is not idea 209's.
            for b in ("whole", "per_copy"):
                want = str(CFG["printed_by_209"].get(size, {}).get(b, "")).strip()
                got = f"{wins[size][b]['won']} of {wins[size][b]['total']}" if b in wins[size] else ""
                if want and got != want:
                    raise fc.StepFailed(f"{size} against {b}: re-count {got}, idea 209 printed {want}")
        for b in ("live_frustum", "tables_168"):
            if b in wins[size]:
                ctx.metrics[f"wins_{b}_{size}"] = float(wins[size][b]["won"])
    holes: Dict[str, Dict[str, Dict[str, float]]] = {}
    tables_holes = CORE.NOT_RECORDED
    for size in sizes:
        lines = (REPO / CFG["holes"][size]).read_text(encoding="utf-8").splitlines()
        totals = CORE.hole_totals(lines)
        holes[size] = {a: {**acc, "share": CORE.hole_share(acc)} for a, acc in totals.items()}
        if CORE.HOLE_ARM_TABLES in totals:
            tables_holes = "recorded"
    out = {"ratios": ratios, "wins": wins, "paths": paths, "holes": holes, "tables_holes": tables_holes,
           "missing_arms": missing}
    (ctx.stage_dir / "rescore.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    return {"rescore": _rel(ctx, ctx.stage_dir / "rescore.json")}


def body_consistency(ctx: Context) -> Dict[str, Any]:
    """Before anything is printed: the re-scored median ratio of the shared arm over every baseline, per seed model and scene size,
    must reproduce idea 209's recorded per-seed median within 0.0001. A mismatch ends the run INCOMPLETE. A quick run is not judged."""
    path = ctx.stage_dir / "consistency.json"
    if not _full(ctx):
        path.write_text(json.dumps({"judged": False, "note": "quick run: not judged"}, indent=1), encoding="utf-8")
        return {"consistency": _rel(ctx, path), "consistency_ok": None}
    rs = _read(ctx, "rescore")
    record = _json(REPO / CFG["record_summary"])["ratio"]
    rows: List[Dict[str, Any]] = []
    for size in _sizes(ctx):
        for base in CORE.RATIO_BASES:
            recorded = CORE.recorded_seed_medians(record.get(size, {}), base)
            if not recorded:
                raise fc.StepFailed(f"idea 209's record has no per-seed median for {size} against {base}")
            rows += CORE.consistency_rows(size, base, recorded, rs["ratios"][size][base], TOL)
    ok = bool(rows) and all(r["ok"] for r in rows)
    largest = CORE.largest_difference(rows)
    path.write_text(json.dumps({"judged": True, "tolerance": TOL, "ok": ok, "largest_diff": largest, "rows": rows},
                               indent=1, default=float), encoding="utf-8")
    if not ok:
        bad = [r for r in rows if not r["ok"]][:8]
        raise Incomplete("INCOMPLETE: the re-score does not reproduce idea 209's recorded medians (tolerance "
                         f"{TOL:g}). First differing: " + "; ".join(
                             f"{r['size']} {r['base']} seed {r['seed']}: re-scored {r['replayed']}, recorded {r['recorded']}"
                             for r in bad))
    return {"consistency": _rel(ctx, path), "consistency_ok": ok, "consistency_largest_diff": float(largest)}


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Reads the rescore and the consistency result, writes summary.md and decides through GateSpec (full run only)."""
    if not _full(ctx):
        raise Incomplete("INCOMPLETE: quick run: wiring only, never a result")
    if "rescore" not in ctx.out or "consistency" not in ctx.out:
        raise Incomplete("INCOMPLETE: the re-score or the consistency stage has not run")
    rs = _read(ctx, "rescore")
    cons = _read(ctx, "consistency")
    rows = []
    for size in CFG["sizes"]:
        mine = [r for r in cons["rows"] if r["size"] == size]
        rows.append({"unit": f"scene size {size}", "reproduces_record": bool(mine) and all(r["ok"] for r in mine)})
    result = GATE_SPEC.evaluate(rows, expected=len(CFG["sizes"]))
    lines = [f"# {IDEA.name} - summary (full run)", "",
             f"Gate: {GATE}", "",
             f"Decision: {result.verdict} ({result.detail}). Not a win: a PASS means only that the re-score reproduces idea 209's "
             f"recorded medians.", "",
             f"Consistency: the re-score reproduces idea 209's recorded per-seed median ratios: {len(cons['rows'])} comparisons, "
             f"largest difference {_fmt(float(cons['largest_diff']))} (tolerance {TOL:g}).", "",
             "## Per-path win counts of the shared arm (corrected)", "",
             "| scene size | against | paths won | paths | idea 209's printed count |", "|---|---|---:|---:|---|"]
    for size in CFG["sizes"]:
        for b in CORE.WIN_BASES:
            w = rs["wins"][size][b]
            printed = CFG["printed_by_209"].get(size, {}).get(b, "not printed in 209's summary")
            lines.append(f"| {size} | {b} | {w['won']} | {w['total']} | {printed} |")
    lines += ["", "Paths where the shared arm is not faster than live frustum culling (per-path median over the seed models):", ""]
    for size in CFG["sizes"]:
        lost = rs["wins"][size]["live_frustum"]["lost"]
        lines.append(f"- {size}: {', '.join(lost) if lost else 'none'}.")
    lines += ["", "Idea 209's README (recorded text, by hand): faster than live frustum culling on "
              + "; ".join(f"{s} {v['live_frustum']}" for s, v in CFG["by_hand_in_209_readme"].items() if s in CFG["sizes"])
              + " paths; faster than the tables on "
              + "; ".join(f"{s} {v['tables_168']}" for s, v in CFG["by_hand_in_209_readme"].items() if s in CFG["sizes"]) + ".", "",
             "## Per-seed median ratios (shared over base, the record's statistic)", "",
             "| scene size | base | seed 1337 | seed 2024 | seed 7 |", "|---|---|---:|---:|---:|"]
    for size in CFG["sizes"]:
        for b in CORE.RATIO_BASES:
            rr = rs["ratios"][size][b]
            lines.append(f"| {size} | {b} | " + " | ".join(_fmt(rr.get(s, float("nan"))) for s in ("1337", "2024", "7")) + " |")
    lines += ["", "## Holes (wrongly hidden pixels over visible pixels; reported only)", ""]
    for size in CFG["sizes"]:
        for arm, acc in rs["holes"][size].items():
            lines.append(f"- {size} {arm}: hidden {acc['hidden_px']:.0f} of visible {acc['visible_px']:.0f} pixels, "
                         f"share {100.0 * acc['share']:.3f} %." if acc["share"] == acc["share"] else
                         f"- {size} {arm}: no visible pixels.")
    if rs["tables_holes"] == CORE.NOT_RECORDED:
        lines.append("- tables_168: not recorded. Idea 209's holes CSVs hold no rows for the tables arm (idea 209's config says its "
                     "holes were not measured). A new holes pass of the tool with the tables arm would be needed.")
    lines += ["", "## Consistency rows", "", "| scene size | base | seed | recorded | re-scored | difference | result |",
              "|---|---|---|---:|---:|---:|---|"]
    for r in cons["rows"]:
        lines.append(f"| {r['size']} | {r['base']} | {r['seed']} | {r['recorded']:.6f} | {r['replayed']:.6f} | "
                     f"{r['diff']:.6f} | {'ok' if r['ok'] else 'MISMATCH'} |")
    lines += ["", "## Closed elsewhere (read, not re-run)", "",
              "- Defect 2 (mixed-scene parity, 173 frames): " + CFG["closed_elsewhere"]["defect_2"] + ".",
              "- Defect 3 (one batched call per frame): " + CFG["closed_elsewhere"]["defect_3"] + ".", "",
              "## Run time by stage (seconds)", "", "| stage | seconds |", "|---|---:|"]
    lines += [f"| {k[len('seconds_'):]} | {x} |" for k, x in ctx.out.items() if k.startswith("seconds_")]
    lines += ["", "## Not verified", "",
              "- Nothing is timed; the medians are the recorded ones, re-read from the recorded timing rows.",
              "- Only the recorded runs: 27 paths and three seed models per scene size, T100k_1 single-mesh scenes.",
              "- The mixed scene is not re-scored here (defect 2 is closed by winner 213).",
              "- The count of paths where the tables arm is faster is taken from the recorded tables rows; no new run was made.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STAGE_END["end"] = time.time() + float(CFG["stage_limits"][name]["timeout_s"])
        t0 = time.time()
        out = dict(body(ctx))
        out[f"seconds_{name}"] = round(time.time() - t0, 1)   # the real time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


STAGES = [
    _stage("source", body_source, "pins, the recorded runs named by idea 209's state file"),
    _stage("rescore", body_rescore, "per-path medians, win counts, per-seed ratios, holes from the recorded rows"),
    _stage("consistency", body_consistency, "the re-scored ratios must reproduce idea 209's recorded medians (0.0001)"),
    _stage("summary", body_summary, "summary.md and the GateSpec decision (full run only)"),
]

# a raised stage limit keeps finished stages: the stage limits and any "_" key stay out of the resume fingerprint
_FP_CFG = {k: v for k, v in CFG.items() if k != "stage_limits" and not str(k).startswith("_")}
PARAMS = Params(common=dict(config=_FP_CFG),
                full=dict(sizes=list(CFG["sizes"])),
                quick=dict(sizes=list(CFG["quick"]["sizes"]), paths=int(CFG["quick"]["paths"])))

# Nothing is timed on the hardware here.
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=[])

if __name__ == "__main__":
    PIPE.main()
