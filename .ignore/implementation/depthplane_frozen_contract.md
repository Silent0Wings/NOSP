# FROZEN CONTRACT — Idea 08 `depth-and-plane-predictor` (Model 3)

**This document is authoritative.** Every workstream implements against it verbatim.
Changing anything here requires changing this file first.

Plan: `.ignore/implementation/plan_depth_and_plane_predictor.md`
Playground: `playground/08_depth_and_plane_predictor/` (governed by `playground/PLAYGROUND_RULES.md`)

---

## 0. Scope decision (recorded)

Plan §1.2 allows `D ∈ {0..3}` symmetric **or** per-side `(dNear, dFar) ∈ {0..3}²` *if*
`asymmetric-split-depth-experiment` (idea 07) finds asymmetry useful.

**Idea 07 is a stub whose `run_flow.py` fabricates its numbers**
(`near_advantage = np.where(...)` in `playground/07_asymmetric_split_depth/scripts/run_flow.py`
is a hand-written constant, not a measurement). There is therefore **no evidence** for
asymmetry, and per plan §1.3 / §5 a claim may never exceed what was measured.

**Scope for v1: SYMMETRIC budgets only.** `budgetMode = 0`, `K = 4`, `D ∈ {0,1,2,3}`.
The `.nospdp` header carries `budgetMode` so per-side mode can land later without a
format break. Idea 07 is **not** a dependency of this flow.

---

## 1. Notation and the budget prefix property (the central design fact)

A depth-`D` tree has `2^D − 1` internal (forced) nodes. Node indices are **preorder of a
full binary tree**: node `i` has children `2i+1` and `2i+2`.

**Slot side (pinned 2026-10-09):** `2i+1` is the **lower** side of node `i`'s plane along its
axis and `2i+2` the **upper** side — the order `BuildWithSplitTree` emits. It is decided by
geometric side, never by `HierarchicalLabel` child order (whose `child[0]` is the h ≥ 0 =
upper side). Mapping by child order replayed every D ≥ 2 child plane on its sibling; datasets
written before this fix (cache tag without `lv2`) are invalid for D ≥ 2. Pinned by
`TestBunnyReplayPrefixArgmin` in `tests/spatial/test_depth_plane_labeler.cpp`.

| budget D | forced nodes | planes |
|---|---|---|
| 0 | (none) | 0 — pure SAH |
| 1 | 0 | 1 |
| 2 | 0,1,2 | 3 |
| 3 | 0,1,2,3,4,5,6 | 7 |

`PlaneCountForBudget(D) = D == 0 ? 0 : (2^D − 1)`.

**Prefix property (a theorem, not a test target):** the forced node set of budget `D` is a
prefix of the forced node set of budget `D+1`. Therefore **one** greedy labelling pass at
`maxBudget = 3` produces the plane for every node of every budget. The labeler then performs
`K` builds (one per budget) and `K` cost evaluations, never `1 + 2 + 4 + 8` label passes.
Per HTP `budget_prefix_property`, the *cost* of budget `D` must be recomputed by an
independent build at budget `D` (a forced prefix at depth 3 with SAH below is **not**
guaranteed to equal a build where levels > D are pure SAH) — so the K builds are mandatory,
not an optimization.

### Budget cost semantics (exact, pinned by HTP)
- **D = 0** → `BuildDefaultSAH`. `costByBudget[0]` must equal `C_SAH` **exactly**.
- **D = 1** → `BuildWithSplitTree` with only node 0 present. Must equal
  `OptimalSliceEvaluator`'s root-only best cost exactly (same rays, same grid).
- **D ≥ 2** → `BuildWithSplitTree` with nodes `0 .. 2^D−2` present.
- A node is applied only when `present == true` **and** the node's triangle set still admits
  a two-sided split (≥ 2 triangles, `MeshSplitter::ValidateSplit` passes). Otherwise that
  subtree recurses with standard binned SAH. Never a childless internal node.

