# Implementation Plan: Cached Partition Buckets (suggest the optimal n cached splits, flip between them by camera region)

**Feature Name:** `cached-partition-buckets`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section D (entry `cached-partition-buckets`); mirrored in `.ignore/todo/todo_raylib_integration.md` and `.ignore/todo/todo_models_ml.md`
**Depends on:** `plane-validity-radius-heatmap` (shares `ScoreFixedPlane`, the view-independent tree cache, the gain-retention definition, the flat-pose rule and `NeighborhoodSampler`); `bunny-ground-truth-dataset`; `collection-campaign-runner` (per-pose winners across categories as the candidate pool; falls back to the dataset's own labels until it lands); `runtime-inference-replay-runner` (paths + comparison)
**Compared against:** `model2-learned-lut` (Model 2), Model 1, the every-frame oracle, static SAH, the `plane-validity-radius-heatmap` gate
**Target Files:**
- `include/nosp/spatial/RetentionMatrix.hpp`, `src/spatial/RetentionMatrix.cpp` (new: pose × candidate retention matrix + `.nosprm` file)
- `include/nosp/spatial/BucketSelector.hpp`, `src/spatial/BucketSelector.cpp` (new: coverage curve, greedy cover + swap refinement, knee / full-coverage suggestion, region assignment)
- `include/nosp/neural/BucketPartitionCache.hpp`, `src/neural/BucketPartitionCache.cpp` (new: runtime region lookup, prebuilt trees, boundary hysteresis, `.nospbkt` file)
- `src/tools/BucketSuggestMain.cpp` (new executable `nosp_bucket_suggest`)
- `src/tools/RuntimeReplay.cpp` (from `runtime-inference-replay-runner`: `--predictor buckets`)
- `tools/training/plot_buckets.py`, `tools/training/tests/test_buckets.py` (new: plots + readers)
- `tests/spatial/test_retention_matrix.cpp`, `tests/spatial/test_bucket_selector.cpp`, `tests/neural/test_bucket_partition_cache.cpp` (new)
- `CMakeLists.txt`

**Architectural References:** `architectural_solution.md` §3.1 (cost objective, ray grid), §3.3 (Model 2: learned LUT for exact lookup of partition parameters), §2 (Runtime subgraph); `design_intent.md` §1.2 (non-unique optima; Model 2 gap-filling must be measured), panel ④ (memorize vs generalize).

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-10-06)
Move the camera around a pose where the best split is known. If one plane keeps ≥ 90% of its effectiveness over a neighborhood, plotting that over the sphere gives a landscape with **peaks** (planes that serve large regions) and **valleys** (fragile poses and region borders). For each peak, cache one suggested split. At runtime the system **flips between the cached partitions** by camera region, with no inference.

This is a different question from `plane-validity-radius-heatmap`:
| | Validity radius map | Cached buckets (this entry) |
|---|---|---|
| Runtime work | infers again when the camera leaves the radius | **never infers**; looks up the region, swaps to a prebuilt tree |
| Number of distinct splits | unbounded (one per inference) | **n**, chosen offline |
| Output | per-pose radius | n planes + a region map over the sphere |

It is also the non-neural form of what Model 2 (learned LUT, `architectural_solution.md` §3.3) promises, so it is the **baseline Model 2 must beat**.

### 1.2 Decisions (user, 2026-10-06)
| Question | Decision |
|---|---|
| Effectiveness | **Gain retention ≥ 0.90**: `ρ(q at p) = (C_SAH(p) − C_q(p)) / (C_SAH(p) − C_opt(p))`, the same formula and flat rule as the heat map |
| Choosing n | **Coverage curve + suggestion**: report coverage for n = 1..n_max, suggest the **knee** and the **smallest n with full coverage**; `--buckets n` overrides |
| Relation to models | **Separate runtime mode + comparison entrant** next to Model 1 / Model 2 on the same paths |

