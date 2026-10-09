# Implementation Plan: Confirm the Missing `demo-asset-coverage` CMake Smoke Block Was Not a Lost Concurrent Edit

**Feature Name:** `verify-cmake-smoke-block-not-lost`
**Plan Status:** ✅ Executed — Branch A (withdrawal confirmed) — 2026-10-08
**Target Files:**
- `CMakeLists.txt` (only touched in the restore branch; otherwise read-only evidence)
**Architectural References:**
- Backlog entry: `verify-cmake-smoke-block-not-lost` — `.ignore/todo/todo.md` line 628

---

## 1. Problem Statement & Scope

### 1.1 Problem
Mid-session a `demo-asset-coverage-across-demos` CTest block (`smoke_nosp_bunny_meshtest`, `smoke_nosp_bunny_procedural` with `--smoke 3` / `--smoke 2`) was appended to `CMakeLists.txt` by a concurrent workstream, and it is now absent from the file with no matching targets anywhere in the tree. Nobody has confirmed whether the removal was intentional (targets never landed) or a lost concurrent edit — an unresolved provenance question over test registrations.

### 1.2 Scope
- `confirm-with-owner`: check with the demo-asset-coverage workstream whether those `add_test` entries were deliberately withdrawn or need restoring.
- Record the evidence sweep and close the entry in exactly one of the two Done-when branches.

### 1.3 Non-Goals
- No re-design of the smoke-test infrastructure (the generic `NOSP_DEMO_SMOKE_TESTS` loop stays as-is).
- No resurrection of demo executable targets: if the workstream says the `nosp_bunny_meshtest` / `nosp_bunny_procedural` demos themselves were meant to land, that is a new backlog entry — out of this Low entry's scope (recorded escalation path).
- No unrelated `CMakeLists.txt` edits in either branch.

## 2. Architectural Principles & Golden Rules
- **Evidence before action:** the restore branch may only run after the sweep documents what exists; the default documented resolution is the withdrawal confirmation, not a speculative restore.
- **A test never names a missing target:** restoring `add_test` lines without their demo targets would configure cleanly but fail at run time — restoration is valid only alongside the targets.
- **One convention:** restored tests follow the existing smoke gate shape (`TIMEOUT` + `PASS_REGULAR_EXPRESSION "SMOKE OK"`).
- **Traceable closure:** whichever branch fires, the entry closes with a note carrying the evidence and date.

## 3. Already-Implemented / Baseline State
- Repo-wide sweep already run (re-run at execution to confirm): `smoke_nosp_bunny_meshtest`, `smoke_nosp_bunny_procedural`, `nosp_bunny_meshtest`, `nosp_bunny_procedural`, and `demo-asset-coverage` produce ZERO matches in `CMakeLists.txt`, `src/`, `tests/`, `.ignore/` and `audits/` — the block, its targets, and any workstream artifact by that name are all absent.
- Current smoke registrations live entirely in the generic loop in `CMakeLists.txt` (backlog: `smoke-flag-coverage-across-demos`): `NOSP_DEMO_SMOKE_TESTS` lists 16 demo targets, each gets `smoke_<target>` running `--smoke 30` from the source root with `TIMEOUT 120` and `PASS_REGULAR_EXPRESSION "SMOKE OK"`.
- No plan file or backlog entry named `demo-asset-coverage-*` exists under `.ignore/implementation/` or `.ignore/todo/`; the only tangential trace is a `build_meshtest/` scratch directory noted in `audits/audit_20261006-012557_Git_Status_Conformity.md`.
- `add_test` referencing a non-existent executable name configures successfully but fails when the test runs — hence "restore only with targets" is a hard rule, not a preference.

## 4. Staged Implementation Breakdown

### Stage 1: Evidence Sweep
- **Stage 1, Item 1:** Re-run the five searches (block names, target names, workstream id) across `CMakeLists.txt`, `src/`, `tests/`, `.ignore/`, `audits/` and record the hit list in the plan's execution status (expected, per baseline: none).
- **Stage 1, Item 2:** Inventory the surviving smoke infrastructure: the 16-entry `NOSP_DEMO_SMOKE_TESTS` loop with its frame count, timeout and output gate — this is the state any branch must leave intact.