---

## 2. Plane coordinates: node-local normalized offsets

`DepthPlaneNode::t ∈ [0.05, 0.95]` is normalized **within that node's own tight AABB**, and
`SplitPlane::AxisAligned(axis, nodeBounds, t)`. This matches `LabelNode` / `DatasetRecord`
(`bestT`) exactly. The runtime reconstructs the plane from the *build-time* node bounds —
which are deterministic given the same scene, config and forced ancestors, so the runtime
must re-derive bounds by walking the same forced splits in preorder. `BuildWithSplitTree`
owns that walk; the predictor only supplies `(axis, t)` per preorder node.

---

## 3. `.nospdp` binary format v1

Independently versioned (`kDepthPlaneSchemaVersion = 1`) — it does **not** touch
`kDatasetSchemaVersion` (frozen at 2) or `kHierDatasetVersion` (frozen at 1).

```
DepthPlaneHeader (exactly 64 bytes)
  | recordCount x DepthPlaneRecord (exactly 4468 bytes)
=> expected file size = 64 + 4468 * recordCount
```

### `DepthPlaneHeader` — 64 bytes
| offset | type | field |
|---:|---|---|
| 0 | `char[8]` | magic `NOSPDP\0\0` |
| 8 | `uint16` | `version` = 1 |
| 10 | `uint16` | `budgetMode` (0 = symmetric K=4) |
| 12 | `uint32` | `recordCount` |
| 16 | `uint32` | `candidateCount` = 153 (frozen axis sweep, `stepCount = 50`) |
| 20 | `uint32` | `maxNodes` = 7 |
| 24 | `uint32` | `recordSize` |
| 28 | `float` | `ct` = 1.0 |
| 32 | `float` | `ci` = 1.2 |
| 36 | `uint32` | `payloadCrc32` (CRC32 over everything after the header) |
| 40 | `uint32` | `lambdaCount` = 5 |
| 44 | `float[5]` | `lambdaGrid` = {0, 0.0005, 0.001, 0.002, 0.005} |
**Total 64.** `static_assert(sizeof(DepthPlaneHeader) == 64)`.

### `DepthPlaneNodeRecord` — 628 bytes
| offset | type | field |
|---:|---|---|
| 0 | `int8` | `axis` (−1 = absent / unlabelled) |
| 1 | `uint8` | `present` |
| 2 | `uint8[2]` | reserved |
| 4 | `float` | `t` |
| 8 | `float` | `cost` (+inf expected when absent) |
| 12 | `float` | `headroomPct` |
| 16 | `float[153]` | `costVector` |
**Total 1+1+2+4+4+4+612 = 628.** `static_assert(sizeof(DepthPlaneNodeRecord) == 628)`.

### `DepthPlaneRecord` — 4468 bytes
| offset | type | field |
|---:|---|---|
| 0 | `CameraPoseRecord` | `pose` (36 bytes, frozen, shared) |
| 36 | `float` | `sahCost` |
| 40 | `float[4]` | `costByBudget` (+inf where unmeasured) |
| 56 | `uint8[4]` | `planesByBudget` |
| 60 | `uint8[5]` | `bestBudgetByLambda` (argmin for each λ, ties → lowest D) |
| 65 | `uint8` | `nodeCount` (present prefix length, ≤ 7) |
| 66 | `uint8[2]` | reserved |
| 68 | `float` | `footprint` |
| 72 | `DepthPlaneNodeRecord[7]` | `nodes` (preorder) |
**Total 72 + 7·628 = 4468.** `static_assert(sizeof(DepthPlaneRecord) == 4468)`.

