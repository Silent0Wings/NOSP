# Implementation Plan: Collection Campaign Runner (`nosp_collect`: pick meshes × categories, try all, record winners)

**Feature Name:** `collection-campaign-runner`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section D (entry `collection-campaign-runner`); mirrored in `.ignore/todo/todo_spatial_splitting.md`
**Depends on:** `bunny-ground-truth-dataset` (provenance sidecar, mesh SHA-256), `split-family-registry` (`--families`, `.nospfam`); categories activate as `camera-frame-split-family`, `view-depth-camera-to-object-slide`, `free-oriented-split-family`, `pca-split-family` and `per-view-structure-selection` land
**Feeds:** `pipeline-runner-orchestrator` (its `collect` stage calls `nosp_collect`), `family-comparison-report`, `cross-mesh-generalization` → `multi-mesh-dataset`
**Target Files:**
- `src/tools/CollectMain.cpp` (new executable `nosp_collect`)
- `include/nosp/spatial/CollectionCampaign.hpp`, `src/spatial/CollectionCampaign.cpp` (new: campaign model, category expansion, manifest, winners)
- `include/nosp/spatial/MeshCatalog.hpp`, `src/spatial/MeshCatalog.cpp` (new: named meshes + pinned SHA-256)
- `include/nosp/spatial/TimingProbe.hpp`, `src/spatial/TimingProbe.cpp` (new: repeat-and-median timing pass)
- `src/spatial/BatchDataCollector.cpp` (no behaviour change; expose a per-mesh entry the campaign calls)
- `CMakeLists.txt` (target + tests)
- `tests/spatial/test_collection_campaign.cpp` (new)
- `tools/training/nosp_campaign.py`, `tools/training/tests/test_campaign_manifest.py` (new: manifest reader)

**Architectural References:** `architectural_solution.md` §3.1 (Fibonacci sampling, cost objective), §3.2 (plane definition), §2 (DataGen subgraph); `design_intent.md` §1.2 (one slice per viewpoint, non-unique optima), §2 (Fibonacci + relaxation), §1.3 (view-aligned root hypothesis already measured).

---

## 1. Problem Statement & Scope

### 1.1 The requested flow (user, 2026-10-06)
```
main entry: pick 1+ categories (or all), 1+ objects (or all)
Fibonacci poses (constant density)
  loop pose
    loop object (mesh)
      loop category
        [repeat n] split the mesh → collect → average
store everything
```
Categories requested:
1. split along the **model's own orientation axes**: try every interpretation and keep the winners (user answer: "we don't pick one, we try all and pick the winners");
2. split by a plane **facing the camera forward vector, slid forward and backward**, collecting every station;
3. build **many spatial partitioning algorithms** and suggest which one is best for that view.

### 1.2 What already exists or is planned (this plan wires it up, it does not re-plan it)
| Requested piece | Owner | State |
|---|---|---|
| Fibonacci poses + relaxation | `orbit-repulsion-relaxation` (`OrbitRig`, `OrbitParams::relaxSteps`) | implemented in working tree |
| Model axes: authored frame X/Y/Z | family 0 `axis` (meshes are scored in their authored frame, so world axes = object-local axes) | implemented |
| Model axes: principal axes | family 4 `pca` (`pca-split-family`) | planned |
| Camera-forward plane slid along the view | family 1 `view_depth`, dense slide mode (`view-depth-camera-to-object-slide`) | planned |
| Camera right / up planes | family 2 `camera_frame` | planned |
| Arbitrary orientations | family 3 `free_oriented` | planned |
| Per-view best algorithm | `per-view-structure-selection` (new, companion plan) | planned |
| Single-mesh collector, checkpoint, resume, provenance | `BatchDataCollector`, `nosp_datagen` | implemented |

**What is missing is the main entry.** Today `nosp_datagen` collects one mesh, with no category choice. Nothing records a shared pose set across several meshes, nothing names the per-category winner and the overall winner per view, and nothing measures timing robustly.

