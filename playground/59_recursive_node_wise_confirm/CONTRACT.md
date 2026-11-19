# 09 recursive-node-wise-predictor — FROZEN INTERFACE CONTRACT

> **Note, 2026-11-09:** this file is a verbatim copy of
> `playground/09_recursive_node_wise_predictor/CONTRACT.md`, kept as the interface
> contract for idea 59, which reuses idea 09's flow. Read "09" below as idea 09.
> The only change in idea 59 is the view count: the full run uses 1024 views with
> 256 held out (idea 09: 240 and 60), and the gate it declares is "for every seed:
> pooled depth-2 model cost / pooled depth-2 heuristic cost (longest axis,
> t = 0.5) on the held-out views < 1.0", not the depth-2 versus depth-1 gate in
> section 0 and section 5. Current status is
> `_output/59_recursive_node_wise_confirm/full/verdict.json`.

Backlog entry: `recursive-node-wise-predictor` (`.ignore/todo/todo.md`).
Spec: `.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md` §4.2.
Rules: `playground/PLAYGROUND_RULES.md`, `.agents/AGENTS.md`.

Every name, path, flag, tensor shape and metric name below is **frozen**. Implement
exactly this; do not rename, re-scope or invent parallel spellings. If a frozen
name is genuinely impossible, stop and report the conflict instead of diverging.

---

## 0. Idea in one paragraph

A *shared, lightweight* node model applied recursively down the partition tree:

    h_child = f_psi(h_parent, g_local, v_cam)

`g_local` = the node's local geometry features (AABB, primitive count, centroid,
covariance, PCA axis, projected screen size). `v_cam` = the camera descriptor.
The model runs **once per tree level on the whole level's node batch** (one ORT
`Run` per level), never once per node. Its recursion is **unrolled to a fixed max
depth** so the exported ONNX graph is shape-static and deterministic.

**Gate (fixed before results, PLAYGROUND_RULES rule 4):** on held-out views, the
depth-2 recursive prediction's composite traversal cost is strictly lower than
the single-split root model's cost.

---

## 1. Cost metric — the ONE measure every number in this flow uses

The repository's frozen contract (`TraversalKernel.hpp`, `ViewpointMetrics`):

    C = ct * boxTests + ci * triTests        (default ct = 1.0, ci = 1.2)

`RecursiveTreeCost` (new, `include/nosp/neural/RecursivePredictor.hpp`) measures
exactly that for an arbitrary binary partition tree over a ray set, by direct
simulation — never by summing `LabelNode::cost` fields:

    cost = sum over rays r of  [ ct * (internal nodes r's box test reaches)
                              + ci * (triangles of the leaf r terminates in) ]

Formally, for a node with its own triangle subset `T` and its own penetrating ray
subset `R` (rays whose slab test against the node's *tight* AABB succeeds, using
`HierarchicalLabeler::FilterRaysToBox` semantics — a ray with its origin inside
the box counts as penetrating, forward half only, `t in [0, 1e30f]`):

* leaf:  `cost(T, R) = ci * |T| * |R|`
* split: `cost(T, R) = ct * |R| * 2 + cost(T_left, R_left) + cost(T_right, R_right)`
  where `R_left`/`R_right` are `R` filtered to the two children's tight AABBs
  (a ray may penetrate both — it is then counted in both, which is correct).

`2` node tests per ray per level is the settled accounting: every ray that
penetrates a node box tests both children.

Triangle classification is `MeshSplitter::ClassifyTriangles` over the plane
`SplitPlane::AxisAligned(axis, nodeBounds, t)` — the same call the labeler makes —
and `t` is the **normalized offset within that node's own bounds** (identical
meaning to `LabelNode::t` and `HierarchicalNodeRecord::t`).

A **parity requirement** ties this to the shipped engine: for a single forced
root split, `RecursiveTreeCost` must be within 1e-4 of
`ViewpointMetricProfiler::ProfileViewpoint(BuildWithSplit(...)).primaryCost`.
That test is the proof that the gate metric is the repository's metric.

