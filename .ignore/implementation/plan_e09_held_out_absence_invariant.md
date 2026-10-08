# Implementation Plan: Restore E09's honest-absence checks for runs without held-out predictions

**Feature Name:** `e09-held-out-absence-invariant`
**Plan Status:** 🟢 Completed 2026-10-07
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **B2**.

**Target Files:**
- `src/render/example/models/TrainingReplayModel.cpp` (`RegisterInvariants`, around `:1027-1068`).
- `tests/render/examples/test_training_replay_model.cpp`.

**Architectural References:**
- `plan_invariant_not_applicable_status.md` §3.4: remove a vacuous registration only with a justification, and never lose real checks.
- `plan_example_step_player_framework.md` §2.1: every visual claim is a live invariant.

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07 by diff against HEAD `6fc4818`)
HEAD's `e09_held_out_state_is_honest` had a `!heldOutAvailable_` branch with three genuine checks:
1. `heldOut_` is empty ("no prediction file matched yet held-out views are loaded");
2. `StepCount(kLevelPerHeldOutView) == 1`;
3. `HeldOutUnavailableReason() == kHeldOutUnavailable`.

To avoid the new vacuity rule, the invariant is now registered only `if (heldOutAvailable_)`. On every run without predictions, including the CTest bound fixture `e09_bound_run_fixture`, none of the three checks runs any more.

### 1.2 Scope
1. Keep the conditional registration for the populated case.
2. Add `e09_held_out_absence_is_honest`, registered when `!heldOutAvailable_`. It returns Pass or Fail on the three checks at every step, so it is always applicable and does not trip the vacuity rule.
3. Add negative tests that inject each of the three violations.

### 1.3 Non-Goals
- Producing held-out predictions in the fixture (that belongs to `dataset-fingerprint-chain` / `pipeline-e2e-acceptance-suite`).

## 2. Golden Rules
- An honest-absence check is a real check: it evaluates the absent state, and it is never n/a.
- The registration decision happens after `SetMesh` → `Load()`. The shell calls `SetMesh` before `RegisterInvariants` (`ExampleShell.cpp:746` vs `:780`), so `heldOutAvailable_` is known by then.

## 3. Baseline
- `training_replay_model` and `training_replay_model_bound` pass.
- `verify_nosp_ex_training_replay` passes with 5 invariants (snapshot header "invariants (5: 5 ok, 0 red, 0 n/a)").

## 4. Staged Implementation
**Stage 1, Item 1:** The new invariant body is the HEAD branch, verbatim, returning `CheckResult::Pass("held-out absent and reported: " + kHeldOutUnavailable)` when all three hold.
**Stage 2, Item 1:** Register it in the `else` of the existing `if (heldOutAvailable_)`.
**Stage 3, Item 1:** Model test on the bound fixture: the invariant is present, Pass on every step, and the P/F/A count is updated (6 invariants).
**Stage 3, Item 2:** Negative tests through a test-only seam (friend or test hook):
- inject one stray held-out row → Fail naming it;
- force 2 held-out steps → Fail;
- alter the reason → Fail.

Each must make `--verify-all-levels` exit 1.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | bound fixture | absence invariant Pass on all steps; the vacuity rule is not tripped |
| N | 3 injections | each Fails, and verify exits 1 |
| I | `verify_nosp_ex_training_replay` | green, with 6 invariants |
| D | snapshot JSON | deterministic |

## 6. Acceptance Criteria
- On a run without predictions, all three HEAD checks are evaluated on every step.
- Each one demonstrably fails when violated.
- The full CTest is green.

## 7. Result (2026-10-07)

All staged items are implemented and verified.

**Stage 1, Item 1 — the invariant body.** `e09_held_out_absence_is_honest` in
`src/render/example/models/TrainingReplayModel.cpp` (§2b, registered in the new `else` of the
former `if (heldOutAvailable_)`) restores the three checks and returns `Pass` or `Fail` on every
step; it has no `NotApplicable` path, so it cannot trip the vacuity rule. On success it reports
`held-out absent and reported: unavailable: no held-out predictions for this run`.

**Stage 2, Item 1 — registration.** The populated `e09_held_out_state_is_honest` keeps its
existing body and its `if (heldOutAvailable_)` guard; the absence invariant is registered in the
`else`, so every run registers exactly six invariants either way.

**Stage 3, Item 1 — positive test.** The bound fixture now reports 6 invariants
(`invariants.Count() == 6`), the absence invariant is green on every step, and the level walk
reports 0 n/a.

**Stage 3, Item 2 — negative tests.** A test-only fault seam
(`TrainingReplayModel::HeldOutAbsenceFault` + `SetHeldOutAbsenceFaultForTest`, applied by `Load()`)
lets a test corrupt the honest-absence state exactly the way a regression would. Three injections
are each caught, both by the registry walk (`FirstFailure()` names
`e09_held_out_absence_is_honest`) and by the real headless shell path, which exits 1 naming it:
- `StrayRow` — a held-out row exists although no prediction file matched;
- `ExtraStep` — the unavailable held-out level reports two steps instead of one;
- `ClobberedReason` — the reason no longer names the missing file.

The un-injected baseline in the same test is green (`--verify-all-levels` → `VERIFY OK`, exit 0),
so each exit 1 is attributable to the injected fault alone.

**Evidence (build-j, 2026-10-07).**

```
ctest --test-dir build-j -C Release -R "training_replay_model|verify_nosp_ex_training_replay" --output-on-failure
  1/4 e09_bound_run_fixture ............ Passed  34.48 sec   (fixture regenerated from scratch)
  2/4 verify_nosp_ex_training_replay ... Passed   0.10 sec
  3/4 training_replay_model ............ Passed   0.22 sec
  4/4 training_replay_model_bound ...... Passed   0.44 sec
  100% tests passed out of 4
```

```
nosp_ex_training_replay --verify-all-levels --run-dir <bound_run>
  verify training_replay: level 0 'per-epoch', 3 steps x 6 invariants
  verify training_replay: level 1 'per-held-out-view', 1 steps x 6 invariants
  VERIFY OK (4 steps, 24 checks: 24 pass, 0 red, 0 n/a, 2 level(s))       [exit 0]
```

`training_replay_model` = 59 checks / 0 failures; `training_replay_model_bound` = 104 checks /
0 failures, including the three fault cases:

```
  absence fault held-out rows    -> red 'e09_held_out_absence_is_honest', --verify-all-levels exit 1
  absence fault two steps        -> red 'e09_held_out_absence_is_honest', --verify-all-levels exit 1
  absence fault nameless reason  -> red 'e09_held_out_absence_is_honest', --verify-all-levels exit 1
```

**Note on the seam.** The fault is inert unless a test sets it (`ApplyHeldOutAbsenceFaultForTest`
returns immediately for `None`), so no real run can observe it. §3.4's rule is honoured: the
registered check is a genuine always-applicable one, and nothing it replaced was lost.
