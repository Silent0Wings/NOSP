# U4 baked SH visibility envelopes — smoke evidence (2026-10-11)

Plan: `.ignore/implementation/plan_svm_curved_occlusion_split.md` §4.8, Stage 1 Item 9, Stage 2 Items 11–12, Stage 3 Items 13–14.
**Status: unit tests green; G-U4 NOT REACHED (smoke only).** G-U4 needs the trained conditional field (U1b) and a G2c or G-U3 PASS. Every number below comes from an **analytic** field of the §4.3 form (a = 1, D = 8, σ_x = 0.6, σ_ω = 0.35, seed 2026) on a procedural torus, so none of it is a gate value.

## How it was built and run

- Power: `Win32_Battery.BatteryStatus = 2` (AC). No timing claims are made here.
- **Disk C: was full** (54–366 MB free during the session), so `cmake --preset release -B build-variants/svm-u4` failed at the raylib FetchContent step ("No space left on device"). The test was instead compiled directly with the same first-party flags as the `nosp_warnings` target:
  `cl /std:c++20 /O2 /EHsc /W4 /permissive- /WX /DNDEBUG /I include /external:I build/_deps/raylib-src/src … tests/spatial/test_directional_visibility_envelope.cpp tests/NoAllocTestHarness.cpp src/spatial/DirectionalVisibilityEnvelope.cpp` → 0 warnings.
- GCC check: `g++ -std=c++20 -Wall -Wextra -Werror -fsyntax-only` on the module, the test and `src/tools/svm_surface/ModeEnvelope.cpp` → 0 warnings. `ModeEnvelope.cpp` also compiles under MSVC `/W4 /WX` (`/c`).
- CTest registration: `directional_visibility_envelope` (CMake block `svm-curved-occlusion-split: U4`). It has not been run through CTest because no tree could be configured.
- Run: `u4_tests.exe` → **783/783 checks passed**, exit 0, 1.4 s.

## Exactness results (all must hold, all hold)

| Check | Result |
|---|---|
| CRC32 known vector `"123456789"` | `0xCBF43926` ✔ |
| Full-sphere icosphere counts L0–L5 | 12 / 42 / 162 / 642 / 2,562 / 10,242, all unit length, antipodes present ✔ |
| SH formulas (double) vs independent associated-Legendre reference | max \|Δ\| = 1.2e-14 (1,162 directions) ✔ |
| SH runtime float vs double on the same input | max \|Δ\| = 1.53e-7 ✔ |
| SH orthonormality, exact Gauss–Legendre × φ quadrature | double 5.6e-16, float 2.0e-7 ✔ |
| LS fit recovers an order-3 SH unit field | coefficients < 1e-4, ε < 1e-4 ✔ |
| `ĝ_n + ε_n ≥ g_n` on every bake direction (level 4) | 653,310 pairs, **0 violations** ✔ |
| Parent envelope ≥ children's maxima at bake directions | **0 violations** ✔ |
| Query conservative at bake directions (all-pass and half-space frusta, τ ∈ {−0.2, 0, 0.3}) | 0 true-front units missed; 0 outputs beyond the unit rule ✔ |
| Query with τ = −∞ equals the frustum set over unit boxes (BruteForce-style) | 0 mismatches ✔ |
| `NOSP_EXPECT_NO_ALLOC`: `Query`, `ShBasis`, `UnitUpper` | 0 allocations ✔ |
| `.nospenv` v1 round trip | byte-identical; field-CRC mismatch, corruption, bad magic and truncation each refused with their own error ✔ |
| Normal-cone conservativeness (128 cones × 642 directions × 3 distances) | culled 83,600 / 246,528 pairs, **0 unsafe triangles** ✔ |

## Smoke numbers (analytic field; context only)

| Quantity | Value | Proposed G-U4 bar |
|---|---|---|
| Held-out (level 5) violation rate | 404 / 2,611,710 = **0.0155 %** (max violation 0.0118) | ≤ 0.1 % |
| Margin ε: mean / max | 0.465 / 0.589 (f range ≈ ±1.5) | — |
| Fit RMS (mean per slot) | 0.175 | — |
| Share of pruned units pruned at internal nodes (τ = 0, 2,561 eyes) | **54.5 %** | ≥ 30 % |
| Kept units / true-front units | **1.63** (the envelope keeps 63 % more units than the field's own front set) | — (fidelity ≤ 0.5 pp in P and S) |
| True-front units dropped at held-out directions | 0.0006 % | — |
| Culled units: envelope / normal cone / both | 67,878 / 111,855 / 38,127 | not comparable on an analytic field |

## Findings

1. **The bound is exact where it is promised, and generalises well:** 0 violations on bake directions, and 0.0155 % on held-out directions, about 6× under the proposed 0.1 % bar.
2. **Looseness is the risk, not correctness.** With order-3 SH and an ω bandwidth of 0.35, ε averages about 0.47, so the envelope keeps 1.63× the field's front set. On the real field this shows up as a positive `fidelity_dS_pp` (fewer triangles skipped) and could fail the 0.5 pp fidelity bar. If it does, the levers are a higher SH order (25 coefficients at order 4), a per-band split, or a lower σ_ω in the field. The `--bake-level` and SH order are the knobs to sweep before G-U4.
   *Note (2026-10-16): the `fidelity_dS_pp` figures in this finding are pre-2026-10-16 S_all semantics (triangle units); the key now reports S_ff in cluster units.*
3. **Normal-cone correction.** The widely used sphere-corrected cone test `axis·(c − e) ≥ cutoff·|c − e| + r` is not strictly conservative. `NormalConeBackfacing` uses `+ r·(1 + cutoff)`, which is, and the property test checks it on every culled pair.

## Not reached

- **G-U4** (fidelity in pixel P/S, query time ≤ 0.25× U2 on dragon_res1, normal-cone comparison on real visibility). `nosp_svm_surface envelope` is implemented (`src/tools/svm_surface/ModeEnvelope.cpp`) and measures all of it from the ID buffer, but it has not run. It is blocked on (a) U1b's trained `.nospfield` (none exists; rule 9 forbids a synthetic path) and (b) a configurable build tree (disk full).