**Depth-1 (baseline) tree** = root split, both children leaves.
**Depth-2 (idea under test) tree** = root split + each child split, all four
grandchildren are leaves. `depth` is counted as the number of split levels.

---

## 2. C++ deliverables (owner: C++ subagent)

### 2.1 New files

| Path | Role |
|---|---|
| `include/nosp/neural/RecursivePredictor.hpp` | public contract + cost kernel |
| `src/neural/RecursivePredictor.cpp` | implementation |
| `tests/neural/test_recursive_predictor.cpp` | CTest suite |
| `tools/bench/hier_datagen.cpp` | `nosp_hier_datagen` CLI (see 2.3) |

`CMakeLists.txt` edits are **not** yours — report the exact target stanzas you
need and the orchestrator wires them (avoids concurrent-edit collisions).

### 2.2 `nosp::neural` API (frozen)

```cpp
namespace nosp::neural {

/// One predicted split of one node.
struct NodeSplit {
    std::int32_t axis = -1;      ///< -1 => leaf, 0..2 => X/Y/Z
    float        t    = 0.5f;    ///< normalized offset within the node's own AABB
};

/// Flat, preorder-indexed partition tree (root = 0; child indices > parent's).
struct PartitionTree {
    static constexpr std::uint32_t kInvalidNode = 0xFFFFFFFFu;
    static constexpr std::uint32_t kMaxDepth    = 4;   ///< D = 4 => 15 nodes

    std::vector<NodeSplit>     splits;   ///< splits[i]; axis < 0 => node i is a leaf
    std::vector<std::uint32_t> parent;   ///< parent[i]; kInvalidNode for the root
    std::vector<std::uint32_t> child;    ///< 2 entries per node, kInvalidNode for leaves
    std::uint32_t              depth = 0;///< number of split levels actually present
};

/// FROZEN cost measure, §1. Allocation-free after warm-up.
[[nodiscard]] float RecursiveTreeCost(
    std::span<const nosp::spatial::Triangle> scene,
    const nosp::spatial::BoundingBox&        sceneBounds,
    const PartitionTree&                     tree,
    std::span<const nosp::spatial::Ray>      rays,
    float ct = 1.0f, float ci = 1.2f);

/// Build the depth-`levels` tree implied by per-node (axis, t) predictions.
/// Only the first `min(levels, kMaxDepth)` levels are expanded; deeper nodes
/// stay leaves. Returns a tree with `2^(levels+1) - 1` records or fewer.
[[nodiscard]] PartitionTree BuildPredictedTree(
    std::span<const NodeSplit> levelMajorSplits, std::uint32_t levels);

/// Node features of one node (mirrors nosp_hier_features.py exactly, §3.3).
inline constexpr std::size_t kNodeFeatureCount = 24;
inline constexpr std::size_t kCameraFeatureCount = 12;
inline constexpr std::size_t kHiddenSize = 64;

struct NodeFeatures {
    float values[kNodeFeatureCount]{};
    void   Fill(std::span<const nosp::spatial::Triangle> tris,
                const nosp::spatial::BoundingBox& nodeBounds,
                const nosp::spatial::Camera3D&    camera,
                float sceneRadius) noexcept;   ///< identical order/formula to §3.3
};

struct CameraFeatures {
    float values[kCameraFeatureCount]{};
    void  Fill(const nosp::spatial::Camera3D& camera,
               const nosp::spatial::BoundingBox& sceneBounds) noexcept;
};

/// Batched, per-level recursive inference (sub-task `batched-node-inference`).
///
/// Contract: the ONNX graph is UNROLLED to depth 4 over a STATIC shape
/// ([N, ...]) and is invoked ONCE PER LEVEL, never once per node. The caller
/// supplies, for every node of the tree in preorder, the node index of its
/// parent; the predictor gathers `h_parent` itself inside the graph.
class RecursivePredictor {
public:
    struct Config {
        std::uint32_t maxNodes   = 15;   ///< static batch N of the exported graph (D = 4)
        std::uint32_t levels     = 4;    ///< unrolled levels in the graph
        std::uint32_t maxDepth   = 4;
        std::uint32_t warmupRuns = 8;
    };

    RecursivePredictor();
    ~RecursivePredictor();
    RecursivePredictor(RecursivePredictor&&) noexcept;
    RecursivePredictor& operator=(RecursivePredictor&&) noexcept;
    RecursivePredictor(const RecursivePredictor&)            = delete;
    RecursivePredictor& operator=(const RecursivePredictor&) = delete;

    /// Load an exported step-graph ONNX (§4). Returns false + message on any
    /// contract violation (wrong input/output names, shapes, dtypes).
    [[nodiscard]] bool Load(const std::filesystem::path& onnxPath, std::string* outError = nullptr);
    [[nodiscard]] bool Ready() const noexcept;

    /// One level of the recursion, batched. `parentIndex[i] == kInvalidNode`
    /// marks a root (its hidden state is the learned root embedding). Buffers
    /// are caller-owned and pre-sized; this call makes ZERO heap allocations.
    [[nodiscard]] bool StepLevel(std::span<const float> nodeFeatures,   ///< [N, 24]
                                 std::span<const float> cameraFeatures, ///< [N, 12]
                                 std::span<const std::uint32_t> parentIndex, ///< [N]
                                 std::span<float> hiddenInOut,          ///< [N, 64]
                                 std::span<NodeSplit> outSplits) noexcept;

    /// Full D-level prediction: exactly `levels` StepLevel calls.
    [[nodiscard]] bool Predict(std::span<const float> nodeFeatures,     ///< [maxNodes, 24]
                               std::span<const float> cameraFeatures,   ///< [maxNodes, 12]
                               std::span<std::uint32_t> parentIndex,    ///< [maxNodes]
                               std::uint32_t levels,
                               PartitionTree& outTree) noexcept;

    struct LatencyStats { double meanUs = 0.0; double p50Us = 0.0; double p99Us = 0.0; };
    /// Total CPU time of `levels` StepLevel calls (sub-task `depth-latency-budget`).
    [[nodiscard]] bool MeasureLatency(std::uint32_t levels, std::uint32_t iterations,
                                      LatencyStats& out) noexcept;
};

} // namespace nosp::neural
```

