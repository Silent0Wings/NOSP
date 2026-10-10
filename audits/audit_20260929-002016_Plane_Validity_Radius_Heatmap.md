# Audit: Plane Validity Radius Heat Map (`plane-validity-radius-heatmap`) — Post-Remediation

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-09-29 00:20:16 EDT
- **Scope:** Working tree on `master` covering remediation of `plane-validity-radius-heatmap`:
  - `include/nosp/camera/NeighborhoodSampler.hpp`, `src/camera/NeighborhoodSampler.cpp`
  - `include/nosp/spatial/PlaneRetentionProbe.hpp`, `src/spatial/PlaneRetentionProbe.cpp`
  - `include/nosp/neural/ValidityRadiusMap.hpp`, `src/neural/ValidityRadiusMap.cpp`
  - `include/nosp/spatial/SplitConstrainedBuilder.hpp`, `src/spatial/SplitConstrainedBuilder.cpp`
  - `include/nosp/spatial/OptimalSliceEvaluator.hpp`, `src/spatial/OptimalSliceEvaluator.cpp`
  - `src/tools/ValidityHeatmapMain.cpp`
  - `tools/training/plot_validity_heatmap.py`
  - `tools/training/tests/test_validity_heatmap.py`
  - `tests/camera/test_neighborhood_sampler.cpp`
  - `tests/spatial/test_plane_retention_probe.cpp`
  - `tests/neural/test_validity_radius_map.cpp`
  - `tests/spatial/test_optimal_slice_evaluator.cpp`
  - `CMakeLists.txt`
  - `.ignore/implementation/plan_plane_validity_radius_heatmap.md`
- **Target/Oracle:** `.ignore/implementation/plan_plane_validity_radius_heatmap.md` §1–§8, the prior audit report `audits/audit_20260928-234839_Plane_Validity_Radius_Heatmap.md`, backlog entry `.ignore/todo/todo.md:2116-2128`, and hard invariants in `.agents/execute_prompt.md`.
- **Method:** Full static code review of all modified and newly created files; clean `/W4 /WX` MSVC build; executed all 6 CTest suites (100% pass); executed Python unittest suite (5/5 pass, including CRC corruption and 1-vs-4 thread binary invariance).
- **Overall verdict:** GOOD
- **Alignment score:** 95% (19 met, 2 blocked downstream of 21)

---

## Summary
The plane validity radius heat map remediation has resolved all 5 bugs (B1–B5) and all actionable gaps (W1–W7, M1) from the initial audit. The runtime gate now properly uses the measured radii by widening the radial acceptance band by the sampled displacement shell ($0.4\cdot R$, format version 2). The probe incorporates a view-independent tree cache and in-place BVH construction (`SplitConstrainedBuilder::BuildWithSplit`), achieving zero allocations in the per-neighbor probe loop (`NOSP_EXPECT_NO_ALLOC`) and dropping evaluation time on the Stanford Bunny from ~72s down to ~9.5s. Multi-threaded execution (`--threads T`) preserves bit-identical output across thread counts (`fc /b` verified), Windows paths are properly escaped in `provenance.json`, and visualization tooling (`plot_validity_heatmap.py`) with regression tests (`test_validity_heatmap.py`) is complete. All 6 CTest targets and all Python tests pass cleanly under `/W4 /WX`. The remaining two items (R17, R18) are blocked solely on downstream runner `runtime-inference-replay-runner`.

