# Implementation Plan: Orbit Target / FOV / Roll Sweeps (measured, one dimension at a time)

**Feature Name:** `orbit-target-fov-roll-sweeps`
**Plan Status:** 🟡 Planned (2026-10-10)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section B (Camera sampling); mirror in `.ignore/todo/todo_camera_rig.md`
**Opened from:** the follow-up line of `multi-distance-orbit-sampling` ("the camera target, field of view and roll are also still single values. Each needs its own measured sweep before any claim about it").
**Depends on:** `orbit-generator-reconciliation` Stage 2 (basis quaternion in `CameraPoseRecord`; §1.4 explains why this is a hard dependency), `multi-distance-orbit-sampling` (shells machinery, provenance v2, `--group-by-radius`), `headroom-ceiling-precheck` (`nosp_headroom_audit`).
**Authority:** `architectural_solution.md` §3.1 (pose = position + quaternion + FOV; metrics "from the exact perspective of a given camera viewpoint"); `design_intent.md` §2 ("every viewpoint is measured"); user standing rule: test, never assume; claims only at measured scope.

**Target Files:**
- `include/nosp/camera/OrbitRig.hpp`, `src/camera/OrbitRig.cpp` (roll and target-pan parameters, applied after direction generation)
- `include/nosp/spatial/BatchDataCollector.hpp`, `src/spatial/BatchDataCollector.cpp`, `src/spatial/DatagenMain.cpp` (CLI: `--fovy`, `--aspect`, `--roll-deg`, `--target-offset`, `--target-bearing-deg`, `--fit-mode`)
- `include/nosp/spatial/DatasetProvenance.hpp`, `src/spatial/DatasetProvenance.cpp`, `tools/training/nosp_schema.py` (provenance format v3)
- `include/nosp/spatial/HeadroomAudit.hpp`, `src/spatial/HeadroomAudit.cpp`, `src/tools/HeadroomAuditMain.cpp` (generic `--group-by <key>`, bootstrap CI, framing fraction, transfer regret)
- `tools/pipeline/camera_dim_sweep.py` (sweep driver: estimate, approval gate, report)
- `tests/camera/test_orbit_rig.cpp`, `tests/spatial/test_batch_data_collector.cpp`, `tests/spatial/test_headroom_audit.cpp`, `tools/training/tests/test_dataset_provenance.py`
- Evidence: `.ignore/benchmark_results/camera_dim_sweeps/{FOV,TARGET,ROLL}_SWEEP_REPORT.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-10)
Every dataset collected so far fixes three camera dimensions:
- **Field of view:** `CollectorConfig::fovyDeg = 45` (`BatchDataCollector.hpp:27`); `nosp_datagen` has **no** `--fovy` flag (a grep of `DatagenMain.cpp` finds none). `aspectRatio = 1.0` likewise has no flag.
- **Target:** always the bounds centre (`OrbitRig.cpp`, `pose.target = center`).
- **Roll:** always 0, because `camera.up = SafeUp(offset)` is the world up (or the alternate up at the poles).

The radius sweep showed that one "fixed" camera dimension (distance) carried real information (pooled oracle gain 1.25 % vs 0.69 % at the bootstrap distance). Whether FOV, target and roll carry information is **unknown**. Nothing may be claimed about them until measured.

### 1.2 Scope
1. Make the three dimensions configurable in `OrbitRig` + `nosp_datagen`, with the **same relaxed direction set** reused in every configuration (the attribution rule from the shells design: only the swept dimension varies).
2. Record them in provenance (v3) so every dataset states which camera it was shot with.
3. Generalise the audit's per-shell breakdown to any grouping key; add a bootstrap confidence interval to the LEARNABLE verdict, a **framing fraction** per configuration and a **transfer regret** matrix (§2.5).
4. Run three sweeps on the real Stanford Bunny in two phases (cheap first pass, confirmation only where the first pass is significant). Each phase is approved by the user before launch (standing rule: no long re-runs without asking).

### 1.3 Non-Goals
- No model training. The consumer is the successor model entry (`view-depth-shift-predictor`); this plan only establishes whether each dimension must be present in its dataset.
- No change to the direction sampler (Fibonacci + relaxation) or to the radius modes.
- No synthetic scenes. The bunny is the only mesh in Phase A. The beam and plates meshes used by `test_bunny_view_depth_headroom.cpp` are **procedurally generated** inside the test, so they are excluded from any learnability claim.
- No frame-time measurement; the metric stays the offline primary-ray box/triangle counts of the v2 record.

### 1.4 Logical pre-checks (must hold before any sweep row is interpreted)
1. **Roll is unrepresentable in today's dataset record.** `MakePoseRecord` (`BatchDataCollector.cpp:25-69`) derives the quaternion from the view *direction* only (`q = Ry(yaw)·Rx(pitch)`) and ignores `camera.up`. A roll sweep would therefore write records with **identical 7D features and different labels** (aliasing). That is unlearnable by construction and would make any later FAIL unattributable. Hence the hard dependency on the basis quaternion (`orbit-generator-reconciliation` Stage 2, which reuses `QuatFromBasis` from `TrajectorySmoother.cpp:325-342`). The sweep driver refuses a roll sweep when the collector's provenance says `pose_quat_convention != "basis"`.
2. **A target offset along the forward axis is a no-op.** `target' = p + k·(c − p)` has the same forward vector; for `k ∈ {0.5, 2, 4}` (powers of two) the float normalisation is bit-exact, so labels must be **bit-identical**. This is a known-answer test of the whole pipeline, not a sweep configuration. Only *pan* offsets (in the image plane) are swept.
3. **Roll by multiples of 90° at aspect 1.0 permutes the ray grid.** Pixel centres `((i+0.5)/M, (j+0.5)/M)` are symmetric under a 90° rotation, so the ray *set* is identical and the summed integer counts of the cost vector must be **identical**. A mismatch is a bug in the ray grid or the view matrix, not a sweep result. Consequence: at aspect 1.0 roll carries information only modulo 90°, so the roll sweep runs at aspect 1.0 **and** at 16:9 (the realistic runtime viewport), reported separately.
4. **FOV is entangled with framing.** `AutoRadius = margin·R_bs / sin(fovy/2)`, so changing `fovy` at a fixed radius changes how much of the object lies inside the frustum. Two protocols run and are never pooled: **P1** fixed absolute radius (the 1× auto-fit at 45°), **P2** radius re-fitted per fovy (constant framing). Each configuration records its framing fraction (§2.4) so gain can be regressed against framing. (The 0.4× shell of the radius sweep had the same entanglement and did not record it; §9.6 of the multi-distance plan adds it retroactively.)
5. **Best-cell agreement is weak evidence under near-ties.** The multi-distance audit reports 96.6 % near-tie views (second-best within 1 %), so "the best cell matches configuration A's on only x % of views" mostly measures tie-breaking noise. The information measure used here is the **transfer regret** (§2.5); the headline number is the pooled oracle-vs-best-constant gain with its CI.

