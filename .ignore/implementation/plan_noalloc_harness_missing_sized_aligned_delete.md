# Implementation Plan: Sized-Aligned Delete Overloads for the No-Allocation Test Harness

**Feature Name:** `noalloc-harness-missing-sized-aligned-delete`
**Plan Status:** 🟢 Completed
**Target Files:**
- `tests/NoAllocTestHarness.cpp` (add `operator delete(void*, std::size_t, std::align_val_t)` and `operator delete[](void*, std::size_t, std::align_val_t)`)
- `tests/NoAllocTestHarness.hpp` (contract comment, if the replaced-forms list is mentioned there)
- `.ignore/todo/todo.md`, `.ignore/todo/todo_spatial_splitting.md` (stale claim in the closed `no-alloc-harness-header` entries)
**Architectural References:**
- Backlog entry: `noalloc-harness-missing-sized-aligned-delete` in `.ignore/todo/todo.md`
- Completed sibling plan: `.ignore/implementation/plan_no_alloc_harness_odr_guard.md` (the twelve moved replacement operators, the eight harness consumers, the two-TU guard)
- Zero-allocation invariant: `.agents/AGENTS.md` §C++20 quality standards (zero heap allocs in query/render loops)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`tests/NoAllocTestHarness.cpp` replaces twelve allocation/deallocation forms but NOT the sized-aligned deletes `operator delete(void*, std::size_t, std::align_val_t)` / `operator delete[](void*, std::size_t, std::align_val_t)` — while the closed `no-alloc-harness-header` entries claim "every matching delete form — including the sized-and-aligned deletes". Two defects in one: a coverage gap and a stale claim. The gap is latent and toolchain-dependent: if an emitted sized-aligned delete resolves to a runtime default that frees with plain `free()`, memory from the harness's `_aligned_malloc`-backed aligned `new` goes through the wrong deallocation API on Windows (heap corruption/leak) instead of the harness's `_aligned_free`.

### 1.2 Goals
- Deallocation of over-aligned types (`alignas(32)`, e.g. `BvhNode`) always reaches the harness's `_aligned_free`/`free` path, regardless of which `operator delete` form the compiler emits.
- No closed entry claims coverage the code does not have.

### 1.3 Non-Goals
- No redesign of the harness (counters, helpers, macro stay as the ODR-guard plan left them).
- No new test suites beyond extending existing harness verification.
- Planning mode: no writes to `tests/**` until a composite plan+execute prompt unlocks them.

## 2. Architectural Principles & Golden Rules
- **Forward, don't fork:** new overloads forward to the same `_aligned_free`/`free` logic as the existing aligned deletes — one deallocation path.
- **Verbatim style:** signatures, `noexcept` specs, `_WIN32` `_aligned_malloc`/`_aligned_free` vs POSIX branches, unnamed sized-delete parameters (MSVC `/W4`) match the twelve existing definitions.
- **Every replacement is link-level:** operators stay in the single definition TU (`NoAllocTestHarness.cpp`), never in the header (ODR contract).
- **Honesty invariant:** tracker wording describes the replaced set exactly (traceability, Plan Prompt STEP 2).
- **Zero-alloc gate preserved:** all eight harness consumers keep passing (`.agents/AGENTS.md`).

## 3. Already-Implemented / Baseline State
- Twelve replacement operators live in `tests/NoAllocTestHarness.cpp` (single definition TU per `plan_no_alloc_harness_odr_guard.md`).
- `nosp_noalloc_harness_tests` two-TU regression target and eight zero-allocation suites pass (10/10 ctest baseline).
- Aligned `new`/`new[]` are already replaced (so allocation of over-aligned types is counted); the *sized-aligned delete* pair is the missing deallocation side.
- No active failure observed on MinGW g++ 16.1.0 — the defect is latent, toolchain-dependent.

## 4. Staged Implementation Breakdown

### Stage 1: Probe & Contracts
- **Stage 1, Item 1 (`probe-emitted-deallocation-forms`):** Compile a scratch TU that `new`/`delete` and `new[]`/`delete[]` an `alignas(32)` type; record which `operator delete` overload the toolchain actually emits (MinGW g++ 16.1.0 with and without `-fsized-deallocation`; MSVC `/W4` if it becomes available). Store the probe transcript under `build/` (scratch, deleted afterwards).
- **Stage 1, Item 2:** Decide the nothrow-aligned question explicitly: whether nothrow-aligned `new` overloads need replacement, or their default forwarding into the counted aligned `new` is acceptable. Record the decision and its rationale in this plan's Execution Status.

### Stage 2: Implementation
- **Stage 2, Item 1 (`add-sized-aligned-delete-overloads`):** Define `(void*, std::size_t, std::align_val_t)` and `(void[], std::size_t, std::align_val_t)` in `tests/NoAllocTestHarness.cpp`, forwarding to the same `_aligned_free`/`free` logic as the existing aligned deletes; same signature/`noexcept`/unnamed-parameter conventions.
- **Stage 2, Item 2:** Extend the two-TU regression target (or its allocation probe) so a delete of an over-aligned allocation is *observed* to resolve to the harness replacement — a link-time or counter-based check, not just a compile.
- **Stage 2, Item 3 (`fix-the-stale-claim`):** Correct the "every matching delete form — including the sized-and-aligned deletes" wording in the closed `no-alloc-harness-header` entries in both `.ignore/todo/todo.md` and `.ignore/todo/todo_spatial_splitting.md`, describing the forms actually replaced (before or after this fix — the wording must match final reality).

### Stage 3: Verification
- **Stage 3, Item 1:** Rebuild all nine affected targets (eight harness consumers + `nosp_noalloc_harness_tests`) — zero warnings under `-Wall -Wextra -Wpedantic`, C++20.
- **Stage 3, Item 2:** `ctest --test-dir build -C Release` — all harness-related suites green (baseline 10/10).
- **Stage 3, Item 3:** Repeat the Stage 1 probe against the fixed harness: every emitted deallocation form for over-aligned `new`/`new[]` resolves to a harness replacement (nm/objdump or link evidence).
- **Stage 3, Item 4:** Grep both todo files for the stale phrase — zero hits; grep `NoAllocTestHarness.cpp` for the new overloads — present exactly once each (single-TU contract intact).

## 5. Definite Acceptance Criteria
1. Both sized-aligned delete forms are defined exactly once, in `tests/NoAllocTestHarness.cpp`, forwarding to the harness deallocation path.
2. Probe evidence shows every deallocation form a compiler can emit for over-aligned `new`/`new[]` allocations resolves to a harness replacement.
3. No closed entry overstates the replaced set (stale phrase gone from both todo files).
4. All harness consumers and `nosp_noalloc_harness_tests` pass; zero warnings under `-Wall -Wextra -Wpedantic`.
5. The nothrow-aligned `new` decision is recorded in this plan with rationale.
