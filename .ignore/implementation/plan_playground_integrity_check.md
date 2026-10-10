# Plan: Playground integrity check

- **Feature:** `playground-integrity-check`
- **Plan Status:** 🟢 Completed (2026-10-10)
- **Written:** 2026-10-10
- **Backlog:** `.ignore/todo/todo.md` → "🚨 BLOCKER: Fake data in playground flows" → `playground-integrity-check`; mirrored in `.ignore/todo/todo_models_ml.md`
- **Sibling:** `playground-fake-data-purge` (`plan_playground_fake_data_purge.md`). That plan owns the rule-9 patterns (`playground/_shared/rule9_patterns.py`, already in the tree) and the `playground_rule9_lint` CTest. This plan **reuses** the module and does not redefine any pattern.
- **Target files:**

| File | Change |
|---|---|
| `playground/check_integrity.bat` | **new**: entry point; `check_integrity.bat [IDEA ...] [--static] [--json]` |
| `playground/_shared/integrity.py` | **new**: the checker (5 checks + launcher check), one result per idea |
| `playground/_shared/gate_spec.py` | **new**: machine-readable gate (`GateSpec`) and the only allowed way to turn rows into a verdict |
| `playground/_shared/pipeline.py` | code hash in the resume fingerprint; provenance block in `verdict.json`; `Pipeline(gate_spec=...)` |
| `playground/_shared/flow_common.py` | `run()` records every binary it launches (ledger); `write_verdict(..., provenance=...)` |
| `playground/_shared/compare_all.py` | `integrity` column; a PASS/FAIL without integrity OK is not shown as a result |
| `playground/NN_*/run_all.bat` (all 17) | call the checker before the flow; ideas 13–17 also move to the `goto :stub` form |
| `playground/NN_*/scripts/run_flow.py` | declare `gate_spec`; the deciding stage decides through `GateSpec.evaluate` |
| `playground/PLAYGROUND_RULES.md` | rule 10 (integrity) |
| `tests/lint/test_playground_integrity.py`, `tests/lint/fixtures/integrity/` | **new**: self-test on 6 seeded bad flows + 1 good flow |
| `CMakeLists.txt` | CTest `playground_integrity_selftest` (LABELS `lint`), next to `playground_rule9_lint` |

- **Architectural references:** `PLAYGROUND_RULES.md` rules 2–5, 8, 9; `.agents/AGENTS.md` §5 "Every flow obeys PLAYGROUND_RULES.md"; `architectural_solution.md` §5 (milestone gates are decided from measured runs only).

## 1. Problem & scope

A flow currently certifies itself. Each failure below happened, and nothing outside the flow caught it:

| Failure | Where it happened |
|---|---|
| Invented costs and a trained model that was never scored produced PASS | ideas 02–07 (`todo.md` evidence table, 2026-10-09) |
| The launcher returned 0 on FAIL (`exit /b %errorlevel%` inside an `if exist (...)` block, expanded at parse time) | idea 07 (fixed); **ideas 13–17 still have it** (`grep '^if exist.*('` on 2026-10-10) |
| The gate says "for every K and both workloads", but the code passes when **any** pair passes (`passed_pairs > 0`) | idea 11 (`run_flow.py:32-35` vs `:191`) |
| A quick or artifact-less number was quoted as a verdict | idea 08 (withdrawn) |
| **Stale resume:** after the fake code was replaced, a quick run resumed the fake stages from `state.json` and published their invented numbers again | idea 03, 2026-10-10 (execution log of `plan_fake_data_idea_03.md`). The cause is in `pipeline.py`: the resume fingerprint hashes params, dataset and stage names, **not code**, so editing a stage's body does not invalidate its recorded outputs |
| Near-unfailable gate (depth-2 vs depth-1), 48 views, 1 seed | idea 09 |

**Scope:** one external checker that is the same for every idea, called automatically by both launch points; the pipeline changes it needs to have evidence to check (code hash, provenance, gate spec); and the stale-resume fix.