Rules that are checked by the suite:
* No window / GPU: everything headless, guarded by `IsWindowReady()` only where
  raylib draws (here: never).
* No heap allocation inside `StepLevel` / `RecursiveTreeCost` after warm-up —
  buffers are reserved in `Load()`/constructors and only `clear()`ed.
* When `NOSP_HAVE_ONNXRUNTIME` is false, `Load` succeeds with a **deterministic
  mock step** (root-split-from-PCA baseline) and `Ready()` is true, so both the
  engine and the tests build without ONNX Runtime. Tests must cover both paths.
* `P99 < 0.2 ms` for `levels = 4` on the dev CPU is a **measured** number
  (sub-task `depth-latency-budget`); the test asserts it with a generous
  warm-up and reports the number it measured when it fails.

### 2.3 `nosp_hier_datagen` CLI (frozen)

    nosp_hier_datagen --mesh OBJ --out PATH.hier
                      [--views N=48] [--rays M=64] [--seed S=1337]
                      [--max-depth D=3] [--ct 1.0] [--ci 1.2]
                      [--dataset PATH.nospds]      (optional: validate pose parity)
                      [--fixture PATH.hier]        (optional: tiny deterministic fixture)

* Loads the OBJ through `nosp::render::LoadObjMesh` (the same loader
  `nosp_datagen` uses), builds the orbit through `nosp::camera::OrbitRig`
  (same params/seed as `nosp_datagen` so poses match the flat dataset).
* Per pose: `HierarchicalLabeler::LabelViewpointWithCachedRays` with a cached ray
  grid from `ViewpointMetricProfiler::GenerateRayGrid(camera, rays, 1.0, out, 0)`,
  then `HierarchicalDatasetFile::Write` of all views.