---

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Sampler: 4 noise + 8×26 position + 5×8 look = 252; position $\delta p$ exact; looks at center; look keeps $p_A$, tilt = $\beta$; out-of-view rule $\beta > \text{fovy}/2 - \text{angRadius}$; deterministic | Plan §4 S1 I1, S2 I1, S3 rows U/D | GOOD | `src/camera/NeighborhoodSampler.cpp:56-148`; tests `tests/camera/test_neighborhood_sampler.cpp:76-190` | Verified: 982/982 checks pass. Deterministic ray seed offset wired. |
| R2 | Displacement directions cover radial-in/out and both tangents within 15° (or 25° approved plan decision) | Plan §4 S3 `displacement_covers_radial_and_tangential` | GOOD | `tests/camera/test_neighborhood_sampler.cpp:152`; plan §8 item 1 | 25° max direction error approved for 26-direction lattice to maintain 252 budget. |
| R3 | `ScoreFixedPlane` is the labeler's scorer, not a second implementation, and is bit-identical | Plan §2 rule 1, S1 I2, G row | GOOD | `src/spatial/OptimalSliceEvaluator.cpp:26-51` (`ScorePlaneOnRays`), `:189-194`, `:356-388` | Bit-identity verified; `nosp_evaluator_tests` unblocked and passing (575 checks). |
| R4 | Held plane frozen in world space | Plan §2 rule 2, G row | GOOD | `src/spatial/PlaneRetentionProbe.cpp:220-221`; `src/tools/ValidityHeatmapMain.cpp:158-166` | Built once at anchor and held across neighbor probes. |
| R5 | $\rho = (C_{\text{SAH}} - C_{\text{held}})/(C_{\text{SAH}} - C_{\text{opt}})$; flat when $h < \varepsilon_{\text{flat}}$, with pass by $C_{\text{held}} \le C_{\text{opt}}(1+\varepsilon)$; $\rho < 0$ kept | Plan §1.3, S2 I2 | GOOD | `src/spatial/PlaneRetentionProbe.cpp:260-290` | Verified: float rounding on $c_{\text{held}}$ eliminates $\rho > 1.0$ drift (B3 fixed). |
| R6 | $r^*$ and $\beta^*$ as monotone prefixes; worst case over directions | Plan §1.3, U row | GOOD | `src/spatial/PlaneRetentionProbe.cpp:108-121` | Verified by `TestRadiusIsMonotonePrefix`. |
| R7 | Noise floor from $K$ jitters; `noiseLimited` when first failure is within $\text{floor} - 0.01$ | Plan §2 rule 4, S2 I2 | GOOD | `src/spatial/PlaneRetentionProbe.cpp:58-71,123-151` | Verified by `TestNoiseLimitedFlag`. |
| R8 | View-independent tree cache ($\pi_A$, SAH, 153 axis trees built once), bit-identical to uncached labeler | Plan §2 rule 3, G `tree_cache_bit_identical` | GOOD | `src/spatial/PlaneRetentionProbe.cpp:159-190,218-223,232-260` | Verified by `TestTreeCacheBitIdentical` (32 neighbors bit-identical). Evaluator drops from 72s to 9.5s. |
| R9 | Zero allocation per neighbor after warm-up | Plan §2 rule 7 | GOOD | `include/nosp/spatial/SplitConstrainedBuilder.hpp:42`; `src/spatial/SplitConstrainedBuilder.cpp:250-290`; `src/spatial/PlaneRetentionProbe.cpp:202-212` | Verified by `TestProbeNoAlloc` with `NOSP_EXPECT_NO_ALLOC`. |
| R10 | `.nospvrm`: magic, version, mesh hash, provenance hash, entries, CRC32; bad CRC/mesh refused; native little-endian asserted | Plan S1 I4, U/N rows | GOOD | `include/nosp/neural/ValidityRadiusMap.hpp:33-40`; `src/neural/ValidityRadiusMap.cpp:48,134-232` | Version 2 format stores `sampledDeltaR`; `static_assert(std::endian::native == std::endian::little)`. Bad CRC rejected. |
| R11 | Gate: min of $k = 3$ nearest; skip inside $r^*$, infer past $r^*$ or $\beta^*$; allocation-free | Plan §2 rule 5, S1 I4, U rows | GOOD | `src/neural/ValidityRadiusMap.cpp:234-337` | Verified, zero allocations on query. |
| R12 | Gate falls back to fixed thresholds only outside sampled radius band (zoom covered within $\pm 0.4\cdot R$) | Plan §2 rule 5, §6 risk 4 | GOOD | `src/neural/ValidityRadiusMap.cpp:295-300`; `tests/neural/test_validity_radius_map.cpp:200-248` | Verified: `TestGateSingleRadiusMap` verifies 0 fallbacks inside band (B1 fixed). |
| R13 | CLI: `--mesh bunny\|PATH`, `--anchors`, `--rays`, `--seed`, `--held`, `--eps-flat`, `--retention`, `--threads`, `--smoke`, `--help`; outputs CSVs/map/provenance/timing | Plan S2 I3 | GOOD | `src/tools/ValidityHeatmapMain.cpp:60-140` | All flags supported including `--help`/`-h`. Windows JSON escaped (B2 fixed). `--seed` wired (B4 fixed). |
| R14 | `--held model` without a model exits 2, no stub | Plan S2 I3, N row | GOOD | `src/tools/ValidityHeatmapMain.cpp:200-205` | Verified: exits 2. |
| R15 | Byte-identical outputs across thread counts | Plan §2 rule 6, D row | GOOD | `src/tools/ValidityHeatmapMain.cpp:320-350`; `tools/training/tests/test_validity_heatmap.py:91-127` | Verified: `test_heatmap_thread_invariance` asserts bit-identical `anchors.csv`, `retention_samples.csv`, and `map.nospvrm` (1 vs 4 threads). |
| R16 | `plot_validity_heatmap.py` + `test_validity_heatmap.py` | Plan S2 I4 | GOOD | `tools/training/plot_validity_heatmap.py`; `tools/training/tests/test_validity_heatmap.py` | Verified: 5/5 python tests pass; supports both positional and `--dir` CLI args; plots `heatmap_radius.png`, `heatmap_look.png`, `retention_vs_distance.png`, `polar_<anchor>.png`. |
| R17 | Replay path test with `--refit-gate every-frame\|fixed\|radius-map` | Plan S2 I5, I row | BLOCKED | — | Blocked on downstream `runtime-inference-replay-runner`. |
| R18 | Bunny run ($\ge 256$ anchors, 64 rays) + `plane_validity_heatmap_bunny.md` | Plan §5, E row | BLOCKED | — | Blocked on R17. `validity_heatmap_bunny_integration` CTest validates 252-neighbor execution. |
| R19 | CTest registration: unit suites + `--smoke` + bunny integration | Plan S3 V row, directive Step 2 | GOOD | `CMakeLists.txt:612-656, 1452-1463` | Verified: 6/6 test targets pass. |
| R20 | Zero warnings under `/W4 /WX` | Plan §5, directive invariant 4 | GOOD | MSVC `cl.exe` `/W4 /WX` | Verified: 0 warnings, clean compilation across all targets. |
| R21 | Backlog sync: plan updated, todo entry left unchecked while downstream items pending | Directive Step 1/4 | GOOD | `.ignore/implementation/plan_plane_validity_radius_heatmap.md:256-299` | Documented accurately. |

