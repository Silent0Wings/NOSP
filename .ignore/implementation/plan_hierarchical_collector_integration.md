# Implementation Plan: Hierarchical Collector Integration (`NOSPHIE` sidecar from `nosp_datagen`)

**Feature Name:** `hierarchical-collector-integration`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/spatial/BatchDataCollector.hpp` (`DatasetGenConfig::hierarchical`, `hierMaxDepth`; `CollectStats::hierNodesWritten`, `hierCrc32`)
- `src/spatial/BatchDataCollector.cpp` (worker labelling, ordered hier journal, checkpoint/resume, finalize)
- `src/spatial/DatagenMain.cpp` (`--hier`, `--hier-max-depth`)
- `include/nosp/spatial/HierarchicalDatasetExporter.hpp`, `src/spatial/HierarchicalDatasetExporter.cpp` (journal read/write helpers; `Write` untouched)
- `tests/spatial/test_batch_data_collector.cpp` (CTest `batch_data_collector`: wiring, root parity, determinism, resume)
- `tools/training/nosp_hier_schema.py` consumer check (read-only use; no schema change)
- `.ignore/benchmark_results/bunny_hier_dataset_provenance.md` (new: the full-orbit bunny evidence)
**Architectural References:**
- Backlog entry: `hierarchical-collector-integration` — `.ignore/todo/todo.md` line 726, mirror `.ignore/todo/todo_spatial_splitting.md`
- Producer contract: `include/nosp/spatial/HierarchicalLabeler.hpp` (`LabelViewpointWithCachedRays`, determinism contract, depth family forced off, `N_Δ ≤ 64`, footprint clamp)
- Format contract: `include/nosp/spatial/HierarchicalDatasetExporter.hpp` (`NOSPHIE` v1: 64-byte header | 52-byte views | 684-byte nodes; `payloadCrc32`; validate-before-open `Write`)
- Flat pipeline contract this must mirror: `.ignore/implementation/plan_batch_data_collector.md` §4.1–§4.4 (atomic claim, ordered writer, `PATH.ckpt`, provenance), `include/nosp/spatial/DatasetProvenance.hpp` (`SameCollectionRun`)
- RESOLVED spec: `.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md`; design intent: `.ignore/design_intent.md` §1.2 ("one slice per viewpoint, by measurement")
- Fake-data rule for the evidence: `playground/PLAYGROUND_RULES.md` rule 9

---

## 1. Problem Statement & Scope

### 1.1 Problem
`hierarchical-split-recursion` shipped `HierarchicalLabeler::LabelViewpoint[WithCachedRays]` and the `NOSPHIE` exporter, and `hierarchical-dataset-python-reader` shipped the numpy mirror, but no tool emits hierarchical records for a whole orbit. `recursive-node-wise-predictor` trained on trees produced by hand-driving the API. The "depth-2 labels exist for the full orbit" Done-when of the recursion entry was deferred here and is still unmet.

### 1.2 Goals
- `nosp_datagen --hier` writes `PATH.hier` next to `PATH.nospds`, one tree per view, from the **same** cached ray grid, camera and evaluator configuration the flat record was scored with.
- `--resume` and checkpointing cover the sidecar with the same guarantees the flat file has (trim uncheckpointed tail, CRC-validated continuation, provenance match).
- Byte-identical `.hier` for the same (mesh, config, seed) regardless of thread count **and** regardless of where a run was interrupted and resumed.
- A root-parity cross-check between the tree and the flat record, enforced, not assumed.

### 1.3 Non-Goals
- No change to the flat `.nospds` byte stream when `--hier` is off (default): every existing dataset and its provenance remain bit-identical.
- No change to `NOSPHIE` v1 or `kDatasetSchemaVersion = 2`; no per-node depth-family label (the labeler forces `viewDepthSteps = 0` by design).
- No zero-allocation guarantee on the hier path: the labeler allocates per node (offline tool); the flat per-view zero-alloc pattern is kept for the flat path only.
- No training-side consumer changes beyond proving `nosp_hier_schema.load_hier_dataset` reads the output.

## 2. Architectural Principles & Golden Rules
- **Same inputs, same measurement:** the tree is scored on the rays, camera and `EvaluatorConfig` (`ct`, `ci`, `stepCount = 50`, `minTriangleRatio`, `rayGrid`) of the flat record. Any divergence is a defect, and Stage 3's root-parity gate exists to catch it.
- **Order is the determinism contract:** workers claim views atomically; only the writer thread serializes, strictly by ascending `viewId`, exactly as the flat writer does.
- **Resume is journal-based, not recompute-based:** labelling a view at depth 3 costs up to 7 node evaluations, so re-labelling checkpointed views on resume is not acceptable; the sidecar needs its own CRC-checkpointed journal.
- **One serializer:** the final `.hier` is produced by the existing `HierarchicalDatasetFile::Write` over the full view list, so the on-disk bytes are the writer's bytes by construction and the Python reader needs no change.
- **Opt-in:** `--hier` default off keeps the flat pipeline unchanged; a wiring defect in the hier path can never corrupt a flat dataset.
- **Evidence is real geometry:** the collector's `GenerateSyntheticScene` is for the CTest wiring run only; the Done-when evidence is a bunny run.

## 3. Already-Implemented / Baseline State
- `src/spatial/BatchDataCollector.cpp:437-510` worker: per-worker `rays`, `hits`, `indices`, `BuildArena`; `GenerateRayGrid(pose.camera, config.rayGrid, config.aspectRatio, rays, 0)`; `EvaluateViewpointWithCachedRays(scene, pose.camera, bounds, rays, hits, indices, arena, evalCfg)`; fills `slots[idx]` then `states[idx].store(1, release)`.
- `src/spatial/BatchDataCollector.cpp:515-600` ordered writer: spins on `states[written]`, appends the 684-byte record, running `ComputeCRC32`, `WriteSidecar(ckPath, ...)` every `checkpointEvery`, telemetry every 16 views, finalize via `PatchHeader` + sidecar + `finalizeProvenance`.
- `src/spatial/BatchDataCollector.cpp:223-290` resume: validates `PATH.ckpt` magic, record count, header magic/recordSize, trims the uncheckpointed tail, re-verifies CRC over the kept records; `SameCollectionRun` against `PATH.provenance.json` (lines 304-373).
- `HierarchicalLabeler::LabelViewpointWithCachedRays(scene, camera, sceneBounds, rays, cfg)` (header lines 160-175): takes the same `rays` span; computes the footprint from `FilterRaysToBox(rays, sceneBounds)`; scores the root against the FULL ray set; `cfg.evaluator` is an `EvaluatorConfig` (depth family forced to 0 internally).
- `HierarchicalDatasetFile::Write(path, views, ct, ci, outError)`: validates every scored node has 153 costs, writes header | views | nodes with `payloadCrc32`; `Read` validates in documented order. No streaming/journal API exists.
- `tests/spatial/test_batch_data_collector.cpp` (CTest `batch_data_collector`, `CMakeLists.txt:2152`): flat determinism/resume tests over `GenerateSyntheticScene`.
- Footprint reality: on the fixed-radius bunny orbit (r = 0.30, 48 poses) 100 % of views land in D = 3 (`hierarchical-footprint-threshold-tuning`); only Shells/LogUniform radius modes reach D = 1/2.

## 4. Staged Implementation Breakdown

### Stage 1: Configuration, CLI and Journal Contracts
- **Stage 1, Item 1:** `DatasetGenConfig` gains `bool hierarchical = false;` and `std::uint32_t hierMaxDepth = kHierMaxDepth;` (validated in `[1, 3]`). `CollectStats` gains `std::uint64_t hierNodesWritten = 0;` and `std::uint32_t hierCrc32 = 0;`. Defaults keep `Collect` behaviour and output bytes identical.
- **Stage 1, Item 2:** `DatagenMain.cpp`: `--hier` (flag) and `--hier-max-depth D` (default 3; parse with the existing `ParseU32`; reject outside `[1,3]` with exit 3); `--help` text updated; `--hier-max-depth` without `--hier` is a usage error.
- **Stage 1, Item 3:** Derive the per-worker `HierarchicalLabelerConfig` **once** from the flat `evalCfg`: `cfg.evaluator = evalCfg` (then `maxDepth = hierMaxDepth`; `minDepth`, `minLeafTriangles`, footprint thresholds at header defaults). Record in a comment that this single derivation is what makes Stage 3's root parity provable.
- **Stage 1, Item 4:** Journal contract (`PATH.hier.journal` + `PATH.hier.ckpt`), defined in `HierarchicalDatasetExporter.hpp` next to the file format: the journal is a sequence of per-view blocks `[u32 viewId][u32 nodeCount][HierarchicalViewRecord-without-firstNodeIndex fields][nodeCount × HierarchicalNodeRecord]` appended strictly in ascending `viewId`; the 32-byte packed checkpoint sidecar holds magic `'HCKP'`, `lastViewId`, `viewsWritten`, `nodesWritten`, `journalBytes`, `crc32` over exactly those bytes, `reserved`. Node records in the journal carry `viewIndex` and `nodeIndex` already final (both are known at write time since views are written in order), so finalize is a copy, not a renumbering.

### Stage 2: Worker Labelling and Ordered Journal Writer
- **Stage 2, Item 1:** Worker: after the flat `EvaluateViewpointWithCachedRays`, when `config.hierarchical`, call `HierarchicalLabeler::LabelViewpointWithCachedRays(scene, pose.camera, bounds, rays, hierCfg)` on the **same** `rays` buffer (unmodified by the evaluator — assert `rays.size()` unchanged) and store the `HierarchicalLabel` in `hierSlots[idx]` (a `std::vector<HierarchicalLabel>` sized `totalViews`, allocated once). Publish both the flat record and the label with the single existing `states[idx].store(1, release)` so the writer never observes a half-filled view.
- **Stage 2, Item 2:** Worker error contract: a label with `!valid` on a non-empty scene, or any scored node whose `costVector.size() != 153`, is thrown as `std::runtime_error` naming the view, exactly as the flat `costVector` size check does; the run aborts with `ok = false` rather than writing an unlabelled view.
- **Stage 2, Item 3:** Writer: immediately after appending the flat record for `written`, append that view's journal block (Stage 1 Item 4) and fold it into a separate running `hierCrc`; on the flat checkpoint cadence also `flush` the journal and write `PATH.hier.ckpt` (same `written - 1` bookkeeping). The flat sidecar is written first, then the hier sidecar; a crash between the two leaves the hier checkpoint one cadence behind, which resume handles by re-labelling at most `checkpointEvery` views (Stage 3 Item 2).
- **Stage 2, Item 4:** Telemetry: the existing `[datagen]` line gains `hier nodes=<count>, mean depth=<x>` when enabled; writer-only, same cadence.
- **Stage 2, Item 5:** Finalize: after `PatchHeader`, read the journal back into `std::vector<HierarchicalExportView>` (pose from the flat record's `CameraPoseRecord`, label from the block), call `HierarchicalDatasetFile::Write(outPath + ".hier", views, evalCfg.ct, evalCfg.ci, &err)`, then write the final `.hier.ckpt` and delete the journal. The memory bound at finalize is `viewCount × (≤15 nodes × ~700 B)`, about 65 MB for 6,144 views — acceptable for the offline tool and stated in the header comment.
- **Stage 2, Item 6:** Provenance: write `PATH.hier.provenance.json` = the flat `DatasetProvenance` JSON plus a `"hierarchical"` object (`kHierDatasetVersion`, `maxDepth`, `minDepth`, `minLeafTriangles`, `footprintSmallMax`, `footprintMediumMax`, `candidateCount = 153`). The flat provenance file is **not** modified (keeps `SameCollectionRun` and every existing sidecar unchanged).

### Stage 3: Resume Parity and the Root-Parity Gate
- **Stage 3, Item 1:** Resume validation, in this order, mirroring the flat path: `--hier` on resume requires `PATH.hier.ckpt` and the journal to exist (else fail "resume: hierarchical sidecar missing — rerun without --hier or start fresh"); validate magic, `journalBytes ≤ file size`, trim the tail beyond `journalBytes`, re-verify `crc32` over the kept bytes, and require `lastViewId ≤` the flat checkpoint's `lastViewId`; `SameCollectionRun` on the flat provenance plus field-equality on the `"hierarchical"` object (a different `maxDepth` is a refusal).
- **Stage 3, Item 2:** Resume start view: `startView = min(flatCkpt.lastViewId, hierCkpt.lastViewId) + 1`. Views between the hier checkpoint and the flat checkpoint already have flat records on disk; they are re-labelled (hier only) and their flat records are **not** rewritten — the worker skips the flat evaluation for `idx < flatStart` and the writer appends journal blocks only. This bounds re-labelling to `checkpointEvery` views.
- **Stage 3, Item 3:** Root-parity gate (logical inference the design permits): the tree root is scored on the full ray set with the same camera and config as the flat record and the depth family cannot influence the axis argmin, so for every view with `nodes[0].axis >= 0`: `nodes[0].axis == rec.bestAxis`, `nodes[0].t == rec.bestT`, `nodes[0].cost == rec.bestCost`, `nodes[0].sahCost == rec.sahCost`, `nodes[0].nearTie == rec.nearTie`, and `nodes[0].costVector` bit-identical to `rec.costVector`. The writer checks this per view and aborts the run on the first mismatch (naming the view and field). Roots demoted to a leaf by the labeler's degenerate guard are counted (`hierRootDemoted`) and reported; they are a finding to explain, not a silent exception.
- **Stage 3, Item 4:** `.hier` structural validity on finalize: `HierarchicalDatasetFile::Read` the file just written (full validation order) and compare `viewCount == recordsWritten`, `nodeCount == hierNodesWritten`, `payloadCrc32 == stats.hierCrc32`; any mismatch is `ok = false`.

### Stage 4: Tests (CTest `batch_data_collector`)
- **Stage 4, Item 1:** Wiring: `GenerateSyntheticScene`, 24 views, `--hier`, threads 1 → `.hier` exists, `Read` succeeds, `viewCount = 24`, every view's `appliedDepth ∈ [1, hierMaxDepth]`, root parity holds on all 24, `.nospds` bytes identical to a run without `--hier` (SHA-256 equality — proves opt-in isolation).
- **Stage 4, Item 2:** Determinism: threads 1 vs 4 → SHA-256 of `.hier` equal and SHA-256 of `.nospds` equal (`determinism-contract`).
- **Stage 4, Item 3:** Resume parity: run A: 24 views, `checkpointEvery = 8`, abort injected after view 13 (test hook: `progress` callback throws, or a view-count cap); run B: `--resume` to completion → `.hier` SHA-256 equals an uninterrupted run; also the crash-between-sidecars case (flat ckpt at 16, hier ckpt at 8) → B re-labels views 9–16 only, final bytes still identical (`resume-checkpoint-parity`).
- **Stage 4, Item 4:** Refusals: resume with `--hier-max-depth` changed → refused with the provenance message; resume without `.hier.ckpt` → refused; a corrupted journal byte → CRC refusal.
- **Stage 4, Item 5:** Python: `tools/training/tests/test_hier_schema.py` gains one test that loads the CTest-produced `.hier` (path passed through the existing fixture mechanism) and checks root parity against the `.nospds` read by `nosp_schema.load_nosp_dataset` — the cross-language check that the training side sees the same labels.

### Stage 5: Full-Orbit Bunny Evidence (the deferred Done-when)
- **Stage 5, Item 1:** Run `nosp_datagen --mesh external/3d/bunny.obj.txt --hier --views <N as the canonical flat dataset> --rays 64 --threads <hw> --out .ignore/benchmark_results/bunny_dataset_<N>.nospds` and a second run in Shells mode (`--radius-scales` as `bunny_dataset_multidist`) so D = 1/2 bands are exercised; keep the flat outputs byte-identical to the existing datasets (SHA-256 check against the committed `.nospds` files where the config matches).
- **Stage 5, Item 2:** Record in `.ignore/benchmark_results/bunny_hier_dataset_provenance.md`: view/node counts, applied-depth histogram per radius mode, root-demotion count (expected 0; any other value explained), root-parity result (must be 0 mismatches), wall-clock and views/s with and without `--hier` (N ≥ 3 runs, median), SHA-256 of `.hier` for threads 1 and the hardware thread count.
- **Stage 5, Item 3:** Update the `hierarchical-split-recursion` Status note in both todo files: "depth-2 labels exist for the full orbit" is now backed by the artefact.

## 5. Definite Acceptance Criteria
1. `nosp_datagen --hier` emits `PATH.hier` that `HierarchicalDatasetFile::Read` and `nosp_hier_schema.load_hier_dataset` both accept, with `viewCount` equal to the flat record count (`per-view-hier-export`).
2. Root parity: 0 mismatches across every view of the CTest runs and both bunny runs; root demotions reported (expected 0).
3. `.hier` SHA-256 identical for threads 1 vs hardware count, and for interrupted-and-resumed vs uninterrupted runs, including the crash-between-sidecars case (`determinism-contract`, `resume-checkpoint-parity`).
4. `.nospds` and `PATH.provenance.json` bytes identical with and without `--hier` for the same config (opt-in isolation, SHA-256 proven in CTest).
5. Bunny evidence artefact exists with depth histograms for fixed-radius and shells runs, N and median timings; the recursion entry's deferred Done-when is ticked against it.
6. CTest `batch_data_collector` green (checks ≥ baseline + the new groups), full suite green, Python suite green; both `.ignore/scripts` reference checkers at 0.