### 1.3 Definitions
- **Pose set** `P`: 1,024 relaxed Fibonacci directions × 3 orbit radii {0.8, 1.0, 1.25}·r₀ = 3,072 poses (camera looks at the center). **Held-out set** `P'`: a different seed, plus the `NeighborhoodSampler` look-offset shells (0.5–8°) around 64 poses of `P'`.
- **Candidate pool** `Q`: the per-pose winning planes over all active categories (deduplicated: same normal within 1e-5 and same `d` within 1e-5·R), plus all 153 world-axis candidates. Every candidate is a **world-space** plane. A camera-relative winner is frozen in world space, as in the heat map plan.
- **Coverage:** `q` covers `p` if `ρ(q at p) ≥ 0.90`, or, at a flat pose (`(C_SAH − C_opt)/C_SAH < ε_flat = 0.5%`), if `C_q(p) ≤ C_opt(p)·(1 + ε_flat)`.
- **Bucket set** `B ⊆ Q`, `|B| = n`. Each pose is **assigned** to the bucket with the highest ρ (ties → lowest candidate index). **Region** = the set of poses assigned to one bucket.
- **Landscape (peaks and valleys):** `L(p) = max_{b∈B} ρ(b at p)` over the sphere. Peaks are region interiors, valleys are poses with `L(p) < 0.90` or on a region border.

### 1.4 Goals
1. The retention matrix `ρ[P × Q]` on the bunny (stored, reusable).
2. Coverage curve `coverage(n)` = share of `P` covered, plus mean `L`, for n = 1..n_max (default 32), with the **knee** and **n_full** suggested.
3. For the chosen n: the bucket planes, the region map, and the peak/valley heat maps.
4. A runtime `BucketPartitionCache`: n prebuilt trees, O(1) allocation-free region lookup, boundary hysteresis, flip = index swap.
5. Held-out and path evaluation against Model 1, Model 2, the every-frame oracle, static SAH and the radius-map gate.

### 1.5 Non-Goals
- The `structures` category (caching n different structure types) is out of scope for v1. Buckets are planes under one builder.
- No new model. "Model chooses the bucket" (classification over n) was not selected; it can be a follow-up if the comparison favors it.
- No optimality claim for the selection. Max coverage is NP-hard; the greedy result and its bound are reported as such (§4 Stage 2, Item 2).

---

## 2. Architectural Principles & Golden Rules
1. **One scorer, one retention definition.** `ρ` comes from `ScoreFixedPlane` and the flat rule of `plane-validity-radius-heatmap`. No second implementation (bit-identity test).
2. **Trees are view-independent, so build each candidate once.** A world-space plane gives the same tree from every camera; only the ray grid changes. `ρ[P × Q]` is |Q| builds plus |P|·|Q| traces.
3. **Select on `P`, judge on `P'` and on paths.** Coverage on the selection set is optimistic by construction; the acceptance numbers come from held-out poses and scripted paths only.
4. **Never hide a valley.** Poses that no bucket covers are listed, counted and drawn. A smaller n is never reported as "full coverage" by dropping them.
5. **Runtime flip is free and allocation-free.** All n trees are built at load. A flip swaps an index. `Lookup` and `Update` are `noexcept` and allocation-free (`NOSP_EXPECT_NO_ALLOC`). The memory for the n trees is reported.
6. **Boundary hysteresis.** A flip happens only after the camera has been inside the new region for `K = 3` consecutive frames **or** is at least `m = 1` lookup cell inside it, so the partition does not flicker on a border. Same idea as `SplitStabilizer`; its config type is reused.
7. **Determinism.** The matrix, the selection, the curve and the region map are byte-identical across thread counts and reruns.
8. **Namespaces:** matrix + selector in `nosp::spatial`, runtime cache in `nosp::neural`.

---

