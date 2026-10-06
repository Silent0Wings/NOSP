# Implementation Plan: Ground-Truth Dataset Collected on the Real Stanford Bunny

**Feature Name:** `bunny-ground-truth-dataset`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → section *Real-Data Pipeline Runners & Architectural Remediation (2026-10-06 investigation)*, entry A1
**Owns:** the reopened **M1 — Ground-truth dataset** gate
**Supersedes:** `datagen-scene-reproducibility` (its Done-when is a strict subset of this plan's)
**Target Files:**
- `src/spatial/DatagenMain.cpp` (CLI: `--mesh`, `--allow-synthetic` removal, provenance sidecar)
- `src/spatial/BatchDataCollector.cpp`, `include/nosp/spatial/BatchDataCollector.hpp` (accept a `MeshFingerprint` in `DatasetGenConfig`; write sidecar on finalize)
- `include/nosp/spatial/DatasetProvenance.hpp`, `src/spatial/DatasetProvenance.cpp` (new: JSON sidecar writer/reader)
- `tools/training/nosp_schema.py` (sidecar reader + mesh-hash validation)
- `tests/spatial/test_batch_data_collector.cpp`, `tests/spatial/test_dataset_provenance.cpp` (new), `tools/training/tests/test_dataset_provenance.py` (new)
- `CMakeLists.txt` (register new tests)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The M1 gate in `todo.md` reads "≥ 5,000 `(pose, cost-vector, best-split)` records **for the Stanford Bunny**". The canonical dataset `.ignore/benchmark_results/m1_dataset_5000.nospds` (CRC `0xA184FB77`) was produced by `nosp_datagen`, whose `main()` hard-codes `BatchDataCollector::GenerateSyntheticScene(cfg.seed, 600)` (`src/spatial/DatagenMain.cpp:223-224`): 600 small triangles in two clusters at x = ±1.5 (`src/spatial/BatchDataCollector.cpp:149-164`). The bunny is never loaded by the collector.

Consequences already measured:
- `bestT` clusters at ≈ 0.22, which is the left edge of the empty inter-cluster gap. Every X split inside the gap yields the same partition, so a constant split ties the oracle and SAH already finds the gap (oracle headroom 0.28% / 0.005%).
- The M2 failure therefore says nothing about the bunny, which is the mesh the design intent names as the target (`design_intent.md` §3).
- Nothing in the dataset file records which mesh it came from, so this went unnoticed through M1 and M2.

### 1.2 Scope
- `nosp_datagen --mesh <path>` loads any OBJ via `nosp::render::LoadObjMesh` (`include/nosp/render/MeshAsset.hpp:119`); default is the canonical bunny via `LoadBunnyMesh()` (`MeshAsset.hpp:143`).
- Verify the bunny's SHA-256 against `kBunnyAssetSha256` (`MeshAsset.hpp:42`) when the default path is used; fail with exit 2 on mismatch.
- Remove the synthetic scene from the CLI entirely. `GenerateSyntheticScene` stays as a library function for unit tests only, and `placeholder-elimination-guard` enforces that.
- Write a `PATH.provenance.json` sidecar beside every `.nospds`: mesh path, mesh SHA-256, vertex/triangle counts, AABB, bounding radius, every `DatasetGenConfig` field (effective values after auto-fit), `EvaluatorConfig` (ct, ci, stepCount, viewDepthSteps, minTriangleRatio, rayGridResolution), orbit radius actually used, git commit SHA (if available, else `"unknown"`), schema version, payload CRC.
- Regenerate the canonical 5,000-view dataset on the bunny and record its provenance.

### 1.3 Non-Goals
- No change to the frozen 64-byte `DatasetHeader` (`include/nosp/spatial/DatasetSchema.hpp:37-53`). Provenance lives in the sidecar.
- No mesh normalization change in the collector: the orbit already auto-fits the radius to bounds (`OrbitRig::AutoRadius`), and the bunny's small scale (R ≈ 0.1247) is handled by scale-aware epsilons where they already exist. If a scale defect appears, open a separate entry, and do not normalize silently.
- No multi-mesh datasets (that is `cross-mesh-generalization`).

## 2. Golden Rules
1. **No silent substitution.** If the mesh cannot be loaded or its hash mismatches, the CLI exits 2 with a message naming the path and the expected hash. It never falls back to any other geometry.
2. **The dataset must identify its geometry.** A `.nospds` without a sidecar is treated as unprovenanced, and downstream stages (`dataset-fingerprint-chain`) refuse it.
3. **Effective values, not arguments.** The sidecar records the post-auto-fit radius and the actual triangle count loaded.
4. **Determinism is preserved.** The same mesh bytes, config and seed must give a byte-identical `.nospds` and sidecar (excluding a single `generated_utc` field that is excluded from the sidecar's own content hash).

## 3. Baseline State (verified 2026-10-06)
- `DatagenMain.cpp:155-204`: `--check-mesh` already loads the bunny headless via `ResolveBunnyAssetPath` + `LoadObjMesh` and prints counts and bounds. The loading path exists and is proven; it is just not used for collection.
- `DatagenMain.cpp:220-226`: collection uses the synthetic scene.
- `BatchDataCollector::Collect(config, scene, progress)` takes `std::span<const Triangle>`, so it is geometry-agnostic. Only the CLI needs to change for the scene source.
- `MeshData::triangles` is already a `std::vector<spatial::Triangle>`-compatible soup (`ExtractTriangles`, `MeshAsset.hpp:201`).
- `tests/spatial/test_bunny_view_depth_headroom.cpp:536,704` already load the bunny in CTest, which proves that the asset is reachable from the test working directory.
- Collection cost: the bunny has 4,968 triangles vs 600, so expect roughly 8–10× per-view time. At 64×64 rays × (153 + 19) forced builds, budget the 5,000-view run as a background job and record wall time in provenance.

## 4. Implementation Stages
**Stage 1: provenance type**
1. Add `DatasetProvenance` (struct + `WriteJson(path)` + `ReadJson(path)`), hand-written JSON with no new dependency, field order fixed, floats printed with `%.9g`.
2. Add `ComputeFileSha256(path)` (reuse an existing SHA-256 if one exists in the tree; grep `Sha256` first; otherwise add a small self-contained implementation with the FIPS 180-4 test vectors as unit tests).

**Stage 2: CLI**
3. `--mesh PATH` (optional). Absent → `LoadBunnyMesh()` + SHA check against `kBunnyAssetSha256`. Present → `LoadObjMesh(PATH)`, and record its hash (no expected hash).
4. Delete the `GenerateSyntheticScene(cfg.seed, 600)` call. There is deliberately no `--synthetic` flag.
5. Print the effective provenance block to stderr as well as writing the sidecar.

**Stage 3: collector finalize**
6. `Collect` writes the sidecar at final close, after `PatchHeader` and before returning ok. On `--resume`, the existing sidecar must match the current mesh hash and config, or resume fails ("resume: mesh or config differs from checkpointed run").

**Stage 4: Python mirror**
7. `nosp_schema.load_nosp_dataset(path, require_provenance=True)` reads the sidecar, checks `payload_crc32` equals the header CRC, and exposes `provenance.mesh_sha256`. `require_provenance=False` exists only for legacy forensics and logs a warning.

**Stage 5: regeneration**
8. Run `nosp_datagen --out .ignore/benchmark_results/bunny_dataset_5000.nospds --views 5000 --rays 64 --steps 50 --seed 1337` (a new name, so the synthetic file is kept for forensics, not overwritten). Write `bunny_dataset_5000_provenance.md` with the command, wall time, header dump, label statistics (`bestAxis` histogram, `bestT` histogram, headroom distribution, nearTie fraction, view-depth label stats).
9. Mark the synthetic `m1_dataset_5000.nospds` as **non-canonical** in its provenance md (append a dated note; do not rewrite history).

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_dataset_provenance.cpp :: sha256_fips_vectors` | `""`, `"abc"`, and the 448-bit vector hash to the FIPS 180-4 digests |
| U | `test_dataset_provenance.cpp :: json_roundtrip` | Write→Read gives field-wise equality, including floats bit-exact via `%.9g` |
| I | `test_batch_data_collector.cpp :: bunny_small_collection` | 32 views, 16×16 rays on the bunny: ok, 32 records, sidecar exists, `triangle_count == kBunnyTriangleCount`, `mesh_sha256 == kBunnyAssetSha256` |
| I | `tools/training/tests/test_dataset_provenance.py :: loader_reads_sidecar` | the Python loader returns the provenance and its CRC equals the header CRC |
| N | `test_batch_data_collector.cpp :: datagen_missing_mesh_exits_2` | run the CLI with `--mesh does/not/exist.obj` → exit code 2, stderr contains the path, **no `.nospds` created** |
| N | `... :: datagen_tampered_bunny_rejected` | copy the bunny to a temp dir with 1 byte flipped, point the default resolver there → exit 2, message names the expected hash |
| N | `test_dataset_provenance.py :: loader_rejects_missing_sidecar` | `require_provenance=True` + no sidecar → raises `ValueError` |
| N | `... :: loader_rejects_crc_mismatch` | sidecar CRC ≠ header CRC → raises |
| N | `test_batch_data_collector.cpp :: resume_rejects_different_mesh` | checkpoint written with mesh A, resume with mesh B → ok == false, message names "mesh" |
| D | `... :: bunny_thread_invariance` | 1 thread vs hardware threads → identical CRC and identical sidecar minus `generated_utc` |
| D | `... :: bunny_rerun_identical` | two runs, same args → byte-identical `.nospds` |
| G | `... :: cli_has_no_synthetic_path` | static check: `DatagenMain.cpp` contains no `GenerateSyntheticScene` (shared with `placeholder-elimination-guard`) |
| G | `test_dataset_provenance.py :: canonical_dataset_is_bunny` | if `bunny_dataset_5000.nospds` exists: provenance `mesh_sha256 == kBunnyAssetSha256` and `record_count == 5000`; absent → skip; present but wrong → **fail** |
| V | `nosp_datagen --check-mesh` | still exits 0 and prints 4968 triangles (folds in `datagen-check-mesh-regression-gate`) |
| E | `.ignore/benchmark_results/bunny_dataset_5000_provenance.md` | contains the exact command, wall time, header dump, label statistics |

## 6. Risks & Mitigations
- **Runtime of 5,000 bunny views.** Mitigation: `--threads 0`, checkpointing already exists; run in the background; the e2e suite uses 32 views.
- **Label degeneracy on a small mesh.** Many offsets near t = 0/1 will be `+inf` (5% guard). That is expected and correct; report the `+inf` fraction per axis in the provenance md.
- **Existing tests that assume a 600-triangle scene.** Tests call `GenerateSyntheticScene` directly, so they are unaffected by the CLI change. Grep tests for `nosp_datagen` invocations that assumed the synthetic scene and update their expectations.

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_datagen nosp_collector_tests
ctest --test-dir build -C Release -R "collector|provenance" --output-on-failure
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_dataset_provenance.py -q
build\bin\nosp_datagen.exe --out .ignore\benchmark_results\bunny_dataset_5000.nospds --views 5000 --rays 64 --steps 50 --seed 1337
```

## 8. Done When
- `nosp_datagen` cannot produce a dataset from anything but a real mesh file, and records which one.
- `bunny_dataset_5000.nospds` + sidecar + provenance md exist, and every HTP row above passes.
- The M1 gate row in `todo.md` and the milestone block in `goal_execution_tracker.md` cite this artifact.
