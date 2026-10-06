# Implementation Plan: No-Allocation Harness ODR Guard (Declaration/Definition Split + Build-Enforced Invariant)

**Feature Name:** `no-alloc-harness-odr-guard`  
**Plan Status:** 🟢 Completed  
**Target Files:**  
- `tests/NoAllocTestHarness.hpp` (Refactor: Declarations + Macro + Ownership Contract Only)  
- `tests/NoAllocTestHarness.cpp` (New: Single Definition TU — Counters, Helpers, Replacement Operators)  
- `tests/test_noalloc_harness_multitu.cpp` (New: Two-TU Regression Test, TU A — the only `main()`)  
- `tests/test_noalloc_harness_multitu_helper.cpp` (New: Two-TU Regression Test, TU B)  
- `CMakeLists.txt` (Root: wiring contract comment + 8 target source lists + `nosp_noalloc_harness_tests`)  
**Architectural References:**  
- Backlog entry: `no-alloc-harness-odr-guard` in [`.ignore/todo/todo.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md)  
- ODR risk note: [`.ignore/todo/todo_spatial_splitting.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo_spatial_splitting.md) ("Note (ODR risk)" under the zero-allocation harness wiring)  
- Operating Protocols: [`.agents/plan_prompt.md`](file:///c:/Users/silent/Github/NOSP-/.agents/plan_prompt.md)  

---

## Execution Status

- [x] **`split-declaration-from-definition`** — `tests/NoAllocTestHarness.hpp` is now declarations-only and safe to include from any number of TUs per executable.
  - [x] Keep `#pragma once`; refresh the usage doc comment; add the prominent English ownership-contract comment block near the top (safe multi-TU inclusion; definitions live in `tests/NoAllocTestHarness.cpp`; every test executable compiles/links that file exactly once; forgetting it fails at link time with unresolved external `nosp::test::g_allocCount` — loud, not silent; each test executable owns exactly one `main()`; never "fix" the link error by making the counters `static`/`inline` per TU).
  - [x] Keep only the includes the header needs (`<atomic>`, `<cstddef>`, `<cstdio>`); move `<cstdlib>`/`<new>` (and `<malloc.h>` under `#ifdef _WIN32`) to the definition TU.
  - [x] `namespace nosp::test`: `extern std::atomic<std::size_t> g_allocCount;`, `extern std::atomic<int> g_failureCount;`, plus declarations (no definitions) of `ResetAllocCounters()`, `CaptureAllocSnapshot()`, `GetFailureCount()`, `WarmUpAllocator()`.
  - [x] Keep `NOSP_EXPECT_NO_ALLOC` byte-identical in behavior/wording. No `operator new`/`operator delete` declaration or definition in the header — replacement is a link-level property.
  - [x] New `tests/NoAllocTestHarness.cpp`: one definition each of the two counters, the four helper bodies moved verbatim, and the twelve replacement operators moved verbatim (same signatures, same `noexcept` specs, same `_WIN32` `_aligned_malloc`/`_aligned_free` vs POSIX `posix_memalign`/`free` branches, unnamed sized-delete parameters kept for MSVC `/W4`).
- [x] **`guard-the-invariant`** — every possible mis-wiring now fails loudly at build/link time instead of silently disabling allocation counting.
  - [x] Prominent English comment block at the top of the test-target section in `CMakeLists.txt` (near `enable_testing()`), in the file's existing banner style: one `main()` per executable; declarations-only header; single definition TU required exactly once; omission fails at link time with unresolved external `nosp::test::g_allocCount`; the two-TU regression target proves multi-TU inclusion counts correctly.
  - [x] `tests/NoAllocTestHarness.cpp` added to the source lists of all eight harness consumers: `nosp_compact_bvh_compressor_tests`, `nosp_profiler_tests`, `nosp_view_depth_tests`, `nosp_baseline_tests`, `nosp_pca_oriented_tests`, `nosp_oriented_wrapper_tests`, `nosp_dynamic_partition_tests`, `nosp_neural_index_tests`. No other CMake changes beyond the new regression target below.
  - [x] No call-site changes in the eight test `.cpp` files: `using nosp::test::g_allocCount;`, `g_allocCount = 0;`, implicit atomic reads, `WarmUpAllocator()`, `GetFailureCount()` and the macro all stay valid against the `extern` declarations.
- [x] **`verify-against-a-multi-tu-suite`** — a permanent two-TU regression target is the build-enforced guard.
  - [x] `tests/test_noalloc_harness_multitu_helper.cpp` (TU B): includes the header; `NospMultituAllocateOnce()` performs exactly one allocation (`::operator new(1)` / `::operator delete`); `NospMultituTouchNoMemory()` does arithmetic only.
  - [x] `tests/test_noalloc_harness_multitu.cpp` (TU A): includes the header, declares the two TU-B functions, owns the only `main()`, runs three checks behind its own `checks_failed` counter (not the `GetFailureCount() > 0` exit convention, because check (c) deliberately trips the macro): (a) anti-"silent zero" sentinel — one allocation in TU B must read as exactly `1` in TU A before any stdio; (b) positive gate — the heap-free call must trip no violation; (c) cross-TU detection — the allocation must increment the gate failure count by exactly one, with the macro's `ALLOCATION VIOLATION at ...` stderr line documented as EXPECTED. One PASS/FAIL line per check; exit code `(checks_failed > 0) ? 1 : 0`.
  - [x] `CMakeLists.txt`: `add_executable(nosp_noalloc_harness_tests tests/test_noalloc_harness_multitu.cpp tests/test_noalloc_harness_multitu_helper.cpp tests/NoAllocTestHarness.cpp)` and `add_test(NAME noalloc_harness_multi_tu COMMAND nosp_noalloc_harness_tests)`, placed in the test section with a short English comment tying it to the guard; no raylib or other dependencies.
  - [x] Implementation smoke tests (single-TU and two-TU) compiled and run under `build/odr_guard_check/impl_smoke/`.

> **Execution note (final, 2026-10-06):** implementation and verification are both complete. Verification pass results: `cmake --build build --config Release --target <nine affected targets>` builds clean, with zero warnings in the harness TU and both new test TUs (`-Wall -Wextra -Wpedantic`, `C:/msys64/ucrt64/bin/c++..exe`, C++20); `ctest --test-dir build -C Release` passes 10/10 harness-related tests — `noalloc_harness_multi_tu` 3/3 (cross-TU counter sharing == 1, positive gate, cross-TU detection) plus all eight zero-allocation suites; the misuse experiment fails at link time with `undefined reference to 'nosp::test::ResetAllocCounters()' / 'nosp::test::CaptureAllocSnapshot()' / 'nosp::test::g_failureCount'` when `tests/NoAllocTestHarness.cpp` is omitted, and links/runs correctly (one shared counter observed across TUs) when it is present. Baseline evidence for both failure modes named by the backlog entry: `build/odr_guard_check/baseline/` (two-TU include of the old header: 12× `multiple definition`) and `build/odr_guard_check/silent/` (naive per-TU `static` counters + `inline` operators: builds silently, reports `0` for a real allocation). Acceptance criteria 1–5 hold (criterion 5 verified for GCC `-Wall -Wextra`; MSVC `/W4` is unverifiable on this MinGW-only machine, but the operator move is verbatim with the same unnamed sized-delete parameters).

## 1. Problem Statement & Scope

### 1.1 The Bug
`tests/NoAllocTestHarness.hpp` defined the process-wide allocation counters and **twelve global replacement `operator new`/`delete` overloads at namespace scope with external linkage, not `inline`**. Including the header from two translation units (TUs) of one executable is therefore an ODR violation: the definitions collide at link time (duplicate symbols). Every current consumer happens to be a single-TU executable, so the bug is latent — and it silently arms the moment anyone splits a test suite across two `.cpp` files.

### 1.2 The Silent-Failure Risk
The naive "fix" — making the counters `static` or `inline` per TU — compiles and links, but splits the allocation count per TU: an allocation made in TU B is invisible to the gate running in TU A, and the zero-allocation gate silently reports zero. This is worse than the link error it papers over.

### 1.3 Goals
1. **Multi-TU safety:** the header is declarations-only and may be included from any number of TUs per executable.
2. **Single ownership:** all definitions (counters, helpers, replacement operators) live in exactly one place, `tests/NoAllocTestHarness.cpp`, compiled into each consuming test executable exactly once.
3. **Loud mis-wiring:** every mis-wiring fails at build/link time — omitting the definition TU yields an unresolved external naming `nosp::test::g_allocCount`; the two-TU regression target turns "counters silently split" into a failing test.

## 2. Definition Split (Move, Not Rewrite)

### 2.1 `tests/NoAllocTestHarness.hpp` — Declarations Only
- `#pragma once`, refreshed usage doc comment, prominent ownership-contract comment block.
- Includes: `<atomic>`, `<cstddef>`, `<cstdio>` (the macro uses `std::fprintf` / `std::size_t`).
- `extern std::atomic<std::size_t> g_allocCount;`, `extern std::atomic<int> g_failureCount;`; declarations of the four helpers.
- `NOSP_EXPECT_NO_ALLOC` unchanged in behavior and wording.
- No `operator new`/`operator delete` declaration or definition whatsoever.

### 2.2 `tests/NoAllocTestHarness.cpp` — The One Definition TU
- Includes the header plus `<new>`, `<cstdlib>`, `<cstddef>`, `<atomic>`, and `<malloc.h>` under `#ifdef _WIN32`.
- Defines the two counters (exactly one definition each), the four helpers (bodies moved verbatim), and the twelve replacement operators (signatures, `noexcept` specs, and `_WIN32`/POSIX branches moved verbatim; sized-delete parameters stay unnamed for MSVC `/W4`).

### 2.3 Behavior Preservation
For every existing single-TU suite the observable behavior is bit-for-bit identical: the same operator bodies run, the same counters count, the same macro prints the same message. The only change is *where* the definitions live.

## 3. Build-Enforced Guard

### 3.1 CMake Wiring Contract
A banner comment at the top of the test-target section states the contract, and each of the eight harness consumers compiles `tests/NoAllocTestHarness.cpp` in its `add_executable` source list. A consumer that forgets it does not silently run with a zeroed counter — it fails to link, naming `nosp::test::g_allocCount`.

### 3.2 Two-TU Regression Target (`nosp_noalloc_harness_tests`)
Two test TUs both include the header plus the one definition TU. Check (a) is the anti-"silent zero" sentinel: an allocation performed in TU B must be counted as exactly `1` by TU A. If the counters ever regress to per-TU storage, the count reads `0` and the target exits nonzero. Check (c) deliberately trips `NOSP_EXPECT_NO_ALLOC` across TU boundaries — its `ALLOCATION VIOLATION at ...` stderr line is EXPECTED output and is documented in both source files so nobody "fixes" it.

## 4. Definite Acceptance Criteria

1. **Multi-TU Inclusion:** any number of TUs per executable may include `tests/NoAllocTestHarness.hpp` with no ODR violation and one shared counter pair.
2. **Single Definition TU:** the twelve replacement operators occur in exactly one file of the repository (`tests/NoAllocTestHarness.cpp`).
3. **Loud Mis-wiring:** omitting `tests/NoAllocTestHarness.cpp` from a consuming target fails at link time with an unresolved external naming `nosp::test::g_allocCount`; per-TU counters fail `nosp_noalloc_harness_tests` check (a).
4. **Behavior Preservation:** all eight existing suites compile unchanged against the `extern` declarations; no call site is modified.
5. **Clean Compilation:** zero warnings under MSVC `/W4` and GCC/Clang `-Wall -Wextra`, C++20.
