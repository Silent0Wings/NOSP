# Implementation Plan: Hierarchical Split Recursion

> **Component:** `hierarchical-split-recursion` | **Difficulty:** Hard | **Effort:** Medium
> **Source Target:** `include/nosp/spatial/HierarchicalLabeler.hpp`, `src/spatial/HierarchicalLabeler.cpp`, `tests/spatial/test_hierarchical_labeler.cpp`, `CMakeLists.txt` (CTest registration)
> **Traceability:**
> - **Todo Item:** hierarchical-split-recursion (todo_spatial_splitting.md L80, todo.md L458)
> - **Spec Decision:** [.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md](../todo/ambiguity/ambiguity_hierarchical_recursion.md) — RESOLVED: clamped dynamic depth [1, 3] + greedy recursive ray filtering
> - **Status:** 🟢 Completed 2026-10-06 (all stages verified; see §5 stage notes and the Status notes in `todo_spatial_splitting.md` / `todo.md`)

---

## 1. Goals

Extend ground-truth labeling from the single root split produced by
`batch-data-collector` to a **greedy top-down tree of view-optimal labels**
up to depth D ∈ [1, 3], so multi-level spatial partitioning has per-node
training targets:

- Every **internal node** of the tree carries `(axis, t, cost, sahCost,
  headroomPct, 153-float costVector)` measured **locally** against the ray
  subset that actually penetrates that node's bounding box.
- Depth adapts per viewpoint to **screen-space instance size**: small/distant
  instances clamp to D = 1 (one primary split, 2 leaf boxes); large/near
  instances expand to D = 3 (up to 7 internal nodes, 8 leaf boxes).
- Complexity is strictly bounded: O(rays × candidates) per level, never an
  exponential joint search across levels.

## 2. Non-goals

- **No per-node view-depth (camera-relative slider) labels.** The flat v2
  `DatasetRecord` already exports the root depth label and no consumer yet
  exists for a per-node depth slider; the labeler therefore forces
  `EvaluatorConfig::viewDepthSteps = 0` by construction — a SCOPE
  decision, not a workaround. (Since the evaluator's camera-parameter
  refactor, depth intervals come from an explicitly passed camera rather
  than ray-grid pose recovery, so nothing about ray-subset shape forces
  this; it stays off because this entry exports the axis family only.)
- **No changes to `DatasetSchema.hpp`** — the v2 record layout and its
  Python reader are a frozen contract; the exporter writes its own
  independently versioned file (stage 5).
- **No `BatchDataCollector` / `nosp_datagen` CLI integration** in this
  entry; the cached-ray entry point exists so that integration is a later,
  mechanical step.
- **No Python-side hierarchical reader** (follow-up task once the exporter
  format settles).

---

## 3. API contract (frozen)

```cpp
// include/nosp/spatial/HierarchicalLabeler.hpp
namespace nosp::spatial {

inline constexpr std::uint32_t kHierMinDepth         = 1;   // D_min
inline constexpr std::uint32_t kHierMaxDepth         = 3;   // D_max
inline constexpr std::uint32_t kHierMinLeafTriangles = 64;  // N_Delta termination
inline constexpr std::uint32_t kHierMaxTreeNodes     = 15;  // 2^(D_max+1) - 1
inline constexpr std::uint32_t kInvalidLabelNode     = 0xFFFFFFFFu;

struct HierarchicalLabelerConfig {
    std::uint32_t minDepth = kHierMinDepth;
    std::uint32_t maxDepth = kHierMaxDepth;
    std::uint32_t minLeafTriangles = kHierMinLeafTriangles;
    float footprintSmallMax  = 0.06f;  // root screen coverage below this -> D = minDepth
    float footprintMediumMax = 0.30f;  // below this -> minDepth+1, otherwise -> maxDepth
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio;
    EvaluatorConfig evaluator{};       // stepCount = 50 -> 153 candidates;
                                       // the labeler forces viewDepthSteps = 0
};

struct LabelNode {
    BoundingBox bounds{};              // tight AABB of this node's triangles
    std::uint32_t depth = 0;           // 0 = root
    std::uint32_t parent = kInvalidLabelNode;
    std::uint32_t child[2] = { kInvalidLabelNode, kInvalidLabelNode };
    std::int32_t  axis = -1;           // -1 => leaf / no valid split
    float t = 0.5f;                    // normalized offset within THIS node's bounds
    float cost = std::numeric_limits<float>::infinity();
    float sahCost = 0.0f;              // unconstrained SAH baseline over this node's rays
    float headroomPct = 0.0f;
    bool  nearTie = false;
    std::uint32_t triCount = 0;
    std::uint32_t rayCount = 0;        // penetrating rays used to score this node
    bool isLeaf = true;
    std::vector<float> costVector;     // 153 entries iff a split was scored here, else empty
};

struct HierarchicalLabel {
    std::vector<LabelNode> nodes;      // preorder; nodes[0] = root
    std::uint32_t appliedDepth = 0;    // depth actually expanded (<= clamped D)
    float footprint = 0.0f;            // root screen coverage in [0, 1]
    bool valid = false;                // false only when the scene was empty
};

class HierarchicalLabeler {
public:
    // Screen-space footprint -> clamped depth in [minDepth, maxDepth].
    [[nodiscard]] static std::uint32_t ClampDepth(
        float footprint, const HierarchicalLabelerConfig& cfg);

    // Sub-task `recursive-ray-filter`: indices (into `rays`) of every ray
    // that penetrates `box`; input order preserved, deterministic.
    [[nodiscard]] static std::vector<std::uint32_t> FilterRaysToBox(
        std::span<const Ray> rays, const BoundingBox& box);

    // Full label for one viewpoint; generates the ray grid internally.
    [[nodiscard]] static HierarchicalLabel LabelViewpoint(
        std::span<const Triangle> scene, const Camera3D& camera,
        const HierarchicalLabelerConfig& cfg = {});

    // Same over a pre-generated ray grid (the BatchDataCollector reuse path);
    // `camera` must be the pose that framed those rays — same contract the
    // evaluator's cached entry point imposes.
    [[nodiscard]] static HierarchicalLabel LabelViewpointWithCachedRays(
        std::span<const Triangle> scene, const Camera3D& camera,
        const BoundingBox& sceneBounds,
        std::span<const Ray> rays, const HierarchicalLabelerConfig& cfg = {});
};

} // namespace nosp::spatial
```

