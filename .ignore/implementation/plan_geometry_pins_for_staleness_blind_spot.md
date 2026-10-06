# Implementation Plan: Geometry Pins for the Staleness Blind Spot

**Feature Name:** `geometry-pins-for-staleness-blind-spot`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tests/spatial/test_view_aligned_splitter.cpp` (parity groups)
- `tests/spatial/test_mesh_splitter.cpp`
- `tests/spatial/test_optimal_slice_evaluator.cpp`
- `tests/spatial/test_split_constrained_builder.cpp` (exemplar — `TestAdversarialMutation`, read-only reference)

**Architectural References:**
- Backlog entry: `geometry-pins-for-staleness-blind-spot` in `.ignore/todo/todo.md` (line 740) and `.ignore/todo/todo_spatial_splitting.md` (line 337)
- Fairness & Oracle Validation in Benchmarks (invariants must catch wrong geometry, not just well-formed structure): `.agents/AGENTS.md`
- Plan Prompt STEP 1 (staged items, measurable exit gates): `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
Structural invariants — reachability, permutation, conservation, oracle parity — pass on a tree built from STALE geometry. The prim-rec red-proof run demonstrated it concretely: with the old cache, `VerifyReachability` and every permutation check stayed green on the stale tree, and only explicit identity/geometry pins failed (`FAILED: 7 of 463 checks`, all 7 in the new group's pins). Any suite that mutates its input and rebuilds, but asserts only structure, has the same blind spot: a stale cache or stale derivation is invisible to it.

### 1.2 Scope
- Audit the rebuild-after-mutation suites the entry names (`test_view_aligned_splitter.cpp` parity groups, `test_mesh_splitter.cpp`, `test_optimal_slice_evaluator.cpp`) and record which pin geometry.
- Add targeted geometry pins (known mutated vertex position vs rebuilt root/leaf box extents) wherever the pattern lacks one.
- No production code, no cache-policy changes.

### 1.3 Non-Goals
- Cache validity itself is owned by `heuristic-cache-validity-audit` (proving or fixing keys) — this entry only makes staleness VISIBLE to existing suites.
- `TestAdversarialMutation` in `tests/spatial/test_split_constrained_builder.cpp` already carries the pins; it is the exemplar, not a change target.
- No new test frameworks, no tolerance-loosening, no changes to oracle-parity logic.

## 2. Architectural Principles & Golden Rules
- **Structure is not geometry:** every rebuild-after-mutation suite must assert at least one value that a stale build would get wrong.
- **Pins are exact and deterministic:** prefer exact float equality against a known mutated vertex / box extent; no epsilon games where bit-exactness holds.
- **Pins are non-vacuous:** each new pin must be shown red when fed pre-mutation geometry.
- **Reuse the exemplar pattern:** fresh-pointer reference build plus geometry pins, exactly as `TestAdversarialMutation` demonstrates.
- **Reference hygiene:** only existing paths appear in comments and notes.

## 3. Already-Implemented / Baseline State
- Exemplar exists: `TestAdversarialMutation` (`tests/spatial/test_split_constrained_builder.cpp`, group 11) mutates `tris[7].v1.x = 500.0f` in place, rebuilds over the same span, compares against a fresh-pointer reference (`SameOutput`) and pins root-AABB geometry — those are the 7 pins that went red on the stale cache while structural checks stayed green.
- `tests/spatial/test_mesh_splitter.cpp` carries structural checks only where measured: `IsPermutation` at lines 123-124, 288-316, and 657 — geometry-pin coverage of its rebuild paths is unaudited.
- `tests/spatial/test_view_aligned_splitter.cpp` carries conservation/containment/determinism plus the `BruteForceIndex` oracle and permutation checks (lines 361-363, 629, 677, 742, 822-823) — all structural; the parity groups are the entry's audit target.
- `tests/spatial/test_optimal_slice_evaluator.cpp` pins a camera-derived distance (`viewDepthBestDistance == interval.DepthAt(viewDepthBestT)` in `TestViewDepthJitteredGridExactness`, line 401) — geometry-derived but not mutation-derived; the audit decides whether its rebuild sites qualify.
- CTest entries exist for all four suites: `mesh_splitter`, `view_aligned_depth_slicing`, `optimal_slice_evaluator`, `split_constrained_builder`.

## 4. Staged Implementation Breakdown

### Stage 1: Audit the Rebuild-After-Mutation Suites
- **Stage 1, Item 1:** `audit-rebuild-tests` — inventory every test in the three named suites that mutates or derives its input and then rebuilds or re-evaluates (search for in-place mutation, mutation-and-compare, and rebuild-over-same-span patterns); for each site record: the mutation, the rebuild path, the structural checks present, and whether any geometry fact is pinned (`Stage 1, Item 1` produces the audit table used in Stage 3).
- **Stage 1, Item 2:** Classify each site: pinned (>= 1 assertion on a geometry value derived from the mutated data) vs unpinned (structure-only). Flag the parity groups of `test_view_aligned_splitter.cpp`, the split paths of `test_mesh_splitter.cpp`, and any evaluator site that re-scores after input change.

### Stage 2: Add Targeted Geometry Pins
- **Stage 2, Item 1:** `add-geometry-pins` — for every unpinned site, add one targeted pin in the `TestAdversarialMutation` style: a known vertex position after mutation checked against the rebuilt root/leaf box extents (e.g. moving a vertex to x = 500 must be visible in the root box max-x), chosen so a stale build necessarily fails it.
- **Stage 2, Item 2:** Prove non-vacuity once per new pin during development: temporarily feed the pre-mutation value (or restore the stale state) and confirm the pin goes red; record that red result in a short comment above the pin so future readers know it was demonstrated, not assumed.

### Stage 3: Verification
- **Stage 3, Item 1:** Run `ctest -R mesh_splitter`, `ctest -R view_aligned_depth_slicing`, `ctest -R optimal_slice_evaluator`, and `ctest -R split_constrained_builder` — all green with the new pins in place.
- **Stage 3, Item 2:** Re-issue the Stage 1 audit table: every rebuild-after-mutation site now shows >= 1 geometry pin; no suite regressed to structure-only coverage.
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` both report 0 (comments added by this entry must cite only existing paths).

## 5. Definite Acceptance Criteria
1. Every rebuild-after-mutation test in the audited suites asserts at least one geometry value derived from the mutated data (backlog `Done when`), with the audit table naming the pin location per site.
2. Every new pin was demonstrated non-vacuous — red against pre-mutation/stale geometry — and the demonstration is recorded in the test comment.
3. CTest `mesh_splitter`, `view_aligned_depth_slicing`, `optimal_slice_evaluator`, and `split_constrained_builder` all pass with the pins added.
4. No production source (`src/`, `include/nosp/`) and no cache policy is modified by this entry.
5. Both `.ignore/scripts` reference checkers report 0.
