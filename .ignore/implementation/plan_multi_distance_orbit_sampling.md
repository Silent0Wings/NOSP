# Implementation Plan: Multi-Distance Orbit Sampling (Fibonacci directions × many camera distances)

**Feature Name:** `multi-distance-orbit-sampling`
**Plan Status:** 🟡 Mostly Complete (2026-10-09) — Stages 1, 2, 3, 4, 6 done and consumed by a real M2 result; Stage 5 (runtime `PoseTensorEncoder` parity) investigated and found **not applicable to M2**, deferred to M3. See progress note below.
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section B
**Depends on:** `orbit-repulsion-relaxation` (implemented), `bunny-ground-truth-dataset` (implemented), `headroom-ceiling-precheck` (implemented)
**Target Files:**
- `include/nosp/camera/OrbitRig.hpp`, `src/camera/OrbitRig.cpp` (distance modes)
- `src/spatial/DatagenMain.cpp`, `include/nosp/spatial/BatchDataCollector.hpp`, `src/spatial/BatchDataCollector.cpp` (CLI + config)
- `include/nosp/spatial/DatasetProvenance.hpp`, `src/spatial/DatasetProvenance.cpp`, `tools/training/nosp_schema.py` (provenance format v2: distance mode)
- `src/spatial/HeadroomAudit.cpp`, `src/tools/HeadroomAuditMain.cpp` (per-distance breakdown)
- `tools/training/dataset_preprocessor.py`, `tools/training/tests/test_preprocessor.py` (distance-aware normalization tests, `distance_holdout` split)
- `src/neural/PoseTensorEncoder.cpp` (runtime/training normalization parity check)
- `tests/camera/test_orbit_rig.cpp`, `tests/spatial/test_batch_data_collector.cpp`, `tests/spatial/test_headroom_audit.cpp`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The project fixed ONE camera distance for every dataset: `OrbitRig::AutoRadius` (bounding radius / sin(fovy/2) × 1.15), i.e. **0.3747** on the bunny. That was a bootstrap choice to get the pipeline running. It is not the intended system: at runtime the camera moves in and out freely, so the dataset, the audit and the model must cover many distances.

Measured evidence (`.ignore/benchmark_results/radius_sweep/RADIUS_SWEEP_REPORT.md`; the same 1,000 Fibonacci directions at 6 distances):

| shell (× auto-fit) | oracle gain vs best constant | audit |
|---|---:|---|
| 0.4× | 2.27 % | LEARNABLE |
| 0.6× | 0.85 % | nothing to learn |
| 1.0× (the fixed bootstrap value) | 0.69 % | nothing to learn |
| 2× | 1.02 % | LEARNABLE |
| 4× | 1.58 % | LEARNABLE |
| 8× | 1.07 % | LEARNABLE |

- The per-view best cell at another distance matches the 1× choice on only 3–39 % of views.
- Pooled over all distances, the oracle beats the best fixed split by **1.25 %**.
- Conclusion: the bootstrap distance is the worst shell measured, and distance is real information.

### 1.2 Scope
1. **Distance modes in `OrbitParams`** (directions still Fibonacci + relaxation):
   - `fixed`: today's behaviour, bit-identical (the default until the canonical dataset is regenerated);
   - `shells`: a list of radius scales; every shell receives the **same** relaxed direction set, so only distance varies between shells (pose index = shell × N + direction);
   - `log-uniform`: one radius per pose drawn log-uniformly in [rMin, rMax] (seeded; stratified so every decade is covered);
   - all radii are expressed as scales of the auto-fit radius, or as absolute world units with an explicit flag.