Design notes:

- **`HierarchicalLabel` is a flat preorder vector**, not a pointer tree:
  preorder indexing keeps the structure deterministic, trivially serializable
  (stage 5), and comparable field-by-field in tests without a walk.
- **`costVector` is per internal node**, sized 153 exactly like the frozen
  `DatasetRecord.costVector` (`stepCount = 50` → 3 × (50 + 1)); rejected
  candidates keep the existing `+infinity` convention.
- **`rayCount` exists for auditability**: the greedy invariant "a child is
  scored only against rays penetrating its box" is directly checkable from
  the exported tree.

---

## 4. Design decisions (from the resolved ambiguity spec)

1. **Clamped dynamic tree depth.** `footprint` = (# frustum rays whose slab
   test hits the ROOT bounds) / (total rays), computed with the same
   IEEE-safe reciprocal-direction convention as `detail::SlabTestInv`.
   `ClampDepth`: footprint < `footprintSmallMax` → D = 1; <
   `footprintMediumMax` → D = 2; else → D = 3; result additionally clamped
   into `[minDepth, maxDepth] ∩ [1, 3]`. The thresholds are config fields
   (defaults 0.06 / 0.30) precisely because the ideal cut-offs depend on
   fovy and orbit radius; tests pin monotonicity and both extremes rather
   than the raw defaults.
2. **Termination (any one → leaf):** depth == clamped D; OR node triangle
   count ≤ `minLeafTriangles` (64, the spec's N_Δ); OR zero penetrating
   rays (unlabelled leaf); OR no valid candidate among the 153
   (unlabelled leaf). The degenerate-split guard
   (`MeshSplitter::ValidateSplit`, `minTriangleRatio`) still applies at
   every level — a child that would starve its sibling becomes a leaf.
3. **Greedy recursive ray filtering.** Root label uses the full ray grid via
   `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays`; then
   `ClassifyTriangles` + `ComputeStats` produce tight child boxes from the
   classified vertex sets, `FilterRaysToBox` partitions the ray set per
   child, and each child is evaluated **independently** on
   (child triangles, penetrating rays, child bounds). No joint optimization
   across levels — that was explicitly rejected as intractable.
4. **Depth family off everywhere in this entry** (see Non-goals): this
   entry exports the axis family only; the flat pipeline already owns the
   root's depth label, and no per-node depth consumer exists yet.

---

## 5. Stages

- [x] **Stage 1 — API contract frozen** (this document, §3; mirrors the
  `HierarchicalLabeler.hpp` handed to implementation).
- [x] **Stage 2 — `recursive-ray-filter`:** `FilterRaysToBox` slab test
  matching `TraversalKernel` conventions (tMax = 1e30f, inf-safe invDir,
  rays starting inside the box count as penetrating), index output, input
  order preserved, deterministic. **Verified:** plan §6 row 1 (filter test
  case keeps 4/6 crafted rays, order + inside-origin + determinism).
- [x] **Stage 3 — `child-slice-evaluator`:** per-node evaluation through
  `EvaluateViewpointWithCachedRays` with `viewDepthSteps` forced to 0;
  scratch spans (`scratchHits` = ray count, `scratchIndices` = triangle
  count) and `BuildArena` re-acquired per node; `bestSplit` + `costVector`
  copied into the `LabelNode`. **Verified:** plan §6 row 6 — the D=1 root
  label is bit-identical to `OptimalSliceEvaluator::EvaluateViewpoint`
  (axis/t/cost/sahCost/153-float vector all `==`).
- [x] **Stage 4 — greedy recursion + screen-space depth clamp:**
  `ClampDepth`, preorder tree construction, termination rules of §4.2,
  parent/child wiring, `appliedDepth`/`footprint` bookkeeping, empty-scene
  early-out (`valid == false`), `kHierMaxTreeNodes` guard.
  **Verified:** plan §6 rows 2–5, 7–8 — full D=3 tree of 15 nodes with
  conservation, box nesting, per-child rayCount == re-filtered parent set,
  monotone clamp, degenerate-ratio and empty inputs, bit-identical reruns.
- [x] **Stage 5 — `hierarchical-dataset-exporter`:** packed, versioned
  binary records (per view: pose, applied depth, footprint; per node:
  depth/parent/bounds/axis/t/cost/sah/headroom/ray+tri counts/153-float cost
  vector) with a 64-byte header (magic, version, view/node counts,
  recordSize, ct, ci, payload CRC32), strict reader mirroring
  `DatasetFile::Read`'s error style (magic / version / recordSize / file
  size / CRC), byte-identical output for identical inputs. Independent
  schema version constant — NOT `kDatasetSchemaVersion`.
  **Verified:** plan §6 rows 9–11 — CTest `hierarchical_dataset_exporter`
  (665 checks): field-exact round-trip over 3 views / 8 nodes (child links
  rebuilt from parent indices), byte-identical rewrites (5,692 bytes), all
  six header/CRC/size rejections, and four structural rejections each
  proven AFTER a correct CRC.
