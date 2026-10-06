# Implementation Plan: Multi-Distance Orbit Sampling (Fibonacci directions × many camera distances)

**Feature Name:** `multi-distance-orbit-sampling`
**Plan Status:** 🟡 Planned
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

## 4. Implementation Stages
1. `OrbitParams::{radiusMode, radiusScales, radiusMin, radiusMax, radiusSeed}` + generation (directions computed once and relaxed once, then replicated per shell / per drawn radius).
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

## 8. Done When
- The orbit generator, datagen, provenance, audit and training splits all handle many camera distances with every HTP row passing.
- The runtime encoder is proven to normalize like training.
- The canonical multi-distance bunny dataset and its per-distance audit exist and are the M1/M2 inputs.
