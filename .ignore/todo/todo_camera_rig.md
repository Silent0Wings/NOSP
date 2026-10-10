# NOSP Sub-Task: Camera Rig & Viewpoint Sampling (`todo_camera_rig.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §3.1](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#31-orbit-camera-rig--ground-truth-collector-raylib-c20)

---

## Features & Task Specifications

- [x] **camera-orbit-generator**: Generate spherical camera orbit poses around target 3D meshes using Fibonacci spiral and spherical coordinates with Raylib Camera3D (Difficulty: Medium, Effort: Medium — `src/camera/OrbitRig.cpp`, `include/nosp/camera/OrbitRig.hpp`) — plan: `.ignore/implementation/plan_camera_orbit_generator.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide uniform, deterministic sampling of camera viewpoints across a bounding sphere enclosing any input 3D mesh.
    - Produce Raylib `Camera3D` instances oriented toward the mesh centroid with valid Up vectors.
  - **Behaviors Implemented:**
    - Calculate tight object bounding sphere (center $\mathbf{c}$, radius $R$).
    - Generate $N$ viewpoints using Fibonacci lattice: $\theta_i = \arccos(1 - 2(i + 0.5)/N)$, $\phi_i = \pi(1 + \sqrt{5})i$.
    - Compute camera positions $\mathbf{p}_i = \mathbf{c} + (R \cdot \text{zoom}) \cdot [\sin\theta\cos\phi, \sin\theta\sin\phi, \cos\theta]^T$.
    - Orient camera with target $\mathbf{c}$ and stable Up vector $\mathbf{u} = (0, 1, 0)$ with pole singularity handling.
    - Verified by `tests/camera/test_orbit_rig.cpp` and `nosp_orbit_demo.exe`.
  - **⚠ Reconciliation pending (2026-10-10):** the formulae above, `architectural_solution.md` §3.1 and `camera_viewpoint_sampling.md` §2 disagree with each other and with the code in six places (auto-fit radius, seed formula, relaxation kernel, pole threshold, quaternion, trajectory mode). Owned by `orbit-generator-reconciliation` below; the code is the frozen behaviour.

- [x] **pose-serializer**: Serialize and deserialize camera viewpoints to JSON, CSV, and contiguous binary buffers for ML pipeline ingestion (Difficulty: Low, Effort: Low — `src/camera/PoseSerializer.cpp`, `include/nosp/camera/PoseSerializer.hpp`) — plan: `.ignore/implementation/plan_pose_serializer.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide zero-copy binary serialization and standard JSON/CSV export formats for camera pose sequences.
    - Guarantee bit-exact reconstruction of camera poses between C++ Raylib sampling and Python PyTorch training.
  - **Behaviors Implemented:**
    - Export 7D pose vector $[p_x, p_y, p_z, q_w, q_x, q_y, q_z]$ alongside camera metadata (FOV, aspect ratio).
    - Compact binary record format (`PoseBinaryRecord`) for high-throughput batch loading.
    - Verified by `tests/camera/test_pose_serializer.cpp`.
  - **⚠ Quaternion semantics (2026-10-10):** the record's $[q_w, q_x, q_y, q_z]$ is written by `BatchDataCollector::MakePoseRecord` from the view **direction only** (`Ry(yaw)·Rx(pitch)`), so camera roll is not representable in any dataset on disk. `TrajectorySmoother` uses a different, basis-derived quaternion. One convention, recorded in provenance: `orbit-generator-reconciliation` Stage 2.