Reader validation order (mirroring `DatasetFile::Read` / `HierarchicalDatasetFile::Read`):
magic → version → `recordSize` → `candidateCount == 153` → `maxNodes == 7` →
`budgetMode == 0` (refuse anything else by name) → exact file size → payload CRC32.
Then structural invariants: `nodeCount ≤ 7`; every record with `nodeCount > i` has
`nodes[i].present == 1`; `present == 0` ⇒ `axis == -1`; `axis` ∈ {−1,0,1,2};
`costByBudget[0] == sahCost` (bit-exact); `planesByBudget[D] == PlaneCountForBudget(D)`.

### Provenance sidecar
`<name>.nospdp.provenance.json`, reusing `DatasetProvenance` fields plus:
`budgetMode`, `maxBudget`, `lambdaGrid`, `candidateCount` (153), `ct`, `ci`,
`datasetSha256`, `meshSha256`, `"complete": true` written **last** (the
`fc.ensure_dataset` contract requires the literal substring `"complete": true`).

---

## 4. ONNX contract — `assets/neural/nosp_model3_depth_plane.onnx`

Model 1 and Model 2 contracts are **untouched** (separate files, separate tensor names).

| kind | name | dtype | shape |
|---|---|---|---|
| input | `camera_pose` | float32 | `[B, 7]` |
| output | `depth_logits` | float32 | `[B, 4]` |
| output | `node_axis_logits` | float32 | `[B, 7, 3]` |
| output | `node_offset` | float32 | `[B, 7]` |
| output | `node_present` | float32 | `[B, 7]` |

- `B` is dynamic (opset 17, `dynamic_axes` on every input and output).
- `node_offset` is produced by a **sigmoid rescaled into `[0.1, 0.9]`**:
  `offset = 0.1 + 0.8 * sigmoid(raw)`. Guaranteed by construction, asserted at load.
- `node_present[b][i] = 1.0` iff `i < 2^argmax(depth_logits[b]) − 1`, else `0.0`.
- The **7-D normalized pose** must be bit-identical to Model 1's normalization. Reuse
  `tools/training/nosp_train/feature_encoder.py` / `dataset_preprocessor.py`; do **not**
  reinvent a second normalizer.
- Required ONNX metadata: `nosp.dataset_sha256`, `nosp.mesh_sha256`,
  `nosp.checkpoint_sha256`, `nosp.scene_source`, `nosp.budget_mode` (= `"symmetric"`),
  `nosp.version` (= `"1"`). Missing `nosp.dataset_sha256` ⇒ the runtime **refuses to load**
  (HTP `unbound_model_refused`), never a silent fallback.

---

## 5. CLI contracts

### 5.1 `build/bin/nosp_depthplane_datagen.exe`
```
--out <path.nospdp>            required
[--views N]                    default 48
[--rays R]                     default 64
[--seed S]                     default 1337
[--radius-scales a,b,c]        default "0.4,0.6,1,2,4,8"
[--max-budget D]               default 3, clamped [0,3]
[--threads T]                  default 0 = hardware_concurrency
[--mesh <path>]                default the canonical bunny (external/3d/bunny.obj.txt)
```
Exit `0` ok, `1` error, `2` environment (mesh missing).
Writes `<out>` then `<out>.provenance.json` (complete:true last). Thread pool + ordered
writer: workers compute `DepthPlaneLabel` per view, records are written in **view order**,
so identical inputs ⇒ byte-identical file.

### 5.2 `build/bin/nosp_headroom_audit.exe --depthplane`
```
--depthplane                   selects the depth-plane audit (mutually exclusive with the
                               flat .nospds path; without it, behaviour is unchanged)
--dataset <path.nospdp>        required
--out <prefix>                 writes <prefix>.md and <prefix>.json
[--group-by-radius]            per distance shell
[--min-headroom-pct F]         default 1.0
```
Exit `0` = LEARNABLE, `5` = NOTHING TO LEARN (the existing convention, see
`_shared/stages.py::headroom_audit`), `1` = error.

