# Implementation Plan: Shared FlatBVH Layout-Contract Validator

**Feature Name:** `flatbvh-layout-contract-validator`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/spatial/TraversalKernel.hpp` (header-inline `ValidateFlatBVH` beside the layout contract)
- `tests/spatial/test_split_constrained_builder.cpp` (gate builder output; subsume `VerifyReachability`)
- `tests/spatial/test_traversal_kernel.cpp` (gate hand-built fixtures + negative case)
- `tests/spatial/test_bunny_view_depth_headroom.cpp` (gate sweep builds)
- `tests/spatial/test_view_aligned_splitter.cpp` (gate Group 5 builds)
**Architectural References:**
- Backlog entry: `flatbvh-layout-contract-validator` in `.ignore/todo/todo.md` (line 1543)
- Layout contract comment: `include/nosp/spatial/TraversalKernel.hpp`, lines 20-21 ("right at `leftOrFirst + 1`")

---

## 1. Problem Statement & Scope

### 1.1 Problem
The `FlatBVH` sibling-adjacent child layout — `count == 0` internal nodes store the left child at `leftOrFirst` and the right child at `leftOrFirst + 1` (`include/nosp/spatial/TraversalKernel.hpp:20-21`) — exists only in comments. A builder that violates it (right child appended after the whole left subtree, indexed as `leftOrFirst + subtreeSize(left)`) causes traversal to skip whole subtrees and silently undercount: the retired `local_bvh` undercounted box tests ~20x (900 vs 19142 on the same 256 rays) and flipped the depth-vs-axis comparison sign (+11.6% to -0.5%) with no suite failure. Reachability checking exists only as a private helper (`VerifyReachability`, `tests/spatial/test_split_constrained_builder.cpp:306`) that flat-iterates nodes — it never walks from the root, never checks sibling adjacency, and no other suite has any check at all.

### 1.2 Scope
- One shared, header-inline `ValidateFlatBVH(const FlatBVH&, std::uint32_t triCount)` callable from any suite: every node reachable exactly once from the root, internal children in-bounds and sibling-adjacent, leaf ranges partitioning `[0, N)` exactly.
- Gate builder output in the four named suites; a negative case proving the validator rejects the historical mis-indexing.

### 1.3 Non-Goals
- No change to `BvhNode`, `FlatBVH`, traversal, or any builder's output — validation only; production behavior is untouched.
- No per-suite validator copies and no new CTest target — the check lands inside existing suites.
- Planning only; no code written in this pass.

## 2. Architectural Principles & Golden Rules
- **Contract beside its declaration:** the validator lives in `TraversalKernel.hpp` directly under the layout-contract comment, so contract and check cannot drift apart.
- **One shared validator:** suites call the same function; `VerifyReachability` is subsumed rather than kept as a second opinion.
- **Loud before published:** any suite that prints a traversal number validates the tree it measured first.
- **Test-only allocation is allowed, but not inside allocation-gated regions:** `ValidateFlatBVH` may allocate its seen-array; call sites are placed outside `NOSP_EXPECT_NO_ALLOC`-gated groups (notably the view-depth suite's zero-allocation group).
- **English only; reference hygiene:** cite only paths that exist.

## 3. Already-Implemented / Baseline State
- `include/nosp/spatial/TraversalKernel.hpp:20-21` — the comment-only contract; `BvhNode` (line 22) and `FlatBVH` (line 34) are defined here; `TraverseRay` (line 107) consumes the `leftOrFirst + 1` layout at line 154.
- `tests/spatial/test_split_constrained_builder.cpp:306-336` — `VerifyReachability(bvh, n, tag)` checks leaf-range partitioning and each triangle index exactly once, but flat-iterates all nodes (no root reachability) and checks no child adjacency; used at ~15 call sites in that file only.
- `tests/spatial/test_traversal_kernel.cpp` — hand-builds small trees (lines 62-92) and a deep tree (line 313) with no layout validation whatsoever.
- `tests/spatial/test_bunny_view_depth_headroom.cpp` and `tests/spatial/test_view_aligned_splitter.cpp` — build and score candidate trees (sweep loops, Group 5) with no layout check before publishing box-test numbers.
- CTest registration exists for all four suites: `split_constrained_builder` (`CMakeLists.txt:402`), `traversal_kernel` (`CMakeLists.txt:361`), `bunny_view_depth_headroom` (`CMakeLists.txt:602`), `view_aligned_depth_slicing` (`CMakeLists.txt:557`).
- The historical failure class (right child at `leftOrFirst + subtreeSize(left)`) is documented in the backlog entry's Note and in the `test-local-bvh-in-view-depth-suite` closure — no test currently reproduces it.

## 4. Staged Implementation Breakdown

### Stage 1: Shared Validator in the Contract Header
- **Stage 1, Item 1:** `shared-validator` — implement `[[nodiscard]] bool ValidateFlatBVH(const FlatBVH& bvh, std::uint32_t triCount)` as a header-inline function in `TraversalKernel.hpp` immediately below the layout-contract comment, with three checks: (a) DFS from node 0 visits every node exactly once (child indices in-bounds, no cycles, final visit count equals `nodes.size()`, empty tree handled per a documented rule); (b) every internal node's children sit at `leftOrFirst` and `leftOrFirst + 1`, both `< nodes.size()`; (c) leaf ranges partition `primIndices` into exactly `[0, triCount)` with each index seen exactly once.
- **Stage 1, Item 2:** Decide the failure-reporting shape (plain `bool` plus an optional suite-side `tag` string passed by the caller, mirroring `VerifyReachability`'s messages) and document that the function may allocate its seen-array, so it must not be called inside allocation-gated test regions.

### Stage 2: Gate the Builders
- **Stage 2, Item 1:** In `tests/spatial/test_split_constrained_builder.cpp`, replace the body of `VerifyReachability` with a call to `ValidateFlatBVH` (keeping its `tag` diagnostics) so every existing call site is upgraded to the full contract check with no signature churn.
- **Stage 2, Item 2:** In `tests/spatial/test_traversal_kernel.cpp`, validate every hand-built fixture tree (the line-62 sample, the deep tree at line 313, and any others) after construction.
- **Stage 2, Item 3:** In `tests/spatial/test_bunny_view_depth_headroom.cpp` and `tests/spatial/test_view_aligned_splitter.cpp`, validate each candidate family's built tree before it can be scored — at minimum the first build of each family and the selected winner per pose (document the exact call points in the Execution Status; both are O(nodes + N) against a 1500-triangle bunny, cheap next to traversal), always outside the zero-allocation-gated groups.

### Stage 3: Negative Case and Verification
- **Stage 3, Item 1:** `negative-case` — in `tests/spatial/test_traversal_kernel.cpp`, construct a deliberately mis-indexed tree that places the right child at `leftOrFirst + subtreeSize(left)` (the exact retired bug) and assert `ValidateFlatBVH` returns `false` for it; also assert the correctly indexed twin of the same fixture returns `true`.
- **Stage 3, Item 2:** Full ctest run — all suites green; the four gated suites now fail before publishing any traversal number if the layout contract is violated.

## 5. Definite Acceptance Criteria
1. `ValidateFlatBVH` exists once in `TraversalKernel.hpp` and is callable from any suite; no suite keeps a private reachability helper (`VerifyReachability` subsumed).
2. All four named suites validate builder output before scoring it: `split_constrained_builder`, `traversal_kernel`, `bunny_view_depth_headroom`, `view_aligned_depth_slicing`.
3. The negative case rejects the historical mis-indexing class (`right child at leftOrFirst + subtreeSize(left)`) — the pattern that produced the "+11.6%" figure now fails a check before it can publish a number (`Done when` of the backlog entry).
4. Full ctest remains green, allocation-gated groups remain at zero allocations, and no production code changes.

## Execution Status (2026-10-16)

- All three items done. Placement deviation: `include/nosp/spatial/FlatBvhValidate.hpp` instead of TraversalKernel.hpp (keeps tool binaries byte-stable; only tests include it).
- Suites: traversal_kernel, split_constrained_builder, bunny_view_depth_headroom pass (bunny verdict unchanged: UNMET -1.48 %).