### Stage 2: Confirm With Owner
- **Stage 2, Item 1:** `confirm-with-owner`: put the Stage-1 evidence to the demo-asset-coverage workstream / repo owner — were the two `add_test` entries deliberately withdrawn (e.g. the targets never landed), or is this a lost concurrent edit?
- **Stage 2, Item 2 (branch A — withdrawn):** record the confirmation as the resolution: no `CMakeLists.txt` change; the entry closes with a Status note stating "withdrawal confirmed, evidence: zero occurrences of the test and target names anywhere in the tree as of <date>" (`confirm-with-owner`).
- **Stage 2, Item 3 (branch B — lost edit, targets identified):** restore the two `add_test` entries beside the demo block, each with its original frame count (`--smoke 3` / `--smoke 2`), `WORKING_DIRECTORY` at the source root, a timeout, and the `SMOKE OK` output gate — but only together with the matching demo targets the workstream identifies (`confirm-with-owner`).
- **Stage 2, Item 4 (escalation path):** if the workstream wants the demo targets that do not exist in the tree, do not stub them here — record a follow-up backlog note instead (scoped assumption: target resurrection exceeds this entry's Low difficulty).

### Stage 3: Verification
- **Stage 3, Item 1:** Full configure + build + `ctest` run is green in whichever branch fired; specifically, no test reports an "unable to find executable"/not-run failure (no registration names a missing target).
- **Stage 3, Item 2:** Re-run the Stage-1 searches: branch A leaves them at zero; branch B now shows exactly the two restored test names and their targets.
- **Stage 3, Item 3:** Diff-scope check: in branch B only the two `add_test` entries (plus identified targets) changed; in branch A `CMakeLists.txt` is untouched.

## 5. Definite Acceptance Criteria
1. The entry's Done-when resolves in exactly one branch: (A) withdrawal confirmed by the owner and recorded as a closing note with the zero-hit evidence, or (B) `smoke_nosp_bunny_meshtest` and `smoke_nosp_bunny_procedural` restored alongside their targets with `ctest -R smoke_nosp_bunny` green.
2. A full `ctest` run passes with zero not-run/missing-executable failures — no registration references a target that does not exist.
3. The surviving 16-target `NOSP_DEMO_SMOKE_TESTS` loop is unchanged (frame count, timeout, `SMOKE OK` gate intact).
4. The Stage-1 evidence sweep results (searched names + hit list) are recorded in the plan's execution status before the branch decision, and the branch decision references them.

---

## 6. Execution Status

**Executed 2026-10-08 — Branch A (withdrawal confirmed).** All results below are as of **2026-10-08**. `CMakeLists.txt` was deliberately left untouched.

### 6.1 Stage 1 — Evidence hit list (re-run as of 2026-10-08)

1. **Tracked-file grep** — `git grep -n -E 'smoke_nosp_bunny|nosp_bunny_meshtest|nosp_bunny_procedural|demo-asset-coverage'`: hits ONLY in `.ignore/todo/todo.md` (the entry itself) and this plan file (the plan itself) — 10 lines total, zero in `CMakeLists.txt`, `cmake/`, `src/`, `include/`, `tests/`, `audits/`.
2. **Full `CMakeLists.txt` history** — 23 commits in `git log --all -- CMakeLists.txt`, each swept with `git grep -E '…' <commit> -- CMakeLists.txt`: **0 hits total** — the block was never committed.
3. **`git stash list`** — empty.
4. **Configured build-tree fossils** — all 78 `CTestTestfile.cmake` files swept for the test/target names: **0 registrations**; likewise **0 hits across all 38 `build.ninja` files** — `nosp_bunny_meshtest` / `nosp_bunny_procedural` targets never existed in any configured build tree.
5. **Workstream artifacts** — no `demo-asset-coverage*` plan file, todo entry, or artifact exists anywhere; only tangential trace is the untracked scratch dir `build_meshtest/` (confirmed present; flagged as repo-hygiene noise by `audits/audit_20261006-012557_Git_Status_Conformity.md`).
6. **Owner decision** — **Branch A — withdrawal confirmed** (repo owner, recorded 2026-10-08). Branch B (restore) is invalid anyway: restoring `add_test` without existing demo targets violates the §2 hard rule "a test never names a missing target", and target resurrection exceeds this Low entry's scope (§1.3 / Stage 2, Item 4).

### 6.2 Stage 2 — Decision

Branch A fired with owner confirmation (2026-10-08). No `CMakeLists.txt` change was made. The backlog entry closes with a `**Verified (2026-10-08):**` note carrying the zero-hit evidence (Stage 2, Item 2 executed).

### 6.3 Stage 3 — Verification results (as of 2026-10-08)

- **Stage-1 grep re-run (Stage 3, Item 2, branch A):** `git grep` over tracked files → hits only in this plan file and `.ignore/todo/todo.md`. After closure, the todo entry's own text and its closing Verified note also match by design — the note deliberately names the test and target names, so those self-referential hits are expected, not a regression. Zero hits remain in any source/build file.
- **Diff-scope check (Stage 3, Item 3, branch A):** `git diff --stat -- CMakeLists.txt` shows only pre-existing modifications belonging to other concurrent workstreams (observed: 1 file changed, 339 insertions(+), 5 deletions(-)); no hunk is attributable to this entry's execution — `CMakeLists.txt` was not edited here.
- **Test registration sanity (Stage 3, Item 1 substitute):** `ctest --test-dir build -N` (dry list, no execution) succeeded: **120 tests total**, **0** referencing `smoke_nosp_bunny*` (the only "bunny" match is the unrelated `bunny_view_depth_headroom`), **30** `smoke_*` registrations present (helper-generated). No registration names a missing demo executable. Per execution instructions the full `ctest` suite was deliberately **not** run (optional; concurrent workstreams active in the tree) — the `ctest -N` dry list is the recorded verification in place of a full run.

### 6.4 Corrected smoke-infrastructure inventory (supersedes §3's baseline and Stage 1, Item 2)

The 16-target `NOSP_DEMO_SMOKE_TESTS` foreach loop **no longer exists**: it was removed by `.ignore/implementation/plan_examples_category_folders.md` (Stage 2, Item 1 — "delete the hand list `NOSP_DEMO_SMOKE_TESTS`"). `git grep NOSP_DEMO_SMOKE_TESTS` now matches only historical notes and an explanatory comment (`CMakeLists.txt:1248`), never an active loop. Smoke registrations are now **structural**, generated by the helper `nosp_add_example()` in `cmake/NospExamples.cmake` (lines 274–291): unless an example declares `NO_SMOKE`, it automatically gets `add_test(NAME smoke_<target> COMMAND <target> --smoke 30)` run from `${CMAKE_SOURCE_DIR}`, with `TIMEOUT 180`, `LABELS "smoke;examples"`, and `PASS_REGULAR_EXPRESSION "SMOKE OK"` (comment: "every example has a smoke test" is structural; a demo built without the helper fails the manifest lint). Current state: 30 `smoke_*` tests listed by `ctest -N`. This is the infrastructure Branch A leaves intact — acceptance criterion 3 is read against the helper, not the removed loop.
