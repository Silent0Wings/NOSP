# Audit: Plane Validity Radius Heat Map (`plane-validity-radius-heatmap`)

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

- **Date:** 2026-09-28 23:48:39 EDT (system clock; note that other audits in `audits/` are dated 2026-10, so the host clock may be behind)
- **Scope:** uncommitted working tree on `master` (base `859f027`):
  - new: `include/nosp/camera/NeighborhoodSampler.hpp`, `src/camera/NeighborhoodSampler.cpp`, `include/nosp/spatial/PlaneRetentionProbe.hpp`, `src/spatial/PlaneRetentionProbe.cpp`, `include/nosp/neural/ValidityRadiusMap.hpp`, `src/neural/ValidityRadiusMap.cpp`, `src/tools/ValidityHeatmapMain.cpp`, `tests/camera/test_neighborhood_sampler.cpp`, `tests/spatial/test_plane_retention_probe.cpp`, `tests/neural/test_validity_radius_map.cpp`
  - modified: `include/nosp/spatial/OptimalSliceEvaluator.hpp`, `src/spatial/OptimalSliceEvaluator.cpp`, `CMakeLists.txt`, `.ignore/implementation/plan_plane_validity_radius_heatmap.md`
- **Target/Oracle:** `.ignore/implementation/plan_plane_validity_radius_heatmap.md` §1–§7 (primary), the backlog entry `.ignore/todo/todo.md:2116-2128`, and the hard invariants in `.agents/execute_prompt.md`. Deviations the implementer recorded in plan §8 are graded as deviations, not waived.
- **Method:** full static read of every file in scope; ran the three test executables; ran `nosp_validity_heatmap` (smoke ×3, `--held model`); decoded `map.nospvrm` and parsed `provenance.json` with Python.
- **Overall verdict:** NEEDS WORK
- **Alignment score:** 64% (11 met, 5 partial, 5 missed of 21)

