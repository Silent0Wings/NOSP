"""
Idea 53 - path segment swap with selector, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_path_segment_swap_with_selector.md

Idea 26's K = 5 cached path trees, with a per-view selector deciding when a swap pays off, against
idea 26's Model 5. Rule 4 pre-check first: if idea 26's Gate 1 does not pass on the headline path
there is nothing to learn, whatever the selector does.

    precheck_idea26_gate1  reads idea 26's recorded Gate 1 (recorded_gate1.py). No pass at the headline
                           lambda ends FAIL here. A missing or stale record ends INCOMPLETE
    the rest               declared with S.not_implemented, so the flow shows its full shape: not built
                           while the pre-check blocks them (README, "What is not built")

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import integrity  # type: ignore # noqa: E402
import recorded_gate1 as R  # noqa: E402
import stages as S  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "paths.json").read_text(encoding="utf-8"))
SOURCE_IDEA = IDEA.parent / CFG["source_idea"]
HEADLINE = CFG["headline_path"]
HEADLINE_LAMBDA = float(CFG["headline_lambda"])
REGIMES: Dict[str, str] = CFG["gate1_regimes"]

GATE = ("for every regime x seed: pooled trace + swap cost of the selector schedule / pooled trace + swap cost "
        "of Model 5 on the held-out runs <= 0.99")

GATE_SPEC = GateSpec(
    quantifier="every", unit="regime x seed",
    criteria=(Criterion("ratio_vs_model5", "<=", CFG["gate_max_ratio"]),),
    quantifier_phrase="for every regime x seed:",
    min_units=len(CFG["regimes"]) * len(CFG["seeds"]), model_scored=True, min_seeds_full=len(CFG["seeds"]),
    baseline="idea 26's Model 5 on the same held-out runs, with its oracle schedule and best fixed tree reported",
    notes="Thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"


# -- helpers --------------------------------------------------------------------------------

def source_root() -> Path:
    """Idea 26's FULL output, in quick mode too: its quick verdict is wiring, never a result (rule 5)."""
    return fc.output_root(SOURCE_IDEA, "full")


def _source_legitimacy() -> Any:
    try:
        return integrity.check_verdict_is_legitimate(SOURCE_IDEA)
    except Exception as exc:  # fail closed, as integrity.check_idea does: unverifiable is never OK
        return integrity.CheckResult("verdict-is-legitimate", "BROKEN", f"cannot verify: {type(exc).__name__}: {exc}")


def _repo_rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(fc.REPO).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def ledger_source_inputs(record: R.Gate1Record) -> None:
    """Puts what the pre-check relied on in the verdict's provenance: the flow hash covers only this
    idea's scripts, so without this a re-run of idea 26 would leave this verdict looking current. The
    integrity check and resume then compare each entry's bytes (rule 10)."""
    prov = record.verdict.get("provenance") or {}
    files = [record.verdict_path, record.gate1_path, *sorted((SOURCE_IDEA / "scripts").glob("*.py"))]
    entries = [{"path": _repo_rel(p), "sha256": fc.sha256_file(p)} for p in files if p.is_file()]
    entries += [{"path": b["path"], "sha256": b["sha256"]} for b in prov.get("binaries", [])
                if b.get("kind") != "dataset"]
    for entry in entries:
        entry.update(kind="source_record", stage=fc.CURRENT_STAGE or "")
        if entry not in fc.BINARY_LEDGER:
            fc.BINARY_LEDGER.append(entry)


# -- stages ---------------------------------------------------------------------------------

def precheck_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        record = R.load_record(source_root(), HEADLINE, REGIMES, _source_legitimacy)
        cells = R.headline_cells(record, HEADLINE_LAMBDA, REGIMES)
        passing = record.gate1["passing_lambdas"]
        headline_ok = R.passes_at(record, HEADLINE_LAMBDA)
        ledger_source_inputs(record)
        ctx.metrics.update({f"idea26_gate1_{k}": v for k, v in R.gate1_metrics(record.gate1, REGIMES).items()})
        ctx.metrics["idea26_gate1_threshold"] = float(record.gate1["threshold"])
        ctx.metrics["idea26_gate1_headline_lambda"] = HEADLINE_LAMBDA

        evidence = {"source_verdict": _repo_rel(record.verdict_path),
                    "source_verdict_sha256": fc.sha256_file(record.verdict_path),
                    "source_verdict_finished_utc": record.verdict.get("finished_utc"),
                    "source_integrity": record.legitimacy,
                    "gate1": _repo_rel(record.gate1_path),
                    "gate1_sha256": fc.sha256_file(record.gate1_path),
                    "gate1_tool_verdict": record.gate1.get("verdict"),
                    "passing_lambdas": passing, "headline_lambda": HEADLINE_LAMBDA,
                    "headline_passes": headline_ok, "headline_cells": cells}
        (ctx.stage_dir / "precheck.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")

        if not headline_ok:
            gains = "; ".join(f"{regime} oracle vs best single tree {100.0 * c['gain_vs_best_single']:.3f} %, "
                              f"vs whole-path tree {100.0 * c['gain_vs_whole_path']:.3f} %"
                              for regime, c in sorted(cells.items()))
            raise GateFailed(f"nothing to learn: idea 26's recorded Gate 1 does not pass at the headline lambda "
                             f"x{HEADLINE_LAMBDA:g} on {HEADLINE} (passing lambdas {passing}; needs >= "
                             f"{100.0 * float(record.gate1['threshold']):g} % over both). At x{HEADLINE_LAMBDA:g}: "
                             f"{gains}. Read from {_repo_rel(record.gate1_path)}, recorded "
                             f"{record.verdict.get('finished_utc')}; no selector is trained; {PROVISIONAL}")
        return {"idea26_gate1": evidence}
    return Stage("precheck_idea26_gate1", fn, "reads idea 26's recorded Gate 1; no pass at the headline lambda = FAIL")


# Not built: nothing past the pre-check can run while idea 26's Gate 1 fails, and idea 26 refused to
# train Model 5, the gate's baseline. Reopening idea 26 is what makes these worth writing.
UNBUILT = (
    ("train_model5_baseline", "the plan's own control: Model 5 on idea 26's dataset, seeds x R1 and R2"),
    ("train_path_selector", "plan Stage 2 Item 2: selector on idea 26's cross-cost matrix, regret loss, selector_core.py pinned by sha256"),
    ("tune_margin", "plan Stage 2 Item 3: swap_policy.py's expected saving and schedule, margin tuned on the same path"),
    ("score_regimes", "plan Stage 2 Item 3: selector and Model 5 schedules on R1 and R2, measured trace and load costs"),
    ("summary", "the one deciding stage: GATE_SPEC.evaluate over regime x seed, then ctx.decide_gate"),
)


def declared_stages() -> List[Stage]:
    return [precheck_stage(), *[S.not_implemented(name, what) for name, what in UNBUILT]]


PARAMS = Params(
    common=dict(source_idea=CFG["source_idea"], headline_path=HEADLINE, headline_lambda=HEADLINE_LAMBDA,
                seeds=CFG["seeds"]),
    full=dict(),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=declared_stages(), gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
