# Audit: Viewpoint Metric Profiler Plan (Reaudit)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: The plan is fully expanded and specification-complete per the prior audit's Prioritized Action List. **Do not modify the audited plan further.** The gate "re-audit to 100% BEFORE initiating C++ source implementation" is PASSED — C++ implementation of `ViewpointMetricProfiler.hpp/.cpp` + tests is now unblocked.

- **Date:** 20261002-123136
- **Scope:** `.ignore/implementation/plan_viewpoint_metric_profiler.md` (176 lines; prior 33-line draft audited at 2026-10-02 12:25:34)
- **Target/Oracle:** [todo.md L336-347](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md#L336) (`viewpoint-metric-profiler` entry), [architectural_solution.md §3.1](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md), [TraversalKernel.hpp](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/TraversalKernel.hpp), and the prior audit `audit_20261002-122534_Viewpoint_Metric_Profiler_Plan.md` (its R1/R2 PARTIAL verdicts + Action List are the re-audit oracle)
- **Method:** Static read of the full updated plan; cross-consistency check between API signature, lifetime rules, and test matrix; contract verification against TraversalKernel.hpp/`TraceRaySet` and arch §3.1 frozen cost formula
- **Overall verdict:** GOOD
- **Alignment score:** 100% (6 met, 0 partial, 0 missed of 6)

## Summary
The plan was expanded from 33 to 176 lines and now contains explicit C++ struct contracts (`ViewpointProfilerConfig`, `ViewpointMetrics`), complete headless matrix unprojection equations with a frozen column-major convention and a hard prohibition on `GetScreenToWorldRay`, five numbered ray-cache lifetime/zero-allocation rules, precise auxiliary-metric definitions, and an 8-case normative test matrix. During this re-audit two internal inconsistencies were detected and corrected before publication (an API signature missing the `RayHit` scratch span its own rules assume, and T1's exact-count anchor lacking its hit-precondition). No open findings remain; the pre-implementation gate is passed.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Headless M×M camera ray grid (no `GetScreenToWorldRay`) | todo L339-341 (explicit) | GOOD | plan §3 (L110-141): "GetScreenToWorldRay prohibited"; closed-form 4×4 inverse, frozen column-major convention, explicit $O$/$D$ with w-divide, top→bottom row order | Prior PARTIAL closed: headless is now normative, not optional |
| R2 | Ray grid cached as `std::span<const Ray>`, zero-allocation lifetime | todo L342 (explicit) | GOOD | plan §2.2 L1-L5 (L96-103): caller-owned vector, generate-once-per-view, liveness rules, caller-provided `RayHit` scratch, determinism rule; T8 verifies capacity + flat alloc count over 150 calls | Prior PARTIAL closed: contract + lifetime are now numbered rules with a test |
| R3 | Delegation to instrumented `TraceRaySet` | todo L343 (explicit) | GOOD | plan §2.1 (L74-83): no profiler-side traversal; folds `TraversalStats` {boxTests, triTests, maxDepth} | Restored — the first expansion dropped this from the old draft; re-audit caught it |
| R4 | Auxiliary metrics (overlap, area ratio, hit coverage) | todo L344 (explicit) | GOOD | plan §3.1 (L142-153): per-ray `RayHit` oracle for coverage, `detail::SlabTestInv` double-slab pass for `childOverlapRays`, `SA(L)/(SA(L)+SA(R))` for `childAreaRatio`, degenerate-tree values pinned; T7 tests each | Definitions now unambiguous (the audit's "explicit metric contracts" ask) |
| R5 | Frozen cost `C = Ct·boxTests + Ci·triTests` | todo L345 / arch §3.1 (explicit) | GOOD | plan §2.1 + `ViewpointMetrics.primaryCost` (L42); defaults Ct=1.0/Ci=1.2 match spec | Auxiliary terms stored alongside, never folded into the minimizer |
| R6 | Normative test matrix + sanity anchor | todo L346-347 (explicit) | GOOD | plan §4 T1-T8 (L155-164): single-leaf anchor with stated precondition, center-ray unproject accuracy, jitter determinism, zero-alloc, budget (<1 s/view), metric determinism (done-when), aux oracles, ray-cache contract | T6 maps 1:1 to tracker "Done when: identical costs for identical inputs" |

## Findings

### Bugs
None open. Two defects found DURING this re-audit were fixed in-place before publication:

#### B1 [Medium] API signature contradicted its own lifetime rules — plan §2 / §2.2 — Resolved
- **What:** `ProfileViewpoint` lacked the `RayHit` scratch span that rules L4, §2.1, and test T8 all assume ("caller-provided"), so an implementer following the signature would have to allocate or invent a hidden buffer — exactly the ambiguity the prior audit's R2 demanded be closed.
- **Fix applied:** signature now takes `std::span<nosp::spatial::RayHit> outHits` (rays.size() entries) before the defaulted `config`, with a doc comment tying it to L1-L4.

#### B2 [Medium] T1 anchor counts were unconditional — plan §4 T1 — Resolved
- **What:** `triTests == 409600` only holds if EVERY ray enters the leaf box; a frustum-shaped ray set aimed at a scene-sized box misses, and the exact-equality assertion would fail for a correct implementation.
- **Fix applied:** T1 now states the precondition (leaf box encloses the full ray set / up to $z_{far}$), asserts `hitCount == 4096` first, and documents why `boxTests == 4096` holds unconditionally (root popped once per ray even on miss).

### Needs Work
None.

### Out of Scope / Misaligned
None.

### Good
- **Headless math is fully pinned:** column-major / column-vector convention, apply $V$ then $P$, closed-form inverse in double (no `MatrixInvert` — consistent with repo R6 raylib-function-free math cores), near-plane origin + normalized direction matching the kernel's parameterization.
- **Lifetime rules mirror the audited house pattern:** caller-owned buffers + spans + warm reuse, same shape as `BuildArena` R3 (split-constrained-bvh-builder).
- **Test matrix covers every tracker sub-task:** `camera-ray-grid-generator` (T2/T3), `ray-grid-cache` (T8), `ray-box-traversal-counter` (T1), `auxiliary-metrics` (T7), `viewpoint-cost-scoring` (T1/T5), `profiler-tests` (T1/T6).
- **Gate honored:** expansion happened BEFORE any C++ source (no `ViewpointMetricProfiler.*` exists yet — verified by scope).

## Prioritized Action List
1. None required. Proceed to implement per plan §5 Execution Steps (header → .cpp → tests T1-T8 → CTest → tick tracker), keeping §2.1/§2.2 contracts intact.

## Assumptions & Limits
- Static plan audit only; no code exists to build/run yet (by design — this is the pre-implementation gate).
- `detail::SlabTestInv` (used by `childOverlapRays`) is kernel-internal ```detail``` API; the plan assumes the profiler may consume it from `nosp::spatial::detail`. If a future audit seals the kernel's internals, the plan should switch to a public ray-box helper — noted as acceptable now because both live in-repo and the kernel is a direct dependency.