* Exit 0 on success, 3 on usage error, 2 on missing/hash-mismatched mesh,
  1 on I/O failure. Prints one line per view plus a summary:
  `views=48 nodes=NNN maxDepth=3 bytes=NNN`.
* **Determinism:** identical inputs -> byte-identical file; single-threaded is
  acceptable and preferred here (the collector's thread-count invariance is a
  separate backlog entry, `hierarchical-collector-integration`).
* `--fixture` additionally writes the same 3-view/8-node deterministic payload
  pattern the exporter suite uses, to
  `tools/training/tests/fixtures/hier_export_fixture.hier` (this is B's
  cross-language round-trip input). It must be committed-ready and byte-stable.

---

## 3. Python deliverables (owner: Python subagent)

### 3.1 `tools/training/nosp_hier_schema.py`

Strict numpy mirror of `NOSPHIE` v1 (`include/nosp/spatial/HierarchicalDatasetExporter.hpp`):
`HIER_MAGIC = b"NOSPHIE\0"`, `HIER_VERSION = 1`, header/view/node sizes 64/52/684,
`HIER_CANDIDATE_COUNT = 153`, packed little-endian dtypes with `itemsize` asserts,
`load_hier_dataset(path) -> (HierarchicalHeader, views_ndarray, nodes_ndarray)`.

Validation order is the C++ reader's: missing file -> size < 64 -> magic ->
version -> `nodeRecordSize` -> `candidateCount` -> exact size
`64 + 52*viewCount + 684*nodeCount` -> payload `zlib.crc32` -> structural rules
(view counts sum to `nodeCount`; `firstNodeIndex` arithmetic; nodes grouped per
view with `nodeIndex` 0..count-1; `parent == 0xFFFFFFFF` iff `nodeIndex == 0`
else a valid index below it in the same view; `depth <= appliedDepth`;
`isLeaf == (axis < 0)`). Every rejection raises `ValueError` with one actionable
sentence. No Python writer for this format.

### 3.1.1 Three validation tiers (resolved divergence)

Cross-checking the three `NOSPHIE` readers against each other produced real
disagreements, and they are resolved by putting every rule in one of three tiers
rather than by loosening a reader until they agree:

1. **Format/structural tier — every reader MUST enforce, identical wording.**
   magic, version, `nodeRecordSize`, `candidateCount`, exact size, payload CRC32,
   view-count sum, `firstNodeIndex` arithmetic, per-view preorder grouping,
   `parent == 0xFFFFFFFF` iff `nodeIndex == 0` else a valid index below it,
   `depth <= appliedDepth`, `isLeaf == (axis < 0)`, and **arity <= 2 children per
   parent**. (The arity rule was missing from
   `playground/09_recursive_node_wise_predictor/scripts/verify_hier_format.py`
   until the cross-check found it; a parent with three children passed silently,
   which no real reader accepts.)
2. **C++-reader-parity tier — the training reader mirrors `Read` exactly.** These
   checks run in the C++ order with the C++ wording so a divergence is a bug.
3. **Extra semantic tier — training-only, may be stricter, never looser.**
   `nosp_hier_schema.py` additionally rejects `axis` outside 0..2, `t` outside
   [0, 1], an internal node with `triCount == 0`, `nearTie` outside {0, 1}, and a
   root with `depth != 0`. The C++ `Read` does not check these.

Being stricter is the safe direction — the training pipeline refusing a file the
engine happens to accept cannot produce a wrong number, while the reverse can —
but two consequences are recorded rather than hidden:

* the `t ∈ [0, 1]` rule is **not** derivable from the splitter:
  `SplitPlane::AxisAligned` documents out-of-range `t` as legal extrapolation. It
  is justified only as "the labeler never emits it", i.e. a semantic tier rule;
* **strict parity is not currently true.** If a file must load in both, the C++
  `Read` should adopt tier 3, or the Python reader should drop it. Until one
  happens, `nosp_hier_schema.py` is deliberately stricter than the engine.

### 3.2 `tools/training/nosp_hier_features.py`

Turns a loaded `.hier` file plus the source OBJ into the training tensors.

