# Implementation Plan: Expected Violation Pollutes the Zero-Allocation Gate Signature

**Feature Name:** `expected-violation-pollutes-gate-signature`
**Plan Status:** 🟢 Completed
**Target Files:**
- `tests/test_noalloc_harness_multitu.cpp` (check (c) and the file-header contract comment, lines 15-20)
- `tests/NoAllocTestHarness.hpp` (macro wording — read-only unless capture approach is chosen; must NOT change real-violation wording)
**Architectural References:**
- Backlog entry: `expected-violation-pollutes-gate-signature` in `.ignore/todo/todo.md` (line 678) and `.ignore/todo/todo_spatial_splitting.md` (line 275)
- Zero-allocation guarantee this gate protects: `.agents/AGENTS.md`, "Zero-Allocation in Query & Render Loops"

---

## 1. Problem Statement & Scope

### 1.1 Problem
CTest suite `noalloc_harness_multi_tu` (target `nosp_noalloc_harness_tests`, registered at `CMakeLists.txt:668`) prints `ALLOCATION VIOLATION at ...` to stderr on every GREEN run, because check (c) deliberately trips `NOSP_EXPECT_NO_ALLOC` to prove the multi-TU counter wiring. The string `ALLOCATION VIOLATION at` is the one signature that must mean "the zero-allocation gate tripped"; now it also appears in healthy output, so a human scanning `ctest -V` or any log/CI grep can mistake an expected line for a real gate trip — or learn to ignore the string entirely.

### 1.2 Scope
- Make the expected diagnostic visually and mechanically distinguishable from a real violation, without changing the macro's wording for genuine failures.
- Define and document the real-failure signature so log-scraping tooling can never confuse the two.

### 1.3 Non-Goals
- No change to `NOSP_EXPECT_NO_ALLOC` semantics, its printed format for real violations, or the failure-count contract (`GetFailureCount()` stays expected-nonzero for this suite by design).
- No new CI/grep tooling is created by this entry — only the signature definition it would rely on.
- No production code; planning only.

## 2. Architectural Principles & Golden Rules
- **The string is the interface:** any log-scraping gate keys on `ALLOCATION VIOLATION at`, so that exact bare line must appear only where a real violation occurred.
- **Don't weaken the real signal:** the macro's wording and file:line reporting for genuine violations stay byte-identical.
- **Banner around expectation, not around reality:** expected output is wrapped/marked; real output stays bare and unambiguous.
- **Documented contract:** the file-header comment of the test is the canonical definition of both signatures.
- **Reference hygiene:** only cite paths that exist; English only.

## 3. Already-Implemented / Baseline State
- `tests/test_noalloc_harness_multitu.cpp:69` — check (c) runs `NOSP_EXPECT_NO_ALLOC(NospMultituAllocateOnce())`, deliberately allocating, so stderr gets one `ALLOCATION VIOLATION at ...` line on every green run.
- `tests/test_noalloc_harness_multitu.cpp:15-20` — the header comment already declares this line "EXPECTED"; the problem is that the bare line itself is indistinguishable from a real trip.
- `tests/NoAllocTestHarness.hpp:93-100` — the macro prints `ALLOCATION VIOLATION at %s:%d: %zu allocations` to stderr on failure; this wording must remain unchanged for real violations.
- CTest registration: `add_test(NAME noalloc_harness_multi_tu ...)` at `CMakeLists.txt:668`; suite is green today with the expected line present.

## 4. Staged Implementation Breakdown

### Stage 1: Disambiguate the Expected Line
- **Stage 1, Item 1:** `disambiguate-the-expected-line` — choose between (a) an unmistakable banner printed immediately before and after check (c)'s invocation (default; e.g. `EXPECTED ALLOCATION VIOLATION follows (check c of noalloc_harness_multi_tu) ... END EXPECTED`) and (b) capturing/suppressing that single macro invocation's stderr. Record the decision in the Execution Status when run; option (b) must route captured output to the test log anyway so the multi-TU proof remains observable.
- **Stage 1, Item 2:** Implement the chosen option entirely inside `tests/test_noalloc_harness_multitu.cpp` around the existing check (c) — the macro in `tests/NoAllocTestHarness.hpp` keeps its exact wording, and checks (a)/(b) and all other suites are untouched.

### Stage 2: Define the Real Failure Signature
- **Stage 2, Item 1:** `define-the-real-failure-signature` — extend the file-header comment (`tests/test_noalloc_harness_multitu.cpp`, lines 15-20) to state the canonical genuine-failure signature: a bare `ALLOCATION VIOLATION at <file>:<line>` line NOT enclosed by the EXPECTED banner, emitted by a suite that did not opt into an expectation (plus `GetFailureCount() > 0` for ctest's failure path).
- **Stage 2, Item 2:** State the scraping rule in the same comment: any grep/CI check must match the bare line (i.e. a line outside any EXPECTED banner), never the banner-wrapped form — so the expectation can never be scraped as success or failure by accident.

### Stage 3: Verification
- **Stage 3, Item 1:** Run `ctest -V -R noalloc_harness_multi_tu` — suite GREEN, the only `ALLOCATION VIOLATION` occurrence is banner-wrapped, and no bare `ALLOCATION VIOLATION at` line appears anywhere in the output.
- **Stage 3, Item 2:** Prove the real signature still fires bare: link a scratch violating TU against the harness (reuse the `build/odr_guard_check/` scratch pattern) and confirm the genuine trip prints the unchanged bare macro line with no banner.
- **Stage 3, Item 3:** Full ctest run — all suites green; the macro's wording for real violations is unchanged.

## 5. Definite Acceptance Criteria
1. A green run of `noalloc_harness_multi_tu` prints no bare `ALLOCATION VIOLATION at` line — every occurrence is inside the EXPECTED banner (`Done when` of the backlog entry).
2. A genuine violation, demonstrated on a scratch violating TU, still prints the unchanged bare macro line, distinguishable both visually and by a banner-excluding grep.
3. The real-failure signature and the scraping rule are documented in the test's file-header comment.
4. `NOSP_EXPECT_NO_ALLOC` wording and semantics are byte-identical to today; full ctest remains green.