## 2. Golden Rules & Math

### 2.1 Camera construction (OrbitRig, after direction generation)
For unit direction `ŝ` (from the relaxed set), radius `R`, centre `c`, half-diagonal `R_bs`:
- `p = c + R·ŝ`
- base basis: `f = normalize(c − p)`, `r = normalize(f × u_world)` with `u_world = SafeUp(ŝ)`, `u = r × f` (exactly `TrajectorySample::FromCamera`'s basis)
- **target pan** `(δ, β)`: `t = c + δ·R_bs·(cos β·r + sin β·u)`, `δ ∈ {0, 0.25, 0.5, 1.0}`, `β ∈ {0°, 45°, …, 315°}`; forward becomes `f' = normalize(t − p)`; `(r', u')` is re-derived from `f'` and `u_world`
- **roll** `ρ`: `u_ρ = cos ρ·u' + sin ρ·r'`; `camera.up = u_ρ`. Raylib's look-at re-derives right from `up`, so this yields roll `ρ` exactly.
- `OrbitPose` gains `rollDeg`, `targetOffsetFrac`, `targetBearingDeg`; `camera.target = t`.
- Validation: at the 0.4× shell (`R = 1.2·R_bs`) a pan of `δ = 1` moves the aim point by 83 % of the camera distance and the frustum may miss the object. Any configuration whose framing fraction (§2.4) is 0 on more than 5 % of directions is **refused** (empty result + message naming δ and the lost fraction), never clamped.

### 2.2 Provenance v3 (closed key set, inserted after `radius_seed`)
`fovy_protocol` ("fixed_radius" | "refit"), `orbit_roll_deg`, `orbit_target_offset_frac`, `orbit_target_bearing_deg`, `orbit_up_mode` ("safe_world_up"), `pose_quat_convention` ("direction_yaw_pitch" for every v1/v2 file; "basis" once the reconciliation plan's Stage 2 lands), `orbit_min_nn_deg_raw`, `orbit_min_nn_deg_relaxed` (shared with the reconciliation plan: one bump, not two). `aspect_ratio` already exists and stays. `kFormatVersion = 3`, `kMinSupportedFormatVersion = 1`; v1/v2 imply roll 0, pan 0, `direction_yaw_pitch`. `nosp_schema.py` gains `PROVENANCE_KEYS_V3` at the identical position.

### 2.3 Audit generalisation
`GroupByRadius` becomes `GroupBy(records, keyFn, relTol)` with key functions: `radius` (unchanged behaviour; bit-identical output on the multi-distance dataset is a test), `radius-decade` (`floor(log2(r / r_auto))`, fixing the LogUniform degeneracy recorded in `plan_multi_distance_orbit_sampling.md` §9.2), `fov` (record field) and `file` (one configuration per file: `nosp_headroom_audit --datasets a.nospds,b.nospds --group-by file`).

### 2.4 Framing fraction
`φ = (triangles whose centroid projects inside the frustum) / (triangle count)`, computed headlessly with the profiler's own view-projection (`ViewpointMetricProfiler.cpp::BuildLookAt/BuildPerspective`). The record stays 36 bytes, so `φ` lives in the audit CSV per view (recomputed from pose + provenance + mesh) and its mean/P10 per configuration in the report.

### 2.5 Statistics
- **Per configuration:** oracle mean `C/C_SAH`, best-constant mean, gain `g = (const − oracle)/const`.
- **Bootstrap CI:** resample views with replacement, `B = 2000`, seed 1337 (deterministic), report the 2.5/97.5 percentiles of `g`. LEARNABLE requires the **lower bound ≥ 1 %** (today's threshold applied to the CI, not to the point estimate).
- **Transfer regret** between configurations A and B sharing the direction set: `ρ_AB = mean_v [ C(cell*_A(v) | B, v) / C(cell*_B(v) | B, v) ] − 1` (apply A's per-view best cell to the same view shot with B). `ρ_AB ≈ 0` means the dimension carries no information for the split choice even when the headroom differs. The "best-cell agreement %" of the radius report is still printed, labelled tie-sensitive.
- **Pooled information gain:** pooled oracle vs the *best constant per configuration* (not one global constant), with CI. This answers "must the model see this dimension?".

### 2.6 Determinism & attribution
Every configuration in a sweep: same mesh SHA-256, same `--seed 1337`, same `N`, same relax steps, same ray grid (64×64), same shell. Direction `i` is the same unit vector in every file (asserted by the collector integration test). Thread count must not change bytes (existing invariant).

## 3. Baseline State (verified 2026-10-10)
- `OrbitRig::Generate`: directions → `makePose(poseIndex, dirIndex, radius)`; `up = SafeUp(offset, yUp)`; target = centre. No roll, no pan, no quaternion.
- `CollectorConfig`: `fovyDeg = 45`, `aspectRatio = 1.0`, neither CLI-exposed. `MakePoseRecord` ignores `up`.
- `OptimalSliceEvaluator::EvaluateViewpoint(…, const Camera3D&, rayGrid, aspectRatio, …)` consumes the full camera, so roll and pan do reach the labels through the view matrix.
- Audit: `GroupByRadius` + `FormatRadiusGroupsMarkdown`; no CI, no framing fraction, no regret matrix, and **no unit test** (a grep of `tests/` for `GroupByRadius` finds nothing).
- Provenance v2 has `orbit_fovy_deg` and `aspect_ratio`; nothing for roll, pan or protocol.

## 4. Staged Implementation Breakdown

### Stage 0 — Prerequisite (owned by `orbit-generator-reconciliation`)
- Item 0.1: basis quaternion in `MakePoseRecord`; provenance `pose_quat_convention`. The roll sweep refuses to run without it.

### Stage 1 — Header contracts
- Item 1.1: `OrbitParams::{rollDeg = 0, targetOffsetFrac = 0, targetBearingDeg = 0}`; `OrbitPose::{rollDeg, targetOffsetFrac, targetBearingDeg}`. Defaults keep `Generate` **bit-identical** (golden test).
- Item 1.2: `CollectorConfig::{rollDeg, targetOffsetFrac, targetBearingDeg, fitMode}`; `enum class FitMode { FixedRadius, Refit }`.
- Item 1.3: `DatasetProvenance` v3 fields (§2.2); `AuditConfig::{bootstrapSamples = 2000, bootstrapSeed = 1337}`; `struct GroupStats { double gain, ciLow, ciHigh, framingMean, framingP10; }`; `struct TransferRegret { std::size_t n; std::vector<double> matrix; }`.

### Stage 2 — Core
- Item 2.1: camera construction per §2.1 in double, cast once; `SafeUp` unchanged; framing-fraction refusal.
- Item 2.2: datagen flags `--fovy D --aspect A --roll-deg R --target-offset F --target-bearing-deg B --fit-mode fixed_radius|refit`; validation: fovy ∈ (1, 179), aspect ∈ [0.25, 4], roll ∈ [−180, 180], offset ∈ [0, 2], bearing ∈ [0, 360); `refit` recomputes `AutoRadius` with the given fovy, `fixed_radius` uses `AutoRadius(45°)`; the effective radius goes to `orbit_radius_effective` as today.
- Item 2.3: provenance v3 writer/readers (C++ and Python), v1/v2 defaults.
- Item 2.4: `GroupBy` generalisation; `--group-by radius|radius-decade|file`; `--datasets`; bootstrap CI; framing fraction; regret matrix; Markdown + CSV.
- Item 2.5: sweep driver `tools/pipeline/camera_dim_sweep.py` (no new C++ tool): emits the exact `nosp_datagen` + `nosp_headroom_audit` command list, estimates cost from the measured per-view time of the 1× shell, **prints the estimate and exits 3** unless `--approved` is passed. Writes `*_SWEEP_REPORT.md` with the exact commands and dataset SHA-256s.

### Stage 3 — Sweeps (data; two phases; each phase needs the user's go)
- **Phase A** (N = 250 directions, 1× shell, 64×64 rays; ≈ 250 × 50 ms ≈ 15 s per configuration):
  - FOV: fovy ∈ {20, 30, 45, 60, 75, 90} × protocol {P1, P2} → 12 configurations (45° P1 is the reference).
  - TARGET: δ ∈ {0.25, 0.5, 1.0} × β ∈ 8 bearings + reference → 25 configurations.
  - ROLL: aspect 1.0 × ρ ∈ {0, 15, 30, 45, 60, 75, 90, 180} + aspect 16:9 × ρ ∈ {0, 45, 90} → 11 configurations.
  - Total ≈ 48 × 250 = 12,000 views ≈ 10–15 min. The known-answer rows (§1.4 items 2–3) run first and gate the rest.
- **Phase B** (N = 1000; the 0.4× and 4× shells added for the distance interaction) **only** for a dimension whose Phase A pooled information gain has a CI lower bound ≥ 1 %. The cost is printed per dimension before launch.

### Stage 4 — Verification
§5. CTest registration: `orbit_rig`, `batch_data_collector`, `headroom_audit` (all extended), `dataset_provenance` (pytest).

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| D | `test_orbit_rig.cpp :: defaults_bit_identical_after_roll_pan_fields` | all radius modes × N ∈ {16, 256}: the new defaults reproduce the pre-change `OrbitPose` bytes (golden) |
| U | `... :: roll_rotates_up_about_forward` | ρ ∈ {−180, −90, −45, 0, 30, 90, 180}, N = 64, \|elevation\| < 85°: `dot(up, forward) = 0 ± 1e-6`, `‖up‖ = 1 ± 1e-6`, signed angle from the base up to `up` about forward = ρ ± 1e-4° |
| U | `... :: target_pan_geometry` | δ ∈ {0.25, 0.5, 1}, β ∈ 8 bearings: `‖t − c‖ = δ·R_bs ± 1e-6`, `(t − c)·f = 0 ± 1e-6` |
| N | `... :: pan_that_loses_the_object_refused` | 0.4× shell, δ = 1 → Generate empty + message naming δ and the lost fraction |
| G | `test_batch_data_collector.cpp :: forward_target_scaling_is_noop` | 8 bunny views, `target = p + k(c − p)`, k ∈ {0.5, 1, 2, 4}: cost vectors **byte-identical** across k |
| G | `... :: roll_90_permutes_square_grid` | 8 bunny views, aspect 1.0, ρ ∈ {0, 90, 180, 270}: cost vectors identical; at 16:9, ρ = 90 differs from ρ = 0 on ≥ 1 view (otherwise aspect does not reach the grid) |
| G | `... :: roll_changes_quaternion_not_position` | with Stage 0 in place: ρ = 45 vs 0 → identical `pos`, different `rot`. Without Stage 0 the test FAILS by design (it is the aliasing detector) |
| U | `... :: same_directions_across_configs` | 3 configurations × 16 directions: the unit direction of record i is bit-identical across files |
| U | `test_headroom_audit.cpp :: group_by_radius_bit_identical_to_v2_output` | the generalised `GroupBy(radius)` reproduces the existing `headroom_audit_bunny_multidist.csv` per-shell rows; skips as INCOMPLETE if the file is absent, never fabricates |
| U | `... :: radius_decade_bins_log_uniform` | 600 constructed radii, log-uniform in [0.4, 8]·r_auto → bins 0.4–0.8, 0.8–1.6, 1.6–3.2, 3.2–6.4, 6.4–8 all populated; the old chain rule returns 1 group on the same input (asserted as the regression this fixes). Constructed radii are allowed here because the test checks a pure grouping function, not a learnability claim |
| U | `... :: bootstrap_ci_deterministic_and_covers_point` | same seed → identical CI; `ciLow ≤ gain ≤ ciHigh`; the width at n = 1000 is smaller than at n = 100 on the same per-view distribution |
| U | `... :: transfer_regret_zero_on_self` | `ρ_AA = 0` exactly; `ρ_AB ≥ 0` for every pair (B's oracle is B's own minimum by definition) |
| U | `... :: framing_fraction_known_answers` | camera far away, looking at the bunny → φ = 1.0; camera looking away → φ = 0.0; 0.4× shell → 0 < φ < 1 |
| G | `test_dataset_provenance.py :: v3_keys_position_and_v1v2_defaults` | the V3 key tuple matches the C++ writer order; v1/v2 load with roll 0, pan 0, `direction_yaw_pitch` |
| N | `camera_dim_sweep.py` | without `--approved`: prints the plan and the time estimate, exits 3, writes nothing |
| E | `camera_dim_sweeps/{FOV,TARGET,ROLL}_SWEEP_REPORT.md` | per-configuration table (gain, CI, φ mean/P10, verdict), regret matrix, pooled information gain with CI, exact commands, dataset SHA-256s, and a **"What is proven / not proven"** section in the style of `RADIUS_SWEEP_REPORT.md` |

## 6. Definite Acceptance Criteria (exit gates)
1. All HTP rows green; `cmake --build build --config Release` with 0 warnings.
2. Both known-answer invariances (forward scaling; 90° roll at aspect 1.0) hold **byte-identically** on the bunny before any sweep row is interpreted.
3. Each sweep report states, per dimension, exactly one verdict: **INFORMATION-BEARING** (pooled gain CI lower bound ≥ 1 % **and** mean off-diagonal regret ≥ 0.5 %), **HEADROOM-ONLY** (per-configuration headroom varies but regret < 0.5 %: the split choice transfers, so the model need not see the dimension), or **NO EFFECT**. Every verdict is stated at the measured scope only (bunny, 1× shell unless Phase B ran, axis-root family, 64×64 rays).
4. The successor model entry (`view-depth-shift-predictor`) cites the verdicts when choosing its dataset dimensions; no dimension is added to or removed from a training set on assumption.

## 7. Risks
- **Cost creep.** Phase A is bounded (≈ 15 min). Phase B is launched per dimension on evidence only, with the estimate printed first.
- **Roll at the poles is ill-defined** (`SafeUp` switches reference axis). The roll test excludes \|elevation\| > 85°, and the report marks pole views.
- **Pan at near shells empties the frustum.** Refused by construction (Stage 2, Item 2.1).
- **Provenance bump breaks readers.** Both readers are already version-aware; the v3 test pins the key order.

## 8. Verification Commands
```
ctest --test-dir build -C Release -R "orbit_rig|batch_data_collector|headroom_audit" --output-on-failure
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_dataset_provenance.py -q
tools\training\.venv\Scripts\python tools/pipeline/camera_dim_sweep.py --dimension fov --phase A
tools\training\.venv\Scripts\python tools/pipeline/camera_dim_sweep.py --dimension fov --phase A --approved
```

## 9. Done When
- Roll, target pan and the FOV protocol are first-class, provenance-recorded camera parameters with bit-identical defaults.
- The audit reports CI-bounded verdicts, framing fraction and transfer regret for any grouping.
- Three sweep reports exist with verdicts at measured scope, and the two known-answer invariances are pinned as CTest rows.