* Walks each view's preorder tree, re-deriving each node's triangle subset by
  `ClassifyTriangles` parity: sides are decided by the triangle **centroid**
  against `plane = axis-aligned at t within the parent's bounds` (`h >= 0` is the
  left/`child[0]` side). A node's subset must reproduce `triCount` from the
  record — assert it, and fail loudly naming the view/node if it does not.
* Emits, per node: `features [24]` (§3.3), `camera [12]` (§3.3), `parentIndex`,
  `depth`, `positionInLevel`, plus labels `(axis, t)` from the record and the
  measured costs, per view.
* Also emits the **depth-1 baseline label** for the same view: the record's root
  `(axis, t)` — the single-split root model's prediction target.

### 3.3 Feature order (FROZEN — both languages must agree bit-for-bit in order)

`features[24]`, all normalized by the scene radius `R` (or by documented
dimensionless quantities), in this exact order:

    0-2   local AABB centre, relative to the scene centre, / R
    3-5   local AABB extents (max - min) / R
    6     primitive count / 1000
    7-9   centroid of the node's triangle vertices, relative to scene centre, / R
    10-15 upper triangle of the 3x3 covariance (xx, yy, zz, xy, xz, yz) / R^2
    16-18 dominant PCA eigenvector (unit, sign-canonicalized: first non-zero
          component positive; ties -> lowest index wins)
    19    sqrt(largest eigenvalue) / R
    20    node depth / maxDepth
    21    projected screen size = (AABB diagonal projected through the camera's
          vertical FOV at the node's centre distance) clipped to [0, 1]
    22    rayCount / root rayCount (the root is handed every ray, so the
          denominator is rays * rays)
    23    node volume / scene volume (0 when either volume <= 0)

`camera[12]`: camera position relative to the scene centre / R (3), normalized
look direction (3), normalized up (3), distance to the scene centre / R (1),
`fovy` in radians (1), `footprint` of the view record (1).

The look direction is decoded from the pose record's OWN encoding
(`q = Ry(yaw) * Rx(pitch)`): `yaw = 2 atan2(rotY, rotW)`, `pitch = 2 atan2(rotX,
rotW)`, direction `(cos p cos y, sin p, cos p sin y)`; up is world `+Y`, or `-Z`
when `|dir.y| > 0.9995`. It is NOT the TrajectorySmoother `rotate(-Z, q)` basis,
which reads this record a median 64° off. Parity is enforced by
`test_cross_language_feature_parity_on_a_real_hier` (C++ `--dump-features` vs
`build_dataset_samples`, all 36 lanes within 1e-5).

### 3.4 `tools/training/nosp_train/models_recursive.py`

`RecursiveNodeModel` — the shared step function, in torch:

    h_child = SiLU(W_h @ [h_parent, g_local, v_cam] + b_h)  through a 2-layer
    MLP backbone (hidden 64 -> 64), heads:
      axis_logits [3]            -> CE against the label axis
      t           [1] sigmoid    -> BCE/MSE against the label t
      is_leaf     [1] sigmoid    -> BCE against "node was a leaf in the record"

* `hidden dim = 64` (`kHiddenSize`), input = `64 + 24 + 12 = 100`.
* A learned root embedding supplies `h_parent` for the root's slot.
* A `BatchedRecursiveForward` helper applies the step **level by level** over a
  whole tree's node batch (one gather + one MLP per level) — the training-side
  mirror of `RecursivePredictor::StepLevel`.
* `export_onnx(model, path, levels=4, max_nodes=15)` writes the step graph of §4.

### 3.5 `tools/training/train_recursive_predictor.py`

CLI: `--hier PATH.hier --mesh OBJ --out-dir DIR --seeds 1337,7 --epochs N
[--views-holdout K] [--device cpu] [--quick]`.

* Split views into train/held-out (`--views-holdout`, default 12 of 48; split by
  view index with a fixed seed, held-out views never seen in training).
* Supervised imitation of the labeler's per-node `(axis, t)` + leaf flag, with
  the loss `L = CE(axis) + MSE(t) + BCE(is_leaf)`; the sign/axis label is the
  record's, so no symmetry term is needed for the axis family.
* Prints, per seed: `[recursive] run dir: <dir>` (one line per seed, the same
  contract `train_model1` uses), final losses, and held-out axis accuracy.
* Writes `<dir>/model.onnx` (via §3.4), `<dir>/metrics.json`,
  `<dir>/run.json` (seed, epochs, dataset fingerprint, held-out view indices).

### 3.6 `tools/training/eval_recursive_predictor.py`

CLI: `--hier PATH.hier --runs DIR1,DIR2 --out PATH.md --levels 2
--baseline-levels 1 [--mesh OBJ] [--latency-repeats N]`. `--dataset` is
accepted and optional; `--out` is an absolute path whose parents are created.

* Held-out views only. The C++ binary predicts the tree (depth `--levels`,
  autoregressively — §4.1) and measures it (the cost is never re-implemented in
  Python): `nosp_recursive_eval` prints one JSON object per view — `view`,
  `cost_depth1`, `cost_depth2`, `ratio`, `nodes_depth2`, `nodes_depth1`,
  `axis_matches_label`, `nodes_compared`, `cost_heuristic`, `cost_label` — then
  exactly one `LATENCY_JSON {"level": 4, "mean_us", "p50_us", "p99_us",
  "samples", "runtime": "onnx"|"mock"}` line. This script aggregates, reading
  exactly those keys (no alias spellings).
* `cost_heuristic` (longest axis of each node's tight box, `t = 0.5`, expanded
  the same autoregressive way) and `cost_label` (the labeler's own tree, truncated
  to `--levels`) are **reference** costs reported beside the gate. They never
  decide it: a depth-2 tree beats depth-1 for almost any non-degenerate split, so
  the gate alone cannot distinguish a learned model from a trivial rule.
* Writes a markdown report with a per-view table plus a plain `key: value` token
  block (one per line, no backticks or bullets), carrying `meanRatio`,
  `viewsImproved`, `viewsTotal`, `axisAccuracy_holdout`, and — only when a real
  distribution exists — `latencyP99_us_D4`, always followed by `latencyRuntime`.
  The verdict line is `GATE: PASS|FAIL — mean ratio X.XXXX (< 1.0 required)`.
* **Token block ordering is load-bearing.** A consumer pattern such as
  `key[^-\d]*(-?[\d.]+)` treats `[^-\d]` as able to cross newlines, so a token
  whose value is not numeric scans forward and adopts the first digit on a later
  line — including a digit inside a later key's NAME. Measured: with
  `axisAccuracy_holdout: nan` above `latencyP99_us_D4: 12.5`, that pattern reads
  the accuracy as `99.0`. Two rules follow, and both are enforced: an unmeasured
  `latencyP99_us_D4` is **omitted** rather than printed as `nan`, and the
  digit-bearing key is emitted first with the digit-free keys last.
  Consumers should still anchor with `[ \t]*:[ \t]*` (as the flow now does).
* Exit 0 when the gate passes, 1 when it fails (a measured result, not a crash),
  3 when an input or binary is missing/unspawnable, with an actionable message.
* The gate decision never depends on latency. `depth-latency-budget` is reported
  beside it, and **no D=4 figure is published unless a distribution backs it.**

### 3.6.1 Latency figure (resolved 2026-10-09)

`nosp_recursive_eval` takes `--latency-repeats` (the pre-contract `--iterations`
spelling is gone) and prints the `LATENCY_JSON` line above, measured by
`RecursivePredictor::MeasureLatency(4, repeats)`: warm-up, then the timed unit
is the **four StepLevel calls (four Runs)** a depth-4 autoregressive prediction
needs (§4.1). It times inference only — no feature building, no tree assembly.
A payload with no samples or a non-finite mean is still reported as
`latencyRuntime: unmeasured` with no `latencyP99_us_D4` token.

The CTest suite no longer asserts the 200 µs budget on the mock step (that check
was vacuous); it reports the real-graph figure when the optional probe graph
exists. `depth-latency-budget` stays an open sub-task until a measured real-graph
P99 is below 200 µs.


### 3.7 `tools/training/tests/`

`test_hier_schema.py` (dtype asserts, corruption matrix, cross-language
round-trip on the committed fixture from §2.3) and `test_models_recursive.py`
(step shape contract, per-level batching equivalence against a per-node loop,
ONNX export name/shape contract, deterministic re-export). Tests must pass with
`sandbox`-friendly paths (`tmp_path`, never `AppData\Local\Temp`).

---

## 4. ONNX graph contract (frozen; Python writes it, C++ reads it)

Exported file: `<run dir>/model.onnx`, opset 17, single graph, **unrolled to
`levels` (default 4)** over static batch `N` (default 15).

Inputs (all `float32`, batch `N`):

| name | shape | meaning |
|---|---|---|
| `node_features` | `[N, 24]` | `g_local` |
| `camera_features` | `[N, 12]` | `v_cam` |
| `parent_index` | `[N]` int64 | parent node index per level (`-1` for roots) |

Output:

| name | shape | meaning |
|---|---|---|
| `axis_logits` | `[N, 3]` | per node, per level of the LAST level processed |
| `t_offset` | `[N, 1]` | sigmoid-normalized offset |
| `is_leaf` | `[N, 1]` | sigmoid leaf probability |

The graph carries `metadata_props`: `nosp.contract = "recursive-node-step/v1"`,
`levels`, `max_nodes`, `hidden`, `node_features`, `camera_features`.
`RecursivePredictor::Load` validates every name/shape/dtype above and fails fast
with one actionable sentence otherwise.

### 4.1 Resolved contradiction: where the recurrence lives

An earlier draft of this contract wrote the API as
`StepLevel(hiddenInOut, ...)` — a per-level step that reads `h_parent` and writes
`h_child` — while ALSO specifying the graph as input `h_parent [N, H]` / output
`h_child [N, H]`. Those two are not the same contract, and both the Python
exporter and the C++ runtime would have coded to different meanings of one word.

**Resolved (authoritative): the recurrence lives INSIDE the unrolled graph.**

* Graph inputs are exactly `node_features [N,24]`, `camera_features [N,12]`,
  `parent_index [N]` int64 — no hidden tensor.
* The graph holds the root embedding as a **constant initializer**, gathers each
  row's parent row via `parent_index` (clamped to row 0 for the root, whose
  gathered value is then discarded), and applies the step `levels` times,
  carrying the hidden state through its own intermediate tensors.