Rows, per shell and pooled, **for every λ in the grid** (plan §1.2 / §5 go-no-go gate 1):
| row | definition |
|---|---|
| `sa` (a) SAH | `C_SAH / C_SAH` = 1.0 by construction |
| root-only | best fixed depth 1 with oracle planes |
| best fixed depth | `min_D mean_v C_v(D)/C_v,SAH` (oracle planes at that D) |
| best fixed (depth, planes) | best *constant* `(axis,t)` per node family — the pose-blind floor |
| oracle per-view D* | `mean_v min_D [C_v(D)/C_v,SAH + λ·planes(D)]` |
| **gain** | `bestFixedDepth − oracleD`, in % of `C_SAH` — **the gate-1 quantity** |
| random budget | uniformly drawn D per view, seeded |

Gate 1: gain ≥ 1.0 % on ≥ 2 shells for **some** λ in the grid.

### 5.3 `build/bin/nosp_eval.exe --depthplane`
```
--depthplane                   selects the depth-plane eval path
--dataset <path.nospdp>        required
--predictions <path.csv>       required
--out <path.md>                required
[--split-name S]
[--required-eta F]             default 0.85
```
Exit `0` = PASS, `1` = FAIL, `3` = fingerprint mismatch (existing convention).

Report rows — plan §1.2 (a)–(g), per shell and pooled, as **mean C/C_SAH**:
`(a)` Model 3, `(b)` oracle D* tree, `(c)` best fixed depth + oracle planes,
`(d)` best fixed depth + best constant planes, `(e)` Model 1 root-only,
`(f)` SAH (= 1.0), `(g)` random budget.
Also reports inference + rebuild time per view.

### 5.4 Prediction CSV (Model 3 → `nosp_eval --depthplane`)
Comment header required (fingerprint chain, same as idea 01):
```
# train_dataset_sha256=<64 hex>
# eval_dataset_sha256=<64 hex>
viewpointId,depth,axis0,t0,axis1,t1,axis2,t2,axis3,t3,axis4,t4,axis5,t5,axis6,t6
```
16 columns. `depth ∈ {0,1,2,3}`; `axisN ∈ {-1,0,1,2}`; `tN ∈ [0,1]`.
Nodes ≥ `2^depth − 1` carry `axis = -1`.

---

## 6. C++ headers (authoritative — written by the orchestrator)

`include/nosp/spatial/DepthPlaneLabeler.hpp`
`include/nosp/spatial/DepthPlaneDatasetFile.hpp`
`include/nosp/spatial/SplitConstrainedBuilder.hpp`  (`BuildWithSplitTree` + `PlaneNode`)
`include/nosp/neural/DepthPlanePredictor.hpp`

Implementations live in `src/spatial/` and `src/neural/` (auto-globbed by
`file(GLOB_RECURSE NOSP_CORE_SOURCES ...)`, so no CMake edit is needed for library code).

---

## 7. Hard invariants every workstream honours

1. `nosp::spatial` / `nosp::neural` namespaces; C++20; English comments only.
2. Zero warnings under MSVC `/W4 /WX` and `-Wall -Wextra -Werror`.
3. Header must compile standalone (IWYU): include everything it uses.
4. No heap allocation in the runtime decode + build path after warm-up (arena-backed
   `BuildWithSplitTree`; preallocated ONNX output tensors). The two copy-out allocations
   of the value-returning `FlatBVH` API are the documented, expected exception.
5. Determinism: identical inputs ⇒ bit-identical outputs (dataset files, builds, labels).
6. Oracle parity: any predicted tree returns the same closest hits as brute force.
   Predictions change cost, never correctness.
7. **No fabricated numbers.** Every reported figure comes from a real measurement of a real
   artifact. A negative result is a valid outcome; a simulated one is not.
8. Never run mutating git commands.

---

## 9. Amendments applied during implementation (contract kept truthful)

These supersede the earlier wording in this document where they differ. Each was
forced by something the original text got wrong, and each is reflected in the
headers.