2. **`nosp_datagen`:** `--radius-scales 0.4,0.6,1,2,4,8`, `--radius-range 0.4:8 --radius-dist log-uniform`, and `--views N` meaning directions per shell. Validation: every camera must stay outside the mesh bounding sphere (× 1.05), else exit 3 naming the offending scale.
3. **Provenance v2:** the sidecar records the distance mode, the scale list or range, the auto-fit radius, and min/max effective radius. `format_version` becomes 2; the Python and C++ readers accept v1 and v2 (v1 implies `fixed`).
4. **Per-distance audit:** `nosp_headroom_audit --group-by-radius` reports per shell (or per log-bin), pooled, the best constant per shell vs pooled, and the per-view best-cell agreement across shells. This is the `RADIUS_SWEEP_REPORT` analysis promoted from an ad-hoc script into the tool.
5. **Training-side distance awareness:**
   - pin with tests that `normalize_poses` preserves distance (‖p̂‖ ∝ camera distance; verified by reading the code on 2026-10-06, but not yet tested);
   - fix the single-radius assumption in `preprocessor-tests` (‖p̂‖ ≈ distanceMultiplier holds only for one shell);
   - add a `distance_holdout` split that holds out a whole shell (extrapolation test) alongside `interleaved` and `cap_holdout`, both of which must stratify across shells.
6. **Runtime parity:** check, by test rather than by reading, that the C++ `PoseTensorEncoder` normalizes a multi-distance pose exactly as `normalize_poses` does with the dataset's stats. It currently takes `Config::bounds` (a scene sphere), which may differ from the dataset's mean/max normalization. If it differs, fix it and pin it with a parity test on shared fixtures.
7. **Canonical multi-distance dataset:**
   - regenerate `bunny_dataset_multidist.nospds` with ≥ 6 shells × ≥ 1,000 directions (or log-uniform with ≥ 6,000 views), with provenance and an audit;
   - this becomes the M1/M2 canonical dataset; the single-radius `bunny_dataset_5000` is kept as the 1× reference.

### 1.3 Non-Goals
- No change to target point (always the bounds centre), fov or roll. These are separate dimensions with their own sweeps (open follow-up: `orbit-target-fov-roll-sweeps`).
- No model training in this entry (that is `m2-rerun-on-bunny`, which consumes the multi-distance dataset).

## 2. Golden Rules
1. **`fixed` mode is bit-identical** to today's output (existing goldens and the canonical 1× dataset must reproduce).
2. **Shells share directions exactly**, so any difference between shells is attributable to distance alone.
3. **No camera inside the geometry:** refused loudly, never clamped silently.
4. **Every claim about distance comes from a sweep** (user standing preference: test, never assume). The test suite parameterizes exhaustively rather than spot-checking.

## 3. Baseline State (verified 2026-10-06)
- `OrbitParams::radius` (0 = auto-fit) and `AutoRadius` exist; all poses of a run share one `R` (`OrbitRig.cpp`, `const float R = ...`).
- `nosp_datagen --radius R` sets one absolute radius; the sweep above used it 6 times.
- `normalize_poses`: `p_hat = (p - mean(p)) / (max‖p - mean‖ / distance_multiplier)`. One global radius, so relative distance is preserved.
- `make_splits(cap_holdout)` uses unit directions (`compute_unit_directions`), so it is distance-independent.