**Non-goals:**
- No new rule-9 patterns (owned by the purge plan).
- No re-running of flows. The checker reads code and `_output/`, and runs launchers only against **stub** flows.
- No fixing of individual idea gates. Idea 11's mismatch is reported BROKEN here and fixed under `playground-issue-idea-11`.
- No human-judgement replacement: `verdict-is-not-trivial` flags for review and never fails a flow.

## 2. Principles

1. **Not self-certifying.** The checker lives in `_shared/` and `check_integrity.bat` and imports nothing from an idea folder. It parses idea code with `ast` and never executes it.
2. **Fail closed.** A check that cannot decide (unparsable file, missing provenance) returns BROKEN with "cannot verify: ...", never OK.
3. **Statuses:** `OK`, `BROKEN: <reason>`, `REVIEW: <reason>` (only `verdict-is-not-trivial`), `N/A: <reason>` (e.g. no verdict on disk yet).
4. **Evidence over inference.** Freshness and provenance come from hashes recorded at run time, not from file mtimes alone (mtimes change with git checkouts).
5. **Cheap pre-run.** The checks `run_all.bat` runs before a flow are static and finish in < 2 s per idea.

## 3. Baseline (verified 2026-10-10)

- `pipeline.py`: the fingerprint is `sha256({params, dataset, stages})[:16]`, with no code. `verdict.json` (`flow_common.write_verdict`) has no provenance: no code hash, no binary list, no resumed-stage list.
- `rule9_patterns.py` exists (237 lines): `check_file`, `check_files`, `decorative_check`, `tree_files`, `RULES`, `WARNING_RULES = {"decorative-training"}`. CTest `playground_rule9_lint` is registered (`CMakeLists.txt:1502-1507`).
- `compare_all.py` already shows `VOID` for archived `verdict.voided-*.json` files and flags a launcher exit code that disagrees with `verdict.json`.
- Launchers: 01–12 use the safe form; 13–17 still have the block form.
- Gates are free text (`Pipeline(gate="...")`). Decisions are hand-written (`ctx.decide("PASS" if passed == len(rs) else "FAIL", ...)` in `stages.m2_summary`; idea 11 uses `elif passed_pairs > 0`).

## 4. Staged implementation

### Stage 1 — Contracts

**Stage 1, Item 1 — `GateSpec`** (`playground/_shared/gate_spec.py`):
```python
@dataclass(frozen=True)
class GateSpec:
    quantifier: Literal["every", "any", "at_least"]   # over the unit rows
    unit: str                    # e.g. "seed x split", "K x workload"
    metric: str                  # key in each row, e.g. "meanEta"
    op: Literal[">=", ">", "<=", "<"]
    threshold: float
    at_least: int | None = None  # only with quantifier == "at_least"
    min_units: int = 1           # expected row count in full mode (missing rows -> verdict cannot be PASS)
    baseline: str = ""           # what the metric is compared against, in words
    baseline_nested: bool = False   # True when the model's choice space contains the baseline (depth-2 ⊇ depth-1)
    min_views_full: int = 256
    min_seeds_full: int = 3

    def evaluate(self, rows: list[dict]) -> GateResult: ...   # the ONLY way to get PASS/FAIL
    def describe(self) -> str: ...                             # canonical sentence for README / verdict.json

@dataclass(frozen=True)
class GateResult:
    verdict: Literal["PASS", "FAIL"]; passed: int; total: int; detail: str
```
`ctx.decide_gate(result: GateResult, report=...)` wraps `ctx.decide`. A pre-check gate (headroom audit → `GateFailed`) is a second `GateSpec` with the same evaluation path.

