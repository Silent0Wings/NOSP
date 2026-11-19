# Implementation Plan: Path Segment Swap Scheduler (K = 5 cached path-weighted trees, a network predicts when to swap)

**Feature Name:** `path-segment-swap-scheduler`
**Plan Status:** 🟢 Completed — implementation (2026-10-16, build + audit + unit tests; NOT RUN: Gate 1 / training / Gate 2 are tracked by the todo entry `path-segment-swap-scheduler-run`). Deviations: replay = `nosp_swap_scheduler eval`; `write-path` in `nosp_swap_scheduler`; swaps realized at segment granularity (audit finding 1, see `SwapScheduleOracle.hpp`).
**Backlog entry:** `.ignore/todo/todo.md` → section N (entry `path-segment-swap-scheduler`); mirrored in `.ignore/todo/todo_spatial_splitting.md`, `.ignore/todo/todo_models_ml.md`, `.ignore/todo/todo_raylib_integration.md`
**Playground:** `playground/26_path_segment_swap_scheduler/` (governed by `playground/PLAYGROUND_RULES.md`; a `Pipeline` declaration on `playground/_shared/pipeline.py`)
**Depends on:** `path-specialized-partition` (section M: `PathRaySet`, `PathWeightedBuilder`, `.nosppt`; **not built yet**, so it is a hard dependency); `runtime-inference-replay-runner` (replay harness, `RuntimeReplay.hpp`); `dataset-fingerprint-chain` (implemented); `onnxruntime-runtime-bridge` (implemented).
**Compared against:** the best single tree in the bucket (static); the section M single path tree over the whole path (static, no swaps); per-segment greedy argmin (swaps whenever another tree is cheaper, swap cost ignored when deciding); the nominal-path DP schedule replayed by arc position (lookup table); the oracle DP on the actual run (upper bound); `cached-partition-buckets` region switching where that entry has landed.
**Related, not the same:** `cached-partition-buckets` (n root-plane trees, switched by sphere region, no model, all resident); `partitioner-gradient` §J (structure types switched per view; ideas 10–12 ended FAIL / NOTHING TO LEARN); `path-specialized-partition` §M (one tree for the whole path, no switching). This entry is the first one where **a swap has a cost** and **only one tree is resident**, so *when* to swap is a real decision.

**Target Files:**
- `include/nosp/spatial/PathSegmentation.hpp`, `src/spatial/PathSegmentation.cpp` (new: arc-length segments over a pose file, segment fingerprints)
- `include/nosp/spatial/SegmentCostMatrix.hpp`, `src/spatial/SegmentCostMatrix.cpp` (new: per-segment candidate trees, cross-cost matrix `c[tree × segment]`, `.nospscm` file)
- `include/nosp/spatial/SwapBucketBuilder.hpp`, `src/spatial/SwapBucketBuilder.cpp` (new: K-medoids selection over the cost matrix, rebuild of the K trees on their cluster rays, `.nospswb` bucket file)
- `include/nosp/spatial/FlatBvhSerialize.hpp`, `src/spatial/FlatBvhSerialize.cpp` (new: `FlatBVH` ↔ bytes into a pre-reserved buffer; `FlatBVH` has no file format today, `TraversalKernel.hpp:34`)
- `include/nosp/spatial/SwapScheduleOracle.hpp`, `src/spatial/SwapScheduleOracle.cpp` (new: Viterbi DP with swap cost and load lead, regret table per sample)
- `include/nosp/spatial/PathPerturber.hpp`, `src/spatial/PathPerturber.cpp` (new: seeded perturbed runs of a nominal path)
- `include/nosp/neural/SwapScheduler.hpp`, `src/neural/SwapScheduler.cpp` (new: runtime predictor + async prefetch + frame-boundary swap, one resident + one staging slot)
- `src/tools/SwapSchedulerMain.cpp` (new executable `nosp_swap_scheduler`: build bucket, label, evaluate)
- `src/tools/RuntimeReplay.cpp` / `src/tools/RuntimeReplayMain.cpp` (extend: `--predictor swap --bucket FILE --poses FILE`)
- `tools/training/nosp_train/model5_swap_scheduler.py`, `tools/training/train_model5.py`, `tools/training/export_model5_onnx.py`, `tools/training/tests/test_model5.py` (new)
- `tools/training/plot_swap_schedule.py` (new)
- `tests/spatial/test_path_segmentation.cpp`, `tests/spatial/test_segment_cost_matrix.cpp`, `tests/spatial/test_swap_bucket_builder.cpp`, `tests/spatial/test_flatbvh_serialize.cpp`, `tests/spatial/test_swap_schedule_oracle.cpp`, `tests/spatial/test_path_perturber.cpp`, `tests/neural/test_swap_scheduler.cpp` (new)
- `CMakeLists.txt`

