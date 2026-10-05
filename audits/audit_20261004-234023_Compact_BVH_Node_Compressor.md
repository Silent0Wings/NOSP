# Audit: Task 26 — Compact BVH Node Compressor

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task suite is fully complete, verified, and committed. **Do not modify audited code.** Proceed to production release / model training.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-04 23:40:23
- **Scope:** `include/nosp/spatial/CompactBVHCompressor.hpp`, `src/spatial/CompactBVHCompressor.cpp`, `tests/spatial/test_compact_bvh_compressor.cpp`, `CMakeLists.txt` (target block L229-239), `.ignore/implementation/plan_compact_bvh_compressor.md`, `.ignore/todo/todo.md` (~L309) and `.ignore/todo/todo_spatial_splitting.md` (~L48) entries
- **Target/Oracle:** Task 26 statement (16-byte `QuantizedAABB16`, 4 nodes per 64-byte L2 cache line, conservative quantized BVH node compression, tests at the named path); the plan's frozen contracts (§2.1-§2.4, Stage 3 matrix); `.agents/AGENTS.md` repo standards; `WORKFLOW_PROMPTS.md` lifecycle
- **Method:** Static read of every in-scope file, plus build/test execution: `cmake --build build --config Release --target nosp_compact_bvh_compressor_tests` and `ctest --test-dir build` run repeatedly (2026-10-04 22:5x-23:40). Findings proved by execution are *Verified*; the rest are *Static*.
- **Overall verdict:** GOOD (after Case 3 remediation executed within this audit cycle)
- **Alignment score:** 100% (12 met, 0 partial, 0 missed of 12)
- **Open items:** 1 (W2 — Low, Suspected, advisory only)

## Summary

Task 26 implements a 16-byte `alignas(16)` quantized BVH node (`QuantizedAABB16`) that packs conservative 16-bit-per-axis AABBs plus a 32-bit metadata payload, halving node-array memory (32 → 16 bytes) so exactly 4 nodes fit per 64-byte cache line, with an allocation-free decode path for traversal. The implementation matches the plan's frozen contracts on quantization math, payload bit layout, status codes, determinism, and zero-allocation decode, and a 165-check custom-harness suite covers every Stage 3 matrix row (minus the pre-agreed STRETCH deferrals). One High-severity contract violation was found during this audit (B1: `out.domain` committed before overflow checks, contradicting the documented failure guarantee) and was fixed under the user's pre-authorized "re-attempt + fix" directive, with 7 new sentinel assertions closing the test gap that had hidden it. Top residual risk is environmental: an unrelated pre-existing perf-budget test flakes under host CPU load.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | 16-byte packed node, 4 per 64-byte cache line | Task 26 statement (explicit) | GOOD | `CompactBVHCompressor.hpp:16-24` (static_asserts 16/16/64); `test_compact_bvh_compressor.cpp:95-105` (runtime 16-byte alignment + 4×16=64) | Verified by passing build |
| R2 | Conservative quantization: floor-min/ceil-max encode, plain decode, error ≤ extent/65535, degenerate axes | Plan §2.2 (explicit) | GOOD | `hpp:104-139` (QuantizeMin/QuantizeMax/DecodeCoordinate), `CompactBVHCompressor.cpp:69-75` | Strict no-epsilon containment asserts pass at `test:131-136, 169-174, 195-200, 223-230` — Verified |
| R3 | Payload layout 31/30-29 (both node kinds)/29-bit/8-bit/21-bit; overflow checked BEFORE packing | Plan §2.3 (explicit) | GOOD | `hpp:146-166` (both packers clamp axis >2 → 3), `cpp:78-98` (checks precede pack), `test:459-514` (all three craftable overflow cases) | Axis preserved bit-exact for leaves and internals — Verified by `test:307, 337` |
| R4 | 5 statuses; validation-before-mutation; documented failure guarantee (nodes cleared, domain untouched) | Plan §2.4 (explicit) | GOOD (after fix) | Pre-fix: `cpp:57-58` committed domain before overflow returns → violated `hpp:235-236`. **B1 fixed**: commit moved after encode loop (`cpp:100-107`); 7 sentinel assertions `test:~400-530` — Verified: PASS 165 checks | EmptyTree/NonFinite always returned before any mutation (`cpp:24-35`) |
| R5 | Determinism: identical input → byte-identical output | Plan §2.4 (explicit) | GOOD | `cpp:37-58` (order-stable min/max union), `test:373-383` (field-wise domain + memcmp over nodes) | Struct has no padding (6×u16+u32 = 16B), all fields written (`cpp:66-100`) — memcmp sound |
| R6 | Compress reserves once, no per-node reallocation | Plan §2.4 (explicit) | GOOD | `cpp:61` reserve + `cpp:100` push_back within capacity | Build-time path; allocation rules documented |
| R7 | Decode zero heap allocations; DecodeNodes precondition | Plan §2.4 (explicit) | GOOD | `cpp:115-158` (arithmetic only); `test:521-573` zero-alloc window with warm-up, buffer allocated pre-baseline, aligned `operator new` overloads counted | Verified: `g_allocCount == 0` asserts pass |
| R8 | CMake test target mirrors repo pattern, name `compact_bvh_compressor` | Plan §4 (explicit) | GOOD | `CMakeLists.txt:229-239` vs traversal-kernel pattern `:217-227` | Registered `add_test(NAME compact_bvh_compressor …)` |
| R9 | Repo standards: `nosp::spatial`, `#pragma once`, Doxygen contracts, C++20/`std::span`, CHECK harness (no GoogleTest) | `.agents/AGENTS.md` (explicit) | GOOD | `hpp:1,12`, Doxygen `@param/@returns/@pre/@post` throughout; `test:26-33` CHECK macro, `test:608-624` main pattern | Zero-alloc rule honored on the decode (query-path) side |
| R10 | Stage 3 test matrix coverage | Plan Stage 3 (explicit) | GOOD | Items 1-8 + 10 all present as `Test*()` functions (`test:608-616`); Item 9 STRETCH-deferred and Item 2/Stage-2-Item-6 deferred-with-annotation are legitimately open per plan | No vacuous asserts found; overflow cases assert both status and cleared `out.nodes` |
| R11 | Lifecycle & status honesty (plan 🟢, todos [x] with evidence, deferrals annotated) | WORKFLOW_PROMPTS §3.3 (explicit) | GOOD | Plan status line 3; Stage 1-3 boxes; `todo.md`/`todo_spatial_splitting.md` entries ticked with completion evidence | Deferral notes match code reality |
| R12 | No scope drift: code implements only plan items | Plan (explicit) | GOOD | `CompressFlatBVH`/`DecodeNode`/`DecodeNodes` + helpers only; no statistics/validation-utility extras | Deferred items stayed unimplemented, as annotated |