## 3. Baseline State (verified 2026-10-06)
- Shared pieces planned in `plane-validity-radius-heatmap`: `ScoreFixedPlane`, the view-independent tree cache, `NeighborhoodSampler`, the flat-pose rule.
- `OrbitRig` (relaxed Fibonacci, `OrbitParams::relaxSteps`); `ViewpointMetricProfiler::GenerateRayGrid`.
- `SplitConstrainedBuilder::BuildWithSplit` (root plane + SAH below) builds a candidate tree.
- `SplitStabilizer` / `SplitStabilizerConfig{consecutiveFrameThreshold = 3, ...}` (`include/nosp/neural/SplitStabilizer.hpp:9-13`).
- `PredictionCache` quantizes position (0.05·R) and angle (2.5°), but caches predictions, not prebuilt trees.
- Model 2 (`model2-learned-lut`): memorizes trajectory poses; its gap-filling on unseen views must be measured (`design_intent.md` §1.2). This entry gives that measurement a non-neural reference.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: `RetentionMatrix`** (`nosp::spatial`)
```cpp
struct PoolCandidate { SplitPlane plane; std::uint16_t categoryId; std::uint32_t sourcePose; }; // sourcePose = UINT32_MAX for axis-grid entries
struct RetentionMatrixConfig { std::uint32_t directions = 1024; std::array<float,3> radiusScales{0.8f,1.0f,1.25f};
                               std::uint32_t rays = 64; float epsFlat = 0.005f; float threshold = 0.90f; std::uint64_t seed = 1337; };
class RetentionMatrix {
public:
    [[nodiscard]] std::uint32_t PoseCount() const noexcept;
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept;
    [[nodiscard]] float Rho(std::uint32_t pose, std::uint32_t cand) const noexcept;       // NaN at flat poses
    [[nodiscard]] bool  Covers(std::uint32_t pose, std::uint32_t cand) const noexcept;
    [[nodiscard]] std::span<const PoolCandidate> Pool() const noexcept;
    static RetentionMatrix Compute(std::span<const Triangle>, std::span<const PoolCandidate>,
                                   const RetentionMatrixConfig&, std::uint32_t threads);
    void Save(const std::filesystem::path&) const;   // .nosprm: magic NOSPRM\0, version, mesh sha256, config, pool, ρ (f32), cover bits, CRC32
    static RetentionMatrix Load(const std::filesystem::path&);
};
```
Storage: ρ as `float32` row-major (3,072 × |Q|; with |Q| ≈ 600 that is ~7.4 MB) plus a packed coverage bitset.

**Stage 1, Item 2: `BucketSelector`** (`nosp::spatial`)
```cpp
struct CoveragePoint { std::uint32_t n; float coverage; float meanBestRho; float p10BestRho; std::uint32_t uncovered; };
struct BucketSelection {
    std::vector<std::uint32_t> buckets;            // indices into the pool, selection order
    std::vector<std::uint16_t> assignment;         // per pose → bucket slot (0..n-1), UINT16_MAX = uncovered
    std::vector<float>         bestRho;            // L(p)
};
struct BucketSuggestion {
    std::vector<CoveragePoint> curve;              // n = 1..nMax
    std::uint32_t kneeN;                           // Kneedle on coverage(n)
    std::optional<std::uint32_t> fullCoverageN;    // empty if no n ≤ nMax covers all of P
    float greedyUpperBoundGap;                     // (1 − 1/e) bound gap reported at kneeN
};
[[nodiscard]] BucketSuggestion SuggestBucketCount(const RetentionMatrix&, std::uint32_t nMax = 32);
[[nodiscard]] BucketSelection  SelectBuckets(const RetentionMatrix&, std::uint32_t n);
```

**Stage 1, Item 3: `BucketPartitionCache`** (`nosp::neural`)
```cpp
struct BucketFileEntry { SplitPlane plane; std::uint16_t categoryId; float regionShare; };
class BucketPartitionCache {
public:
    static BucketPartitionCache Load(const std::filesystem::path& nospbkt, std::span<const Triangle>); // builds all n trees
    [[nodiscard]] std::uint16_t Lookup(const Camera3D&) const noexcept;    // region id, O(1)
    [[nodiscard]] const spatial::FlatBVH& Update(const Camera3D&) noexcept; // applies hysteresis, returns the active tree
    [[nodiscard]] std::uint16_t ActiveBucket() const noexcept;
    [[nodiscard]] const BucketTelemetry& Telemetry() const noexcept;       // flips, held frames, out-of-band lookups
    [[nodiscard]] std::size_t TreeMemoryBytes() const noexcept;
};
```
`.nospbkt`: magic `NOSPBKT\0`, version, mesh sha256, `.nosprm` hash, n, bucket planes, and a **cube-map lookup table** (6 faces × 64 × 64 cells × 3 radius bands → bucket id, 1 byte each ≈ 72 KB) built from the pose assignment by nearest-pose labeling. A camera radius outside [0.8, 1.25]·r₀ clamps to the nearest band and is counted as out-of-band.

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Matrix.** Build the pool (dedupe winners, add the 153 axis candidates). Build every candidate tree once. For each pose, generate its ray grid once and trace every candidate tree and the SAH tree; compute `C_opt(p)` as the minimum over the full labeler at `p` (not only over the pool, so `ρ ≤ 1` is guaranteed and a pool gap shows up as `ρ < 1`). Parallel over poses, ordered by pose id.

