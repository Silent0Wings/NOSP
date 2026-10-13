# Implementation Plan: Split-Family Registry (one scorer, many plane families)

**Feature Name:** `split-family-registry`
**Plan Status:** 🟢 Completed
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry C6
**Depends on:** `bunny-ground-truth-dataset`
**Enables:** `camera-frame-split-family`, `view-depth-camera-to-object-slide`, `free-oriented-split-family`, `pca-split-family`, `multi-level-mixed-family-labels`, `family-comparison-report`, `split-gallery-viewer`
**Target Files:**
- `include/nosp/spatial/SplitFamily.hpp`, `src/spatial/SplitFamily.cpp` (new: interface + registry)
- `src/spatial/OptimalSliceEvaluator.cpp`, `include/nosp/spatial/OptimalSliceEvaluator.hpp` (iterate registered families through the existing `scorePlane`)
- `include/nosp/spatial/FamilyDatasetSchema.hpp`, `src/spatial/FamilyDatasetFile.cpp` (new `.nospfam` sidecar)
- `src/spatial/BatchDataCollector.cpp` (write the sidecar)
- `tools/training/nosp_family_schema.py` (new Python reader)
- `tests/spatial/test_split_family_registry.cpp` (new), `tools/training/tests/test_family_schema.py` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user's goal is "try multiple orientations and measure which one is best". Today:
- the labeler hard-codes **two** families inside one function (`OptimalSliceEvaluator.cpp:167-266`): 153 axis-aligned and 19 view-depth;
- `EvaluationResult` grows a bespoke field group per family (`viewDepthCostVector`, `viewDepthBestT`, …, `OptimalSliceEvaluator.hpp:45-108`), and the dataset record grows bespoke fields (schema v1→v2 bump for three floats);
- adding camera-frame, free-oriented and PCA families this way means three more schema bumps and three more ad-hoc field groups;
- the family scoring is already unified through `scorePlane` (`OptimalSliceEvaluator.cpp:136-162`: classify → `ValidateSplit` → `BuildWithSplit` → `ProfileViewpoint`), and `SplitPlane::Oriented` + `BuildWithSplit` already accept any unit normal (`MeshSplitter.hpp:28-47`, `SplitConstrainedBuilder.hpp:83-90`). **The scorer is general; only the candidate generation and storage are not.**

### 1.2 Scope
```cpp
struct FamilyCandidate {          // one plane + the family-local parameters that produced it
    SplitPlane plane;
    std::array<float, 4> params;  // family-defined (e.g. axis,t | normal xyz,d | slider,dist)
};
class ISplitFamily {
public:
    virtual ~ISplitFamily() = default;
    virtual std::uint16_t Id() const noexcept = 0;          // frozen numeric id
    virtual const char* Name() const noexcept = 0;          // "axis", "view_depth", ...
    virtual std::uint32_t CandidateCount() const noexcept = 0; // fixed per config
    // Fill exactly CandidateCount() candidates for this pose (degenerate ones flagged).
    virtual void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const = 0;
};
struct FamilyContext { const Camera3D& camera; const BoundingBox& sceneBounds;
                       std::span<const Triangle> tris; const PcaFrame* pca; };
```
- `SplitFamilyRegistry` holds an ordered list of families. Ids are frozen: 0 = axis, 1 = view_depth, 2 = camera_frame, 3 = free_oriented, 4 = pca.
- The evaluator scores every registered family through `scorePlane` and returns a `FamilyResult { costs[], bestIndex, bestCost, headroomPct, degenerateCount, valid }` per family.
- **The axis family is the existing code moved behind the interface.** Its costs must be bit-identical to the v2 `costVector` (hard gate).
- **The view-depth family is the existing band sweep moved behind the interface**, also bit-identical.
- Storage: a `.nospfam` sidecar (header: magic `NOSPFAM\0`, version, family table {id, name, candidateCount, paramLayout}; then per view, for each family: costs[candidateCount], params of the best candidate, bestIndex, degenerateCount). The `.nospds` v2 file is untouched, so every existing reader keeps working.

### 1.3 Non-Goals
- No model changes. Models consume families in later entries.
- No removal of the v2 bespoke fields (kept for compatibility; they are now *derived* from families 0 and 1 and asserted equal).

