# Implementation Plan: Same-Thread Nesting Precondition for the Split-Constrained Builder

**Feature Name:** `nested-build-threadlocal-precondition`
**Plan Status:** 🟢 Completed
**Target Files:**
- `src/spatial/SplitConstrainedBuilder.cpp` (prim-record cache, `PrepareArena`, both `Build*` entry points)
- `include/nosp/spatial/SplitConstrainedBuilder.hpp` (entry-point precondition documentation)
**Architectural References:**
- Backlog entry: `nested-build-threadlocal-precondition` in `.ignore/todo/todo.md` (line 750) and `.ignore/todo/todo_spatial_splitting.md` (line 347)
- Zero-allocation invariant the guard must respect: `.agents/AGENTS.md`, "Zero-Allocation in Query & Render Loops"

---

## 1. Problem Statement & Scope

### 1.1 Problem
`BuildCtx::recs` (defined at `src/spatial/SplitConstrainedBuilder.cpp:311`) aliases `gPrimRecs.data()` — the `thread_local` prim-record buffer created at line 258 — while `PrepareArena` (line 804) can `gPrimRecs.resize(n)` (line 848) and `gPrimRecsSrc.resize(n)` (line 885). A nested `Build*` call on the SAME thread would reallocate those buffers and dangle the outer call's alias, corrupting the build silently. Today the build path has no callbacks, so nesting is unreachable — but the cache comment ("thread_local keeps the builder re-entrant across threads", line 257) overstates the guarantee: per-thread buffers make builds safe ACROSS threads, not re-entrant on one thread. A future refactor that introduces same-thread nesting would hit silent UB instead of a loud failure.

### 1.2 Scope
- State the no-same-thread-nesting precondition precisely on both `Build*` entry points and on the prim-record cache.
- Add a debug-only build-depth guard that asserts on nested entry.

### 1.3 Non-Goals
- No redesign of the arena/cache architecture (no per-call arena, no callback plumbing) — the precondition is documented and asserted, not structurally removed.
- No release-build behavior change; no performance work; no production-allocation changes. Planning only.

## 2. Architectural Principles & Golden Rules
- **Precision over reassurance:** the comment must say exactly what thread_local buys (cross-thread isolation) and what it does not (same-thread re-entrancy).
- **Fail loud, not silent:** any future same-thread nesting trips an assert in debug builds rather than corrupting a tree.
- **Zero-cost in release:** the depth counter compiles out or is a single scalar increment — no allocation, no locking, no measurable overhead on the build path.
- **Guard the invariant, don't change it:** `PrepareArena` resize semantics and both build algorithms stay behaviorally identical.
- **English only; reference hygiene:** cite only existing paths.

## 3. Already-Implemented / Baseline State
- `src/spatial/SplitConstrainedBuilder.cpp:257-258` — `static thread_local std::vector<PrimRec> gPrimRecs;` with the imprecise "re-entrant across threads" comment; second cache `gPrimRecsSrc` at line 302 with the same aliasing exposure.
- `src/spatial/SplitConstrainedBuilder.cpp:311` — `struct BuildCtx` where `recs` aliases `gPrimRecs.data()` (contract comment at lines 309-311).
- Entry points: `BuildDefaultSAH` (line 937) and `BuildWithSplit` (line 957); each calls `PrepareArena` (lines 941, 962) then captures `gPrimRecs.data()` into `BuildCtx` (lines 944, 965).
- `PrepareArena` (line 804) resizes both thread_local vectors when the triangle count changes (lines 848, 885) — the reallocation that would dangle a nested caller's alias.
- No nesting guard, depth counter, or assert exists anywhere in the file; no callback exists on the build path today, so the defect is latent, not active (all suites pass).

## 4. Staged Implementation Breakdown

### Stage 1: Document the Precondition
- **Stage 1, Item 1:** `document-no-nesting` — add a precondition comment to both `BuildDefaultSAH` and `BuildWithSplit` (declaration docs in `include/nosp/spatial/SplitConstrainedBuilder.hpp` plus a short pointer at the definitions in `src/spatial/SplitConstrainedBuilder.cpp`): "must not be called re-entrantly on the same thread; a nested call would resize the shared thread_local prim-record buffers and dangle the outer `BuildCtx::recs` alias."
- **Stage 1, Item 2:** Reword the cache comment at `src/spatial/SplitConstrainedBuilder.cpp:257` (and the matching contract comment near `gPrimRecsSrc`, line 302) so the claim is precise: per-thread buffers make concurrent builds on DIFFERENT threads safe; same-thread nesting is forbidden and asserted in debug builds (cross-reference the Stage 2 guard).

### Stage 2: Debug-Only Nesting Guard
- **Stage 2, Item 1:** `debug-nesting-guard` — introduce a `static thread_local int` build-depth counter with an RAII scope guard around the `PrepareArena` + build body of both entry points: increment on entry, decrement on exit (exception-safe), and `assert(depth == 0)` at entry so a nested call fires immediately.
- **Stage 2, Item 2:** Gate the whole guard behind the standard debug mechanism (`#ifndef NDEBUG` with `<cassert>`; the repo defines no `NOSP_ASSERT` macro — verified by search, so do not invent a new macro unless a repo-wide convention appears later). Document the release-build policy: counter and assert compiled out, zero overhead, precondition remains documentation-only in release.

### Stage 3: Verification
- **Stage 3, Item 1:** Red-proof the guard: in a scratch build (reverted after recording), add a temporary self-nesting `Build*` call on one thread and capture the assert transcript showing the guard fires at depth 1. Record the transcript location in the Execution Status.
- **Stage 3, Item 2:** Full ctest run — all suites green; the guard is silent on every legitimate (non-nested) build, and zero-allocation gates (`noalloc_harness_multi_tu` and the delta-based suite gates) stay green because the counter is a scalar with no allocation.

## 5. Definite Acceptance Criteria
1. The no-same-thread-nesting precondition is documented on both `Build*` entry points and on the prim-record cache (`document-no-nesting`), replacing the imprecise "re-entrant across threads" claim.
2. A debug build asserts on nested entry — proven by a recorded red-proof transcript of a synthesized same-thread nesting (`debug-nesting-guard`).
3. Release builds carry no guard overhead (counter/assert compiled out), and the documented release policy states so.
4. Full ctest remains green and all zero-allocation gates remain at zero allocations — no behavior change for any non-nested caller.