**Architectural References:** `architectural_solution.md` §3.1 (composite cost `Ct·box + Ci·tri`, camera ray grid), §3.3 (dual models: memorize vs generalize; this entry tests both regimes), §2 (runtime subgraph: inference off the frame thread, swap at a frame boundary); `design_intent.md` §1.2 (benefits are measured, never assumed; near-ties are expected), §1.3 (small headroom on the bunny); `plan_path_specialized_partition.md` §1.4 (path, ray-entry probability, path cost); `plan_partitioner_gradient.md` (Gate 1 / Gate 2 pattern, expected-cost loss).

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-10-18)
The user supplies a defined camera path. Along that path, **K = 5 spatial partitions of one mesh** are built and cached in a **bucket**. A neural network, trained on data collected along the path, predicts **when a swap should happen**: from segment `n_x` the active partition is swapped for another one at segment `n_y`. The network predicts the optimal swap segment and the partition to swap to.

### 1.2 Decisions (user, 2026-10-18)
| # | Question | Decision |
|---|---|---|
| Q1 | What is one cached partition, and who picks the 5? | **Path-weighted trees** (section M builder). The path is clustered into K = 5 groups of segments offline; one tree is built per group from that group's rays. The system picks them from the path. |
| Q2 | What does a swap cost? | **Load cost, 1 resident.** Only the active tree is resident; the other 4 stay in the bucket. A swap costs a measured load time, and a load must start early enough to finish before `n_y` (prefetch lead). |
| Q3 | What does the network output? | **The next swap event.** At segment `n_x` with active tree `k`: `Δ = n_y − n_x` (or "no swap within the horizon") and `k_to`. |
| Q4 | What must the network generalize to? | **Both regimes:** R1 the same path (held-out half-frame offsets) and R2 perturbed runs of the path (held-out seeds). Each is reported separately. |

### 1.3 Open decisions (owner; plan defaults are used until decided)
| # | Question | Default in this plan |
|---|---|---|
| D1 | Segment count N and how segments are cut | Equal arc length (camera position path length, plus angular change weighted by `R_mesh` so a pure rotation still advances); N swept over {32, 64, 128}, 64 reported as the headline |
| D2 | Swap cost unit: exchange rate `λ` between load time and traversal cost | `C_swap(b) = λ · t_load(b)`, with `t_load` measured (ms) and `λ` swept over {0, 0.25, 1, 4, 16}× the median per-segment cost of the static best tree per ms. No λ is claimed before the sweep. `λ = 0` is the "free swap" control. |
| D3 | Where the bucket lives (what "load" means) | On disk as one `.nospswb` file; a load = read + deserialize one tree into the pre-reserved staging slot on a worker thread. RAM-resident bytes (copy only) is a second mode, `--bucket-store ram`. |
| D4 | Frame rate used to convert load time to frames | 60 fps; `L_load(b) = ceil(t_load(b) / frame_ms)` |
| D5 | Perturbation ranges for R2 | speed ×[0.5, 2] (piecewise-constant re-timing per segment), lateral offset ≤ 0.25·`R_mesh`, look jitter ≤ 8°, all seeded |
| D6 | Network horizon H | 8 segments; `Δ ∈ {0..H−1} ∪ {none}` |
| D7 | Workload | Primary-ray composite traversal cost (same as section M D1). Frustum-culling cost is reported as a second column, not gated. |
| D8 | Gate 1 threshold | ≥ 1 % pooled `J` reduction of the oracle DP vs **both** static baselines, in at least one regime (same pooled rule the owner set for idea 10 on 2026-10-17) |