1. **`.nospdp` record sizes are 628 / 4468 bytes**, not the 628 / 4472 first written
   here. `DepthPlaneNodeRecord::axis` is `int8` (not `int32`) so the record lands on
   exactly 628 with no padding: `1 + 1 + 2 + 4 + 4 + 4 + 4·153`. Verified by
   `static_assert` in the header and by the reader's size checks.

2. **`nodeCount` is a COUNT of present slots, not a present-prefix length.** Slot `s`
   may legitimately be absent while its *sibling* is present, because the greedy pass
   demotes one side to a leaf independently of the other. What does hold — and is what
   the writer and reader enforce — is **ancestor closure**: `Present(s) ⇒
   Present(parent(s))`. That is the invariant the prefix property actually needs,
   because it guarantees a forced plane is always resolved under the same forced
   ancestors the labeler measured (and therefore that its node-local `t` lands on the
   same world plane at build time).

3. **`SplitConstrainedBuilder::PlaneNode` is `{int axis; float t; bool present;}`**,
   not a world-space `SplitPlane`. A world-space plane cannot be replayed at runtime
   without shipping the label-time node bounds; node-local `(axis, t)` can, because
   the builder re-derives each node's tight box by walking the same forced splits. This
   is also the convention `DatasetRecord::bestT` and `DepthPlaneNode::t` already use.

4. **`BuildConfig` gained `minTriangleRatio`** (default `MeshSplitter::kDefaultMinTriangleRatio`).
   Without it the builder had no way to reject the same skewed planes the labeler
   rejected, so a label could be replayed into a degenerate split. Safe to add: nothing
   in the repository aggregate-initializes `BuildConfig` positionally.

5. **Degenerate forced node ⇒ SAH subtree, not a leaf.** `BuildWithSplit`'s root-only
   fallback (a single leaf) is correct for a root but would DELETE the whole subtree
   beneath a mid-tree forced node, so the tree path falls back to the standard SAH
   cascade in place. The SAH cascade was extracted into a lambda to make that possible
   without duplicating it; the pre-existing paths reach the same code with identical
   results (pinned by `nosp_builder_tests`: 466 checks PASS).

6. **Entry point is `nosp_depthplane_datagen`, not `--emit-depthplane` on the flat
   collector.** The depth label's record type, threading and file format are distinct
   enough that bolting it onto the `.nospds` writer would have put two formats in one
   tool. `--checkpoint` / `--resume` were not carried over: an interrupted run is
   regenerated. The audit DID land as the planned `nosp_headroom_audit --depthplane`,
   because it shares the flat audit's exit-code contract that the orchestrator reads.

7. **Audit row "best fixed (depth, planes)" is reported as unavailable, not estimated.**
   It needs a rebuild per view with constant planes, which the stored cost vectors
   cannot yield. Estimating it from a surrogate would be exactly the fabrication plan
   §1.3/§5 forbid.

8. **`PlaneCountForBudget(0) == 0`, `(1) == 1`, `(2) == 3`, `(3) == 7`.** Budget 0 has
   no build of its own beyond `BuildDefaultSAH`, and `costByBudget[0]` is assigned
   FROM `sahCost`, which is what makes `depth0_equals_sah` true by construction.

> **Observed launcher bug, not fixed outside this idea:** every
> `playground/NN_*/run_all.bat` for ideas 07 and 09–17 wraps its flow call in an
> `if exist (...)` block ending in `exit /b %errorlevel%`. In a batch parenthesised
> block `%errorlevel%` is expanded at PARSE time, so those launchers return the exit
> code of whatever ran *before* the flow and report **0 on a FAIL** — a rule-2
> violation. Idea 08's own launcher uses a `goto` label and was verified to return 4.
> The other ten belong to other in-flight workstreams and were left untouched.

## 8. Workstream file ownership (as actually executed)