* Graph outputs are exactly `axis_logits [N,3]`, `t_offset [N,1]`, `is_leaf [N,1]`.

Consequences the implementation must respect:

1. **Row 0 of the output batch is the ROOT's prediction.** Row 0 always belongs
   to the root. Other rows may come in any parent-before-child order (preorder
   for a label tree, creation order for an autoregressive one): the graph
   gathers by `parent_index`, and `Predict` recovers each row's tree slot from
   the parent links (`AssignTreeSlots`: first child = `child[0]` = slot `2s+1`,
   second = slot `2s+2`). Reading rows as if they were level-major is WRONG
   for any tree with a depth-2 level (it gave the right child the left-left
   grandchild's prediction on 48/48 views before the fix).
2. **Evaluation is AUTOREGRESSIVE, one `Run` per level (resolved
   2026-10-09).** A child's features (triangle subset, tight box, filtered
   rays) depend on its parent's *predicted* split, so they cannot exist before
   that split is predicted. `nosp_recursive_eval` therefore runs level by
   level: Run 1 decides the root; the predicted split creates the real
   children; Run 2 (root + children rows) decides them; and so on. Feeding the
   label tree's own child geometry instead (the earlier behaviour) leaks the
   labeler's splits into the evaluation. Training stays teacher-forced on the
   label tree: the graph's per-row output depends only on the row's ancestors,
   so the two layouts compute the same function. `depth-latency-budget`
   therefore measures `levels` Runs. The sub-task forbids one call **per
   node**, never per level.