- [x] **viewpoint-metric-profiler**: Measure viewpoint-specific rendering metrics including traversal depth, overdraw, and ray intersections (Difficulty: Hard, Effort: High — `src/camera/ViewpointMetricProfiler.cpp`, `include/nosp/camera/ViewpointMetricProfiler.hpp`) — plan: `.ignore/implementation/plan_viewpoint_metric_profiler.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Quantify the spatial partition efficiency of candidate split planes from the exact perspective of a given camera viewpoint.
    - Provide ground truth objective loss metrics driving optimal split selection.
  - **Behaviors Implemented:**
    - Cast an $M \times M$ grid of camera rays through the camera frustum into partitioned bounding boxes.
    - Count total Ray-AABB intersection evaluations and triangle intersection tests.
    - Estimate occlusion potential by measuring front-to-back sub-box overlap along view rays.
    - Verified by `tests/camera/test_viewpoint_metric_profiler.cpp`.

## Real-Data Pipeline Runners & Architectural Remediation (2026-10-06): mirrors of `todo.md`

> Master entries, the Heightened Test Protocol (HTP) and the verified findings live in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) under *Real-Data Pipeline Runners & Architectural Remediation (2026-10-06 investigation)*, section B. Tick here only when the master entry is ticked. Nested sub-tasks below were added by the 2026-10-10 validity audit of the camera-rig plans; each is mirrored in the master entry.

- [ ] **orbit-repulsion-relaxation**: Fibonacci + 50–100 annealed Thomson repulsion steps (design_intent §2), with spacing telemetry; `camera-orbit-generator` shipped without it. ✅ Implemented 2026-10-06 (default 50, measured); box stays open until `pipeline_e2e` passes — plan: [`.ignore/implementation/plan_orbit_repulsion_relaxation.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_orbit_repulsion_relaxation.md) (§9 audit 2026-10-10) — mirror of `todo.md`
  - [ ] `reconcile-camera-orbit-generator`: absorbed by `orbit-generator-reconciliation` Stage 1 (one decision per diverging row; the code wins for rows 1–4).
  - [ ] `spec-text-matches-kernel`: `camera_viewpoint_sampling.md` §2.2 still shows the all-pairs inverse-square kernel with 0.98 cooling; the code uses the truncated kernel `1/d² − 1/rc²`, a uniform grid for every N, a linear anneal normalised by the max force. Rewrite §2.2 to the implemented kernel, keep the old snippet as history (plan §9.1; decision R3).
  - [ ] `spacing-telemetry-per-run`: the design-intent requirement "log min NN before and after; it must not decrease" is not met by the pipeline: `nosp_datagen` never calls `ComputeSamplingStats` (only the demo and examples do) and provenance has no spacing keys (plan §9.2).
    - [ ] datagen prints raw (`relaxSteps = 0`) and relaxed min NN / mean NN / min-over-mean once per run.
    - [ ] provenance v3 keys `orbit_min_nn_deg_raw`, `orbit_min_nn_deg_relaxed` (single bump shared with `orbit-target-fov-roll-sweeps` and `orbit-generator-reconciliation`).
    - [ ] datagen exits 3 with both numbers if relaxed < raw (enforced, not assumed).
  - [ ] `default-50-seed-stability`: the "50 steps is the measured optimum" sentence rests on one seed (1337) and one bounding box. Run 3 seeds × {50, 75, 100} × N ∈ {256, 1024, 4096} in Release (≈ 30 s), append the table to `orbit_relaxation_stats.md`, and restate the default's justification at that scope (plan §9.3). The default stays 50 either way (inside the design-intent band).
  - [ ] `sampling-stats-shells-footgun`: `ComputeSamplingStats` over a Shells result returns min spacing 0 (each direction appears once per shell). Fixed by the unique-direction overload in `orbit-generator-reconciliation` Stage 2, Item 2.3; test `sampling_stats_unique_directions` (plan §9.4).
  - [ ] `closing-e2e`: `pipeline-e2e-acceptance-suite` PASS at the closing commit (HTP rule; the suite is still unbuilt).