## 2. Golden Rules
1. **One scorer.** No family may compute its own cost. They only emit planes. This is what keeps families comparable (the `OptimalSliceEvaluator.cpp:123-135` comment states the same rule).
2. **Fixed candidate count per (family, config)**, so cost vectors are dense, indexable and trainable.
3. **Degenerate = `+inf`, counted, never silently replaced** (the same convention as today).
4. **Bit-identity regression gate** for families 0 and 1 against the pre-refactor evaluator on the bunny and the two contrasting meshes.

## 3. Baseline State (verified 2026-10-06)
- `GenerateCandidateGrid` (`OptimalSliceEvaluator.cpp:22-40`), axis loop (`:167-181`), depth sweep (`:183-266`).
- `ComputeViewDepthInterval`, `ComputeViewDepthBand`, `BuildViewDepthSweep`, `BuildViewDepthSplit` in `ViewAlignedSplitter`.
- `CentroidCovariance` + `SymmetricEigen3` (cyclic Jacobi) in `src/spatial/PCAOrientedIndex.cpp:5-6,102-119`. Hoist these to a shared `PcaFrame ComputePcaFrame(tris)` for family 4.
- Per-view cost: (153 + 19) forced builds today. Every new family adds forced builds linearly. Budget them in each family's plan.

## 4. Implementation Stages
1. Interface + registry + `FamilyContext` (header only, compiles, no behaviour change).
2. `AxisFamily` wrapping `GenerateCandidateGrid`; `ViewDepthFamily` wrapping the band sweep.
3. Evaluator: a new `EvaluateFamilies(...)` that iterates the registry; the old `EvaluateViewpointWithCachedRays` becomes a thin adapter that fills the v2 fields from families 0/1.
4. `.nospfam` writer in the collector (ordered writer, same CRC + checkpoint discipline as `.nospds`); `--families axis,view_depth,...` CLI flag; provenance records the family table.
5. Python reader with an `itemsize` assert, mirroring `nosp_schema.py`.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_split_family_registry.cpp :: ids_frozen` | the registry exposes ids 0..4 with exactly these names; duplicate id registration fails |
| U | `... :: candidate_count_fixed` | `Generate` writes exactly `CandidateCount()` entries for 48 bunny poses |
| G | `... :: axis_family_bit_identical_to_v2` | for 48 bunny poses + 16 poses × 2 contrasting meshes: family-0 costs `memcmp`-equal to the legacy `costVector` |
| G | `... :: view_depth_family_bit_identical` | family-1 costs are bit-equal to the legacy `viewDepthCostVector`; `bestT` and `degenerateCount` are equal |
| G | `... :: single_scorer_enforced` | static check: no `ProfileViewpoint`/`TraceRaySet` call in `SplitFamily.cpp` or the family sources |
| U | `... :: degenerate_is_inf_and_counted` | a family that emits a plane outside the mesh → `+inf` and `degenerateCount` incremented |
| I | `... :: collector_writes_nospfam` | 32-view bunny collection with `--families axis,view_depth` → the sidecar exists, its CRC is valid, and the Python reader loads it |
| N | `test_family_schema.py :: rejects_unknown_family_id` | a sidecar naming id 99 → raises |
| N | `... :: rejects_count_mismatch` | the header says 153 but the payload implies 152 → raises |
| D | `test_split_family_registry.cpp :: nospfam_thread_invariant` | 1 vs N threads → identical sidecar bytes |
| E | `.ignore/benchmark_results/split_family_registry_parity.md` | the bit-identity table per mesh + per-view timing per family |

## 6. Risks & Mitigations
- **Silent drift during the refactor.** The bit-identity gate (G rows) is mandatory before any new family is added.
- **Sidecar size.** Free-oriented families can be large (e.g. 42 normals × 25 offsets = 1,050 floats/view → 4 MB per 1,000 views). That is acceptable; record the size in provenance.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R "split_family|evaluator|collector" --output-on-failure
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_family_schema.py -q
```

## 8. Done When
- New families can be added by implementing one interface, with zero changes to the scorer or the `.nospds` schema.
- Families 0/1 are bit-identical to today's labels on all three meshes.