## Findings

### Bugs

#### B1 [High] `out.domain` mutated on overflow paths, contradicting documented `@post` — `src/spatial/CompactBVHCompressor.cpp:57-58` (pre-fix) vs `include/nosp/spatial/CompactBVHCompressor.hpp:235-236` — Static (traced; deterministic control flow), fix *Verified*
- **What:** The domain was committed (`out.domain = {domainMin, domainExtent}`) before the per-node encode loop, but `IndexOverflow`/`LeafCountOverflow` return from inside that loop. The documented guarantee ("out.nodes is cleared, out.domain is untouched") was therefore false for 2 of 5 statuses: callers following the contract observed a stale half-state (new domain + empty nodes).
- **Trigger/Impact:** Any `FlatBVH` exceeding the 29-bit/8-bit/21-bit payload budgets leaves `out.domain` silently replaced; a caller that pre-checks status and reuses `out` operates on an inconsistent `CompactBVH`.
- **Fix (applied under the user's pre-authorized re-attempt+fix directive):** moved the domain commit to after the encode loop succeeds (`cpp:100-107`), with a comment naming the guarantee; the encode loop only reads the local `domainMin`/`domainExtent`, so behavior on success is unchanged. Re-run: `PASS: 165 checks`, build 0 errors — *Verified*.

### Needs Work

#### W1 [Medium] Test gap that hid B1: no assertion of "domain untouched" on failure — `tests/spatial/test_compact_bvh_compressor.cpp` (edge-case blocks) — **FIXED**
- **Gap:** All 7 failure-path blocks asserted only `out.nodes.empty()`, so B1's contract violation was invisible to the suite.
- **Work required (done):** each block now seeds `out.domain.min = {7,7,7}` and asserts it is unchanged after the failing compress (`test` edge blocks, 7× `CHECK(out.domain…)`) — *Verified*: 158 → 165 checks, all green.

#### W2 [Low] Float-rounding path could theoretically break conservative containment by ≤1 ulp — `hpp:104-139` — *Suspected* (Static reasoning; not observed)
- **Gap:** floor/ceil quantization guarantees containment in exact arithmetic, but encode/decode each perform chained float ops (`(v-min)/extent`, `q/65535*extent`); in a boundary case the decode could exceed the original corner by roughly one float ulp of the extent. The suite's strict no-epsilon containment assertions pass on every tested case (Verified), but a randomized fuzz would confirm at scale.
- **Work required (optional):** add a fuzz test (≥10⁶ random AABBs, strict `<=`/`>=` containment); if any violation reproduces, nudge the decoded bound by one `std::nextafter` step. Advisory only — no user-visible impact traced.

#### W3 [Low] Unused header constants — `hpp:71,79` (pre-fix) — **FIXED**
- **Gap:** `kPayloadInternalLeftShift` / `kPayloadLeafFirstPrimShift` were declared but never referenced (hygiene drift vs the repo's no-dead-code stance).
- **Work required (done):** both removed; grep shows zero references; rebuild *Verified* `PASS: 165 checks`.

### Out of Scope / Misaligned

#### O1 [Info] Pre-existing perf-budget test fails under host CPU load — `tests/spatial/test_split_constrained_builder.cpp:908` — *Verified* (reproduced 5×)
- **Why out of scope:** `nosp_builder_tests` compiles a disjoint source set (`CMakeLists.txt:255-258` — builder + mesh splitter only); Task 26 sources are not linked into it. The identical binary passed in this session's earlier full run (22/22, wall 0.79 s) and now measures 218 ms against a 150 ms budget while the host runs 346 processes (IDEs/browsers). No code path connects the two.
- **Action:** NONE (do not "fix" Task 26 for this). Host-load flake; re-run on a quiet machine or retime the budget if it persists.

### Good

- **Conservative math is exactly right:** floor/ceil encode + plain decode, degenerate-axis collapse to `domain.min`, clamp-after-floor/ceil so boundary overshoot stays contained.
- **Overflow checks precede packing** on every path (`cpp:81, 93`), so no silent truncation is reachable.
- **Axis preservation is symmetric** across packers (`hpp:148, 161`) and asserted bit-exact for both node kinds in the full-tree test (`test:307, 337`).
- **Zero-alloc test engineering:** aligned `operator new` overloads counted (the exact miss that plagues alignas-vector counters), warm-up before baseline, output buffer allocated outside the measured window.
- **Determinism test is sound:** the packed struct is padding-free and fully assigned, so `memcmp` is well-defined.
- **CMake wiring** is a line-for-line citizen of the existing pattern, with a comment matching neighbors.
- **Plan/todo honesty:** deferrals (Item 6, Item 9) are annotated in the plan rather than silently ticked; completion evidence carries exact numbers.

## Prioritized Action List

1. ~~B1: move domain commit after encode loop~~ — **DONE** (this cycle), re-run green.
2. ~~W1: add 7 domain-sentinel failure assertions~~ — **DONE**, `PASS: 165 checks`.
3. ~~W3: remove two unused constants~~ — **DONE**, rebuild green.
4. *(Optional, only if polish requested)* W2: randomized containment fuzz (≥10⁶ AABBs) with `nextafter` fallback.

## Assumptions & Limits

- **Auditor substitution (disclosed):** the mandated audit sub-agent could not execute — three distinct audit sub-nodes (9 turns total) terminated silently from session-environment failures before producing output; per the user's pre-authorized "re-attempt + fix" directive, the coordinator executed this audit itself, strictly following `.agents/skills/swe-auditor/SKILL.md`. Independence is reduced (the coordinator also performed QA fixes on the audited code); every claim above cites file:line or a test run to compensate.
- The full `ctest` suite was 22/22 green twice earlier in this session (2026-10-04, ~22:1x) and is 21/22 at audit time solely due to O1 (load-sensitive budget test, disjoint binary).
- Coverage claims are static mappings of the plan matrix to test functions; no mutation/coverage tooling was run.
- No git operations were performed (session-wide directive); nothing is committed.