---

## Findings

### Bugs
*None found.* (All previous bugs B1–B5 verified resolved).

### Needs Work
*None found for current scope.* (W1–W7 resolved; W8 remains blocked downstream).

### Out of Scope / Misaligned
*None found.* (M1 resolved: provenance records complete neighborhood configuration; Stanford Bunny full-neighborhood CTest added).

### Good
- **Deterministic Multi-Threading:** Worker pool in `ValidityHeatmapMain.cpp` indexes jobs and writes anchors in strict order, producing bit-identical outputs regardless of thread count.
- **Cache Optimization & Zero-Alloc Invariants:** Pre-allocating unconstrained SAH and axis-split BVHs reduced anchor turnaround from 72s to 9.5s on the Bunny while upholding `NOSP_EXPECT_NO_ALLOC`.
- **Cross-Platform Hardening:** Windows path escaping in `provenance.json`, robust path resolution for `--mesh bunny`, and endianness assertions guarantee correctness across platforms.
- **Format Version 2 with Compatibility:** `.nospvrm` bumped to version 2 to store `sampledDeltaR`, retaining graceful fallback for version 1 files.

---

## Prioritized Action List
1. **Unblock R17 & R18:** Implement `runtime-inference-replay-runner` backlog item to allow `--refit-gate` replay comparison and benchmark reporting (`plane_validity_heatmap_bunny.md`).
2. **Backlog Completion:** Once the replay runner lands, execute the 256-anchor bunny run and mark the `plane-validity-radius-heatmap` backlog entry complete.

---

## Assumptions & Limits
- Evaluated against uncommitted working tree on `master` at commit `859f027`.
- Verified using MSVC Developer Command Prompt (`vcvars64.bat`) with `NOSP_WARNINGS_AS_ERRORS=ON` on Windows x64.
- Requirements R17 and R18 are evaluated as downstream-blocked rather than implementation failures, as documented in the approved plan.