### 1.4 Definitions
- **Mesh** `M`: the bunny (`external/3d/bunny.obj.txt`) by default; any mesh through `--mesh`. Fingerprinted by sha256.
- **Path** `Π = (π_1 … π_F)`: an ordered pose file read by `ReadPosesCsv` (`include/nosp/spatial/DatasetProvenance.hpp:159`); its sha256 is in every output.
- **Segments** `S_1 … S_N`: contiguous frame ranges with equal arc length (D1). `seg(f)` is the segment that frame `f` belongs to.
- **Frame rays** `rays_f`: the labeler's `W×H` camera ray grid at `π_f` (default 64×64), the same grid as section M.
- **Candidate trees** `U_1 … U_N`: `U_i = PathWeightedBuilder(M, rays of S_i, α)`, one per segment.
- **Cross-cost matrix** `c[i, s] = Σ_{f∈S_s} CompositeTraversalCost(TraceRaySet(U_i, rays_f))`, an N × N matrix.
- **Bucket** `B = {T_1 … T_K}`, K = 5. The K medoid segment groups `G_1 … G_K` come from K-medoids on `c` (§4 Stage 2, Item 2); `T_k = PathWeightedBuilder(M, rays of G_k, α)`. A group does not have to be contiguous, so a tree can serve a revisit.
- **Bucket cost** `C[k, s] = Σ_{f∈S_s} CompositeTraversalCost(TraceRaySet(T_k, rays_f))`.
- **Load time** `t_load(k)`: the measured median of 31 loads of `T_k` from the bucket store into the staging slot (AC power recorded). `L_load(k) = ceil(t_load(k)/frame_ms)` frames.
- **Schedule** `σ : {1..N} → {1..K}`, the active tree per segment. A **swap event** `e = (n_x → n_y, k_from → k_to)`: the load of `k_to` starts at the beginning of `n_x`, and `k_to` becomes active at the first frame of `n_y`. The event is **feasible** if the frames from the start of `n_x` to the start of `n_y` are at least `L_load(k_to)`.
- **Objective** `J(σ) = Σ_s C[σ(s), s] + λ · Σ_{s: σ(s) ≠ σ(s−1)} t_load(σ(s))`, counted only over feasible schedules. With one staging slot, at most one load is in flight, so a new load cannot start before the previous one has finished.
- **Realized cost** on a run: the cost of the frames actually traced with whichever tree was resident at each frame. A late load means the old tree is kept until the load finishes; that is charged as it happened, never as if the swap had been on time. `stall frames` = the frames run on the wrong tree because a load was late.
- **Oracle** `σ*`: `argmin J` by DP over (segment, active tree, in-flight load) states (§4 Stage 2, Item 4).
- **Regret** `ρ(σ̂) = (J_real(σ̂) − J(σ*)) / J(σ*)`.
- **Regimes:** **R1** (same path): train on the nominal frames; test on half-frame poses `π_{f+½}` (position lerp, orientation slerp), never seen. **R2** (perturbed): train on runs `r = 1..R_train` of `PathPerturber(Π, seed_r)`; test on held-out seeds. Each run has its own oracle `σ*_r`.

### 1.5 Goals
1. `nosp_swap_scheduler build` produces the bucket (`.nospswb`, K = 5 trees + provenance) and the cross-cost matrix for a pose file.
2. `nosp_swap_scheduler label` produces per-run oracle schedules, swap events and regret tables for R1 and R2 (`.nospsws` dataset).
3. **Gate 1** (no training before it): the oracle schedule beats the best single bucket tree and the section M whole-path tree by ≥ 1 % pooled `J` (D8), per regime and per λ. If it does not, the entry records NOTHING TO LEARN and stops.
4. Model 5 (swap-event network), trained and exported to ONNX; 3 seeds.
5. A runtime `SwapScheduler` (inference off the frame thread, async prefetch, frame-boundary swap, zero allocation), replayed on R1 and R2 against every baseline.
6. A report with regret, stall frames, swap count, resident memory and inference time, per regime, N and λ.

### 1.6 Non-Goals
- No unseen paths (a different path around the same mesh). That was the third Q4 option and was not chosen; it can be a follow-up.
- No K sweep in the acceptance run: K = 5 is the user's contract. K ∈ {2..8} is reported as an informational curve only, if time allows (ask first).
- No mesh deformation, no multi-mesh scenes.
- No optimality claim for the bucket selection (K-medoids is a heuristic); the DP oracle is exact only **given** the bucket.
- No GPU upload. The trees are CPU traversal structures; "load" is the D3 store → staging slot transfer. A GPU-resident variant would be a separate entry.

---