**Stage 2, Item 2: Selection.**
1. Greedy max coverage: repeatedly add the candidate that covers the most uncovered poses; tie → higher sum of ρ over all poses → lower index.
2. 1-swap refinement: try replacing each chosen bucket with each unchosen candidate; accept a swap only if coverage rises (tie → mean `L` rises); repeat until no improving swap or 10 passes.
3. Assignment: each pose → the chosen bucket with the highest ρ.
4. Curve for n = 1..nMax; `kneeN` by Kneedle (normalized curve, maximum distance to the chord); `fullCoverageN` = the smallest n with `uncovered == 0`.
5. Report the greedy guarantee honestly: greedy coverage ≥ (1 − 1/e) × optimum. No claim of optimality.

**Stage 2, Item 3: Regions, peaks and valleys.** Region map on the sphere (assignment colored per bucket); landscape `L(p)`; valley list (uncovered poses, plus poses whose region differs from a neighbor's on the Fibonacci adjacency graph). Each bucket gets a "peak" record: its region share, mean ρ inside, and its region center (normalized mean direction).

**Stage 2, Item 4: Executable `nosp_bucket_suggest`.**
```
nosp_bucket_suggest --out DIR [--mesh bunny|PATH] [--dataset X.nospds] [--campaign campaign.json]
                    [--directions 1024] [--rays 64] [--threshold 0.90] [--max-buckets 32]
                    [--buckets n] [--matrix DIR/matrix.nosprm] [--threads T] [--smoke]
```
Outputs: `matrix.nosprm` (reused when `--matrix` is given and its hash matches), `curve.csv`, `suggestion.json` (`kneeN`, `fullCoverageN`, the bound gap), `buckets_knee.nospbkt`, `buckets_full.nospbkt` (when n_full exists) and `buckets_n<k>.nospbkt` for `--buckets k`, `assignment.csv`, `valleys.csv`, `provenance.json`.

**Stage 2, Item 5: Plots.** `plot_buckets.py DIR`: `coverage_curve.png` (coverage and mean ρ vs n, knee and n_full marked); `regions_n<k>.png` (equirectangular, one categorical color per bucket, uncovered poses in a neutral hatch); `landscape_n<k>.png` (`L(p)` sequential palette: peaks bright, valleys dark, 0.90 contour); a 3D region overlay in `nosp_collection_viewer` once it lands.

**Stage 2, Item 6: Held-out and path evaluation.**
- Held-out `P'`: coverage, mean and p10 `L`, assignment accuracy against the best bucket at each `p'`.
- Paths via `nosp_runtime_replay --predictor buckets --buckets FILE` (slow-orbit, fast-orbit, jitter, revisit, teleport) next to `--predictor oracle|model1|model2` and the radius-map gate. Per path: mean `C/C_SAH`, share of frames with ρ ≥ 0.90 against that frame's oracle, inferences (0 for buckets), rebuilds (0 for buckets), flips per second, lookup time, tree memory.

### Stage 3: Verification, Parity & Benchmarking

| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| G | `test_retention_matrix.cpp :: rho_matches_validity_probe` | for 16 (pose, candidate) pairs, `Rho` bit-equals the `PlaneRetentionProbe` value for the same plane and camera |
| G | `... :: own_winner_rho_is_one` | for every pose whose winner is in the pool: `Rho(p, winner) == 1` (or the pose is flat) |
| U | `... :: rho_never_above_one` | `C_opt` is the full-labeler minimum → every non-flat ρ ≤ 1 + 1e-6 |
| U | `... :: pool_dedup` | two winners with equal normal and `d` within tolerance → one pool entry |
| N | `... :: file_crc_and_mesh_mismatch` | a flipped byte or another mesh's sha → load throws with a message |
| D | `... :: thread_invariant` | 1 vs 8 threads → identical `.nosprm` bytes |
| U | `test_bucket_selector.cpp :: greedy_fixture` | hand-built 6-pose × 4-candidate cover table → the expected greedy order, the 1-swap result and `fullCoverageN == 2` |
| U | `... :: curve_monotone` | coverage(n) is non-decreasing in n |
| U | `... :: knee_on_known_curve` | a synthetic saturating curve → the Kneedle knee at the expected n |
| U | `... :: no_full_coverage_reported` | a table where one pose is uncoverable → `fullCoverageN` empty and that pose in `valleys.csv` |
| G | `... :: heldout_is_separate` | `P'` shares no pose with `P` (different seed); the acceptance numbers are read only from the `P'` and path outputs |
| U | `test_bucket_partition_cache.cpp :: lookup_matches_assignment` | every pose in `P` → `Lookup` returns its assigned bucket (cube-map nearest labeling has no error at the sample poses) |
| U | `... :: hysteresis_no_flicker` | a camera oscillating ±0.5 cell across a border for 100 frames → 0 flips; a camera that crosses and stays → exactly 1 flip after K frames |
| U | `... :: flip_is_index_swap` | `NOSP_EXPECT_NO_ALLOC` around 10k `Update` calls including flips; tree addresses stable |
| G | `... :: active_tree_bit_identical` | the active tree equals `BuildWithSplit(bucket plane)` built fresh (node-by-node) |
| N | `... :: out_of_band_counted` | a camera radius of 2·r₀ → clamped band, `outOfBand` incremented |
| V | `nosp_bucket_suggest --smoke` (CTest) | 64 directions × 1 radius × 16 rays, exit 0 |
| I | `... :: bunny_suggest` | bunny, 1,024 directions: all outputs exist; Python readers load them; plots written |
| I | replay, 5 paths × {oracle, buckets@knee, buckets@n_full, model1, model2, radius-map, static SAH} | all CSVs exist; buckets show 0 inferences and 0 rebuilds |
| E | `.ignore/benchmark_results/cached_buckets_bunny.md` | the command; the coverage curve with knee and n_full; bucket planes + region shares; held-out coverage and p10 `L`; the path table; tree memory per n; and the Model 2 vs buckets row (`design_intent.md` §1.2: Model 2 gap-filling, measured) |

---

## 5. Definite Acceptance Criteria
- ρ is bit-identical to the validity probe; the matrix, the selection and the curve are thread-invariant.
- The suggestion reports `kneeN` and `fullCoverageN` (or states that no n ≤ 32 covers every pose, and lists the valleys).
- At the suggested n, on **held-out** poses and on the scripted paths: the share of frames with ρ ≥ 0.90 is reported per path, with 0 inferences and 0 rebuilds, flips only at region changes (no flicker on the jitter path: ≤ 1 flip), and `Update` allocation-free.
- The comparison table vs Model 1, Model 2, the every-frame oracle, static SAH and the radius-map gate exists. **If buckets match or beat Model 2 on held-out poses, the report says plainly that Model 2 adds nothing over a lookup of n planes** on the bunny.
- 0 warnings under MSVC `/W4 /WX`; all tests above pass.

## 6. Risks & Mitigations
- **Small headroom makes everything "covered".** At flat poses any plane passes, which can make n = 1 look sufficient. Mitigation: the curve also reports coverage over **non-flat poses only**, and the flat share is printed next to every number.
- **Matrix cost.** ≈ 3,072 × 600 traces with prebuilt trees. Record the wall time; `--directions 256` for iteration, 1,024 for the evidence run.
- **Region boundaries are where most loss happens.** Mitigation: hysteresis plus the valley list; the path table reports loss on border frames separately.
- **Memory for n trees** grows linearly; it is reported per n so the knee can be weighed against memory.

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_bucket_suggest nosp_retention_matrix_tests nosp_bucket_selector_tests nosp_bucket_partition_cache_tests
ctest --test-dir build -C Release -R "retention_matrix|bucket_selector|bucket_partition_cache|bucket_suggest" --output-on-failure
build\bin\Release\nosp_bucket_suggest.exe --out .ignore\benchmark_results\buckets_bunny --mesh bunny --directions 1024 --rays 64
tools\training\.venv\Scripts\python tools\training\plot_buckets.py .ignore\benchmark_results\buckets_bunny
build\bin\Release\nosp_runtime_replay.exe --predictor buckets --buckets .ignore\benchmark_results\buckets_bunny\buckets_knee.nospbkt --path all
```
