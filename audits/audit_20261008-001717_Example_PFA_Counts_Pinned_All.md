# Audit: example-pfa-counts-pinned-all

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)** — Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)** — Core work is safe and operational. Review non-blocking suggestions only if requested.
> - **Case 3: Verdict MEDIUM / NEEDS WORK** — Execute the Prioritized Action List, re-run tests, update the audit.
> - **Case 4: Verdict BAD** — **Halt dependent work.** Resolve critical items in the Prioritized Action List immediately.
> - **Case 5: Verification Blocked** — Resolve build/test environment, re-audit.

- **Date:** 2026-10-08 00:17 (local)
- **Scope:** `.ignore/implementation/plan_example_pfa_counts_pinned_all.md`, `.ignore/todo/todo.md` (entry `example-pfa-counts-pinned-all`), `.ignore/benchmark_results/example_pfa_counts.md` (untracked), and `git diff` of the 13 model/panel test files the plan names as targets.
- **Target/Oracle:** `plan_example_pfa_counts_pinned_all.md` §1-6.
- **Method:** Static read of the plan (status: `🟡 Planned`), the todo.md entry and its sub-tasks, the `example_pfa_counts.md` table, and `git diff` of all 13 `tests/render/examples/test_*_model.cpp` + `tests/render/test_invariant_panel.cpp` files against HEAD. No build was run (not needed — the question is whether the claimed artifacts exist and are consistent, which is answerable from source/diff alone).
- **Overall verdict:** BAD
- **Alignment score:** 31% (2 met, 3 partial, 4 missed of 9, weighted; see table)

## Summary
This task, as claimed in the brief ("pins exact pass/fail/n/a counts for 9 examples... and proves a silently-n/a check would be caught"), **is not done**, and nothing in the repository claims it is done. The plan file's own status line reads `🟡 Planned` (not even "In progress"). In `todo.md` the entry `example-pfa-counts-pinned-all` is `[ ]`, and all three of its sub-tasks — `measure-13`, `pin-9`, `mutation-check` — are also `[ ]`. This is the one task of the three in this audit batch where the system of record itself says "not done," so the finding is mostly about *partial, inconsistent, uncommitted progress toward* the plan rather than a false completion claim.