## Summary
The measurement pipeline is in place and mostly correct. It has a deterministic 252-neighbor sampler, a single shared scorer (`ScorePlaneOnRays`) behind both the labeler and `ScoreFixedPlane`, a retention probe with correct ρ, flat, and monotone-prefix radius rules, a CRC-checked `.nospvrm` map, a k-nearest gate, and a CLI. All 1,060 unit checks pass, and the smoke run exits 0. The most serious defect is in the runtime gate. Its "inside the sampled band" test uses the min/max anchor orbit radius, and the tool samples every anchor at one fixed orbit radius. On a real map the band is 4.8e-7·R wide, so the gate falls back to the fixed thresholds on essentially every pose and never uses the measured radii. Also, `provenance.json` is invalid JSON on Windows, and `--seed` does nothing. The plan's performance and scale requirements are not met: there is no tree cache, the probe allocates per neighbor, and it is single-threaded. Plotting, the replay path test, and the benchmark report are missing; the replay and report are blocked on `runtime-inference-replay-runner`.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Sampler: 4 noise + 8×26 position + 5×8 look = 252; position δp exact and looks at center; look keeps p_A, tilt = β; out-of-view rule `β > fovy/2 − angRadius`; deterministic | Plan §4 S1 I1, S2 I1, S3 rows U/D | GOOD | `src/camera/NeighborhoodSampler.cpp:56-142`; tests `tests/camera/test_neighborhood_sampler.cpp:76-190` | Verified: 978/978 pass |
| R2 | Displacement directions cover radial-in/out and both tangents within 15° | Plan §4 S3 `displacement_covers_radial_and_tangential` | MEDIUM (partial) | `tests/camera/test_neighborhood_sampler.cpp:152` uses 25° | Measured worst case 20.38° (tangent-1). Documented as a plan decision in §8 item 1 |
| R3 | `ScoreFixedPlane` is the labeler's scorer, not a second implementation, and is bit-identical | Plan §2 rule 1, S1 I2, G row | GOOD | `src/spatial/OptimalSliceEvaluator.cpp:26-51` (shared helper), `:189-194` (labeler), `:356-388` (fixed plane) | Verified by `TestScoreFixedPlaneBitIdentical`. The extraction is mechanically identical to the removed lambda body |
| R4 | Held plane frozen in world space | Plan §2 rule 2, G row | GOOD | `src/spatial/PlaneRetentionProbe.cpp:193-194`; `src/tools/ValidityHeatmapMain.cpp:154-161` | The view-depth winner is rebuilt once at the anchor and then held |
| R5 | ρ = (C_SAH − C_held)/(C_SAH − C_opt); flat when h < ε_flat, with pass by `C_held ≤ C_opt(1+ε)`; ρ < 0 kept | Plan §1.3, S2 I2 | GOOD | `src/spatial/PlaneRetentionProbe.cpp:205-230` | Minor precision mix: see B3 |
| R6 | r* and β* as monotone prefixes; worst case over directions | Plan §1.3, U row | GOOD | `src/spatial/PlaneRetentionProbe.cpp:108-121` | Verified by `TestRadiusIsMonotonePrefix` |
| R7 | Noise floor from K jitters; `noiseLimited` when the first failure is within floor − 0.01 | Plan §2 rule 4, S2 I2 | GOOD | `src/spatial/PlaneRetentionProbe.cpp:58-71,123-151` | Verified by `TestNoiseLimitedFlag` |
| R8 | View-independent tree cache (π_A, SAH, 153 axis trees built once), bit-identical to the uncached labeler | Plan §2 rule 3, G `tree_cache_bit_identical` | BAD (missed) | `src/spatial/PlaneRetentionProbe.cpp:193-199` rebuilds everything per neighbor | Acknowledged in plan §8 item 2. About 72 s per anchor at 16 rays (implementer's figure) |
| R9 | Zero allocation per neighbor after warm-up | Plan §2 rule 7 | BAD (missed) | Labeler allocates per call: `src/spatial/OptimalSliceEvaluator.cpp:57,172,202,225,257,351` | No `NOSP_EXPECT_NO_ALLOC` test on the probe |
| R10 | `.nospvrm`: magic, version, mesh sha256, provenance hash, entries, CRC32; bad CRC/mesh refused | Plan S1 I4, U/N rows | MEDIUM (partial) | `src/neural/ValidityRadiusMap.cpp:134-232` | FNV-1a-64 instead of SHA-256 (§8 item 3). Byte order is host order, not explicitly little-endian as the header comment claims (`ValidityRadiusMap.hpp:33`) |
| R11 | Gate: min of k = 3 nearest; skip inside r*, infer past r* or β*; allocation-free | Plan §2 rule 5, S1 I4, U rows | GOOD | `src/neural/ValidityRadiusMap.cpp:234-337` | Verified, including the no-alloc guard |
| R12 | Gate falls back to fixed thresholds only **outside the sampled radius band** (zoom covered within ±0.4·R) | Plan §2 rule 5, §6 risk 4 | BAD (partial) | `src/neural/ValidityRadiusMap.cpp:289-295` | B1: with tool-produced maps, the band has zero width |
| R13 | CLI: `--mesh bunny\|PATH`, `--anchors`, `--rays`, `--seed`, `--held`, `--eps-flat`, `--retention`, `--threads`, `--smoke`; outputs anchors/samples/map/provenance/timing | Plan S2 I3 | MEDIUM (partial) | `src/tools/ValidityHeatmapMain.cpp:48-113,233-330` | No `--threads`; `bunny` alias missing; `--seed` inert (B4); provenance JSON invalid (B2) |
| R14 | `--held model` without a model exits 2, no stub | Plan S2 I3, N row | GOOD | `src/tools/ValidityHeatmapMain.cpp:176-181` | Verified: exit 2 |
| R15 | Byte-identical outputs across thread counts | Plan §2 rule 6, D row | MEDIUM (partial) | — | Single-threaded. CSVs reproduce exactly (Verified). `map.nospvrm` changes with `--out` (B5) |
| R16 | `plot_validity_heatmap.py` + `test_validity_heatmap.py` | Plan S2 I4 | BAD (missed) | — | Not started |
| R17 | Replay path test with `--refit-gate every-frame\|fixed\|radius-map` | Plan S2 I5, I row | BAD (missed) | — | Blocked on `runtime-inference-replay-runner` |
| R18 | Bunny run (≥256 anchors, 64 rays) + `plane_validity_heatmap_bunny.md` | Plan §5, E row | BAD (missed) | — | Blocked by R8 (runtime) and R17 |
| R19 | CTest registration: three unit suites + `--smoke` | Plan S3 V row, directive Step 2 | GOOD | `CMakeLists.txt` (+48 lines in tests block, +35 lines for the tool) | Verified: suites pass, smoke exits 0 |
| R20 | Zero warnings under `/W4 /WX` | Plan §5, directive invariant 4 | GOOD | `build/` configured with `NOSP_WARNINGS_AS_ERRORS=ON`; the targets are built and up to date | Verified: `ninja: no work to do` on the four targets |
| R21 | Backlog sync: plan `🔵 In Progress`, todo entry left unchecked while incomplete | Directive Step 1/4 | GOOD | plan line 4, §8 | Correctly not marked complete |

## Findings

### Bugs

#### B1 [High] Gate's radial band has zero width for every map the tool writes, so the map is never used — `src/neural/ValidityRadiusMap.cpp:289-295` — Verified
- **What:** `OutsideBand` returns true unless `minOrbit ≤ ‖p − c‖/R ≤ maxOrbit`. `nosp_validity_heatmap` generates anchors with `OrbitParams` defaults (`RadiusMode::Fixed`, `src/tools/ValidityHeatmapMain.cpp:225-227`), so all anchors share one orbit radius. A decoded smoke map has band [3.0050945, 3.0050950], width **4.8e-7·R**.
- **Trigger/Impact:** In `OnInferred`, a pose that is not exactly on that radius sets `refFallback_ = true`. In `ShouldInfer`, any `now` off that radius takes the fixed 0.05·R / 2.5° path. That includes every position neighbor with a radial component, every zoom, and float drift. In practice, the "radius-map" gate behaves like the fixed gate, and the path comparison in plan §5 would measure nothing. The unit tests miss this because `GateMap()` (`tests/neural/test_validity_radius_map.cpp:158-163`) hand-builds a [2.5, 3.5] band that the tool cannot produce.
- **Fix:** Widen the band by the sampled displacement, which is what the plan specifies (§6: "Zoom is covered within ±0.4·R only"). Store the largest position shell in the map, as a format version bump, and test against it:
  ```cpp
  // header: float sampledDeltaR_ = 0.4f;  (saved/loaded, version 2)
  return orbit < map_->MinOrbitRadius() - map_->SampledDeltaR() ||
         orbit > map_->MaxOrbitRadius() + map_->SampledDeltaR();
  ```
  Add a test that loads a map with a single orbit radius and checks that a 0.1·R radial move stays on the map path (`fallbacks == 0`).

#### B2 [Medium] `provenance.json` is invalid JSON on Windows — `src/tools/ValidityHeatmapMain.cpp:315-318` — Verified
- **What:** `command` and `mesh` are written without escaping. `argv[0]` is `C:\Users\...\nosp_validity_heatmap.exe`, so the file contains `\U`, `\G`, and similar sequences.
- **Trigger/Impact:** `json.load` fails with `Invalid \escape: line 2 column 17`. The planned Python reader (R16) and any provenance check cannot read the file.
- **Fix:** Escape `\` and `"` (and control characters) before writing strings, or write paths with `std::filesystem::path(...).generic_string()` and escape the rest. Add a smoke assertion that the file parses.

#### B3 [Low] Mixed precision makes ρ ≠ 1 at the anchor — `src/spatial/PlaneRetentionProbe.cpp:205-218` — Verified
- **What:** `cHeld` is the double `metrics.primaryCost`, but `cOpt` and `cSah` are the labeler's values rounded to float.
- **Trigger/Impact:** Noise jitter 0 of anchor 0 in the smoke run has `c_held=2860.40003`, `c_opt=2860.40015`, and ρ = 1.00000083. ρ can exceed 1 for the identical plane, and the claim that "the labeler's own best plane has ρ = 1" holds only within float tolerance. At the 0.97 threshold this never flips a verdict, but it breaks the plan's "bit-equal" framing and makes `cHeld < cOpt` possible.
- **Fix:** `s.cHeld = held.valid ? static_cast<double>(static_cast<float>(held.composite)) : kInf;` (the same rounding the labeler applies at `OptimalSliceEvaluator.cpp:195`).

#### B4 [Low] `--seed` is accepted and recorded but has no effect — `src/tools/ValidityHeatmapMain.cpp:90-92,328` — Verified
- **What:** `args.seed` never reaches the neighborhood or the ray jitter. `NeighborhoodConfig::seed` is documented as reserved (`NeighborhoodSampler.hpp:29-31`).
- **Trigger/Impact:** The `anchors.csv` and `retention_samples.csv` files from `--seed 99` are byte-identical to the default run, but provenance records `"seed": 99`, which misleads anyone reproducing the run. The plan (§2 rule 6) says neighbor sets derive from (anchor id, seed).
- **Fix:** Either derive the noise jitter seeds from `hash(seed, anchorId, jit)` (keeping jitter 0 = seed 0 for the ρ-at-anchor property), or remove the flag and the provenance field.

#### B5 [Low] `map.nospvrm` depends on the output directory and the binary path — `src/tools/ValidityHeatmapMain.cpp:310` — Verified
- **What:** `provenanceHash = Fnv1a64(commandLine)`, and the command line includes `argv[0]` and `--out DIR`.
- **Trigger/Impact:** Two identical runs with different `--out` produce different map bytes, which defeats the D-row "identical `map.nospvrm`" check.
- **Fix:** Hash the measurement inputs only: mesh hash, rays, anchors, ε_flat, retention, neighborhood config, and view-depth steps.

### Needs Work

#### W1 [High] View-independent tree cache (R8) — `src/spatial/PlaneRetentionProbe.cpp:185-233`
- **Gap:** Every neighbor rebuilds the held-plane tree, the SAH tree, all 153 axis trees, and the view-depth trees. Plan §6 sizes the run at about 64.5k neighbor evaluations. Without the cache, the acceptance run (R18) is impractical.
- **Work required:** 1. In the probe constructor, build the SAH tree and the 153 axis trees once (they do not depend on the camera), keeping them in owned storage. 2. Build π_A's tree once per anchor. 3. Per neighbor, re-trace those trees with `ProfileViewpoint` and rebuild only the view-depth candidates. 4. Add `tree_cache_bit_identical`: at 32 neighbors, assert that the cached `C_opt`/`C_SAH` are bit-equal to `EvaluateViewpointWithCachedRays` and have the same argmin.

#### W2 [Medium] Allocation-free probe loop (R9) — `src/spatial/OptimalSliceEvaluator.cpp:57,172,202,225,257,351`
- **Gap:** Each labeler call allocates the candidate grid, the cost vectors, the valid list, the sweep, and top-K. The probe inherits this once per neighbor.
- **Work required:** 1. With W1 in place, score candidates through scratch vectors held in `ProbeScratch` instead of calling the allocating labeler. 2. Wrap a warm second anchor in `NOSP_EXPECT_NO_ALLOC` in `test_plane_retention_probe.cpp`.

#### W3 [Medium] Plotting and reader (R16) — `tools/training/plot_validity_heatmap.py` (absent)
- **Work required:** 1. Write the reader for `anchors.csv`, `retention_samples.csv`, and `.nospvrm`. 2. Produce `heatmap_radius.png` and `heatmap_look.png` (equirectangular, hatched `noise_limited` cells), `retention_vs_distance.png` with the noise band, and `polar_<anchor>.png` for the 4 smallest and 4 largest r*. 3. Add `tools/training/tests/test_validity_heatmap.py` that runs on the CTest smoke output. Fix B2 first.

#### W4 [Medium] CLI and determinism gaps (R13, R15) — `src/tools/ValidityHeatmapMain.cpp:68-113`
- **Work required:** 1. Add `--threads T`, parallelizing over anchors with an ordered writer by anchor id. 2. Add the `heatmap_thread_invariant` test (1 vs 8 threads, byte-identical CSVs and map, after B5). 3. Accept `--mesh bunny` as an alias for the default asset, and resolve the default relative to the source or binary directory instead of the CWD (`kDefaultMesh` is CWD-relative, `:45`).

#### W5 [Medium] Gate test fixture does not represent real maps — `tests/neural/test_validity_radius_map.cpp:158-163`
- **Gap:** Every gate test uses a two-radius band that the tool never produces, which is how B1 got past the tests.
- **Work required:** Add a gate test built from a single-orbit-radius map (like the real one) or from a map loaded from the smoke output, covering a radial move and a tangential move inside r*.

#### W6 [Low] Plan decisions pending — plan §8 items 1 and 3
- **Gap:** The 25° sampler tolerance (R2) and FNV-1a instead of SHA-256 (R10) are recorded deviations, not approved changes.
- **Work required:** Get the user's decision. Either change `directionsPerShell` to about 64 (and update the 252 count everywhere) or amend the plan row to 25°. Either keep FNV and amend the plan, or switch to SHA-256.

#### W7 [Low] Header claims little-endian, code writes host order — `include/nosp/neural/ValidityRadiusMap.hpp:33`, `src/neural/ValidityRadiusMap.cpp:37-44`
- **Work required:** Correct the comment to "host byte order (little-endian on all supported targets)", or add a `static_assert(std::endian::native == std::endian::little)`.

#### W8 [Blocked] Replay path test, model phase, benchmark report (R17, R18)
- **Work required:** After `runtime-inference-replay-runner` lands, add `--refit-gate every-frame|fixed|radius-map` and `--predictor oracle`, run slow-orbit/jitter/revisit, and write `.ignore/benchmark_results/plane_validity_heatmap_bunny.md`. Fix B1 first, or the radius-map column is meaningless.

### Out of Scope / Misaligned

#### M1 Smoke run uses a synthetic soup and a reduced neighborhood — `src/tools/ValidityHeatmapMain.cpp:189-191,217-222`
- **Why misaligned:** The plan's V row is "`--smoke`: 4 anchors × 16 rays". The implementation also swaps the bunny for a 300-triangle soup, cuts the neighborhood to 4 directions and 2 bearings, and disables the view-depth family (`viewDepthSteps = 0`). The smoke therefore never exercises the default 252-neighbor layout or the view-depth winner path in `WinningPlane`. `provenance.json` records `view_depth_steps` but not the reduced neighborhood.
- **Action:** FIX
- **Details:** Keep the speed-ups, but record `directions_per_shell`, `look_bearings`, and `noise_jitters` in provenance. Add a second, slower CTest label (or an `I`-row test) that runs the bunny with the default neighborhood on 1–2 anchors.

### Good
- **One scorer, extracted mechanically.** `ScorePlaneOnRays` (`OptimalSliceEvaluator.cpp:26-51`) is the removed lambda body verbatim. Both families and `ScoreFixedPlane` call it, and the bit-identity test passes.
- **Aggregation as a pure function.** `AggregateAnchorRetention` (`PlaneRetentionProbe.cpp:34-154`) makes the prefix, flat, negative-ρ, and noise-limited rules testable with synthetic samples, and they are tested.
- **Out-of-view handling uses the plan's formula** (`fovy/2 − angRadius`, `NeighborhoodSampler.cpp:75-76,113`). Skipped look neighbors are a trailing block, so the CSV writer's prefix assumption (`ValidityHeatmapMain.cpp:285-287`) holds as long as `lookShellsDeg` is ascending.
- **Robust map loader.** CRC first, then magic, version, an exact size check, and mesh-hash refusal with both hashes in the message (`ValidityRadiusMap.cpp:134-195`). Truncation is bounds-checked in `ByteReader`.
- **Gate hot path is allocation-free** (fixed-size top-k arrays, `ValidityRadiusMap.cpp:241-275`), and that is tested with `NOSP_EXPECT_NO_ALLOC`.
- **No false completion.** The backlog entry stays unchecked, and plan §8 lists the deviations and blockers honestly.

## Prioritized Action List
1. **B1:** widen the gate band by the sampled displacement (store it in the map), and add the single-radius gate test (**W5**). Without this, the deliverable's runtime half does not work.
2. **B2:** escape the JSON strings in `provenance.json`; assert in the smoke run that the file parses.
3. **W1:** build the view-independent tree cache with the `tree_cache_bit_identical` test. This is the critical path for R18.
4. **W2:** make the per-neighbor loop allocation-free and guard it with `NOSP_EXPECT_NO_ALLOC`.
5. **B3, B4, B5:** apply float rounding to `cHeld`, wire or remove `--seed`, and hash the config instead of argv.
6. **W4 + M1:** add `--threads`, the thread-invariance test, the `--mesh bunny` alias, and the full-neighborhood bunny test; record the reduced smoke config in provenance.
7. **W3:** write `plot_validity_heatmap.py` and its tests.
8. **W6, W7:** get the plan decisions on the 15°/64-direction and SHA-256 questions; fix the endianness comment.
9. **W8 (blocked):** replay path test, model phase, and benchmark report once `runtime-inference-replay-runner` exists.

## Assumptions & Limits
- The audited code is the uncommitted working tree as of the timestamp above. No code was modified by this audit.
- The `/W4 /WX` claim (R20) is inferred from the existing `build/` tree (configured with `NOSP_WARNINGS_AS_ERRORS=ON`) reporting `no work to do` for the four targets. A clean rebuild was not run because `vswhere`/`vcvars64` was not on PATH in this shell.
- `ctest` is not on PATH in this shell, so the test executables in `build/tests/` and `build/bin/nosp_validity_heatmap.exe` were run directly with the same arguments CTest uses.
- The labeler refactor is covered by the probe's bit-identity test only. `nosp_evaluator_tests` (the labeler's own regression suite) does not build under `/WX` for pre-existing reasons (plan §8). It was not run, so a regression in the axis or view-depth families outside the tested pose is *not excluded*. Running it under the `warnings-noerror` preset would confirm.
- B1's consequence for `ShouldInfer` is traced from code, using the measured band width of a real tool output. A gate run on a tool-produced map was not executed.
- The 72 s/anchor timing and the "pre-existing build issues" in plan §8 are the implementer's figures and were not re-measured.
- The execute directive names `c:\Users\silent\Github\NOSP-`; this audit used the open repo `C:\Users\Gica\Github_Clones\NOSP-`, as the implementer did.