**Stage 1, Item 2 — provenance in `verdict.json`** (new key, written by `Pipeline._verdict`):
```json
"provenance": {
  "flow_sha256": "<run_flow.py>", "shared_sha256": "<sorted _shared/*.py>",
  "git_commit": "<HEAD or null>", "git_dirty": true,
  "binaries": [{"path": "build/bin/nosp_eval.exe", "sha256": "...", "stage": "eval"}],
  "stages": [{"name": "eval", "status": "ran|resumed", "code_sha256": "...", "finished_utc": "..."}],
  "gate_spec": {...}, "units": {"views": 6000, "seeds": 3},
  "predictions": [{"csv": "...", "model_sha256": "...", "onnx": "..."}]
}
```
`flow_common.run()` appends each launched executable (path and sha256, hashed once per process) to a per-run ledger, which is how `binaries` gets filled. `predictions` is filled by the purge plan's `S.onnx_predictions` from the CSV v1 header.

**Stage 1, Item 3 — stale-resume fix.** The resume fingerprint adds `flow_sha256` and `shared_sha256`. Each stage record in `state.json` stores `code_sha256`. A stage is resumable only if its recorded `code_sha256` equals the current one; otherwise it and all later stages re-run. This prevents the idea-03 incident; check C4 detects any verdict produced before the fix.

**Stage 1, Item 4 — checker API** (`playground/_shared/integrity.py`):
```python
CHECKS = ("no-fake-data", "launcher", "exit-code-propagates", "verdict-matches-gate",
          "verdict-is-legitimate", "verdict-is-not-trivial")
STATIC = ("no-fake-data", "launcher", "verdict-matches-gate")   # pre-run set

@dataclass(frozen=True)
class CheckResult:
    check: str; status: Literal["OK", "BROKEN", "REVIEW", "N/A"]; reason: str; evidence: str  # file:line

def check_idea(idea: Path, *, static_only: bool) -> list[CheckResult]: ...
def summarize(results) -> str:  # "OK" | "BROKEN: <first broken reason>" | "REVIEW: <reason>"
```
CLI: `python integrity.py [IDEA ...] [--static] [--json]`. Exit 0 when nothing is BROKEN, 1 otherwise; REVIEW and N/A do not fail. `--json` prints one object per idea for `compare_all.py`.

### Stage 2 — Checks and wiring

**Stage 2, Item 1 — the checks.**

| ID | Check | Static | BROKEN when |
|---|---|---|---|
| C1 | `no-fake-data` | yes | `rule9_patterns.check_files(idea/scripts/*.py)` returns any violation not in `WARNING_RULES`; `decorative-training` → BROKEN as well (the todo lists "trained model never evaluated" as a no-fake-data failure; the lint keeps it as a warning) |
| C2 | `launcher` | yes | `run_all.bat` has `%errorlevel%` inside a parenthesised block; or does not call `check_integrity.bat` before the flow; or does not end with `exit /b %errorlevel%` on the flow line |
| C3 | `exit-code-propagates` | no | in a scratch copy (`playground/_cache/integrity/<idea>/` holding the copied `run_all.bat`, a stub `_shared/env.bat` that sets `NOSP_PY`, a stub `check_integrity.bat` exiting 0, and a stub `scripts/run_flow.py` exiting `N`), the launcher does not return `N` for each N ∈ {0, 1, 3, 4}, or the stub branch (no `run_flow.py`) does not return 3. No junctions to the real venv/build are needed: the stubs use the interpreter the checker runs under. The scratch copy is deleted afterwards. |
| C4 | `verdict-matches-gate` | yes | the Pipeline has no `gate_spec`; or any `ctx.decide(` call's verdict argument is not derived from a `GateSpec.evaluate(...)` result (AST def-use inside the deciding function); or the README's declared gate sentence ≠ `gate_spec.describe()` (rule 4: README declares it); or the free-text `gate` contains a quantifier word ("every", "each", "all", "both") while `gate_spec.quantifier` is `any`, or vice versa |
| C5 | `verdict-is-legitimate` | no | for `_output/<idea>/full/verdict.json`: `mode != "full"`; no `provenance` (verdict predates this plan → BROKEN "cannot verify, re-run"); `flow_sha256`/`shared_sha256` ≠ current files; any listed binary's sha256 ≠ current `build/bin` file; any stage `resumed` with `code_sha256` ≠ current (the idea-03 case); gate units `total < gate_spec.min_units`; for a flow whose `gate_spec.metric` comes from a model (declared `model_scored=True`), no `predictions` entry, or a `model_sha256` that is not the hash of an ONNX exported in the same run. A quick verdict alone → `N/A: quick only (rule 5)`; no verdict → `N/A: not run`; only `verdict.voided-*` → `N/A: VOID` |
| C6 | `verdict-is-not-trivial` | no | never BROKEN. **REVIEW** when `baseline` is empty, `baseline_nested` is true, `units.views < min_views_full`, or `units.seeds < min_seeds_full` |