- [ ] **multi-distance-orbit-sampling**: Fibonacci camera rig over many camera distances (shells sharing one direction set, or log-uniform radii); the fixed auto-fit radius was a bootstrap value. Measured: 4/6 distance shells LEARNABLE (point estimates, no CI), pooled oracle gain 1.25 % (`radius_sweep/RADIUS_SWEEP_REPORT.md`). Mostly done 2026-10-09 and consumed by the M2 FAIL — plan: [`.ignore/implementation/plan_multi_distance_orbit_sampling.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_multi_distance_orbit_sampling.md) (§9 audit 2026-10-10) — mirror of `todo.md`
  - [ ] `declared-tests-that-do-not-exist`: the plan's §8 said "every HTP row passing"; three declared rows and one E artifact are absent (plan §9.1). Wrong gate check, corrected in the plan; the rows must exist before the Done-when is true.
    - [ ] `test_batch_data_collector.cpp :: multidistance_bunny_collection` — 3 shells × 8 directions on the bunny: 24 records, provenance v2 lists the shells, per-record radii match the shells to 1e-5, bytes identical at 1 and 4 threads.
    - [ ] `test_headroom_audit.cpp :: group_by_radius_reproduces_sweep` — `GroupByRadius` currently has **zero** tests. On `bunny_dataset_multidist.nospds` the per-shell oracle / best-constant rows equal `headroom_audit_bunny_multidist.csv` to 1e-5 and the pooled 0.98769 / 1.00015; skips as INCOMPLETE (never PASS) when the file is absent.
    - [ ] `bunny_dataset_multidist_provenance.md` — the E artifact: exact `nosp_datagen` command, SHA-256s, per-shell radii, collection time (the numbers exist in `m2_gate_bunny_summary.md` and the sidecar; the file does not).
    - [ ] `runtime_matches_training_normalization` is **pending**, not green; re-homed under `runtime-encoder-parity-m3` below. It must not be listed as a passing `G` row.
  - [ ] `group-by-radius-log-uniform-degeneracy`: `GroupByRadius` chains sorted radii while `r[k] ≤ r[k−1]·(1+relTol)`; on a LogUniform dataset (near-continuous radii, mean consecutive ratio ≈ 1.003 at 1,000 views) **all records chain into one group** and the per-distance breakdown collapses to the pooled row. The promised "log mode by decade bins" was never implemented (plan §9.2). Owned by `orbit-target-fov-roll-sweeps` Stage 2, Item 2.4 (`--group-by radius-decade` + regression test asserting the chain rule returns 1 group on constructed log-uniform radii).
  - [ ] `learnable-verdict-confidence-interval`: the 1 % threshold is applied to point estimates; the 2× (1.02 %) and 8× (1.07 %) shells are within plausible noise of it at n = 1,000 (plan §9.3). Add a deterministic bootstrap CI (B = 2000, seed 1337) to `AuditHeadroom`, restate the per-shell table, and re-word "4 of 6 shells LEARNABLE" at the scope the CI supports. The pooled 1.25 % (n = 6,000) remains the headline.
  - [ ] `agreement-metric-is-tie-sensitive`: "best cell matches the 1× choice on only 3–39 % of views" is weak evidence when 96.6 % of views are near-ties (plan §9.4). Compute the transfer-regret matrix (shell A's best cell applied to shell B's view; §2.5 of the sweep plan) on the **existing** 6-shell records (no new collection) and report it next to the agreement column, labelled tie-sensitive.
  - [ ] `interleaved-split-direction-identity`: `i % 5 == 0` with `pose index = shell·N + direction` and N = 1000 holds out the **same 200 directions in every shell**; that is a direction-generalisation test, undocumented, and it silently changes meaning when `N % 5 ≠ 0` (plan §9.5).
    - [ ] `make_splits("interleaved")` selects by `direction = i mod N` using provenance `orbit_view_count` on shells datasets.
    - [ ] test: held-out direction set identical across shells for N ∈ {999, 1000, 1001}; document the semantics in `dataset_preprocessor.py`'s docstring.
  - [ ] `framing-fraction-per-shell`: at 0.4× the camera sits at 1.2·R_bs with a frustum fitted at 3.0·R_bs, so part of the bunny is outside the frustum; the 2.27 % gain conflates distance with partial framing (plan §9.6). Recompute the per-view framing fraction φ from the existing dataset + mesh (headless, profiler view-projection), add mean/P10 per shell to the audit, restate the shell findings with φ beside them.
  - [ ] `runtime-encoder-parity-m3`: carried to M3 with concrete content (plan §9.7): freeze the training convention (7D `[p̂, q]`, `q` = basis quaternion per `orbit-generator-reconciliation` R5, `p̂` from `norm_stats.json`); parity test = 100 poses from `bunny_dataset_multidist` → C++ features == Python `normalize_poses` to 1e-6 with the same stats, including the quaternion-convention check; the fate of `nosp::neural::PoseTensorEncoder` (12D/28D) is decided by `feature-vector-contract`, not here.
  - [ ] `viewer-shells`: `collection-flow-viewer` colours by shell index (from `radius_scales_csv`), per-shell toggle, per-shell count in the HUD; shell index computed once at load (zero per-frame allocation); known-answer test for 3 constructed poses; `--smoke` exit 0 (plan §9.8).
  - [ ] `closing-e2e`: `pipeline-e2e-acceptance-suite` PASS at the closing commit.

- [ ] **orbit-generator-reconciliation**: One frozen formulation for the sampler (docs corrected to the code), one quaternion convention for the whole camera module (basis-derived, carries roll, recorded in provenance), per-run spacing telemetry, and the missing `trajectory-mode` (great circle, helix) as an `OrbitTrajectory` generator (Difficulty: Medium, Effort: Medium — `.ignore/Camera sampling/camera_viewpoint_sampling.md`, `include/nosp/Core.hpp`, `include/nosp/camera/CameraQuaternion.hpp`, `src/spatial/BatchDataCollector.cpp`, `src/camera/OrbitRig.cpp`, `src/camera/OrbitTrajectory.cpp`, `src/spatial/DatagenMain.cpp`, `src/spatial/DatasetProvenance.cpp`, `tools/training/nosp_schema.py`, `tests/camera/test_orbit_trajectory.cpp`) — plan: [`.ignore/implementation/plan_orbit_generator_reconciliation.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_orbit_generator_reconciliation.md) (Stage 1, Item 1) — mirror of `todo.md`
  - **Depends on:** `orbit-repulsion-relaxation`, `multi-distance-orbit-sampling`. **Blocks:** `orbit-target-fov-roll-sweeps` (its Stage 0 is this entry's Stage 2).
  - **Why (verified 2026-10-10):** six documented behaviours differ from the code (plan §1.1): auto-fit radius (docs: 1.5·R_bs; code: 1.15·R_bs/sin(fovy/2) ≈ 3.0·R_bs), seed formula (spec's `(N−1)` variant puts points exactly on the poles; code does not), relaxation kernel, pole threshold (0.999 vs 0.9995), quaternion (direction-only in the collector vs basis in `TrajectorySmoother`; `OrbitPose` has none), and `trajectory-mode` (absent; Model 2's `memorization-training` claims it used it but actually azimuth-sorted scattered Fibonacci views, `model2_learned_lut.py:236-238`).
  - [ ] `stage1-docs-reconciliation` (no code): decisions R1–R4 written into `camera_viewpoint_sampling.md` §7; §2.1/§2.2 snippets replaced; `architectural_solution.md` §3.1 annotated (poles on ±Y; `(i+0.5)/N ≡ (2i+1)/(2N)`); `plan_camera_orbit_generator.md` marked superseded.
    - [ ] tick in `todo.md` `camera-orbit-generator`: `bounding-sphere-fit`, `fibonacci-sphere-sampler`, `repulsion-relaxation-optimizer` (grid sub-bullet), `pole-safe-up-vector`, `orbit-tests` — each "as frozen by R1–R4"; leave the "log min NN" sub-bullet, `raylib-camera-builder`, `trajectory-mode` open and pointing here.
    - [ ] grep gate: `1 - 2i/(N-1)` and `0.98` appear only in history notes.
  - [ ] `stage2-one-quaternion`:
    - [ ] R5 convention written in `Core.hpp` beside `CameraPoseRecord` (camera→world, local `(+X, +Y, −Z)` → `(right, trueUp, forward)`, scalar-first, unit, `w ≥ 0`).
    - [ ] `QuatFromBasis` relocated to `include/nosp/camera/CameraQuaternion.hpp`; `MakePoseRecord` and `TrajectorySample::FromCamera/FromOrbitPose` call it (lint: one implementation).
    - [ ] test `basis_vs_legacy_relation`: on 1,000 relaxed directions (|el| < 85°) exactly one of `q_b = k_L⊗q_l`, `q_b = q_l⊗k_R`, `q_b = k_L⊗conj(q_l)⊗k_R` holds with a constant `k` within 1e-6; the relation is **measured and recorded**, not assumed.
    - [ ] test `quaternion_carries_roll` (the aliasing detector the sweep plan needs); golden test that `TrajectorySample::FromCamera` bytes are unchanged.
    - [ ] provenance v3 key `pose_quat_convention` (`direction_yaw_pitch` for all v1/v2 files, `basis` for new); `dataset_preprocessor` refuses to concatenate datasets of different conventions.
    - [ ] `ComputeSamplingStats` unique-direction overload + datagen telemetry + exit-3 rule (shared with `spacing-telemetry-per-run` above).
  - [ ] `stage3-trajectory-mode`:
    - [ ] `OrbitTrajectory::Generate` — great circle with inclination (closed, equal arc steps) and helix (monotone elevation across both hemispheres, `turns` revolutions); pure math, no RNG, no Raylib calls.
    - [ ] `nosp_datagen --path great_circle[:incl[:phase]] | helix[:turns[:band]]`; record order = path order; provenance `orbit_path_kind` + parameters.
    - [ ] `nosp_orbit_demo` key `P` cycles none → great circle → helix with a pre-reserved polyline.
    - [ ] tests: equal steps (incl ∈ {0, 30, 60, 90} × count ∈ {8, 64, 360}), helix monotone + span, pole-safe up along the path, bitwise determinism, and `path_is_not_a_sorted_scatter` (mean consecutive step of the great circle < 1/5 of the azimuth-sorted Fibonacci scatter's).
    - [ ] validity flag under `model2-learned-lut :: memorization-training` in `todo.md`: the memorised "trajectory" was an azimuth sort of scattered views; re-measure on a real ordered path once this exists (model work stays in `todo_models_ml.md`).
  - **Done when:** every row of plan §1.1 has one recorded decision and every named document agrees; one quaternion implementation, recorded per dataset; spacing telemetry enforced per run; `OrbitTrajectory` green; `pipeline_e2e` clause pending like every section-B entry.

- [ ] **orbit-target-fov-roll-sweeps**: Measure, one dimension at a time and on the real bunny, whether the camera target (always the bounds centre), field of view (always 45°, no `--fovy` flag exists) and roll (always 0) carry information for the split choice, the way the radius sweep did for distance — with known-answer invariances, CI-bounded verdicts, a framing fraction and a transfer-regret matrix, and a two-phase cost gate approved by the user before each launch (Difficulty: Medium, Effort: High — `src/camera/OrbitRig.cpp`, `src/spatial/BatchDataCollector.cpp`, `src/spatial/DatagenMain.cpp`, `src/spatial/DatasetProvenance.cpp`, `src/spatial/HeadroomAudit.cpp`, `src/tools/HeadroomAuditMain.cpp`, `tools/pipeline/camera_dim_sweep.py`, `tools/training/nosp_schema.py`) — plan: [`.ignore/implementation/plan_orbit_target_fov_roll_sweeps.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_orbit_target_fov_roll_sweeps.md) (Stage 1, Item 1) — mirror of `todo.md`
  - **Depends on:** `orbit-generator-reconciliation` Stage 2 (hard: without the basis quaternion a roll sweep writes identical features with different labels — aliasing, unlearnable by construction), `multi-distance-orbit-sampling`, `headroom-ceiling-precheck`. **Feeds:** `view-depth-shift-predictor` (which dimensions its dataset must contain).
  - **Logical pre-checks (plan §1.4), pinned as tests before any sweep row is read:**
    - [ ] `forward_target_scaling_is_noop`: `target = p + k(c − p)`, k ∈ {0.5, 1, 2, 4} → cost vectors byte-identical (only *pan* offsets are swept).
    - [ ] `roll_90_permutes_square_grid`: aspect 1.0, ρ ∈ {0, 90, 180, 270} → identical cost vectors; at 16:9, ρ = 90 ≠ ρ = 0 on ≥ 1 view (so roll is swept at both aspects, never pooled).
    - [ ] `roll_changes_quaternion_not_position`: fails by design until the basis quaternion lands.
    - [ ] FOV protocols P1 (fixed radius) and P2 (re-fit radius per fovy) are run and reported separately; φ recorded per configuration.
  - [ ] `stage1-contracts`: `OrbitParams::{rollDeg, targetOffsetFrac, targetBearingDeg}` (defaults bit-identical, golden test); `CollectorConfig::{rollDeg, targetOffsetFrac, targetBearingDeg, fitMode}`; `AuditConfig::{bootstrapSamples, bootstrapSeed}`; `GroupStats`, `TransferRegret`.
  - [ ] `stage2-core`:
    - [ ] camera construction: pan `t = c + δ·R_bs·(cos β·r + sin β·u)`, roll `u_ρ = cos ρ·u' + sin ρ·r'`; configurations with φ = 0 on > 5 % of directions refused, never clamped.
    - [ ] datagen flags `--fovy --aspect --roll-deg --target-offset --target-bearing-deg --fit-mode`, validated ranges.
    - [ ] provenance v3 (`fovy_protocol`, `orbit_roll_deg`, `orbit_target_offset_frac`, `orbit_target_bearing_deg`, `orbit_up_mode`, plus the keys shared with the other two entries), v1/v2 defaults, Python mirror pinned.
    - [ ] audit: `GroupBy` generalisation (`radius` bit-identical to today, `radius-decade`, `file`), bootstrap CI, framing fraction φ, transfer-regret matrix; Markdown + CSV.
    - [ ] `camera_dim_sweep.py`: emits exact commands, prints the time estimate from the measured 1× per-view time, exits 3 unless `--approved`.
  - [ ] `stage3-sweeps` (each phase needs the user's go):
    - [ ] Phase A, N = 250, 1× shell, 64×64 rays: FOV 12 configs (6 fovy × P1/P2), TARGET 25 (3 δ × 8 bearings + ref), ROLL 11 (8 at aspect 1.0 + 3 at 16:9) ≈ 12,000 views ≈ 10–15 min.
    - [ ] Phase B, N = 1000 + 0.4× and 4× shells, only for a dimension whose Phase A pooled information gain has CI lower bound ≥ 1 %.
    - [ ] reports `camera_dim_sweeps/{FOV,TARGET,ROLL}_SWEEP_REPORT.md` with one verdict per dimension: INFORMATION-BEARING (CI low ≥ 1 % and mean off-diagonal regret ≥ 0.5 %), HEADROOM-ONLY (headroom varies, regret < 0.5 %: the choice transfers), or NO EFFECT — at measured scope only, with a "proven / not proven" section.
  - **Prohibited:** synthetic scenes (the beam/plates meshes of `test_bunny_view_depth_headroom.cpp` are procedurally generated and excluded from learnability claims); pooling P1 with P2; pooling aspect 1.0 with 16:9; interpreting agreement % as information under 96.6 % near-ties.
  - **Done when:** the three dimensions are provenance-recorded camera parameters with bit-identical defaults; the audit gives CI-bounded verdicts, φ and regret for any grouping; three reports exist and the successor model entry cites them when choosing its dataset dimensions.