### 1.3 Decision on "repeat n and average" (user question answered)
The labels are **counts** (box tests + triangle tests of a fixed ray grid → composite cost `Ct·box + Ci·tri`), not times. CPU/GPU stutter cannot change a count, so repeating the counted pass returns the same number n times. Therefore:
- **Counted labels run once.** A test proves that a second pass is bit-identical (D gate), which is the "correctness" check the repeat loop was meant to give.
- **The repeat loop applies to timing only** (`--timing-repeats n`). Stutter produces one-sided outliers (spikes), so the statistic is the **median** with MAD and min, never the mean (`sum/n`), which a single spike would skew.
- Timing never decides a label. It is a diagnostic column in a separate file, excluded from determinism checks.
- Separately, sub-pixel ray-grid jitter *does* change counts. That is owned by `jitter-label-stability` (`mitigation-evaluation`). If that entry adopts multi-seed averaging, the campaign exposes it as `--jitter-seeds k` (default 1). Until then, the flag is rejected with the owning entry id.

### 1.4 Decision on loop order
The work unit is **(mesh, pose)**, and **all selected categories are evaluated inside one unit** (category innermost, as in the user's flow). This lets the ray grid and the SAH baseline be computed once per unit and shared by every category. The pose set is generated **once** from (N, seed, relaxSteps) as unit directions and shared by every mesh; each mesh scales it by its own auto-fit radius. Results do not depend on whether the scheduler walks poses or meshes first. Execution is mesh-major (one `Collect` per mesh, parallel over poses inside), so each mesh keeps its own dataset, checkpoint and resume. A test proves that pose `i` has the same direction in every mesh's dataset.

### 1.5 Goals
- `nosp_collect --meshes bunny,elongated_diagonal,high_depth_complexity --categories all --views 256 --out <dir>` produces, per mesh, the `.nospds` + `.nospfam` (+ `.nospstruct`) + provenance, plus a campaign manifest and a `winners.csv`.
- `--categories` accepts `all` or a list of names; `--meshes` accepts `all`, catalog names or OBJ paths.
- Per (mesh, pose): the best candidate per category, the overall best plane across categories (composite cost, ties within 0.1%, using the `family-comparison-report` compare library), and the best structure (from `per-view-structure-selection`).

### 1.6 Non-Goals
- No new split family and no new cost metric (one scorer: `split-family-registry` golden rule 1).
- No combined multi-mesh dataset file. Output is one dataset per mesh plus a manifest (user decision).
- No training changes. `cross-mesh-generalization` consumes the manifest later.
- No silent substitution: an unavailable category is never replaced with another one.

---

## 2. Architectural Principles & Golden Rules
1. **Thin front end.** `nosp_collect` only expands the selection and calls the existing per-mesh collector. A single-mesh, `axis,view_depth` campaign must be **byte-identical** to `nosp_datagen` with the same config (G gate).
2. **One scorer, shared rays.** Categories emit planes or structures. Scoring stays in `OptimalSliceEvaluator::scorePlane` / the shared counted kernel.
3. **Category availability is explicit.** `all` expands to the categories that are implemented; the manifest lists the missing ones as `unavailable: <owning-entry-id>`. Naming an unavailable category explicitly → exit 2.
4. **Meshes are pinned.** Every catalog mesh has a pinned SHA-256; an ad-hoc path is hashed and recorded. A hash mismatch → exit 3. There is no synthetic fallback (section rule: bunny / real meshes only).
5. **Timing is quarantined.** Timing runs single-threaded in a separate pass after the counted pass, and is written to `*.timing.csv` only. Label files never contain timing.
6. **Determinism.** Same config + seed → byte-identical label files and manifest (minus a `createdUtc` field that is excluded from the hash) for any thread count.
7. **Zero allocation per unit.** Per-worker arenas (existing `BatchDataCollector` discipline) are reused across categories; no per-category heap growth after warm-up (`NOSP_EXPECT_NO_ALLOC` on the inner evaluation).
8. **Namespace:** `nosp::spatial` (campaign, catalog, timing probe); executable in `src/tools/`.

---

## 3. Baseline State (verified 2026-10-06)
- `DatasetGenConfig` / `BatchDataCollector::Collect` (`include/nosp/spatial/BatchDataCollector.hpp:16-100`): one scene span, ordered writer, CRC checkpoint, provenance sidecar, resume refused on provenance mismatch.
- `nosp_datagen` CLI (`src/spatial/DatagenMain.cpp:5-59`): `--mesh`, `--views`, `--threads`, `--rays`, `--steps`, `--radius`, `--seed`, `--checkpoint`, `--resume`, `--check-mesh`. There is no `--families` flag yet; the registry plan adds it.
- Meshes on disk: `external/3d/bunny.obj.txt` (SHA prefix `e4bfe098950c61c4`), `assets/models/elongated_diagonal.obj.txt`, `assets/models/high_depth_complexity.obj.txt` (used by `bunny_view_depth_headroom`).
- `MeshAsset` loader parses `.obj.txt` directly (`mesh-asset-pipeline`).
- Tests: `tests/spatial/test_batch_data_collector.cpp`, `tests/spatial/test_dataset_provenance.cpp`.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: `MeshCatalog`**
```cpp
namespace nosp::spatial {
struct CatalogMesh {
    std::string_view name;        // "bunny", "elongated_diagonal", "high_depth_complexity"
    std::string_view relPath;     // repo-relative
    std::string_view sha256;      // pinned full hex digest
};
[[nodiscard]] std::span<const CatalogMesh> MeshCatalogEntries() noexcept;
[[nodiscard]] const CatalogMesh* FindCatalogMesh(std::string_view name) noexcept;
}
```
The two contrasting meshes get their full SHA-256 pinned during Stage 2 (computed once and recorded in the evidence artifact).

**Stage 1, Item 2: Category model**
```cpp
enum class CategoryKind : std::uint8_t { PlaneFamily, Structures };
struct CategoryInfo {
    std::string_view name;          // "axis","view_depth","camera_frame","free_oriented","pca","structures"
    CategoryKind     kind;
    std::uint16_t    familyId;      // valid for PlaneFamily (frozen registry ids 0..4)
    std::string_view owningEntry;   // backlog id that provides it
    bool             available;     // compiled + registered in this build
};
struct CategorySelection {
    std::vector<CategoryInfo> active;       // expanded, registry order
    std::vector<CategoryInfo> unavailable;  // requested via "all" but not built
    std::string               error;        // non-empty = unknown or unavailable category named explicitly
};
// C++20 (no std::expected): failure is reported through CategorySelection::error.
[[nodiscard]] CategorySelection ExpandCategories(std::string_view csv); // "all" | "axis,pca,..."
```
Name aliases accepted for the user's wording: `model_axes` → `{axis, pca}`; `view_slide` → `view_depth` in dense slide mode; `algorithms` → `structures`.

**Stage 1, Item 3: Campaign config + manifest**
```cpp
struct CampaignConfig {
    std::vector<std::string> meshes;          // catalog names or paths; "all" expands the catalog
    std::string              categoriesCsv = "all";
    DatasetGenConfig         base;            // views, rays, steps, seed, threads, checkpoint ...
    std::uint32_t            relaxSteps = 0;  // forwarded to OrbitParams; 0 = OrbitRig default
    std::string              viewDepthMode = "band";   // "band" (legacy 19) | "slide" (64 stations)
    std::uint32_t            timingRepeats = 0;        // 0 = no timing pass
    std::uint32_t            timingWarmup  = 2;
    std::filesystem::path    outDir;
    bool                     resume = false;
};
struct CampaignMeshResult {
    std::string name, path, sha256;
    std::filesystem::path dataset, familySidecar, structSidecar, provenance, timingCsv;
    std::uint32_t crc32 = 0; std::uint64_t records = 0;
};
struct CampaignResult {
    bool ok = true; std::string errorMessage; int exitCode = 0;
    std::string poseSetSha256;               // hash of the shared unit-direction pose set
    std::vector<CampaignMeshResult> meshes;
    CategorySelection categories;
};
[[nodiscard]] CampaignResult RunCampaign(const CampaignConfig&,
                                         void (*progress)(std::string_view mesh, std::uint32_t done, std::uint32_t total) = nullptr);
```
Manifest `<outDir>/campaign.json`: schema version, config echo, git commit, `poseSetSha256`, expanded/unavailable categories with owning entries, per-mesh results, and `createdUtc` (excluded from the content hash `manifestSha256`).

**Stage 1, Item 4: Winners table**
`<outDir>/<mesh>/winners.csv`, one row per pose:
`pose_id, az, el, best_<category>_cost, best_<category>_param0..3 (per category), overall_best_category, overall_best_cost, ties (pipe-joined categories within 0.1%), sah_cost, gain_vs_sah_pct, best_structure, best_structure_cost` (structure columns empty when `structures` is inactive).

**Stage 1, Item 5: `TimingProbe`**
```cpp
struct TimingSummary { double medianUs, madUs, minUs; std::uint32_t n; };
[[nodiscard]] TimingSummary TimeRepeated(std::uint32_t warmup, std::uint32_t repeats,
                                         std::span<double> scratchUs, auto&& fn);
```
`scratchUs` is caller-owned (no allocation per call). Output: `<mesh>.timing.csv` with `pose_id, category, stage(build|trace), median_us, mad_us, min_us, n`.

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Selection expansion.** Parse `--meshes` (resolve catalog names → paths; hash files; verify pins) and `--categories` (`ExpandCategories`). Fail fast with exit 2 (unknown or unavailable category, missing mesh) or exit 3 (hash mismatch) **before** any collection.

**Stage 2, Item 2: Shared pose set.** Generate the unit-direction pose set once from `(views, seed, relaxSteps)` via `OrbitRig`, hash it (`poseSetSha256`), and pass the same parameters to every mesh's collect. Each mesh's provenance records the same `poseSetSha256`.

**Stage 2, Item 3: Per-mesh collection.** For each mesh in catalog order, call `BatchDataCollector::Collect` with the expanded family list (`--families`, registry plan) and, if active, the structure sidecar writer (`per-view-structure-selection`). Each mesh writes under `<outDir>/<mesh>/`. Resume is per mesh; a mesh whose final CRC already matches the manifest is skipped.

**Stage 2, Item 4: Winners derivation.** After a mesh completes, read back its sidecars (not in-memory state, so the winners are derived from what was stored) and compute per-pose winners with the `family-comparison-report` compare library: composite-cost argmin, ties within 0.1%, and the 5% guard asserted on every winner. If that library has not landed yet, this item implements the selection in `CollectionCampaign.cpp` behind the same function name and the compare-library entry later absorbs it.

**Stage 2, Item 5: Timing pass (optional).** If `timingRepeats > 0`: single-threaded, for a deterministic subset of poses (every `max(1, views/64)`-th pose), time the per-category build and the trace separately with `TimeRepeated`. This pass runs after the counted pass so it cannot perturb labels.

**Stage 2, Item 6: CLI.**
```
nosp_collect --out DIR [--meshes all|NAME|PATH,...] [--categories all|NAME,...]
             [--views N] [--rays M] [--steps K] [--seed S] [--relax-steps R]
             [--view-depth-mode band|slide] [--timing-repeats n] [--timing-warmup w]
             [--threads T] [--checkpoint K] [--resume] [--list] [--smoke]
```
`--list` prints the catalog and every category with availability and its owning entry. `--smoke` runs bunny × `axis` × 4 views × 16 rays into a temp dir and exits 0.
Exit codes: 0 ok · 2 bad selection / missing input · 3 mesh hash mismatch · 4 resume/provenance mismatch · 5 I/O failure.

### Stage 3: Verification, Parity & Benchmarking

Tests in `tests/spatial/test_collection_campaign.cpp`, CTest target `nosp_collection_campaign_tests`; Python in `tools/training/tests/test_campaign_manifest.py`.

| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_collection_campaign.cpp :: expand_all_lists_unavailable` | `all` → active = implemented categories in registry order; every unbuilt one is in `unavailable` with a non-empty owning entry |
| U | `... :: aliases_expand` | `model_axes` → {axis, pca}; `algorithms` → {structures} |
| N | `... :: named_unavailable_category_exit_2` | `--categories camera_frame` before it lands → exit 2, message names `camera-frame-split-family` |
| N | `... :: unknown_mesh_exit_2` / `hash_mismatch_exit_3` | a byte-flipped copy of a catalog mesh → exit 3, nothing written |
| G | `... :: single_mesh_equals_datagen` | bunny, `axis,view_depth`, 32 views, 32 rays: `.nospds` and `.nospfam` byte-identical to `nosp_datagen` with the same config |
| G | `... :: no_synthetic_scene` | static check: `GenerateSyntheticScene` is not referenced in `CollectMain.cpp` / `CollectionCampaign.cpp` |
| G | `... :: winners_respect_guard` | every `overall_best` row's plane has ≥ 5% triangles per side; no single-leaf root is ever a winner (`HasUsableRoot`) |
| U | `... :: shared_pose_directions` | 3 meshes × 32 views: pose `i` unit direction equal (≤ 1e-6) across meshes; `poseSetSha256` identical in all provenance files |
| U | `... :: winners_from_disk_match_memory` | winners derived from sidecars == winners from the in-memory results |
| D | `... :: counted_pass_repeat_is_bit_identical` | running the counted pass twice → identical cost vectors (this replaces "repeat n and average" for counts) |
| D | `... :: thread_invariant` | 1 vs 8 threads → identical label files + identical `manifestSha256` |
| U | `... :: timing_median_rejects_spike` | `TimeRepeated` on a fake fn with 9× 10 µs and 1× 1000 µs → median 10, mean would be 109 |
| G | `... :: timing_not_in_labels` | label files byte-identical with `--timing-repeats 0` vs `5` |
| U | `... :: timing_probe_no_alloc` | `NOSP_EXPECT_NO_ALLOC` around `TimeRepeated` and around one (mesh, pose) evaluation after warm-up |
| N | `test_campaign_manifest.py :: rejects_missing_dataset` | manifest lists a file that does not exist → raises |
| V | `nosp_collect --smoke` (CTest) | exit 0, no window |
| I | `... :: three_mesh_campaign` | bunny + 2 contrasting meshes, `--categories all`, 32 views, 32 rays → manifest valid, Python reader loads all, `winners.csv` has 32 rows per mesh |
| E | `.ignore/benchmark_results/collection_campaign_3mesh.md` | the command, the manifest hash, per-mesh per-category win counts, the unavailable-category list, and the timing medians |

Oracle parity: plane-family scoring keeps the existing BruteForce parity tests; structure parity belongs to `per-view-structure-selection`.

---

## 5. Definite Acceptance Criteria
- One command collects any subset of {meshes} × {categories} on real meshes, with no synthetic path, and writes a hash-verified manifest.
- A single-mesh `axis,view_depth` campaign is byte-identical to `nosp_datagen` (100%).
- Label files are byte-identical across 1/8 threads and with or without timing.
- `winners.csv` exists per mesh, and every winner passes the 5% guard and the usable-root check.
- All tests pass; 0 warnings under MSVC `/W4 /WX`; `NOSP_EXPECT_NO_ALLOC` passes on the per-unit evaluation.
- Evidence artifact `collection_campaign_3mesh.md` exists with the producing command.

## 6. Risks & Mitigations
- **Cost growth.** With all families the bunny needs about 172 + 75 + 64 + 600 + 75 forced builds per pose. Record per-category build counts in the manifest; the evidence run uses 32 views.
- **Categories land in different orders.** `all` expansion plus the `unavailable` list keeps campaigns valid at every stage of the rollout.
- **Contrasting meshes lack pinned hashes today.** Stage 2, Item 1 pins them; a later change to those files fails loudly (exit 3) instead of drifting silently.

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_collect nosp_collection_campaign_tests
ctest --test-dir build -C Release -R "collection_campaign|collect_smoke" --output-on-failure
build\bin\Release\nosp_collect.exe --list
build\bin\Release\nosp_collect.exe --out .ignore\benchmark_results\campaign_3mesh --meshes all --categories all --views 32 --rays 32 --timing-repeats 9
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_campaign_manifest.py -q
```