3. `hiddenInOut` is retained in the C++ signature ONLY as the caller-owned
   `[N, 64]` scratch buffer for builds or graphs that do expose a hidden tensor;
   for a §4-conforming graph the predictor validates its size and leaves it
   untouched. It must never be load-bearing for correctness.

---

## 5. Playground flow (owner: flow subagent)

`playground/09_recursive_node_wise_predictor/scripts/run_flow.py`, a `Pipeline`
declaration (rule 8), built only from **reused** `_shared` stages plus
idea-local `run_script` stages:

    1 datagen        nosp_datagen            -> flat .nospds (shared cache)
    2 hier_datagen   nosp_hier_datagen       -> .hier trees (+ committed fixture)
    3 audit          S.headroom_audit        -> is there anything to learn?
    4 train          train_recursive_predictor.py x seeds
    5 eval           eval_recursive_predictor.py -> per-view costs, gate report
    6 summary        decides PASS/FAIL

* `--quick`: 6 views / 8 rays / 2 epochs / 2 held-out views, still end to end.
* Full: 48 views / 64 rays / fixed seed list.
* Gate string (frozen, do not move after the first full run):
  `"depth-2 recursive cost < single-split root model cost on held-out views (mean ratio < 1.0)"`.
* Exit codes per `PLAYGROUND_RULES.md` §2; `verdict.json` via
  `flow_common.write_verdict`; key metrics must include `meanCostRatio_d2_d1`,
  `viewsImproved`, `viewsTotal`, `axisAccuracy_holdout`, `latencyP99_us_D4`.
