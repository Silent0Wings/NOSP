# Implementation Plan: Surface the BuildWithSplit Degenerate-Fallback Outcome

**Feature Name:** `degenerate-fallback-outcome-surface`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/spatial/TraversalKernel.hpp` (`FlatBVH` — shared `HasUsableRoot()` predicate beside the struct)
- `include/nosp/spatial/SplitConstrainedBuilder.hpp` (`BuildWithSplit` doc comment — the scoring trap)
- `tests/spatial/test_bunny_view_depth_headroom.cpp` (replace private `HasUsableRoot`)
- `tests/spatial/test_view_aligned_splitter.cpp` (replace private `usableRoot` lambda)
**Architectural References:**
- Backlog entry: `degenerate-fallback-outcome-surface` in `.ignore/todo/todo.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`SplitConstrainedBuilder::BuildWithSplit` falls back to a single-leaf tree when the forced root plane leaves one side empty (e.g. t=0/1 candidates). At the call site that fallback is indistinguishable from a real two-sided root, so any sweep that minimises box tests will select it — a single-leaf tree trivially minimises box tests (its box-test count is exactly the ray count) while carrying no hierarchy. Two suites therefore carry private, hand-rolled copies of the same gate: `HasUsableRoot` in `tests/spatial/test_bunny_view_depth_headroom.cpp:404-406` and an identical `usableRoot` lambda in `tests/spatial/test_view_aligned_splitter.cpp:1141-1143`, both testing `nodes.size() > 1 && nodes[0].count == 0`. The predicate exists nowhere in the production API, so a third suite could re-derive it wrongly and the trap stays one API away. This is the artifact behind the withdrawn +23.09% figure and the bogus 98.7% group-5 "win" from a single degenerate t=0.95 root (see the entry's Note; `plan_view_aligned_depth_slicing.md` §status).

### 1.2 Scope
- Expose the fallback outcome through the production API so callers can tell "forced root collapsed" from "forced root built" without inferring it from node counts.
- Replace both per-suite private gates with the shared predicate.
- Document the scoring trap on `BuildWithSplit`.

### 1.3 Non-Goals
- No change to builder behavior: the fallback still builds, still logs once to stderr — only its *outcome becomes visible*.
- No change to sweep tables or candidate sets (`kViewDepthSweep` raw sweeping is tracked by other entries, not this one).
- No change to `FlatBVH`'s memory layout or the traversal kernel — the predicate is a read-only accessor over `nodes`.
- No gate rewrites beyond the two named suites; other `nodes.size() > 1` checks (e.g. `tests/spatial/test_split_constrained_builder.cpp:451`) are non-vacuous-output assertions, not fallback gates, and stay untouched.

## 2. Architectural Principles & Golden Rules
- **One shared predicate:** the fallback test is defined once, beside the `FlatBVH` struct it inspects — suites consume it, never re-derive it.
- **Header-inline, zero cost:** a `constexpr`/inline accessor adds no link edge and no allocation; query/render-loop rules in `.agents/AGENTS.md` are unaffected.
- **API over inference:** a semantic outcome ("this tree is usable") is exposed by the type, not reconstructed at each call site from layout details.
- **Documented trap travels with the API:** the scoring rule ("fallback box-test count == ray count; never score it") sits on `BuildWithSplit` where candidates are produced.

## 3. Already-Implemented / Baseline State
- `BuildWithSplit` is declared at `include/nosp/spatial/SplitConstrainedBuilder.hpp:88-91`; its doc comment (`:83-87`) already states the fallback exists ("single-leaf tree with a one-shot stderr log — never a childless internal node, never a silent empty tree") but says nothing about scoring or how to detect the outcome.
- `FlatBVH` is declared at `include/nosp/spatial/TraversalKernel.hpp:34-35` (`std::vector<BvhNode> nodes; Preorder; nodes[0] is the root`); the node contract at `:20-25` (`count == 0 -> internal`) is what makes `nodes[0].count == 0` the two-sided-root test.
- Both private gates are byte-equivalent in semantics: `test_bunny_view_depth_headroom.cpp:405` and `test_view_aligned_splitter.cpp:1142` both return `bvh.nodes.size() > 1 && bvh.nodes[0].count == 0`.
- Consumers of the private gates: the bunny suite calls `HasUsableRoot` at 8 sites (`:444, :466, :612, :845, :884, :1483, :1512, :1517`); the view-aligned suite calls `usableRoot` at 2 sites (`:1161, :1181`).
- CTest coverage in place: `split_constrained_builder` (`CMakeLists.txt:402`), `view_aligned_depth_slicing` (`:557`), `bunny_view_depth_headroom` (`:602`), `traversal_kernel` (`:361`) — all green at baseline (39/39 suites).

## 4. Staged Implementation Breakdown

### Stage 1: Shared Predicate Contract
- **Stage 1, Item 1:** (`surface-the-outcome`, decision) Scoped assumption recorded: expose the outcome as a predicate on `FlatBVH` — `[[nodiscard]] bool HasUsableRoot() const noexcept` (header-inline in `TraversalKernel.hpp`, returning `nodes.size() > 1 && nodes[0].count == 0`) — rather than a flagged return from `BuildWithSplit`. Rationale: a flagged return would ripple into every existing `BuildWithSplit` call site across two suites; the predicate is additive and lets both suites switch without touching build calls. Alternative rejected for this plan; re-open only if a caller needs the outcome at build time.
- **Stage 1, Item 2:** Add the accessor to `FlatBVH` in `include/nosp/spatial/TraversalKernel.hpp` with a doc comment naming both semantics: true = real two-sided root (usable, scoreable); false = single-leaf fallback or empty tree (never scoreable — its box-test count is exactly the ray count).

### Stage 2: Gate Migration & Trap Documentation
- **Stage 2, Item 1:** (`share-the-gate`) Replace the private `HasUsableRoot` function in `tests/spatial/test_bunny_view_depth_headroom.cpp:404-406` with calls to `bvh.HasUsableRoot()`; keep the local name as a thin forwarder only if it improves readability at the 8 call sites — the predicate body must not remain local.
- **Stage 2, Item 2:** (`share-the-gate`) Replace the `usableRoot` lambda in `tests/spatial/test_view_aligned_splitter.cpp:1141-1143` with `bvh.HasUsableRoot()` at both call sites; delete the lambda.
- **Stage 2, Item 3:** (`document-the-trap`) Extend the `BuildWithSplit` doc comment in `include/nosp/spatial/SplitConstrainedBuilder.hpp:83-91`: when the empty-side fallback fires, the resulting single-leaf tree's box-test count equals the ray count, so it must never be scored as a sweep candidate — gate on `FlatBVH::HasUsableRoot()` before comparing metrics.

### Stage 3: Verification
- **Stage 3, Item 1:** Grep both suites for any remaining local fallback derivation (`nodes.size() > 1` combined with `nodes[0].count == 0`) — expected: zero outside the shared accessor.
- **Stage 3, Item 2:** Add/extend one unit check in `tests/spatial/test_split_constrained_builder.cpp`: force a degenerate root (empty side), assert `!bvh.HasUsableRoot()`; build a normal interior split, assert `bvh.HasUsableRoot()` — the negative case proves the predicate rejects exactly the artifact it exists for.
- **Stage 3, Item 3:** Full `ctest` — especially `split_constrained_builder`, `view_aligned_depth_slicing`, `bunny_view_depth_headroom`, `traversal_kernel` — must stay green; the migration is mechanical (same semantics), so any red is a regression, not a tolerated delta.

## 5. Definite Acceptance Criteria
1. No suite re-derives the fallback test locally: grep finds the `nodes.size() > 1 && nodes[0].count == 0` formula only inside `TraversalKernel.hpp` (`Done when`, part 1).
2. The fallback cannot be scored through the documented API: `BuildWithSplit`'s doc comment states the box-test-count == ray-count trap and directs callers to `FlatBVH::HasUsableRoot()` (`Done when`, part 2).
3. A negative-case test proves a degenerate forced root reports `HasUsableRoot() == false` and an interior split reports `true` (Stage 3 Item 2).
4. Full `ctest` is green (all suites, no deltas) after the migration.
5. Builder behavior is unchanged: no edit to `SplitConstrainedBuilder.cpp`, no change to the fallback's tree shape or stderr log.