| WS | files |
|---|---|
| A (C++ spatial) | `src/spatial/DepthPlaneLabeler.cpp`, `src/spatial/DepthPlaneDatasetFile.cpp`, `src/spatial/SplitConstrainedBuilder.cpp` |
| B (CLIs + audit) | `src/tools/DepthPlaneDatagenMain.cpp`, `include/nosp/spatial/DepthPlaneAudit.hpp`, `src/spatial/DepthPlaneAudit.cpp`, `src/tools/HeadroomAuditMain.cpp` |
| C (Python) | `tools/training/nosp_depthplane_schema.py` — the `model3_*` / `train_model3.py` / `export_model3_onnx.py` files were **not written** (G1 failed, so no training runs) |
| D (runtime) | `include/nosp/neural/DepthPlanePredictor.hpp` was written; `src/neural/DepthPlanePredictor.cpp` was **not** — the ONNX exporter that would produce its input does not exist |
| E (playground) | `playground/08_depth_and_plane_predictor/**` |
| F (tests) | `tests/spatial/test_depth_plane_labeler.cpp` — `tests/neural/test_depth_plane_predictor.cpp` was **not** written |

The C++ library TUs are auto-globbed by `file(GLOB_RECURSE NOSP_CORE_SOURCES …)`
so `nosp_app` and the engine build them with no CMake line. The CLIs and test
executables are declared explicitly against `NOSP_DEPTHPLANE_SOURCES`, an
intentional closed TU list (see the comment at that block).

## 10. Workstream C landed (2026-10-16, owner decision "start Model 3 code")

- `tools/training/model3_depth_plane.py` (network, loss, decode, tree rows), `train_model3.py`,
  `export_model3_onnx.py`, `predict_model3.py`; idea-08 config `playground/08_*/configs/model3_depth_plane.yaml`
  (the trainer's defaults; nothing tuned, no run measured).
- ONNX exactly as section 4 (names, shapes, dynamic B, opset 17, `node_offset` in [0.1, 0.9], `node_present`
  rule, metadata incl. `nosp.budget_mode` / `nosp.version`); plus Model 1's normalization keys
  (`nosp.pose_features=p_hat_quat7`, `nosp.pose_norm_center` / `_radius`) so the runtime can encode poses.
  The 7-D pose uses `dataset_preprocessor.normalize_poses` on an adapter record array (no second normalizer).
- **Amendment to section 5.4:** predictions are written as CSV v1 **tree rows** (`viewId,node,familyId,p0..p3`,
  family 0, params {axis, t}) for the measured evaluator `nosp_pred_eval --hier`, not the 16-column file for
  the never-built `nosp_eval --depthplane`. The `.nospdp` slot order (child 2i+1 = lower side) is remapped to the
  tree-mode heap order (child 2i+1 = h >= 0 side) by `HEAP_FROM_NOSPDP = (0, 2, 1, 6, 5, 4, 3)`.
- Proof of the remap and format (`tools/training/tests/test_model3.py`, real data): the .nospdp's own label
  planes, written as tree rows and scored by `nosp_pred_eval --hier` against a .nospds + axis-only .hier of the
  same 12 views, reproduce `costByBudget` exactly on 12 / 12 views.
- Loss v1: depth expected relative cost with non-finite budgets masked and the softmax renormalized; per-node
  axis CE + SmoothL1(t) on label-present slots. The per-node cost-aware term (`node_expected_cost`, renormalize-masked rule) landed the same day.
- Workstream D landed the same day: `src/neural/DepthPlanePredictor.cpp` (decode rules, refusal contract, load-time
  node_present probe, per-pose bound zero-allocation calls; PredictBatch loops per pose, documented in the header),
  tested by `tests/neural/test_depth_plane_predictor.cpp` on a real exported Model 3 (fixture CTest `model3_fixture`):
  C++ decode == Python ORT decode on 16 poses, refusals, zero allocation, oracle parity on 16,384 rays.
- The flow's predict stage + .nospds/.hier label pair are wired (2026-10-16); still open: any full run (asked separately).