## 2. Architectural Principles & Golden Rules
1. **One cost instrument.** Every number comes from `TraceRaySet` + `CompositeTraversalCost` (`TraversalKernel.hpp:197`, `:71`) on identical ray spans. Box tests alone are never reported as the result.
2. **Swap cost is measured, never assumed.** `t_load` is timed on the real store with AC power recorded (memory: check power before timing). `λ` is swept, so no single exchange rate decides the verdict.
3. **Realized, not intended.** Every schedule is scored on what was actually resident at each frame. A late prefetch shows up as stall frames and higher cost, never as zero.
4. **Gate before training.** Gate 1 decides whether there is anything to learn. A negative Gate 1 closes the entry with a recorded result (same rule as §J ideas 10–12).
5. **Lookup tables are entrants.** In R1 the nominal-path DP schedule replayed by arc position is the baseline the network must beat; if the two tie, the report says plainly that the network adds nothing on a fixed path.
6. **Held-out is separate.** R1 half-frame poses and R2 held-out seeds are never seen by the bucket builder, the labeler's training split, or the model. A test asserts this.
7. **Zero allocation on the frame thread.** `SwapScheduler::Update` is `noexcept` and allocation-free (`NOSP_EXPECT_NO_ALLOC`). The resident and staging slots are reserved at load time to the largest tree in the bucket. A swap exchanges slot indices at a frame boundary. Inference and loading run on a worker thread (same pattern as `ModelHotReload`'s worker-thread build and warm-up).
8. **RAII.** The ONNX session (`OnnxRuntimeBridge`), the worker thread and the bucket file handle are owned by RAII members with deterministic destructors; the worker is joined in the destructor.
9. **Fingerprint chain.** `.nospswb`, `.nospscm`, `.nospsws` and the ONNX metadata all carry the mesh sha256, pose-file sha256, N, K, α and the ray grid size. A mismatch on load → exit 2, never silent use.
10. **Determinism.** The bucket, matrix, oracle and dataset are byte-identical across runs and thread counts (fixed-order reductions).
11. **Namespaces:** segmentation, matrix, bucket, serializer, oracle and perturber in `nosp::spatial`; runtime scheduler in `nosp::neural`.
12. **Long runs need the owner's OK** (memory: no long re-runs without asking). The smoke and quick modes run freely; the full run is proposed with a measured time estimate first.

---

## 3. Baseline State (verified 2026-10-18 in the working tree)
- Pose IO exists: `ReadPosesCsv` / its writer (`include/nosp/spatial/DatasetProvenance.hpp:153-159`).
- Cost: `TraceRaySet` (`TraversalKernel.hpp:197`), `CompositeTraversalCost` (`:71`, `:79`), `FlatBVH { nodes, primIndices }` (`:34`). **No serializer for `FlatBVH` exists** (no Save/Load in `TraversalKernel.hpp` or `SplitConstrainedBuilder.hpp`), so Stage 1 Item 4 adds one.
- Paths: `OrbitTrajectory::GreatCircle` / `Helix` (`include/nosp/camera/OrbitTrajectory.hpp:48-54`); replay paths `ReplayPath {Static, SlowOrbit, FastOrbit, Jitter, Revisit, Teleport}` (`include/nosp/neural/RuntimeReplay.hpp:29`). None of them takes a pose file today; Stage 2 Item 7 adds `--poses`.
- Runtime patterns to reuse: `ModelHotReload` (worker-thread build, warm-up, deferred release; `include/nosp/neural/ModelHotReload.hpp:35`), `DynamicPartitionController` double-buffered refit (reserved to the 2N−1 node bound), `SplitStabilizer` hysteresis config.
- **Not built:** section M `PathRaySet`, `PathWeightedBuilder`, `.nosppt` (`plan_path_specialized_partition.md`). This entry starts after section M Stage 1–2 lands. Until then, Stage 1 Items 1, 4, 5, 6 (segmentation, serializer, oracle, perturber) can be built and tested with `BuildDefaultSAH` / `BuildWithSplit` trees as stand-ins, which tests the mechanics but **not** the idea.
- Prior evidence that bounds expectations: §J ideas 10–12 (per-view structure switching) FAIL / NOTHING TO LEARN; bunny root-split headroom ~2–6 % (`design_intent.md` §1.3). This entry's swaps change whole path-weighted trees, so its ceiling differs and is measured by Gate 1, not assumed either way.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: `PathSegmentation`** (`nosp::spatial`)
```cpp
struct SegmentationConfig { std::uint32_t segments = 64; float angularWeight = 1.0f; }; // angular term scaled by R_mesh
struct PathSegment { std::uint32_t firstFrame; std::uint32_t frameCount; float arcStart; float arcEnd; };
class PathSegmentation {
public:
    static PathSegmentation Build(std::span<const camera::OrbitPose> poses, float meshRadius, const SegmentationConfig&);
    [[nodiscard]] std::span<const PathSegment> Segments() const noexcept;
    [[nodiscard]] std::uint32_t SegmentOfFrame(std::uint32_t frame) const noexcept;  // O(1) table
    [[nodiscard]] std::uint32_t SegmentOfArc(float arc01) const noexcept;            // for replays by arc position
    [[nodiscard]] std::array<std::uint8_t, 32> Fingerprint() const noexcept;          // pose sha256 + config
};
```
Every segment has at least 1 frame; when `F < N`, building is refused (exit 2).

**Stage 1, Item 2: `SegmentCostMatrix`** (`nosp::spatial`)
```cpp
struct SegmentCostConfig { std::uint32_t rayW = 64, rayH = 64; float alpha = 0.75f; std::uint32_t kMin = 1; float ct = 1.0f, ci = 1.2f; };
class SegmentCostMatrix {
public:
    static SegmentCostMatrix Compute(std::span<const Triangle>, std::span<const camera::OrbitPose>, const PathSegmentation&,
                                     const SegmentCostConfig&, std::uint32_t threads);
    [[nodiscard]] double Cost(std::uint32_t tree, std::uint32_t segment) const noexcept; // c[i, s]
    [[nodiscard]] std::uint32_t Size() const noexcept;                                   // N
    void Save(const std::filesystem::path&) const;  // .nospscm: magic NOSPSCM\0, version, fingerprints, config, f64 N×N, CRC32
    static SegmentCostMatrix Load(const std::filesystem::path&);
};
```
`alpha` defaults to the best held-out α from section M's sweep once it exists; until then 0.75 with the value recorded.

**Stage 1, Item 3: `SwapBucket` + `SwapBucketBuilder`** (`nosp::spatial`)
```cpp
struct SwapBucketEntry { std::uint32_t medoidSegment; std::vector<std::uint32_t> segments; std::uint64_t byteSize; };
struct SwapBucket {
    std::array<SwapBucketEntry, 5> entries;       // K = 5 (compile-time contract; K-sweep builds use the dynamic overload)
    std::vector<double> cost;                     // C[k, s], K × N row-major
};
[[nodiscard]] SwapBucket BuildSwapBucket(std::span<const Triangle>, std::span<const camera::OrbitPose>, const PathSegmentation&,
                                         const SegmentCostMatrix&, const SegmentCostConfig&, std::uint64_t seed);
void SaveSwapBucket(const std::filesystem::path& nospswb, const SwapBucket&, std::span<const FlatBVH> trees); // offsets table + serialized trees
```
`.nospswb`: magic `NOSPSWB\0`, version, fingerprints, K, N, per-tree byte offset + size + CRC32, the cost table `C`, then the serialized trees, so that one tree can be read alone.

**Stage 1, Item 4: `FlatBvhSerialize`** (`nosp::spatial`)
```cpp
[[nodiscard]] std::uint64_t SerializedSize(const FlatBVH&) noexcept;
void SerializeInto(const FlatBVH&, std::span<std::byte> out);                       // exact size, no allocation
[[nodiscard]] bool DeserializeInto(std::span<const std::byte> in, FlatBVH& reserved) noexcept; // no growth if reserved ≥ size; false on CRC / size mismatch
```

**Stage 1, Item 5: `SwapScheduleOracle`** (`nosp::spatial`)
```cpp
struct SwapCostModel { std::array<double, 5> loadMs; double lambda; double frameMs = 1000.0 / 60.0; };
struct SwapEvent { std::uint32_t issueSegment; std::uint32_t activateSegment; std::uint8_t from; std::uint8_t to; };
struct OracleSchedule { std::vector<std::uint8_t> active; std::vector<SwapEvent> events; double objective; };
[[nodiscard]] OracleSchedule SolveSwapSchedule(std::span<const double> costKxN, const PathSegmentation&,
                                               const SwapCostModel&, std::uint8_t initialTree);
[[nodiscard]] double RealizedCost(std::span<const double> perFrameCostKxF, std::span<const SwapEvent> issued,
                                  const PathSegmentation&, const SwapCostModel&, std::uint32_t* stallFrames) noexcept;
// Per-sample regret table for training: for segment n_x and active k, the J increase of choosing (Δ, k_to) then acting optimally.
void RegretTable(const OracleSchedule&, std::span<const double> costKxN, const PathSegmentation&, const SwapCostModel&,
                 std::uint32_t horizon, std::span<float> out /* N × K × (H+1) × K */);
```

**Stage 1, Item 6: `PathPerturber`** (`nosp::spatial`)
```cpp
struct PerturbConfig { float speedMin = 0.5f, speedMax = 2.0f; float lateralMax = 0.25f; float lookJitterDeg = 8.0f; };
[[nodiscard]] std::vector<camera::OrbitPose> PerturbPath(std::span<const camera::OrbitPose> nominal, float meshRadius,
                                                         const PerturbConfig&, std::uint64_t seed);
[[nodiscard]] std::vector<camera::OrbitPose> HalfFramePath(std::span<const camera::OrbitPose> nominal); // R1 held-out
```
A perturbed run keeps the nominal segmentation by arc position (`SegmentOfArc`), so `n_x` / `n_y` mean the same place on the path in every run; the number of frames per segment changes with speed.

**Stage 1, Item 7: `SwapScheduler`** (`nosp::neural`)
```cpp
struct SwapSchedulerConfig { std::uint32_t horizon = 8; bool useNetwork = true; /* false = replay a fixed schedule (lookup entrant) */ };
struct SwapTelemetry { std::uint32_t swaps, lateLoads, stallFrames, inferences; double inferP99Us, loadP99Ms; };
class SwapScheduler {
public:
    static SwapScheduler Load(const std::filesystem::path& nospswb, const std::filesystem::path& onnx,
                              const PathSegmentation&, const SwapSchedulerConfig&);  // reserves both slots to the largest tree
    [[nodiscard]] const spatial::FlatBVH& Update(const Camera3D&, float arc01) noexcept; // frame thread: no alloc, no block
    [[nodiscard]] std::uint8_t ActiveTree() const noexcept;
    [[nodiscard]] const SwapTelemetry& Telemetry() const noexcept;
    [[nodiscard]] std::size_t ResidentBytes() const noexcept;                          // resident + staging
    ~SwapScheduler();                                                                   // joins the worker
};
```
ONNX contract (Model 5): input `swap_features [B, F_in]` (float32), outputs `delta_logits [B, H+1]` (index H = no swap within the horizon) and `target_logits [B, K]`. Metadata carries the fingerprints, H, K and the feature layout version.

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Segmentation and candidate trees.** Arc length `a(f) = Σ ‖p_f − p_{f−1}‖ + w·R_mesh·∠(d_f, d_{f−1})`; cut at `N` equal arc quantiles. Build `U_i` for each segment with `PathWeightedBuilder` on that segment's rays (section M). Trace every `U_i` on every segment's rays to fill `c`. Cost: N builds + N²·(frames/segment) traces; at N = 64 this is ~64 builds and 64 × F ray-grid traces. The time is measured in the quick mode and reported before a full run.

**Stage 2, Item 2: Bucket selection (K = 5).** K-medoids (PAM: BUILD + SWAP) on the asymmetric cost `d(i, s) = c[i, s] / c[s, s] − 1` (how much worse tree `i` is on segment `s` than that segment's own tree), with a fixed seed and lowest-index tie breaking. Each medoid's group is the set of segments assigned to it. Rebuild `T_k` on the pooled rays of `G_k` (pooled tree, not the medoid's own tree; both are scored and the better one per group is kept, with the choice recorded). Fill `C[k, s]`.

**Stage 2, Item 3: Load timing.** Serialize the trees into `.nospswb`. Time 31 loads of each tree (disk store: read + `DeserializeInto`; RAM store: copy + `DeserializeInto`) into a reserved slot; take the median and p99. Record machine, power state and store mode.

**Stage 2, Item 4: Oracle DP.** The state at the start of segment `s` is `(active a, inflight b or none, framesLeft)`. `framesLeft` is bucketed to the segment grid (a load issued at the start of segment `x` is ready at the start of the first segment `y` whose start frame is ≥ `start(x) + L_load(b)`), which keeps the state space at `K·(K+1)·(H+1)` per segment. Transitions: keep; issue a load of `b ≠ a` (only when nothing is in flight); activate a finished load. Cost per segment `C[a, s]`, plus `λ·t_load(b)` when the load is issued. The DP is exact on this discretization; a test compares it with brute-force enumeration on small N (§Stage 3). The swap events come from the backtrack.

**Stage 2, Item 5: Dataset `.nospsws`.** For each run (R1 nominal and half-frame; R2 seeds) and each segment: features, the oracle label `(Δ*, k_to*)`, and the regret table row. Features `F_in` (layout v1): camera position relative to the mesh center / `R_mesh` (3), view direction (3), velocity over the last segment (3), arc position `u` (1), `sin/cos` of `2π·u·{1,2,4}` (6), active tree one-hot (K), segments since the last swap / H (1), in-flight flag (1). The layout version is in the file and in the ONNX metadata. Splits: R1 train = nominal frames, test = half-frame; R2 train seeds 0..R_train−1 (default R_train = 64), validation 8 seeds, test 32 held-out seeds. Raw per-segment costs are stored so λ can be swept without collecting again.

**Stage 2, Item 6: Model 5 (Python).** A small MLP with two heads (`delta_logits`, `target_logits`). Loss: **expected regret**, `Σ_{Δ,k} p(Δ) p(k) · regret[Δ, k]` from the regret table, plus 0.1 × cross-entropy on the oracle label for stability (weight recorded). 3 seeds; early stopping on validation regret. One model per regime (R1, R2), plus an R2 model tested on R1 (cross-check). Ablations: no arc features (does it read pose or memorize `u`?), no active-tree input, no velocity. Export to ONNX, with a Python-vs-ONNX logit parity test (max abs diff ≤ 1e-5).

**Stage 2, Item 7: Runtime `SwapScheduler` + replay.** At each segment boundary the frame thread posts the features to the worker (lock-free single-slot mailbox). The worker runs inference; if `Δ̂ = 0` or the predicted ready time would be late, it starts loading `k_to` into the staging slot right away; otherwise it waits and re-infers at the next boundary. When the load has finished and the current frame is the first frame of the target segment, `Update` swaps the slot indices. A load that finishes late activates at the next frame boundary and the frames in between are counted as stall frames. `nosp_runtime_replay --predictor swap --bucket FILE --poses FILE` replays a pose file (nominal, half-frame or perturbed) and writes a per-frame CSV: resident tree, cost, stall flag, inference µs, load ms.

**Stage 2, Item 8: Executable `nosp_swap_scheduler`.**
```
nosp_swap_scheduler build  --poses PATH.csv --mesh bunny|PATH --out DIR [--segments 64] [--alpha A] [--rays 64] [--threads T] [--smoke]
nosp_swap_scheduler label  --bucket DIR/bucket.nospswb --poses PATH.csv --out DIR [--runs 64] [--heldout 32] [--lambda-sweep] [--store disk|ram]
nosp_swap_scheduler gate1  --dataset DIR/schedule.nospsws --out DIR
nosp_swap_scheduler eval   --dataset DIR/schedule.nospsws --onnx MODEL5.onnx --out DIR
```
Outputs: `cost_matrix.nospscm`, `bucket.nospswb`, `load_times.csv`, `schedule.nospsws`, `gate1.json`, `eval_<regime>.csv`, `provenance.json`.

**Stage 2, Item 9: Plots.** `plot_swap_schedule.py DIR`: a path timeline (segments on x; oracle active tree vs network vs greedy vs lookup as colored bands; swap issue and activation marks; stall frames in red); the cross-cost heat map with the medoid groups; regret vs λ per regime; a 3D path trail colored by the active tree (in the raylib replay visual once `--visual` exists for this predictor).

**Stage 2, Item 10: Playground flow `26_path_segment_swap_scheduler`.** A `Pipeline` declaration: `build → label → gate1 → (train → export → eval)` with `run_all.bat` exit codes 0 PASS / 4 FAIL / 3 INCOMPLETE / 1 ERROR / 2 env; `reports/verdict.json` via `flow_common.write_verdict`. Gate 1 NOTHING TO LEARN → exit 4 and no training (unless forced and recorded). Quick mode: N = 16, 16×16 rays, 8 R2 runs.

### Stage 3: Verification, Parity & Benchmarking

| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_path_segmentation.cpp :: equal_arc_cut` | a straight constant-speed path of 640 frames, N = 64 → every segment has 10 frames; arc boundaries equal within 1e-6 |
| U | `... :: rotation_advances_arc` | a pure in-place rotation advances the arc (angular term), so segments are not empty |
| N | `... :: too_few_frames_refused` | F < N → refused with a message |
| G | `test_segment_cost_matrix.cpp :: diag_matches_section_m` | `c[s, s]` bit-equals section M's `C_path` for that segment's tree on the same rays |
| G | `... :: costs_from_trace_ray_set` | 8 random cells recomputed with `TraceRaySet` + `CompositeTraversalCost` directly → bit-equal |
| D | `... :: thread_invariant` | 1 vs 8 threads → identical `.nospscm` bytes |
| U | `test_swap_bucket_builder.cpp :: pam_fixture` | a hand-built 8 × 8 cost table with 2 obvious clusters, K = 2 → expected medoids and groups |
| U | `... :: k_is_five` | the bunny smoke bucket has exactly 5 trees, every segment in exactly one group |
| G | `... :: bucket_tree_equals_fresh_build` | each `T_k` deserialized from `.nospswb` equals `PathWeightedBuilder` on `G_k` rays (node-by-node) |
| U | `test_flatbvh_serialize.cpp :: round_trip` | serialize → deserialize equals the source (nodes, prims); `TraceRaySet` stats equal |
| U | `... :: no_alloc_when_reserved` | `NOSP_EXPECT_NO_ALLOC` around `DeserializeInto` into a slot reserved to the largest tree |
| N | `... :: corrupt_refused` | a flipped byte → `false`, slot unchanged |
| U | `test_swap_schedule_oracle.cpp :: dp_equals_bruteforce` | N ≤ 8, K = 3, random costs and load times, 200 cases → DP objective equals exhaustive enumeration of feasible schedules |
| U | `... :: lambda_zero_free_swap` | λ = 0 and `L_load = 0` → the oracle equals per-segment argmin |
| U | `... :: huge_lambda_no_swap` | λ → ∞ → zero swaps, oracle = best single tree |
| U | `... :: late_load_charged` | an issued swap with `L_load` larger than the gap → `RealizedCost` counts the stall frames on the old tree; never cheaper than on time |
| U | `... :: one_load_in_flight` | a schedule with two overlapping loads is infeasible (rejected by DP and by `RealizedCost`) |
| U | `test_path_perturber.cpp :: seeded_and_bounded` | same seed → identical poses; offsets ≤ 0.25·R; jitter ≤ 8°; speed within [0.5, 2] |
| G | `... :: heldout_disjoint` | the R1 half-frame poses and R2 held-out seeds share no pose with any training run, the bucket's rays or the training split |
| U | `test_swap_scheduler.cpp :: update_no_alloc` | `NOSP_EXPECT_NO_ALLOC` around 10k `Update` calls including ≥ 5 swaps |
| U | `... :: swap_at_frame_boundary` | a swap changes `ActiveTree` only between frames; the resident tree's address is one of the two reserved slots |
| G | `... :: replay_matches_offline` | replaying a fixed schedule (`useNetwork = false`) → per-frame costs equal `RealizedCost` for the same events |
| N | `... :: fingerprint_mismatch` | a bucket for another mesh or pose file, or an ONNX with other K / H / layout → refused (exit 2) |
| U | `tools/training/tests/test_model5.py` | `.nospsws` reader `itemsize` assert; loss = expected regret on a hand table; ONNX parity ≤ 1e-5 |
| D | `test_model5.py :: deterministic_training` | same seed → identical weights and ONNX hash |
| V | `nosp_swap_scheduler build --smoke` (CTest, smoke label) | N = 16, 16×16 rays, exit 0, all outputs exist |
| I | `... :: bunny_quick` | quick mode end to end on a bunny great-circle path: bucket, labels, Gate 1 JSON |
| E | `.ignore/benchmark_results/path_segment_swap_scheduler.md` | per regime × N × λ: `J` of oracle, network, lookup, greedy, best bucket tree, section M whole-path tree; regret, stall frames, swaps; load times; resident bytes (2 slots) vs all 5; inference p99; machine + power state |

Paths for `I` / `E`: the bunny `front_arc` (expected to need few swaps), a full `great_circle`, a `helix` across both hemispheres, and one authored fly-through with a revisit (tests non-contiguous groups). All are pose files written by section M's `--write-path`.

---

## 5. Definite Acceptance Criteria
1. **Mechanics:** every Stage 3 test passes; the DP equals brute force; the bucket file round-trips; 0 warnings under MSVC `/W4 /WX`; `SwapScheduler::Update` is allocation-free.
2. **Gate 1 is recorded** per regime and λ: oracle `J` vs the best single bucket tree and vs the section M whole-path tree. If the oracle gains < 1 % pooled against both in every regime (D8), the verdict is **NOTHING TO LEARN** and the entry closes with that result (no training).
3. **If trained (Gate 2):**
   - R2 (perturbed): over 3 seeds and the 32 held-out runs, the network's pooled realized `J` beats the nominal-path DP schedule replayed by arc position by ≥ 0.5 %, and its pooled regret vs the per-run oracle is reported.
   - R1 (same path): the network vs the lookup schedule on half-frame poses is reported either way. If it does not beat the lookup, the report states that **on a fixed path the network adds nothing over the oracle lookup table**.
   - Stall frames ≤ 1 % of frames at the reported λ; inference p99 < 0.1 ms; resident memory = 2 tree slots, reported next to all-5-resident memory.
4. Results are reported only at the scope measured (mesh, paths, N, λ, store mode, power state); nothing is claimed beyond those.

## 6. Risks & Mitigations
| # | Risk | Mitigation |
|---|---|---|
| R1 | Bunny headroom is small, so 5 trees may barely differ (§J ideas 10–12 precedent) | Gate 1 before any training; the front-arc / revisit paths are where differences should be largest; the result is recorded either way |
| R2 | Load time is so small (bunny trees are a few hundred KB) that the swap is effectively free, so the problem becomes argmin | λ sweep covers that case explicitly (λ = 0 control); the disk store plus the λ sweep make the trade-off visible; if every λ that matches measured load times gives zero regret for greedy, that is reported |
| R3 | The network memorizes arc position `u` instead of reading the pose | The no-arc-features ablation; R2 perturbations change frames per segment and lateral position, so a pure-`u` model can be told apart |
| R4 | Depends on unbuilt section M | Mechanics (Items 1, 4, 5, 6) are built and tested first with SAH / split trees as stand-ins, labeled as stand-ins in every output |
| R5 | N² trace cost for the matrix | Quick mode first; the measured time is reported and the owner is asked before the full run |
| R6 | DP discretization (loads finish on segment boundaries) differs from the per-frame reality | `RealizedCost` is per frame and is what is reported; a test checks that DP `J` and realized `J` of the oracle events agree when load times are multiples of segment length |
| R7 | Timing noise (laptop on battery throttles ~3×) | Record AC and power state before every load-time measurement; repeat 31 times, report median and p99 |

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_swap_scheduler nosp_runtime_replay nosp_path_segmentation_tests nosp_segment_cost_matrix_tests nosp_swap_bucket_builder_tests nosp_flatbvh_serialize_tests nosp_swap_schedule_oracle_tests nosp_path_perturber_tests nosp_swap_scheduler_tests
ctest --test-dir build -C Release -R "path_segmentation|segment_cost_matrix|swap_bucket|flatbvh_serialize|swap_schedule_oracle|path_perturber|swap_scheduler" --output-on-failure
build\bin\nosp_path_tree.exe --write-path great_circle --mesh external/3d/bunny.obj.txt --frames 720 --out build\swap\great_circle.poses
build\bin\nosp_swap_scheduler.exe build --poses build\swap\great_circle.poses --mesh bunny --out build\swap\gc --smoke
build\bin\nosp_swap_scheduler.exe label --bucket build\swap\gc\bucket.nospswb --poses build\swap\great_circle.poses --out build\swap\gc --lambda-sweep
build\bin\nosp_swap_scheduler.exe gate1 --dataset build\swap\gc\schedule.nospsws --out build\swap\gc
playground\26_path_segment_swap_scheduler\run_all.bat quick
```