* `README.md` gets the idea, the gate, how to run it, and the latest full result
  table. Unimplemented steps must be declared with `S.not_implemented(...)`,
  never faked.

---

## 6. Verification bar (what "done" means for every subagent)

1. `cmake --preset release && cmake --build --preset release` clean under
   `/W4 -WX` (warnings are errors: no unused parameters, no sign-conversion slop).
2. `ctest --test-dir build -C Release --output-on-failure` green, including the
   new `recursive_predictor` test.
3. `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/`
   green (baseline 121 passed / 3 skipped plus the new tests).
4. No mutation of the frozen contracts: `tools/training/nosp_schema.py` and the
   flat v2 record stay byte-identical; `HierarchicalDatasetFile`'s 64/52/684
   layout and `kHierDatasetVersion = 1` are untouched.
5. Every claimed number is measured in this repo and printed by the tool that
   measured it. No estimated, extrapolated or "expected" numbers in reports.
6. Zero git mutations. English comments/assertions/docs only.

---

## 7. Non-goals (explicitly out of scope)

* `hierarchical-collector-integration` (thread-count-invariant `.hier` emission
  from the pool) — a separate backlog entry; single-threaded `nosp_hier_datagen`
  covers this flow's need.
* World-space oriented splits (that is Idea 16's `oriented` family); this entry's
  label space is the axis family the labeler already exports.
* Any new Raylib demo/HUD work (`todo_raylib_integration.md`).

### 7.1 Orbits: why `audit` and the gate do not share one dataset

`nosp_hier_datagen` writes ONE single-radius auto-fit `OrbitRig` orbit (the
`RadiusMode::Fixed`, `radius = 0` default), while the flow's step-1 flat dataset
reuses the shared multi-shell cache every other idea uses. That is a deliberate
split, not an oversight:

* the **gate** compares depth-2 against depth-1 **inside the same `.hier` file**,
  so both trees see identical camera poses, identical rays and identical
  geometry — the comparison is exact regardless of any other dataset;
* the **audit** is a coarse pre-check ("is there any view-dependent root headroom
  on the bunny at all?"), and running it on the existing multi-shell dataset
  costs nothing while a second multi-shell hierarchical collection would.

Aligning the two (a `--radius-scales` mode for `nosp_hier_datagen`, plus the
thread-count-invariant emission from the collector pool) is exactly the open
backlog entry `hierarchical-collector-integration`, and belongs there.
