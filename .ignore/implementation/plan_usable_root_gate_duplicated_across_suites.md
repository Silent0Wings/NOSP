# Implementation Plan: Hoist the Duplicated Usable-Root Gate Into One Shared Predicate

**Feature Name:** `usable-root-gate-duplicated-across-suites`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `include/nosp/spatial/TraversalKernel.hpp` (shared `HasUsableRoot(const FlatBVH&)` beside `FlatBVH`)
- `tests/spatial/test_bunny_view_depth_headroom.cpp` (delete local `HasUsableRoot`, line 404)
- `tests/spatial/test_view_aligned_splitter.cpp` (delete `usableRoot` lambda, lines 1141-1143)
- `src/neural/DynamicPartitionController.cpp` (`AdoptTreeChildBounds`, lines 425-446 — third hand-rolled copy)
**Architectural References:**
- Backlog entry: `usable-root-gate-duplicated-across-suites` in `.ignore/todo/todo.md` (line 1673)
- Related but separate open entry: `degenerate-fallback-outcome-surface` in `.ignore/todo/todo.md` (line 1554) — production API surfacing, out of scope here

---

## 1. Problem Statement & Scope

### 1.1 Problem
The "usable two-sided root" predicate — `nodes.size() > 1 && nodes[0].count == 0` (or its negation) — is encoded by hand in three places that can silently disagree: `HasUsableRoot` in `tests/spatial/test_bunny_view_depth_headroom.cpp:404`, the `usableRoot` lambda in `tests/spatial/test_view_aligned_splitter.cpp:1141-1143`, and the single-leaf handling in `DynamicPartitionController::AdoptTreeChildBounds` (`src/neural/DynamicPartitionController.cpp:425-446`, which re-derives "is the root a real two-sided split" from `root.count == 0` plus a `right < nodes.size()` bounds check). `box-test-metric-is-gameable` closed on the principle that a one-node tree must be excluded from scored comparisons; if one copy drifts, two suites measure different things while both pass.

### 1.2 Scope
- One shared helper `HasUsableRoot(const FlatBVH&)` declared inline beside `FlatBVH` in `TraversalKernel.hpp`, cited by every call site.
- Replace both suite-local definitions and re-express the controller's root check through the shared predicate with identical behavior.

### 1.3 Non-Goals
- No API surfacing of the builder's fallback outcome (that is `degenerate-fallback-outcome-surface`, still open) — this entry only unifies the existing predicate.
- No change to any suite's scoring, rejection counts, or the controller's published child bounds.
- Planning only; no code written in this pass.

## 2. Architectural Principles & Golden Rules
- **Single source of truth:** one definition of "usable root"; suites and production code cite it, never re-derive it.
- **Semantics frozen:** the predicate's truth value is bit-identical to today's `nodes.size() > 1 && nodes[0].count == 0` — this is a hoist, not a rule change.
- **Contract beside the type:** the helper lives in `TraversalKernel.hpp` next to `FlatBVH` and the layout comment it depends on.
- **The trap stays documented:** the helper's doc comment carries the single-leaf fallback rationale (box-test count equals ray count; must never be scored).
- **English only; reference hygiene:** cite only paths that exist.

## 3. Already-Implemented / Baseline State
- `tests/spatial/test_bunny_view_depth_headroom.cpp:404-406` — local `HasUsableRoot` with the exact predicate; used ~10 times in that file (lines 444, 466, 612, 845, 884, 1483, 1512, 1517 …).
- `tests/spatial/test_view_aligned_splitter.cpp:1141-1143` — `usableRoot` lambda, identical body; used to reject degenerate candidates from both sweep families (lines 1161, 1181).
- `src/neural/DynamicPartitionController.cpp:425-446` — `AdoptTreeChildBounds` hand-rolls the layout knowledge: `root.count == 0` with `left = root.leftOrFirst; right = left + 1; right < nodes.size()` decides between publishing the two child boxes, else falls back to publishing the root box twice (single-leaf or malformed tree).
- `include/nosp/spatial/TraversalKernel.hpp` — contains no `HasUsableRoot` today (verified by search); `FlatBVH` is defined at line 34, layout contract at lines 20-21.
- Test coverage exists for all three affected consumers: CTest `bunny_view_depth_headroom` (`CMakeLists.txt:602`), `view_aligned_depth_slicing` (`CMakeLists.txt:557`), `dynamic_partition_controller` (`CMakeLists.txt:1177`).

## 4. Staged Implementation Breakdown

### Stage 1: Shared Predicate
- **Stage 1, Item 1:** `hoist-shared-predicate` — add `[[nodiscard]] inline bool HasUsableRoot(const FlatBVH& bvh)` to `TraversalKernel.hpp` directly beside `struct FlatBVH`, body exactly `bvh.nodes.size() > 1 && bvh.nodes[0].count == 0`, with a doc comment stating why single-leaf fallbacks are excluded (box tests == ray count; the withdrawn +23.09% artifact) and that the check depends on the sibling-adjacent layout contract at lines 20-21.

### Stage 2: Migrate the Three Call Sites
- **Stage 2, Item 1:** In `tests/spatial/test_bunny_view_depth_headroom.cpp`, delete the local `HasUsableRoot` (line 404) and route all its call sites through the shared `nosp::spatial::HasUsableRoot`.
- **Stage 2, Item 2:** In `tests/spatial/test_view_aligned_splitter.cpp`, delete the `usableRoot` lambda (lines 1141-1143) and use the shared predicate in both sweep-family rejection checks (lines 1161, 1181).
- **Stage 2, Item 3:** In `src/neural/DynamicPartitionController.cpp`, re-express `AdoptTreeChildBounds`'s root test through the shared predicate — decide first whether the controller's `root.count == 0 && right < nodes.size()` check is truth-equivalent to `HasUsableRoot(tree_)` for every tree shape it can receive (root `leftOrFirst` non-zero is the one divergence candidate); keep the published bounds byte-identical in all cases (empty tree, single-leaf fallback, real split, malformed index) and record the equivalence argument in the Execution Status.

### Stage 3: Verification
- **Stage 3, Item 1:** Grep audit: the literal predicate `nodes.size() > 1 && nodes[0].count == 0` (and its direct negation form) appears exactly once in the repository — in `TraversalKernel.hpp`; no suite re-derives it.
- **Stage 3, Item 2:** Full ctest run — `bunny_view_depth_headroom`, `view_aligned_depth_slicing`, and `dynamic_partition_controller` all green with unchanged rejection counts and unchanged controller child bounds.

## 5. Definite Acceptance Criteria
1. A single `HasUsableRoot(const FlatBVH&)` definition in `TraversalKernel.hpp` serves every call site; neither suite carries a local copy (`Done when` of the backlog entry).
2. The controller's `AdoptTreeChildBounds` cites the shared predicate (or a documented, proven-equivalent form derived from it) with byte-identical output for all four tree shapes.
3. Grep shows the hand-written predicate exactly once in the repository.
4. The three affected CTest suites remain green with unchanged behavior; no scoring, gating, or API-surface change occurs.