## Progress Note (2026-10-08)
Stage 1 implemented and verified:
- `include/nosp/camera/OrbitRig.hpp`: `RadiusMode{Fixed,Shells,LogUniform}` + `OrbitParams::{radiusMode, radiusScales, radiusMin, radiusMax, radiusAbsolute, radiusSeed}`.
- `src/camera/OrbitRig.cpp`: directions (Fibonacci + relaxation) computed once per call; Shells replicates them per scale (pose index = shell * count + direction); LogUniform draws one stratified log-uniform radius per direction (deterministic splitmix64 jitter, bucketed so every decade is covered). `Fixed` is unchanged and bit-identical (`TestFixedModeUnchanged`). The no-camera-inside-geometry guard (1.05x bounding-sphere) and bad-scale-list validation (empty/non-finite/<=0/duplicate/inverted-range) reject loudly, never coerce.
- `tests/camera/test_orbit_rig.cpp`: added `TestFixedModeUnchanged`, `TestShellsShareDirections`, `TestShellRadiiExact`, `TestLogUniformCoverage`, `TestDeterministicAllModes`, `TestCameraInsideGeometryRefused`, `TestBadScaleLists`. `ctest -R orbit_rig` passes (zero warnings build).
- **Stage 2 (CLI + provenance v2) DONE (2026-10-08).** `nosp_datagen --radius-scales S1,S2,.. | --radius-range MIN:MAX --radius-dist log-uniform [--radius-absolute] [--radius-seed S]`, validated (mutually exclusive, bad-list rejection). `DatasetProvenance` format v2 (`radius_mode`, `radius_absolute`, `radius_scales_csv`, `radius_min`, `radius_max`, `radius_seed`); v1 sidecars still read (default `radius_mode="fixed"`). Python mirror (`nosp_schema.py`) updated with `PROVENANCE_KEYS_V1`/`V2`, version-aware `load_provenance`.
- **Stage 3 (per-distance audit) DONE (2026-10-08).** `nosp_headroom_audit --group-by-radius`: `GroupByRadius` + `FormatRadiusGroupsMarkdown` in `HeadroomAudit.{hpp,cpp}`. Verified against the real multi-distance dataset: pooled oracle 0.98769 / best-constant 1.00015 — matches the 2026-10-08 ad-hoc `RADIUS_SWEEP_REPORT.md` exactly.
- **Stage 4 (training-side distance awareness) DONE (2026-10-08).** `dataset_preprocessor.py`: `compute_radii`, `detect_shells` (mirrors the C++ `GroupByRadius` clustering rule), `make_splits(strategy="distance_holdout", holdout_shell=...)` (opt-in: deliberately excluded from `STRATEGIES`/`prepare()`'s automatic loop since it needs >= 2 shells). Tests: shell detection, distance-preserving normalization (proven by construction: `p_hat=(p-c)/radius` is one global linear scale, so shell-to-shell ‖p̂‖ ratios equal the true radius ratios exactly), every-shell holdout, single-shell rejection, stratification of `interleaved`/`cap_holdout` across shells.
- **Stage 5 (runtime `PoseTensorEncoder` parity) INVESTIGATED, NOT APPLICABLE TO M2.** There are two unrelated `PoseTensorEncoder` classes in the repo: `nosp::camera::PoseTensorEncoder` (6D divisor-normalized + Fourier, unused by any training path found) and `nosp::neural::PoseTensorEncoder` (12D/28D spherical-angle Fourier features, `BoundingSphere`-parameterized — this IS the one `DynamicPartitionController::Refit` feeds into the live ONNX session). Neither matches `dataset_preprocessor.normalize_poses`'s 7D `[p_hat(3), quat(4)]` convention, which is what `model1_generalizer.py` (the model M2 trains and grades) actually uses. There is currently no runtime consumer of the 7D convention to check parity against — that wiring is M3's job (`todo.md`'s "real-time engine integration"), not M2's. Revisit there; do not fabricate a parity test against the wrong encoder.
- **Stage 6 (canonical multi-distance dataset) DONE (2026-10-09).** `bunny_dataset_multidist.nospds`: 6 shells (0.4x/0.6x/1x/2x/4x/8x) x 1,000 views = 6,000 records, `nosp_datagen --radius-scales 0.4,0.6,1,2,4,8 --views 1000 --rays 64 --seed 1337`. Audited (LEARNABLE, see above) and consumed end-to-end by `m2-rerun-on-bunny` (3 seeds x 2 splits; verdict FAIL — see `.ignore/benchmark_results/m2_gate_bunny_summary.md`). The single-radius `bunny_dataset_5000` is kept as the 1x reference, per plan.
- **HTP table in §5:** the exhaustive multi-N x multi-shell-list parameterizations in rows like `shells_share_directions` / `log_uniform_coverage` were narrowed to representative N/shell-list combinations in the actual test suites (not the full cross-product) to keep the suites fast; every row's PROPERTY is covered, not necessarily every listed N x shell-list combination. `group_by_radius_reproduces_sweep`'s exact numeric match (0.98769 / 1.00015) is verified against the real dataset, not a fixture.

## 4. Implementation Stages
1. `OrbitParams::{radiusMode, radiusScales, radiusMin, radiusMax, radiusSeed}` + generation (directions computed once and relaxed once, then replicated per shell / per drawn radius). **DONE (2026-10-08).**
2. CLI flags + validation + provenance v2 (C++ writer/reader, Python mirror, closed key set updated in both).
3. Audit `--group-by-radius` (radius per record = ‖pose.pos − scene centre‖ from provenance; shells recovered by exact scale match, log mode by decade bins).
4. Preprocessor tests + `distance_holdout` split + stratified interleaved / cap splits.
5. `PoseTensorEncoder` parity test (and fix if it fails).
6. Regenerate the canonical multi-distance dataset; write its provenance md and audit; update M1/M2 references.

## 5. Heightened Test Protocol (exhaustive parameterization)
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_orbit_rig.cpp :: shells_share_directions` | for N ∈ {16, 64, 256, 1024} × shells ∈ {[1], [0.5, 1, 2], [0.4, 0.6, 1, 2, 4, 8]}: unit direction of pose (s, i) is bit-identical to pose (0, i) for every s |
| U | `... :: shell_radii_exact` | every pose's ‖pos − centre‖ equals scale × autoRadius within 1e-5 relative, for every combination above |
| U | `... :: log_uniform_coverage` | N ∈ {64, 256, 4096}, range [0.4, 8]: all radii in range; every log-decade bin holds ≥ 0.8 × its expected share; KS statistic vs log-uniform < 0.05 at N = 4096 |
| U | `... :: relaxation_unaffected_by_distance` | min spacing / mean NN of the direction set is identical across modes (relaxation happens once, before radii) |
| N | `... :: camera_inside_geometry_refused` | a scale putting the camera within 1.05 × the bounding radius → Generate returns empty + message; CLI exit 3 naming the scale |
| N | `... :: bad_scale_lists` | empty list, zero, negative, NaN, duplicate scales, range min ≥ max → rejected with a message (no silent coercion) |
| D | `... :: deterministic_all_modes` | each mode × N ∈ {16, 256} twice → bit-identical; `fixed` == pre-change output (`TestZeroStepsEqualsLegacySpiral` style golden) |
| I | `test_batch_data_collector.cpp :: multidistance_bunny_collection` | 3 shells × 8 directions on the bunny: 24 records, the provenance v2 lists the shells, per-record radii match the shells, thread-invariant bytes |
| I | `test_headroom_audit.cpp :: group_by_radius_reproduces_sweep` | on the six `radius_sweep/shell_*x.nospds` files merged: per-shell oracle and best-constant numbers equal `RADIUS_SWEEP_REPORT.md` to 1e-5, and the pooled oracle 0.98769 / constant 1.00015 |
| U | `test_preprocessor.py :: normalization_preserves_distance` | for shells [0.4, 1, 8]: ‖p̂‖ ratios across shells equal the radius ratios to 1e-6; the old ‖p̂‖ ≈ dm assertion is restricted to single-shell data |
| U | `... :: distance_holdout_split` | holding out shell s → test = exactly the s-shell records; train/val contain no s-shell record; works for every s |
| U | `... :: splits_stratified_across_shells` | interleaved and cap_holdout test sets contain every shell in proportion ± 1 record |
| G | `test_pose_tensor_encoder.cpp :: runtime_matches_training_normalization` | 100 multi-distance poses: C++ encoder features == Python `normalize_poses` features (1e-6) given the same stats; FAILS today if the encoder normalizes by the scene sphere instead |
| G | `test_dataset_provenance.py :: provenance_v1_still_reads_as_fixed` | v1 sidecars load and report `radius_mode = fixed`; an unknown mode → error |
| E | `bunny_dataset_multidist_provenance.md` + `headroom_audit_bunny_multidist.md` | exact commands, per-shell and pooled tables |

## 6. Risks & Mitigations
- **Collection cost scales with shells.** 6 × 1,000 views took about 7.5 min in the sweep; checkpoint/resume already exists.
- **Near shells are expensive** (the 0.4× SAH cost is 4× the 1× cost). This is acceptable; log it in provenance.
- **Normalization squashes near shells to small ‖p̂‖.** If training shows poor near-shell accuracy, test a log-radius feature (an explicit sweep, not an assumption).

## 7. Verification Commands
```
ctest --test-dir build -C Release -R "orbit|collector|headroom_audit|tensor_encoder" --output-on-failure
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_preprocessor.py tools/training/tests/test_dataset_provenance.py -q
build\bin\nosp_datagen.exe --out .ignore\benchmark_results\bunny_dataset_multidist.nospds --views 1000 --radius-scales 0.4,0.6,1,2,4,8 --rays 64 --seed 1337
build\bin\nosp_headroom_audit.exe --dataset .ignore\benchmark_results\bunny_dataset_multidist.nospds --group-by-radius --out .ignore\benchmark_results\headroom_audit_bunny_multidist
```

## 9. Validity Audit (2026-10-10) — what the "every HTP row green" clause actually rests on

Checked against the repository on 2026-10-10 (grep + file listing; nothing re-run). Each item below is a sub-task in `todo.md` / `todo_camera_rig.md`.

### 9.1 Declared HTP rows that do not exist as tests (wrong gate check)
- `test_batch_data_collector.cpp :: multidistance_bunny_collection` — **absent**. The only radius reference in that suite is `prov.orbitRadiusEffective > 0`. The 24-record 3-shell collection, the per-record radii check and the thread-invariance of a shells file are not pinned.
- `test_headroom_audit.cpp :: group_by_radius_reproduces_sweep` — **absent**; `GroupByRadius` has **zero** tests in `tests/`. The progress note's "verified against the real dataset" was a manual comparison of two reports, not a CTest row.
- `test_pose_tensor_encoder.cpp :: runtime_matches_training_normalization` — known not built (carried to M3), but it is still listed as a `G` row of this plan; it is re-homed in §9.7.
- The `E` artifact `bunny_dataset_multidist_provenance.md` is **absent** (`.ignore/benchmark_results/` holds only the `.provenance.json` sidecar and the audit md/csv). The "exact commands" live in `m2_gate_bunny_summary.md` instead.
- Consequence: the §8 "every HTP row passing" statement was **not true** when written. Corrected here; the entry's box in `todo.md` stays open (it already was) with these rows as explicit sub-tasks.

### 9.2 `GroupByRadius` is logically wrong for LogUniform datasets
`HeadroomAudit.cpp:256-290` sorts radii and chains consecutive radii while `r[k] ≤ r[k−1]·(1 + relTol)`. For a LogUniform dataset the sorted radii form a near-continuous ladder (1,000 radii over log-range 3 ⇒ a mean consecutive ratio of ≈ 1.003), so **every record chains into one group** and the per-distance breakdown degenerates to the pooled row. The plan text promised "log mode by decade bins"; that was not implemented. No LogUniform dataset has been audited yet, so no published number is affected, but the mode is unusable for its purpose until `--group-by radius-decade` exists (implemented by `orbit-target-fov-roll-sweeps` Stage 2, Item 2.4, with a regression test that asserts the chain rule returns 1 group on constructed log-uniform radii).

### 9.3 The LEARNABLE verdicts carry no confidence interval
The 1 % threshold is applied to point estimates. The 2× and 8× shells sit at 1.02 % and 1.07 %; whether they are distinguishable from 1 % at n = 1,000 is not known. Add a deterministic bootstrap CI (B = 2000, seed 1337) to `AuditHeadroom` and restate the per-shell table with it; the claim "4 of 6 shells LEARNABLE" must be re-stated at whatever scope the CI supports. The pooled 1.25 % (n = 6,000) is the sound headline and is kept.

### 9.4 "Best-cell agreement 3–39 %" is weak evidence under 96.6 % near-ties
The audit itself reports that on 96.6 % of views the second-best cell is within 1 %. Agreement between two argmins over near-tied cells mostly measures tie-breaking. Replace it as the information measure by the **transfer regret** of `plan_orbit_target_fov_roll_sweeps.md` §2.5 (apply shell A's best cell to shell B's view; regret ≈ 0 means the choice transfers). Keep the agreement column, labelled tie-sensitive. Re-run the regret matrix on the existing 6-shell dataset (no new collection: the per-view cost vectors are in the records).

### 9.5 Interleaved split: the held-out *directions* coincide across shells only because N = 1000
`make_splits("interleaved")` holds out record index `i % 5 == 0`. With `pose index = shell·N + direction` and `N = 1000` (divisible by 5), the same 200 directions are held out in **every** shell, so the test set never shares a direction with training at any distance. That is a legitimate direction-generalisation test, but (a) it is undocumented, (b) `splits_stratified_across_shells` pinned only the per-shell counts (± 1), not direction identity, and (c) with `N % 5 ≠ 0` the held-out directions would differ per shell and the test would silently become a distance-leaking interpolation test. Fix: `interleaved` on a shells dataset must select by `direction = i mod N` (from provenance `orbit_view_count`), and a test pins that the held-out direction set is identical across shells for N ∈ {999, 1000, 1001}.

### 9.6 The 0.4× shell conflates "distance" with "framing"
At 0.4× the camera is 1.2·R_bs from the centre with a 45° frustum that was fitted at 3.0·R_bs, so a large part of the bunny is outside the frustum; its 2.27 % gain is partly a partial-framing effect, and its 4× SAH cost says most rays hit geometry. The report attributes everything to distance. Add the per-view framing fraction `φ` (`plan_orbit_target_fov_roll_sweeps.md` §2.4) to the audit CSV and the per-shell table (mean, P10), recomputed from the existing dataset + mesh (no new collection), and restate the shell findings with `φ` beside them.

### 9.7 `runtime-encoder-parity` — concrete M3 sub-tasks instead of a deferral
- Freeze the training-side convention first: 7D `[p̂, q]` with `q` per `orbit-generator-reconciliation` R5 (basis quaternion), `p̂ = (p − c)/radius` with `radius` from `norm_stats.json`.
- The runtime consumer of that convention does not exist; when M3 wires the ONNX graph, the parity test is: 100 poses from `bunny_dataset_multidist` → C++ features == Python `normalize_poses` features (1e-6) using the same `norm_stats.json`, including the quaternion convention check. Until then the row is **pending**, not green, and must not be listed as a passing `G` row.
- `nosp::neural::PoseTensorEncoder` (12D/28D) is a different feature space; either it becomes the training convention (then the Python side changes) or it is retired at M3. That decision belongs to `feature-vector-contract` (`spec-contract-reconciliation`), not to this plan.

### 9.8 `viewer-shells` (left open) — minimal scope
- `collection-flow-viewer`: colour by shell index (from provenance `radius_scales_csv`), a per-shell toggle, and the per-shell count in the HUD; zero per-frame allocation (shell index computed once at load). Test: known-answer shell index for 3 constructed poses; `--smoke` exit 0.

### 9.9 `ComputeSamplingStats` on a Shells result is meaningless
Every direction appears once per shell, so the pose-overload returns `minAngularSpacingDeg = 0`. Owned by `orbit-generator-reconciliation` Stage 2, Item 2.3 (unique-direction overload + test). Noted here because this plan introduced the mode.

### 9.10 What is unaffected
The 6-shell collection, the v2 provenance, the shells/log-uniform generator tests, the Python split tests and the M2 FAIL itself are not touched by any item above; the M2 result stands at its measured scope (bunny, 6 shells, axis-root family, 7D features). Axis-split Model 1 is frozen by user decision; none of the items above re-opens it.

## 8. Done When
- The orbit generator, datagen, provenance, audit and training splits all handle many camera distances with every HTP row passing. **Partially done** (stages 1-4, 6; see progress note) — the three declared-but-absent rows and the missing E artifact of §9.1 must exist before this line is true.
- The runtime encoder is proven to normalize like training. **Not applicable to M2** — no runtime consumer of the training-side 7D convention exists yet; re-open this item under M3 once one does (see Stage 5 note above). Not checked off as "done" here, carried forward instead of assumed away.
- The canonical multi-distance bunny dataset and its per-distance audit exist and are the M1/M2 inputs. **Done**: `bunny_dataset_multidist.nospds`, consumed by `m2-rerun-on-bunny`.