C1, C2 and C4 make up the pre-run set. C3, C5 and C6 run from `check_integrity.bat` without `--static`, from `compare_all`, and in CTest.

**Stage 2, Item 2 — `run_all.bat` wiring** (all 17; block form replaced by the idea-08 `goto` form):
```bat
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict
if errorlevel 1 exit /b 1
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%
:stub
...
```
With `--write-verdict`, a BROKEN idea gets `verdict.json` = `ERROR`, detail `integrity BROKEN: <reason>` (rule 3: every exit 1 writes a verdict). The quick/full target directory follows whether `--quick` is among the forwarded args. An existing `verdict.json` in that mode is renamed `verdict.superseded-<utc>.json` first, so the record is kept.

**Stage 2, Item 3 — `compare_all.py`.** A new `integrity` column from `integrity.py --json` (full set, not just the static checks). A row whose verdict is PASS/FAIL and whose integrity is not OK shows its verdict as `UNTRUSTED (PASS)` / `UNTRUSTED (FAIL)` and is counted under `UNTRUSTED`, never under PASS/FAIL. Exit code 1 if any idea is BROKEN (in addition to the existing ERROR / exit-mismatch rule). REVIEW is printed but does not change the exit code.

**Stage 2, Item 4 — migrate flows to `GateSpec`.** Each existing deciding stage is rewritten to call `GateSpec.evaluate`, with the spec matching the **declared** gate text. The README gate sentence is regenerated from `describe()` only where it is word-for-word equivalent. Where the declared text and the code disagree, the declared text wins and the change is noted in that idea's README. Idea 11 then FAILs or PASSes on "every pair", and this becomes its `playground-issue-idea-11` result. `stages.m2_summary` gets `GateSpec("every", "seed x split", "meanEta", ">=", required_eta, min_units=len(splits)*3, model_scored=True)`.

**Stage 2, Item 5 — rule 10** in `PLAYGROUND_RULES.md`: "A verdict counts only if `check_integrity.bat` reports OK for that idea against the run that wrote it. `compare_all` shows any other PASS/FAIL as UNTRUSTED. The checker is external to every flow; a flow may not import, skip, or reimplement it." Rule 8 also gains: "the deciding stage decides through `GateSpec.evaluate`".

### Stage 3 — Verification

`tests/lint/test_playground_integrity.py <repo_root>` (CTest `playground_integrity_selftest`, LABELS `lint`, TIMEOUT 300) runs on fixture flows under `tests/lint/fixtures/integrity/`:

| HTP | Fixture | Expected |
|---|---|---|
| N1 | `noise_cost/`: eval writes `opt + (sah - opt) * (0.1 + 0.05*np.random.randn(n))` | C1 BROKEN `oracle-plus-noise` |
| N2 | `block_errorlevel/`: launcher with `exit /b %errorlevel%` inside `if exist (...)` | C2 BROKEN; C3 BROKEN (stub exit 4 → launcher 0) |
| N3 | `any_vs_every/`: gate text "for every pair", spec `quantifier="any"` / code `passed > 0` | C4 BROKEN |
| N4 | `quick_as_full/`: `full/verdict.json` containing `"mode": "quick"` | C5 BROKEN |
| N5 | `stale_resume/`: verdict whose `provenance.stages[*].code_sha256` ≠ current `run_flow.py` | C5 BROKEN `resumed stage from older code` |
| N6 | `decorative/`: trains a model, but eval never reads its outputs | C1 BROKEN `decorative-training` |
| G1 | `good/`: real-shaped flow with a `GateSpec`, safe launcher, and fresh provenance | all OK; C6 OK |
| G2 | idea 01 (real tree, read-only) | C1, C2, C3, C4 OK; C5 per its on-disk verdict (`N/A` or OK after a re-run) |
| I1 | today's tree: `integrity.py --json` over all ideas | 02–07 never `OK` with a PASS/FAIL (they are VOID/INCOMPLETE or BROKEN); 11 → C4 BROKEN; 13–17 → C2 BROKEN until Stage 2 Item 2 lands |
| I2 | pipeline unit test: run a 2-stage toy flow, edit stage 1's body, re-run | stage 1 re-runs (not `resumed`) — Stage 1 Item 3 |
| P1 | performance | `--static` over all 17 ideas < 30 s total on the dev machine |

The checker adds no C++ and nothing to any query or render loop, so allocation and `BruteForceIndex` parity tests do not apply. The C++ side is covered by the measured tools it checks for (`nosp_pred_eval` P1–P9 in the purge plan).

## 5. Acceptance criteria

1. `check_integrity.bat` runs on all 17 ideas, and every check returns OK / BROKEN / REVIEW / N/A with file:line evidence.
2. Every `run_all.bat` calls it before the flow. A BROKEN idea exits 1 with an `ERROR` verdict naming the reason and never reaches a gate.
3. `compare_all.bat` shows the integrity column, and no row shows a plain PASS/FAIL unless integrity is OK.
4. `playground_integrity_selftest` is green and catches N1–N6 with the right reasons.
5. The stale-resume path is closed: I2 passes, and an old verdict built on resumed stages is reported BROKEN.
6. Rule 10 is in `PLAYGROUND_RULES.md`. 0 new warnings in the lint tests.

## 6. Execution log (2026-10-10, agent_fake_data_program Phase 2B)