- [x] **Stage 6 — test suite + CTest registration:** target
  `nosp_hierarchical_label_tests`, `add_test(NAME hierarchical_labeler …)`,
  source list mirrors the `nosp_evaluator_tests` block plus
  `HierarchicalLabeler.cpp`. **Verified:** CTest run —
  `hierarchical_labeler` Passed (4305 checks) and the neighbor
  `optimal_slice_evaluator` Passed.
- [x] **Stage 7 — status reconciliation:** both `hierarchical_*` CTest
  suites green (full-suite run: 55/56, the single failure
  `bunny_view_depth_headroom` attributable to concurrent band-guard work
  outside this entry), this plan marked 🟢 Completed, todo checkboxes ticked
  with status notes in `todo_spatial_splitting.md` and `todo.md` (the
  latter recording `greedy-vs-joint-check` as the one unmet verification
  follow-up).

---

## 6. Test matrix (`tests/spatial/test_hierarchical_labeler.cpp`)

Self-contained CHECK harness / own `main()` per repo convention; fixed-seed
synthetic two-cluster scene (~1500 triangles), camera built in-code, no
raylib function calls.

| # | Case | Invariant |
|---|------|-----------|
| 1 | `FilterRaysToBox` | hits kept, misses dropped, input order preserved, disjoint → empty, origin-inside kept, repeated runs identical |
| 2 | `ClampDepth` | tiny footprint → 1, mid → 2, large → 3; monotonic; clamped to `[minDepth, maxDepth]` |
| 3 | Conservation | for every split node: `left.triCount + right.triCount == parent.triCount`; child boxes ⊆ parent box (ε) |
| 4 | Termination | leaves at ≤ 64 triangles; `nodes.size() ≤ kHierMaxTreeNodes`; `depth ≤ 3`; parent/child indices consistent; forced-degenerate config yields a depth-1 unlabelled tree, no crash |
| 5 | Greedy invariant | each child's `rayCount == FilterRaysToBox(parentRays, childBox).size()` on the same grid |
| 6 | D=1 parity | `maxDepth = 1` root `(axis, t, cost, costVector)` bit-identical to `OptimalSliceEvaluator::EvaluateViewpoint` (same code path, same inputs) |
| 7 | Determinism | two runs over the same scene → every node field identical |
| 8 | Empty scene | `valid == false`, zero nodes |
| 9 | Exporter round-trip | write → read → fields identical (stage 5) |
| 10 | Exporter rejection | corrupted payload → CRC error; wrong magic / version / recordSize / truncated size → specific error strings, no partial read (stage 5) |
| 11 | Exporter determinism | two writes of the same labels → byte-identical files (stage 5) |

---

## 7. Risks / open questions

- **Footprint thresholds** (0.06 / 0.30) are defaults, not spec constants;
  the ambiguity decision fixes only the [1, 3] structure. If bunny-orbit
  coverage clusters in one band, retune via config — the suite asserts
  monotonicity and the extremes, not the raw numbers.
- **Accidental perfect-square ray subsets** motivated an earlier version of
  the depth-family-off rule; after the evaluator's camera-parameter
  refactor the rule survives on scope grounds alone (axis family only, flat
  pipeline owns depth labels) — do not re-enable per-node depth labels
  without a consumer decision, not merely a technical one.
- **153-float cost vectors** are tied to `stepCount = 50`; the exporter
  header records candidateCount so a future sweep change is detectable
  rather than silently misaligned.
- **Shared workspace:** `CMakeLists.txt` and the `todo_*.md` files are
  edited by other work items concurrently — edits to them must be
  re-read immediately before modification and kept entry-scoped.
