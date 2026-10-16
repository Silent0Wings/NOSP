# Implementation Plan: Orbit Generator Reconciliation (docs vs code, basis quaternion, trajectory mode)

**Feature Name:** `orbit-generator-reconciliation`
**Plan Status:** 🟡 Planned (2026-10-10)
**Backlog entry:** `.ignore/todo/todo.md` → section B (Camera sampling); mirror in `.ignore/todo/todo_camera_rig.md`. Absorbs the open sub-task `reconcile-camera-orbit-generator` of `orbit-repulsion-relaxation` and the camera-side half of `quaternion-convention` (`spec-contract-reconciliation`).
**Depends on:** `orbit-repulsion-relaxation` (implemented), `multi-distance-orbit-sampling` (provenance v2).
**Blocks:** `orbit-target-fov-roll-sweeps` (Stage 2 here is its Stage 0).
**Authority:** `design_intent.md` §1.1 (intent beats spec; specs own the details), §2 (Fibonacci + relaxation; both hemispheres and poles; orbit paths for trajectory replay); `.ignore/Camera sampling/camera_viewpoint_sampling.md`; `architectural_solution.md` §3.1.

**Target Files:**
- Docs (Stage 1, no code): `.ignore/Camera sampling/camera_viewpoint_sampling.md` §2.1, §2.2, §4; `.ignore/architectural_solution.md` §3.1 (annotation only); `.ignore/implementation/plan_camera_orbit_generator.md`; `.ignore/todo/todo.md` `camera-orbit-generator` sub-tasks
- `src/spatial/BatchDataCollector.cpp` (`MakePoseRecord`), `include/nosp/Core.hpp` (convention comment), `include/nosp/spatial/DatasetProvenance.hpp`, `src/spatial/DatasetProvenance.cpp`, `tools/training/nosp_schema.py`, `tools/training/dataset_preprocessor.py` (quaternion canonicalisation unchanged, convention check)
- `include/nosp/camera/OrbitRig.hpp`, `src/camera/OrbitRig.cpp` (`ComputeSamplingStats` on unique directions; `OrbitTrajectory`)
- `src/spatial/DatagenMain.cpp` (spacing telemetry; `--path`)
- `tests/camera/test_orbit_rig.cpp`, `tests/spatial/test_batch_data_collector.cpp`, `tests/camera/test_orbit_trajectory.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-10)
`camera-orbit-generator` is ticked, `orbit-repulsion-relaxation` is implemented, and yet the documents describing the sampler disagree with the code in six places, two of which are not documentation issues but logical gaps that affect downstream validity:

| # | Sub-task / document | Document says | Code does (`OrbitRig.cpp`, `BatchDataCollector.cpp`) | Kind |
|---|---|---|---|---|
| 1 | `bounding-sphere-fit` (todo), spec §4 item 2 | `R_orbit = R_bs × multiplier`, default 1.5 (todo) or 1.5–2.0 (spec) | `R = 1.15 · R_bs / sin(fovy/2)` = **3.005 · R_bs** at 45° (`AutoRadius`) | doc drift; every dataset on disk used the code's value |
| 2 | `fibonacci-sphere-sampler`, arch §3.1, spec §2.1 | arch: `cos θ_i = 1 − (2i+1)/N`, poles on ±Z; spec: `y = 1 − 2i/(N−1)` (end points exactly at the poles) | `sin(el_i) = lerp(sinMin, sinMax, (i+0.5)/N)`, poles on ±Y. Identical to the arch formula up to the pole axis and ordering; **not** identical to the spec's `(N−1)` variant | doc drift (two formulae, one wrong) |
| 3 | `repulsion-relaxation-optimizer` (todo), spec §2.2 | inverse-square Coulomb over all pairs, `α ← 0.98 α`, O(N²) ≤ 1024 then spatial hash; "log min NN before and after; must not decrease" | truncated kernel `w = 1/d² − 1/rc²` for `d < rc = 3s`, uniform grid for all N, linear anneal normalised by the step's max force. Spacing stats exist (`ComputeSamplingStats`) but `nosp_datagen` **never logs or records them**; only the demo and examples do | doc drift + unmet requirement |
| 4 | `pole-safe-up-vector` | threshold 0.999 | `kPoleThreshold = 0.9995` | doc drift |
| 5 | `raylib-camera-builder` ("plus a quaternion in the frozen convention"), `quaternion-convention` | camera→world quaternion, `q_w ≥ 0`, documented in `Core.hpp` | `OrbitPose` has no quaternion. The collector derives `q = Ry(yaw)·Rx(pitch)` from the **view direction only**, ignoring `camera.up`. `TrajectorySample::FromCamera` derives a different, basis-based quaternion (`QuatFromBasis(forward, right, trueUp)`). Two conventions coexist; neither is written in `Core.hpp` | **logical gap**: roll is unrepresentable in the dataset; the two camera modules disagree |
| 6 | `trajectory-mode` ("ordered continuous paths: great-circle orbit, helix, for Model 2 and the smoothness loss") | emitted by the orbit generator | not in `OrbitRig`. `CameraPathScript` has `slow_orbit` (azimuth revolution at one elevation) and `fly_through` (radial), no helix, no inclined great circle. Model 2's `memorization-training` ([x]) says it trained on "an ordered trajectory from `trajectory-mode`"; it actually used `extract_trajectory_from_dataset`, which **sorts scattered Fibonacci views by azimuth** (`model2_learned_lut.py:236-238`). Consecutive samples in that order jump in elevation, so it is not a continuous path and the smoothness prior has no geometric meaning on it | **logical gap**: a ticked claim rests on a non-existent feature |

Also found: `ComputeSamplingStats` on a `Shells` result returns `minAngularSpacingDeg = 0`, because every direction appears once per shell (the stats run over all poses, not over unique directions). Any caller that reports spacing for a shells dataset gets a meaningless zero.

### 1.2 Scope
1. **Stage 1 (docs only):** one reconciliation table, one decision per row, every diverging document corrected to the code where the code is the deliberate behaviour (rows 1–4), with the superseded formulae kept as annotated history.
2. **Stage 2 (code):** one quaternion convention for the whole camera module, written in `Core.hpp`, used by both `MakePoseRecord` and `TrajectorySample`, recorded in provenance; spacing telemetry in datagen and provenance; `ComputeSamplingStats` over unique directions.
3. **Stage 3 (code):** `trajectory-mode` as an `OrbitTrajectory` generator (great circle with inclination; helix), deterministic, emitting ordered `OrbitPose` sequences, exposed through `nosp_datagen --path`. Model 2's claim is flagged for re-measurement on a real ordered path (the model work itself stays in `todo_models_ml.md`).

### 1.3 Non-Goals
- No change to the direction set, the relaxation kernel, the radius modes or the default parameters. Rows 1–4 are resolved **in favour of the code**: every dataset, audit and M2 result on disk was produced with it, and changing it would invalidate them.
- No model retraining here. Whether Model 2 memorises a true path is measured by its own entry once Stage 3 exists.
- No change to the 36-byte `CameraPoseRecord` layout. The quaternion's *meaning* changes only where roll ≠ 0 or at the poles (§2.2), and the provenance key says which convention a file carries.

## 2. Golden Rules & Math

### 2.1 Reconciliation decisions (Stage 1)
- **R1 — auto-fit radius is frozen as** `R_auto = fitMargin · R_bs / sin(fovy/2)`, `fitMargin = 1.15`, `R_bs = ½‖b_max − b_min‖`. The spec's "distance multiplier 1.5–2.0" becomes "fit margin 1.15 (≈ 3.0·R_bs at 45°)"; the todo's "default 1.5" is corrected. Rationale recorded: the fit must frame the bounding sphere for any fovy; a fixed multiplier does not.
- **R2 — Fibonacci seed is frozen as** `sin(el_i) = sinMin + (sinMax − sinMin)·(i+0.5)/N`, `az_i = (i·golden + offset) mod 2π`, poles on the Y-up axis. Arch §3.1 gets a one-line annotation ("poles on ±Y in the implementation; `(i+0.5)/N` ≡ `(2i+1)/(2N)`"). Spec §2.1's `y = 1 − 2i/(N−1)` snippet is replaced by the frozen formula with the note that the end-point-at-pole variant was never used.
- **R3 — relaxation is frozen as implemented** (truncated kernel, grid neighbourhood, linear anneal, max-force normalisation, Jacobi updates; `orbit_relaxation_stats.md` is the evidence). Spec §2.2's snippet is replaced by a description of the implemented kernel; the todo's "O(N²) ≤ 1024 / spatial hash above" becomes "uniform grid for every N". The requirement "log min NN before and after; must not decrease" is **kept** and implemented in Stage 2 (it was never met).
- **R4 — pole threshold** is 0.9995 (`|dot(dir, worldUp)| > 0.9995` ⇒ alternate up); todo text corrected.
- **R5 — quaternion convention** (Stage 2 implements it): camera→world rotation `q` mapping the camera's local axes `(+X, +Y, −Z)` to `(right, trueUp, forward)`, scalar-first `(w, x, y, z)`, unit length, canonical `w ≥ 0`, derived from the **full basis** `forward = normalize(target − position)`, `right = normalize(forward × up)`, `trueUp = right × forward` (this is `TrajectorySample::FromCamera`'s construction, chosen because it already exists, is tested, and carries roll). Written into `Core.hpp` next to `CameraPoseRecord`.
- **R6 — trajectory mode** (Stage 3): the generator emits ordered sequences; the scattered set and the paths are different products of the same rig, as `design_intent.md` §2 states.

### 2.2 Basis quaternion vs legacy quaternion (what changes in the data)
For a roll-free camera whose `up` is the world up and whose view direction is outside the pole threshold, the legacy `Ry(yaw)·Rx(pitch)` quaternion and the basis quaternion describe rotations that differ at most by (i) a handedness choice (camera→world vs world→camera, i.e. conjugation; `quaternion-convention` flagged exactly this doubt) and (ii) a **constant** rotation `k` fixing which local axis is "forward" (`Ry·Rx` sends the local +X axis to the view direction only if the convention says so; the basis quaternion sends local −Z there). Stage 2 does not assume any of this: the test `basis_vs_legacy_relation` computes both for 1,000 relaxed directions with `|el| < 85°`, estimates `k_L`, `k_R` from the first pose for each of the three candidate relations `q_basis = k_L ⊗ q_legacy`, `q_basis = q_legacy ⊗ k_R`, `q_basis = k_L ⊗ conj(q_legacy) ⊗ k_R`, and asserts that exactly one relation holds within 1e-6 on **all** remaining poses with that constant. The relation and the constant are printed and recorded in the plan (equal and conjugate are the special cases `k = identity`). The provenance key `pose_quat_convention` (`direction_yaw_pitch` for every existing file; `basis` for new files) lets the preprocessor refuse to mix conventions in one training set.
At the poles the two differ by construction (`SafeUp` switches reference axis). This is accepted and documented: with roll free, the pole quaternion is a choice, and the basis quaternion makes that choice explicit through `up`.

### 2.3 Spacing telemetry (Stage 2)
`OrbitRig::ComputeSamplingStats` gains an overload over `std::span<const Vector3> directions` and the pose overload de-duplicates by direction index (`Shells`: the first `count` poses; `Fixed`/`LogUniform`: all). `nosp_datagen` computes raw (`relaxSteps = 0`) and relaxed stats once per run (O(N²) at N ≤ 10k is milliseconds), prints both, and writes `orbit_min_nn_deg_raw`, `orbit_min_nn_deg_relaxed` into provenance v3 (shared bump with the sweep plan). Datagen exits 3 if `relaxed < raw` (the design-intent requirement, now enforced instead of assumed).

### 2.4 OrbitTrajectory (Stage 3)
```cpp
namespace nosp::camera {
enum class TrajectoryKind : int { GreatCircle = 0, Helix = 1 };
struct TrajectoryParams {
    TrajectoryKind kind = TrajectoryKind::GreatCircle;
    int   count = 256;                 // ordered samples, >= 2
    float radius = 0.0f;               // 0 = auto-fit (R1)
    float fovyDeg = 45.0f, fitMargin = 1.15f;
    float inclinationDeg = 0.0f;       // great circle: tilt of the orbit plane about +X (0 = equator, 90 = polar)
    float phaseDeg = 0.0f;             // start angle along the path
    float helixTurns = 3.0f;           // helix: azimuth revolutions from el = -elevBand to +elevBand
    float helixElevBandDeg = 80.0f;    // helix: |elevation| bound (keeps SafeUp out of the pole switch)
    bool  yUp = true;
};
class OrbitTrajectory {
public:
    [[nodiscard]] static std::vector<OrbitPose> Generate(const BoundingBox& bounds, const TrajectoryParams& p);
    /// Sum of consecutive great-circle angles (deg) and the max single step (deg).
    [[nodiscard]] static std::pair<double,double> PathLength(const std::vector<OrbitPose>& poses);
};
}
```
- Great circle: `ŝ(t) = R_x(incl) · (cos t, 0, sin t)`, `t = phase + 2π·i/count` (closed, equal arc steps `360/count` degrees).
- Helix: `el(u) = −band + 2·band·u`, `az(u) = phase + 2π·turns·u`, `u = i/(count−1)` (open path, both hemispheres, monotone elevation).
- Both reuse `SphericalToCartesian`, `SafeUp`, `AutoRadius` and the pose builder; pure math, no Raylib calls; deterministic (no RNG).
- `nosp_datagen --path great_circle[:incl[:phase]] | helix[:turns[:band]]` writes an ordered dataset (record order = path order) with provenance `orbit_path_kind` and parameters (v3 keys, same bump).
- `CameraPathScript::SlowOrbit` is left untouched (it has its own runtime-replay contract); the plan notes the overlap and that a future unification must be bit-identical for replay.

## 3. Baseline State (verified 2026-10-10)
- `OrbitRig.cpp`: `AutoRadius`, golden-angle seed, `RelaxAngles`, `SafeUp` (0.9995), `ComputeSamplingStats` over all poses; three radius modes.
- `BatchDataCollector.cpp:25-69`: direction-only quaternion, `qw ≥ 0`.
- `TrajectorySmoother.cpp:325-359`: basis quaternion (`QuatFromBasis`), used by `TrajectorySample::FromCamera/FromOrbitPose`.
- `CameraPathScript`: `slow_orbit`, `fly_through`, `subpixel_jitter`, `fast_flick`.
- `model2_learned_lut.py:210-250`: azimuth sort of dataset records as the "trajectory".
- Provenance v2: `orbit_relax_steps`, `orbit_relax_seed`, no spacing stats, no quaternion convention, no path kind.
- Tests: `test_orbit_rig.cpp` (31 tests incl. relaxation and radius modes); no trajectory test; no quaternion-convention test.

## 4. Staged Implementation Breakdown

### Stage 1 — Documentation reconciliation (no code)
- Item 1.1: add §7 "Frozen formulation (2026-10-10)" to `camera_viewpoint_sampling.md` with R1–R4; rewrite §2.1/§2.2 snippets to match; mark the old ones as history.
- Item 1.2: annotate `architectural_solution.md` §3.1 (pole axis, `(i+0.5)/N`); no formula deletion.
- Item 1.3: `todo.md` `camera-orbit-generator`: tick `bounding-sphere-fit`, `fibonacci-sphere-sampler`, `repulsion-relaxation-optimizer` (first sub-bullet), `pole-safe-up-vector`, `orbit-tests` with "as frozen by R1–R4"; leave the "log min NN" sub-bullet, `raylib-camera-builder` and `trajectory-mode` open and pointing here.
- Item 1.4: `plan_camera_orbit_generator.md` gets a "Superseded by" header pointing to this plan and the relaxation plan.

### Stage 2 — One quaternion, spacing telemetry
- Item 2.1: `Core.hpp`: convention comment (R5) beside `CameraPoseRecord`; `nosp::camera::QuaternionFromCamera(const Camera3D&) -> std::array<float,4>` moved out of `TrajectorySmoother.cpp` into `include/nosp/camera/CameraQuaternion.hpp` (header-only, shared by both call sites, so there is one implementation).
- Item 2.2: `MakePoseRecord` calls it; `TrajectorySample::FromCamera/FromOrbitPose` call it (bit-identical to their current output: golden test).
- Item 2.3: `ComputeSamplingStats` overloads (§2.3); datagen telemetry + exit 3 rule; provenance v3 keys (`pose_quat_convention`, `orbit_min_nn_deg_raw/relaxed`), Python mirror, `dataset_preprocessor` refuses to concatenate datasets with different `pose_quat_convention`.

### Stage 3 — Trajectory mode
- Item 3.1: `OrbitTrajectory` header + implementation (§2.4).
- Item 3.2: `nosp_datagen --path …`; provenance `orbit_path_kind`, `orbit_path_param_a/b`.
- Item 3.3: `nosp_orbit_demo`: key `P` cycles none → great circle → helix, drawing the path polyline (zero per-frame allocation: polyline buffer reserved once).
- Item 3.4: backlog flag under `model2-learned-lut :: memorization-training` (validity note; re-measure on a real path). Not a code change.

### Stage 4 — Verification
§5.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| D | `test_orbit_rig.cpp :: all_modes_bit_identical_after_reconciliation` | Stage 2 changes nothing in `Generate`: golden bytes for all radius modes × N ∈ {16, 256} |
| U | `test_batch_data_collector.cpp :: basis_vs_legacy_relation` | 1,000 relaxed directions, \|el\| < 85°, roll 0: exactly one of the three relations of §2.2 holds within 1e-6 on every pose with a constant `k` estimated from pose 0; the relation and `k` are printed; a pose where none holds fails the test (it would mean the legacy quaternion is not a function of the direction alone) |
| U | `... :: quaternion_unit_and_canonical` | all records: `‖q‖ = 1 ± 1e-6`, `w ≥ 0` |
| G | `... :: quaternion_carries_roll` | same position, `up` rotated 45° about forward → `rot` differs by a rotation of 45° ± 1e-4° about forward (the aliasing detector required by the sweep plan) |
| D | `test_trajectory_smoother.cpp :: from_camera_bit_identical_after_move` | `TrajectorySample::FromCamera` output bytes unchanged for a 64-camera fixture |
| U | `test_orbit_rig.cpp :: sampling_stats_unique_directions` | Shells [0.5, 1, 2] × N = 256: stats equal the Fixed-mode stats bit-for-bit; the old all-poses behaviour would return min = 0 (asserted as the regression fixed) |
| N | `nosp_datagen` | `relaxed min NN < raw min NN` (forced through a test hook that passes `relaxSteps = 0` as "relaxed") → exit 3 with both numbers in the message |
| U | `test_orbit_trajectory.cpp :: great_circle_equal_steps` | incl ∈ {0, 30, 60, 90}, count ∈ {8, 64, 360}: every consecutive great-circle angle = 360/count ± 1e-4°; all poses on the orbit plane (`\|ŝ · n\| < 1e-6`); closed (last→first step equal too) |
| U | `... :: helix_monotone_and_both_hemispheres` | turns ∈ {1, 3}, band 80, count 256: elevation strictly increasing; first el = −80, last = +80 ± 1e-4; azimuth unwrapped spans `360·turns` ± 1e-3° |
| U | `... :: pole_safe_along_path` | every pose: `dot(up, forward) < 0.01`, `‖forward‖ > 1e-6` |
| D | `... :: deterministic_bitwise` | two calls → identical bytes |
| G | `... :: path_is_not_a_sorted_scatter` | the mean consecutive step of a 256-sample great circle (1.41°) is < 1/5 of the mean consecutive step of azimuth-sorted 256 Fibonacci points (measured, expected ≈ 60–90° because elevation jumps); this pins the difference the Model 2 flag relies on |
| I | `test_batch_data_collector.cpp :: path_dataset_order_and_provenance` | `--path great_circle:30` with 16 samples: record `i` position equals `OrbitTrajectory` pose `i`; provenance v3 names the path and parameters |
| V | `nosp_orbit_demo --smoke 5` | exits 0 with the path overlay active |
| E | `camera_viewpoint_sampling.md` §7, `orbit_relaxation_stats.md` (unchanged) | the frozen formulation is in the spec; grep for `1 - 2i/(N-1)` and `0.98` finds only the history note |

## 6. Definite Acceptance Criteria
1. Rows 1–6 of §1.1 each have one recorded decision and every named document agrees with it.
2. One quaternion implementation in the repo (lint: `QuatFromBasis|Ry\(yaw\)` appears in exactly one source file), written in `Core.hpp`, recorded per dataset.
3. Spacing telemetry is in every new provenance sidecar and enforced (`relaxed ≥ raw`).
4. `OrbitTrajectory` exists with all HTP rows green; the Model 2 memorisation claim carries a validity note pointing at it.
5. 0 warnings; `ctest -R "orbit|trajectory|batch_data_collector"` green; `pipeline_e2e` clause stays pending as for every section-B entry.

## 7. Risks & Mitigations
- **Changing the quaternion changes training features** for new datasets even at roll 0 if the branch in §2.2 is "conjugate". Mitigation: provenance key + preprocessor refusal to mix; the canonical datasets on disk keep their v2 key and remain valid for the frozen axis-split result.
- **Moving `QuatFromBasis` risks a bit change in `TrajectorySmoother`.** Mitigation: golden test before the move; the move is a pure relocation.
- **Trajectory mode duplicates `CameraPathScript::SlowOrbit`.** Accepted for now (different contracts: dataset order vs timed replay); recorded as a follow-up, not silently unified.

## 8. Verification Commands
```
ctest --test-dir build -C Release -R "orbit|trajectory|batch_data_collector" --output-on-failure
build\bin\nosp_datagen.exe --out build\tmp\gc.nospds --path great_circle:30 --views 16 --rays 16
build\bin\nosp_orbit_demo.exe --smoke 5
```

## 9. Done When
- The sampler's documents and code say the same thing, with one frozen formulation per row.
- One quaternion convention, carried in every new sidecar; roll is representable.
- Spacing telemetry recorded and enforced per run.
- Ordered paths exist as a generator product, and the Model 2 claim is flagged for re-measurement.

## Execution note 2026-10-15: measured quaternion relation (corrects the three forms above)

None of the three candidate relations holds (`tests/camera/test_camera_quaternion.cpp`): one-sided k spreads 1.68 / 1.65, and the solved `kL (x) conj(q_l) (x) kR` form leaves a kR spread of 0.99. A sign-pattern search finds exactly one: flip (y, z), i.e. conjugation by Rx(180). The relation is the two-sided constant form

    q_basis = [Ry(-90) (x) Rx(180)] (x) q_legacy (x) [Rx(180)]^-1     (max gap 1.8e-7 over 1000 poses)

For roll-free look-at poses the two conventions therefore carry the same information. Owner decision (2026-10-15): datagen keeps `direction_yaw_pitch` by default and writes `basis` when roll != 0. Provenance v3 records `pose_quat_convention`.