All acceptance criteria 1–6 hold. `ctest -R "playground_(rule9|integrity)"` → 2/2 pass (#54, #55); the self-test asserts 34 conditions.

- [x] **Stage 1 Item 3 — stale-resume fix** (`pipeline.py`): the fingerprint includes `sha256(flow_sha256 + shared_sha256)`; every stage record stores `code_sha256`, and a mismatching record is never resumed. Verified twice: I2 (toy flow: ran → resumed → edit → ran), and a live idea-09 quick run, where a `_shared` edit re-ran all 6 stages and the next run resumed all 6.
- [x] **Stage 1 Item 2 — provenance** in every pipeline `verdict.json`: `flow_sha256`, `shared_sha256`, `git_commit`/`git_dirty` (read-only `git rev-parse` / `git status --porcelain`), `binaries` (path + sha256 + stage, from the `fc.run` ledger), `stages` (ran/resumed + `code_sha256`), `gate_spec`, `units`, `predictions` (filled by the purge plan's ONNX stages once they exist).
- [x] **Stage 1 Item 1 — `GateSpec`** (`_shared/gate_spec.py`), `ctx.decide_gate`, and `run_flow.py --describe-gate` (prints gate + spec, runs no stage).
- [x] **Stage 1 Item 4 / Stage 2 Item 1** — `_shared/integrity.py` + `playground/check_integrity.bat`, checks C1–C6.
- [x] **Stage 2 Item 2** — all 17 `run_all.bat` rewritten to one canonical body (checker first, `goto :stub`); 13–17 no longer have the parse-time `%errorlevel%` bug. C3 passes on all 17.
- [x] **Stage 2 Item 3** — `compare_all.py` integrity column; a PASS/FAIL of a BROKEN idea shows `UNTRUSTED (...)`; exit 1 while any idea is BROKEN.
- [x] **Stage 2 Item 4** — every deciding site migrated (01 via `S.m2_summary`, 07, 08, 09, 10, 11, 12, 15, 16, 17). No direct `ctx.decide(` remains in any flow.
- [x] **Stage 2 Item 5** — rule 10 added to `PLAYGROUND_RULES.md`; rule 8 now requires `GateSpec` and documents code-hashed resume.
- [x] **Stage 3** — `tests/lint/test_playground_integrity.py` + `tests/lint/fixtures/integrity/` (G1 good; N1 noise_cost, N2 block_errorlevel, N3 any_vs_every, N4 quick_as_full, N5 stale_resume, N6 decorative, plus N7 direct_decide); CTest `playground_integrity_selftest` (LABELS `lint`, venv interpreter). P1: static set over 17 ideas in 21.4 s.

**Deviations from the plan text (decided during execution):**
1. C4 does **not** require the README gate sentence to equal `GateSpec.describe()`; that would have forced rewriting every README. Instead: (a) no direct `ctx.decide(` anywhere (AST); (b) a deciding flow must declare a `GateSpec`; (c) the spec's `quantifier_phrase` must be quoted verbatim from the Pipeline gate text, must **name the spec's own unit** (so idea 11's inner "at least one depth level" clause cannot license an any-pair decision; this loophole was found and closed during testing), and its quantifier word must match the spec's quantifier.
2. `GateSpec` grew beyond the plan: a tuple of `criteria` per unit (conjunctive gates such as 15/16), `required_units` (07: the bunny must pass), `RUN_UNIT = "run"` for single-row gates, and `evaluate(rows, expected=...)` so quick runs check their own row count.
3. The binary ledger excludes the venv interpreter. C++ tools launched **inside** a Python helper script (not via `fc.run`) are not recorded. This is a known gap.
4. `fc.run` now turns an `OSError` at launch into `StepFailed`. Before this change, an unlaunchable binary crashed the flow without the ERROR verdict rule 3 requires.

**Gate semantics changed by the migration (declared text wins, rule 4).** No full run has been made under the new code:
- 11: decides on **every** (K, workload) pair. The old code passed on any pair, and its full PASS 3/6 would be a FAIL.
- 15: `axis_accuracy > 0.995` and `offset_mae < 0.005`, as declared. The old code used `>=` / `<=`.
- 16: adds the declared "beats AA-SAH" condition, and a missing metric now fails. The old code defaulted latency to 0 µs. "View-smoothness regularized" is a training property, not a measured criterion; it is noted in the verdict detail.
- 17: mean LOMO η ≥ 0.20 with 5 folds, as declared. The old code also passed on pooled η alone and added an undeclared cost-ratio bound; both are now reported only.
- 08: G2 is one pooled row with the four declared conditions. Until the eval stage measures them, the summary ends INCOMPLETE. It never decided before, because the eval stage calls a non-existent `nosp_eval --depthplane`.
- 07: same verdict semantics (bunny + ≥ 1 contrasting mesh). The redundant `GateFailed` branch is gone.

**Consequences on today's tree:** every pre-existing PASS/FAIL full verdict (01, 09, 10, 11, 12, 15, 16, 17) is BROKEN "no provenance", and `compare_all` shows them as UNTRUSTED until each flow is re-run. Full re-runs need the user's approval.

**Environment incident:** an interrupted foreign build at 15:15 left 6 corrupt executables in `build/bin` ("Exec format error": `nosp_depthplane_datagen`, `nosp_headroom_audit_tests`, `nosp_hier_datagen`, `nosp_partitioner_gradient`, `nosp_recursive_eval`, `nosp_validity_heatmap`). They were deleted and rebuilt with `cmake --build build --target ...` once no foreign ninja was running. The first attempt stopped on a transient compile failure; the retry succeeded, and all 13 binaries now have valid PE headers.
