# Implementation Plan: Pin the exact pass / fail / n/a counts for every example

**Feature Name:** `example-pfa-counts-pinned-all`
**Plan Status:** ✅ Done (2026-10-16)
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **W4**. This is `invariant-not-applicable-status` Stage 3, Item 3 ("every example").

**Target Files:**
- `tests/render/examples/test_{mesh_asset,camera_rays,candidate_sweep,forced_build,split_gallery,training_replay,instance_culling,compare_backends}_model.cpp`.
- `tests/render/test_invariant_panel.cpp`: the self-test example's counts.

**Architectural References:** `plan_invariant_not_applicable_status.md` §3.3 and HTP `I`.

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07)
Exact `--verify-all-levels` P/F/A strings are pinned only for E02 (`959/0/115`, `test_fibonacci_orbit_model.cpp:311-314`), E06 (`169/0/31`), E08 (`15036/0/15000`) and E10 (`469/0/35`).

The other 9 are not pinned: self-test, E01, E03, E04, E05, E07, E09, E11 and E12. If one of their invariants silently became n/a, or one stopped being registered, the "0 red" assertions would still pass.

### 1.2 Scope
1. Measure P/F/A for the 9 with `--verify-all-levels` on the CTest configuration, e.g. E09 with the bound fixture `--run-dir`.
2. Assert the exact summary string (steps, checks, pass, red, n/a, levels) in each model test, through the existing `RunWithStreams` path the E02 test uses.
3. Record the full 13-row table in the entry's Result.

### 1.3 Non-Goals
- Changing any invariant. If the measured counts reveal a defect, file it separately.

## 2. Golden Rules
- Numbers are measured first, then pinned. Never derive them by reasoning alone.
- E09's count changes when `e09-held-out-absence-invariant` lands; whichever lands second updates the pin.

## 3. Baseline
- The verify counts from 2026-10-07 for the 9 are (steps / checks), e.g. E01 6/30, E03 272/2,720, E04 2,768/13,840, E05 60/240, E07 17/68, E11 36/432, E12 60/600.
- These must be re-measured: the P/F/A split was not recorded for these 9.

## 4. Staged Implementation
**Stage 1, Item 1:** A small script runs all 13 with `--verify-all-levels` and writes the table to `.ignore/benchmark_results/example_pfa_counts.md`, with the commands.
**Stage 2, Item 1:** Add the 9 pinned assertions.
**Stage 3, Item 1:** Mutation check: temporarily make one E04 invariant return n/a in a scratch build, and confirm the pinned test fails. Record the result, then revert in the scratch build only.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| I | 13 model tests | exact P/F/A strings |
| G | mutation | a silently-n/a invariant fails its pin |
| E | `example_pfa_counts.md` | 13 rows + commands |

## 6. Acceptance Criteria
- All 13 examples have their exact P/F/A pinned.
- The mutation check is demonstrated.
- All CTests are green.

## Execution log 2026-10-16
- Measured all 13 with `--verify-all-levels` (CTest command lines): every model-test pin equals the measurement; the selftest is pinned by its `verify_` CTest regex; E09 (bare run) is red by design on an unbound run and pinned with the bound-run fixture (24 / 0 / 0).
- Table regenerated (E07 21 / 105 / 73 / 32 after the family tiles) with the n/a justification restored and extended.
- Mutation check demonstrated (`example_pfa_mutation_check.md`).