What exists:
- `example_pfa_counts.md` (untracked, UTF-16LE) has **12 rows**, not 13: `E00, E01, E02, E03, E04, E05, E06, E07, E08, E09, E10, E12`. **E11 (Training Replay) is missing entirely.** A second, independent source (`tick_correction_source_evidence_2026-10-07.md` §4, and the `tick_correction_evidence...md` "Fresh per-example P/F/A" line) explicitly states this file is **pre-existing and was not produced by this plan's work** — so it cannot be cited as evidence of this plan's completion even where it is accurate.
- The working tree (uncommitted) has new `VERIFY OK (...)` exact-string pins added to 7 of the 9 previously-unpinned model tests: E04 candidate_sweep (13840/0/0), E05 forced_build (240/0/0), E06 collection_loop (169/0/31), E07 instance_culling (432/0/0), E08 headroom_audit (15036/0/15000), E09/split_gallery (68/0/0), E12 compare_backends (600/0/0). These 7 numbers are internally consistent with the cross-checking evidence in the `followup-backlog-tick-correction` evidence files.
- **E03 (camera_rays) has no diff at all** — `git diff` against this file is empty despite `git status` reporting it modified (likely a stat-only touch, not a content change). No new pin exists for E03.
- **E01 (mesh_asset) has a new pin that contradicts the cross-checking table.** The diff pins `"VERIFY OK (5 steps, 25 checks: 25 pass, 0 red, 0 n/a, 1 level(s))"`, but every other source in this repo (the pre-existing `example_pfa_counts.md`, and `tick_correction_evidence_2026-10-07.md`'s fresh P/F/A table) states E01 as **6 steps, 30 checks**. This is an unresolved, uninvestigated 5-step/5-check discrepancy — exactly the kind of silent drift the plan exists to catch, and it was not caught or reconciled here.
- **E11 (training_replay) has real new test code, but it belongs to a different plan** (`e09-held-out-absence-invariant`'s honest-absence invariant), not to pinning E11's full-model P/F/A string. No `VERIFY OK` pin for the full E11 run was added.
- **The self-test/E00 pin added is not the self-test's full P/F/A.** `test_invariant_panel.cpp`'s new pin is `"VERIFY OK (24 steps, 48 checks: 48 pass, 0 red, 0 n/a, 1 level(s))"`, attached to `TestVerifyPassesWhenGreen` — a narrow internal scenario, not the self-test example's documented full run (28 steps, 140 checks, per `example_pfa_counts.md` row E00 and the `followup-backlog-tick-correction` evidence). The plan names this exact file as where "the self-test example's counts" should be pinned; what's there instead doesn't match that row.
- **No mutation-check evidence exists anywhere** — no file, log, scratch-build note, or test demonstrating that a seeded/forced n/a in an E04 invariant causes a pinned assertion to fail. This is HTP `G` and the central claim in the task brief ("proves a silently-n/a check would be caught"). It is simply absent.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | 13-row P/F/A table + commands in `example_pfa_counts.md` | plan §4 Stage 1 Item 1 | MISSED | `.ignore/benchmark_results/example_pfa_counts.md` (12 rows, no E11); file is pre-existing per `tick_correction_source_evidence_2026-10-07.md:378-382` | Missing example, and not produced by this plan's own work |
| R2 | Exact P/F/A pinned in the 9 previously-unpinned model tests | plan §4 Stage 2 Item 1 | PARTIAL | `git diff tests/render/examples/*.cpp` — 7/9 pinned (E04,E05,E06,E07,E08,E09,E12); E03 untouched; E01 pinned but contradicts the reference table; E11/E00 pins exist but are not the claimed rows | ~6 of 9 solid, 1 contradictory, 2 wrong-scope |
| R3 | Mutation check: seeded E04 n/a fails its pin, result recorded | plan §4 Stage 3 Item 1, HTP G | MISSED | No file/log found anywhere under `.ignore/benchmark_results/` or `audits/` mentioning a mutation/seeded-n/a demonstration for this plan | Grepped `mutation`, `silently-n/a`/`silently n/a` repo-wide; zero hits relevant to this plan |
| R4 | All 13 examples' P/F/A pinned (Acceptance Criteria) | plan §6 | MISSED | Same as R1/R2 | |
| R5 | All CTests green (Acceptance Criteria) | plan §6 | PARTIAL | Per the sibling `followup-backlog-tick-correction` evidence, the tree was 114/118 at last check, not fully green | Not this plan's fault alone, but the criterion is unmet |
| R6 | Plan/todo reflect true status (no false completion claim) | general tick discipline | MET | Plan status `🟡 Planned`; todo.md entry and all 3 sub-tasks `[ ]` | This is the one thing done correctly: nobody is claiming victory here |

## Findings

### Bugs
#### B1 [Medium] E01 pin contradicts the cross-checked reference value — `tests/render/examples/test_mesh_asset_model.cpp` (diff, `TestVerifyCliContract`)
- **What:** New pin asserts `"VERIFY OK (5 steps, 25 checks: 25 pass, 0 red, 0 n/a, 1 level(s))"`. Every other source for E01 in this repo (`example_pfa_counts.md` row E01, and `tick_correction_evidence_2026-10-07.md`'s independently-measured "Fresh per-example P/F/A" line for E01) says **6 steps, 30 checks**.
- **Impact:** Either the new pin is wrong (asserting on a narrower CLI-contract run, not the full `--verify-all-levels`), or the reference tables are stale. As written, this is an unreconciled contradiction between two "pinned" sources for the same example — precisely the silent-drift risk the plan exists to close.
- **Fix:** Determine which run the 5/25 numbers actually come from (likely a different, narrower test scenario than the full model run) and either relabel the assertion's scope or correct it to 6/30 to match the full-run reference.

### Needs Work
#### W1 [High] Mutation check entirely absent — no file found
- **Gap:** HTP `G` ("the mutation is caught") and the plan's Stage 3 Item 1 both require demonstrating that a seeded n/a-producing change to an E04 invariant fails the new pin. Nothing exists anywhere in `.ignore/benchmark_results/` or `audits/` showing this was attempted.
- **Work required:** In a scratch build, force one E04 invariant to report `NotApplicable`/n/a, re-run `ctest -R "candidate_sweep_model"`, confirm the newly-added `CHECK(out.str().find("VERIFY OK (2768 steps, 13840 checks: 13840 pass, 0 red, 0 n/a, ...)"))` fails, then revert. Record the before/after output.

#### W2 [Medium] E11 (Training Replay) missing from every pinned source
- **Gap:** `example_pfa_counts.md` has no E11 row; no `VERIFY OK` pin for E11's full-model run exists in `test_training_replay_model.cpp` (the diff there belongs to the unrelated `e09-held-out-absence-invariant` work). The sibling `followup-backlog-tick-correction` evidence independently measured E11 as `4 steps, 24 checks: 24 pass, 0 red, 0 n/a` — that number could be reused here but has not been.
- **Work required:** Add the E11 row to `example_pfa_counts.md` and pin the exact string in `test_training_replay_model.cpp`.

#### W3 [Medium] E03 (Camera Rays) has no pin at all
- **Gap:** `git diff` against `tests/render/examples/test_camera_rays_model.cpp` is empty. Reference value (2720 checks) exists in two other documents but no assertion was added here.
- **Work required:** Add the pin for E03.

#### W4 [Low] Self-test/E00 pin is the wrong scope
- **Gap:** `test_invariant_panel.cpp`'s new assertion (24 steps/48 checks) is attached to an internal unit scenario (`TestVerifyPassesWhenGreen`), not the self-test example's full P/F/A (28 steps/140 checks per the reference table). The plan explicitly names this file for "the self-test example's counts."
- **Work required:** Either add a separate pin for the self-test's full run, or clarify in the plan/Result which scenario the file's pin is meant to cover.

### Out of Scope / Misaligned
None — all gaps above are squarely within this plan's stated scope.

### Good
- 7 of 9 new pins (E04, E05, E06, E07, E08, E09, E12) are internally consistent with the independently-measured reference numbers in the sibling tick-correction evidence files.
- The plan/todo status is honest: nothing here falsely claims completion. The failure mode is incomplete/inconsistent work-in-progress, not a false "done" claim.

## Prioritized Action List
1. **W1 (blocking):** Perform and record the mutation check — this is the task's entire stated purpose and is completely missing.
2. **B1:** Reconcile the E01 5/25 vs 6/30 contradiction.
3. **W2, W3:** Add the missing E11 and E03 pins.
4. **W4:** Fix or relabel the self-test/E00 pin's scope.
5. Regenerate `example_pfa_counts.md` from a fresh run (currently stale/pre-existing and incomplete) with all 13 rows, then tick `measure-13`, `pin-9`, `mutation-check`, and the parent entry only once all of the above are true.

## Assumptions & Limits
- Did not run a build; all findings are from static diff/file inspection, which is sufficient to establish presence/absence/consistency of pins and evidence files — the actual pass/fail behavior of the new `CHECK` assertions was not executed by this audit (would require a build; the sibling evidence files already show the tree was not green at last check, 114/118, so a clean run is not currently possible without a rebuild).
- Treated "claimed work" per the task brief as the plan's *intent*, not as an assertion that anyone marked it complete — the repository itself does not claim completion (plan `🟡 Planned`, todo `[ ]`), which is reflected in the BAD verdict being about the state of the implementation, not about a false completion claim.
