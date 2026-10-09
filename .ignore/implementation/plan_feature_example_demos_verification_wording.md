# Implementation Plan: Verifiable Stage-3 Verification Wording for the Feature/Example Demos Plan

**Feature Name:** `feature-example-demos-verification-wording`
**Plan Status:** ✅ Done (2026-10-08)
**Target Files:**
- `.ignore/implementation/plan_feature_example_demos.md` (stage 3 item 3.2; stage 1 "✅ Completed (verified …)" annotation)
- The six example/demo CTest targets the plan claims to verify (evidence collection only — build/run, no source edits)
**Architectural References:**
- Backlog entry: `feature-example-demos-verification-wording` in `.ignore/todo/todo.md`
- Companion entry: `smoke-flag-edge-case-semantics-diverge` (the demos disagree about the flag this wording must name)
- Plan Prompt STEP 1.6 (definite acceptance criteria): `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`plan_feature_example_demos.md` stage 3 claims visual and headless verification of "all 6 targets" but never names the invocation, so "verified" means nothing reproducible. The stage 1 annotation (`✅ Completed (verified 2026-10-05: … --smoke clean-shutdown pass)`) records neither the command nor a frame count, and one stage-2 demo did not terminate under the flag — the same claim held for stage 1 by luck of implementation rather than by a check anyone could re-run. The demos also disagree about the flag's edge semantics (tracked separately in `smoke-flag-edge-case-semantics-diverge`).

### 1.2 Goals
- Stage 3 states the exact command that constitutes headless verification, so "verified" means one reproducible thing.
- Stage 3's completion claim is checkable rather than asserted: per-target exit code and output line recorded as evidence.

### 1.3 Non-Goals
- Fixing the demos' flag semantics (owned by `smoke-flag-edge-case-semantics-diverge`).
- Changing any demo source, CMake target, or CTest registration.
- Planning mode: this entry's edits are documentation-only and confined to `.ignore/implementation/plan_*.md`.

## 2. Architectural Principles & Golden Rules
- **Evidence, not assertion:** every "verified" claim carries the literal command, exit code, and output line.
- **One definition of verified:** `<target> --smoke 30` → exit 0 and an `SMOKE OK` line (align with the shared smoke convention).
- **No retroactive luck:** a claim that cannot be re-run is rewritten or withdrawn, never kept.
- **English only**; existing plan structure (stages, items) preserved.

## 3. Already-Implemented / Baseline State
- `plan_feature_example_demos.md` exists with stage 1 annotated completed-but-unspecified and stage 3 phrased as an unqualified "all 6 targets" claim.
- Stage 2 work is already evidenced per-target (the model the stage-1 note should follow).
- The demos build to `build/examples/`; the shared `--smoke` parse exists but its edge semantics are in flux (see companion entry).

## 4. Staged Implementation Breakdown

### Stage 1: Define the Verification Contract
- ✅ **Stage 1, Item 1 (`document-smoke-invocation`):** Rewrite stage 3 item 3.2 to name the literal command: `<target> --smoke 30` → exit code 0 and an `SMOKE OK` output line; state that a timeout or missing `SMOKE OK` is a failure, not a pass.
- ✅ **Stage 1, Item 2:** Enumerate the six targets explicitly in stage 3 (target names, not the number "6"), so adding/removing a target forces the wording to change.

### Stage 2: Collect Per-Target Evidence
- ✅ **Stage 2, Item 1 (`record-per-target-evidence`):** Run the stage-3 command against each of the six targets; record per target: exact invocation, exit code, observed `SMOKE OK` line (or the failure), and date.
- ✅ **Stage 2, Item 2:** Re-run the stage-1 trio under the same recorded command and replace the unspecific 2026-10-05 annotation with the concrete command + results — or, if a target cannot be made to terminate under the flag, withdraw the claim and note why (the entry's Note explicitly allows either).
- ✅ **Stage 2, Item 3:** Append the evidence table to stage 3 of `plan_feature_example_demos.md` in the same style as its stage-2 evidence.

### Stage 3: Verification of the Wording Itself
- ✅ **Stage 3, Item 1:** Pick one recorded evidence row at random and re-run it verbatim — the outcome must match the recorded exit code and output line (the wording is executable).
- ✅ **Stage 3, Item 2:** Grep `plan_feature_example_demos.md` for remaining bare claims ("all 6 targets", "verified" without a command) — none remain in stage 3 or the stage 1 annotation.
- ✅ **Stage 3, Item 3:** Confirm the entry's `Done when`: stage 3 names the command and every target's verification result is recorded against it.

**Completion note (2026-10-08):** all stages done. The six direct runs of `<target> --smoke 30` from the repository root all exited 0 with a `SMOKE OK` stdout line (no failures), cross-checked by `ctest -R '^smoke_(...)$'` (6/6 passed); one recorded row (`nosp_viewer_presets_demo`) was re-run verbatim and reproduced exit 0 + `SMOKE OK`; the grep for bare claims found none in stage 1/stage 3. Evidence table lives in stage 3 of `.ignore/implementation/plan_feature_example_demos.md`.

## 5. Definite Acceptance Criteria
1. Stage 3 contains the literal command `<target> --smoke 30` with its pass conditions (exit 0 + `SMOKE OK`).
2. All six targets are named, each with invocation, exit code, and output line recorded.
3. The stage 1 "verified" annotation is backed by a re-runnable command, or its claim is withdrawn with a reason.
4. Zero unqualified "verified"/"all N targets" claims remain in the plan's stage 1/stage 3 text.
5. Re-running any recorded evidence row reproduces its recorded result.
