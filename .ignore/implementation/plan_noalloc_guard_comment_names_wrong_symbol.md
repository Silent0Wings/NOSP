# Implementation Plan: No-Alloc Guard Comment Names the Wrong Symbol

**Feature Name:** `noalloc-guard-comment-names-wrong-symbol`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `tests/NoAllocTestHarness.hpp` (ownership-contract comment block, lines 42-43)
- `CMakeLists.txt` (no-alloc wiring banner comment, lines 315-318)
**Architectural References:**
- Backlog entry: `noalloc-guard-comment-names-wrong-symbol` in `.ignore/todo/todo.md` (line 668) and `.ignore/todo/todo_spatial_splitting.md` (line 265)
- Reference transcript: `build/odr_guard_check/misuse_check/link_error_clean.txt`
- Zero-allocation guarantee this guard protects: `.agents/AGENTS.md`, "Zero-Allocation in Query & Render Loops"

---

## 1. Problem Statement & Scope

### 1.1 Problem
The ownership-contract comment in `tests/NoAllocTestHarness.hpp` and the CMake wiring banner in `CMakeLists.txt` promise that omitting `tests/NoAllocTestHarness.cpp` from a target fails with an unresolved external naming `nosp::test::g_allocCount`. The reproduced link failure (`build/odr_guard_check/misuse_check/link_error_clean.txt`) names `nosp::test::ResetAllocCounters()`, `nosp::test::CaptureAllocSnapshot()` (three times) and `nosp::test::g_failureCount` — `g_allocCount` is never printed because the macro touches it only through the helpers. The guard's entire product is its failure message, and a comment naming a symbol the linker never prints erodes trust in the contract.

### 1.2 Scope
- Make the documented misuse diagnostic match what a mis-wired target actually produces, verbatim on the named symbols.
- Keep the guard's promise true as the macro evolves (fix choice must be robust to macro refactors).
- Re-run the two-TU-without-harness link and diff the fresh diagnostic against the comment wording.

### 1.3 Non-Goals
- No change to link wiring, target list, or harness behavior — only comment wording (or, if the alternative fix is chosen, the macro's internal symbol reference with identical observable behavior).
- No production code (`src/`, `include/nosp/`) — planning only; no backlog edits in this pass.

## 2. Architectural Principles & Golden Rules
- **The failure message is the feature:** every symbol named in the comments must appear in a real reproduced `ld` diagnostic, and vice versa.
- **One source of truth:** both comment blocks (`tests/NoAllocTestHarness.hpp`, `CMakeLists.txt`) must say the same thing after the fix.
- **Evidence before wording:** record the fix decision against the existing transcript `build/odr_guard_check/misuse_check/link_error_clean.txt` before editing text.
- **Zero-allocation invariant untouched:** the harness and `NOSP_EXPECT_NO_ALLOC` semantics stay byte-identical unless the alternative fix is deliberately chosen and re-proven.
- **English only, reference hygiene:** never write a path into a comment that does not exist.

## 3. Already-Implemented / Baseline State
- `tests/NoAllocTestHarness.hpp:42-43` — comment claims the link failure names `nosp::test::g_allocCount`; `g_allocCount` itself is declared at line 62 and used only via `ResetAllocCounters()` / `CaptureAllocSnapshot()`.
- `CMakeLists.txt:315-318` — wiring banner repeats the same `nosp::test::g_allocCount` promise (target `nosp_noalloc_harness_tests`, `CMakeLists.txt:663`).
- `build/odr_guard_check/misuse_check/link_error_clean.txt` — the reproduced transcript exists and names exactly: `nosp::test::ResetAllocCounters()`, `nosp::test::CaptureAllocSnapshot()`, `nosp::test::g_failureCount`; `nosp::test::g_allocCount` appears nowhere.
- The misuse-check harness (two TUs plus harness object) already exists under `build/odr_guard_check/misuse_check/` (`multitu_a.cpp`, `multitu_b.cpp`, `NoAllocTestHarness.o`), so the check is reproducible without new scaffolding.

## 4. Staged Implementation Breakdown

### Stage 1: Choose the Fix and Apply the Wording
- **Stage 1, Item 1:** `choose-the-fix` — decide between (a) reword both comment blocks to name the symbols `ld` actually prints (default; lowest risk, zero behavior change) or (b) make `NOSP_EXPECT_NO_ALLOC` reference `g_allocCount` directly so the promised symbol is literally the one named. Record the decision and rationale in the Execution Status when run; option (b) additionally requires re-proving harness behavior (Stage 3, Item 2).
- **Stage 1, Item 2:** Reword the `tests/NoAllocTestHarness.hpp` comment block (lines 42-43) so the promised diagnostic names `nosp::test::ResetAllocCounters()`, `nosp::test::CaptureAllocSnapshot()`, and `nosp::test::g_failureCount`, phrased so the claim stays true if the macro's helper set grows (name the current set, not an exhaustive guarantee).

### Stage 2: Reproduce and Diff the Diagnostic
- **Stage 2, Item 1:** `re-run-the-misuse-check` — rebuild the two-TU link WITHOUT `tests/NoAllocTestHarness.cpp` using the existing procedure recorded for `build/odr_guard_check/misuse_check/`, writing a fresh diagnostic file beside `link_error_clean.txt`.
- **Stage 2, Item 2:** Diff the fresh diagnostic against the (now reworded) comment wording: every symbol the comments promise must appear in the diagnostic, and every `nosp::test::` symbol the diagnostic prints must be covered by the comment's wording.

### Stage 3: Verification
- **Stage 3, Item 1:** Apply the same wording to the `CMakeLists.txt` wiring banner (lines 315-318) so both blocks agree verbatim on the named symbols.
- **Stage 3, Item 2:** Full regression: build all test targets and run ctest — all suites green (if option (b) was chosen, additionally re-run `noalloc_harness_multi_tu` plus the single-TU smoke to prove the macro still counts, reports, and fails exactly as before).

## 5. Definite Acceptance Criteria
1. The diagnostic described in both comment blocks and an actually reproduced link failure agree verbatim on the named symbols (`Done when` of the backlog entry).
2. A fresh misuse-check transcript exists showing `ld` printing exactly the symbols the comments promise.
3. Both comment blocks (`tests/NoAllocTestHarness.hpp` and `CMakeLists.txt`) carry identical, symbol-accurate wording.
4. All existing suites remain green; no harness behavior, target wiring, or allocation-count semantics change.
