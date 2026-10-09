# Partitioner Gradients — Variant A (whole-view) evidence report

**Idea:** `10_partitioner_gradient_whole_view` — *Partitioner Gradient Variant A: cell = the entire view; one structure per (pose, orientation, depth level).*
**Entry:** `.ignore/todo/todo.md` → section J, `partitioner-gradient-whole-view`
**Plans:** [parent](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient.md) · [variant A](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient_whole_view.md)
**Playground:** [playground/10_partitioner_gradient_whole_view](file:///c:/Users/silent/Github/NOSP-/playground/10_partitioner_gradient_whole_view)
**Status:** Gate 1 complete. Rows present for **both** workloads. Keep/drop decided by the computed rules.
**Date:** 2026-10-07 · **Scene:** Stanford Bunny, `external/3d/bunny.obj.txt`, 4,968 triangles

---

## 1. What was measured, and what "cheapest" means

For each camera pose on each depth shell, every cached structure is measured on the whole mesh under two workloads that are **counted in the same pass and stored separately, never blended**:

| workload | cost | counters |
|---|---|---|
| `W_ray` | `Ct·nodeTests + Ci·triTests` | `TraverseCountedTree<true>` — the one counted ray kernel |
| `W_cull` | `Cn·nodeTests + Co·objectTests` | `QueryCountedTree<true>` — the one counted culling kernel |

Weights are the engine defaults `Ct = 1.0, Ci = 1.2, Cn = 1.0, Co = 1.0`. **Raw counts are what is stored**, so these ratios can be swept later without recollecting a single ray.

Variant A's contribution to the accounting is deliberately nothing: one cell, one domain, one full-length ray segment, the whole frustum, **zero** `CountOverhead`. That is what lets its ray costs be required to be *bit-equal* to the independent per-view reference rather than merely close.

## 2. Commands

```powershell
# build
cmake --preset release
cmake --build build --target nosp_partitioner_gradient nosp_layout_whole_view_tests nosp_counted_tree_tests nosp_counted_frustum_query_tests nosp_structure_selector_tests

# collection: 6 depth shells x 512 directions = 3,072 poses; 32x32 ray grid per pose; both workloads
build\bin\nosp_partitioner_gradient.exe --variant whole-view --workload both `
    --out .ignore\benchmark_results\partitioner_gradient\A `
    --radius-scales 0.4,0.6,1,2,4,8 --directions 512 --rays 32 --seed 1337

# Gate 1 tournament over the collected directory
build\bin\nosp_partitioner_gradient.exe --tournament .ignore\benchmark_results\partitioner_gradient\A `
    --out .ignore\benchmark_results\partitioner_gradient\A

# verification suites
ctest --test-dir build -C Release -R "layout_whole_view|counted_tree|counted_frustum_query|structure_selector" --output-on-failure

# the idea's own flow (Gate 1 decision as the exit code)
playground\10_partitioner_gradient_whole_view\run_all.bat
```

**Collection result:** the primary `full` run collected 6,144 poses × 1 cell × 4 slots in **3,182.8 s**, counting both workloads. The 512-direction cross-check collected 3,072 poses × 1 cell × 4 slots in **170 s** (a later identical rerun took 394 s purely from other agents' concurrent load).

**Determinism:** two independent 512-direction runs produced a **byte-identical** `records.bin` —
`SHA-256 302DA4E039F03141AEE4D7A15B81DE22BABDA55B1BB1B323E45F84F8E1E98DF7`. The file carries a magic header, a fixed-layout POD payload and a CRC32 trailer; a flipped byte or a truncated file is refused by the reader rather than half-read.

**Artifacts.**

| what | where |
|---|---|
| full-scale collection, tournament, maps, verdict | `playground/_output/10_partitioner_gradient_whole_view/full/` (`02_tournament/tournament.{md,json}`, `03_plots/` with 24 PNGs + 14 tables, `04_gate1_decision/gate1_summary.md`, `verdict.json`) |
| 512-direction cross-check + its maps | `.ignore/benchmark_results/partitioner_gradient/A2/` |
| raw counts (both runs) | `records.bin` in the collection directory |

**Scale note.** The 512-direction run exists as a **cross-check**, not as the headline: it exists so the verdict could be shown not to depend on sampling density, and because a 3,183 s run is a poor inner loop while the code is being written. It is dominated almost entirely by the `bruteforce` oracle entrant, whose counted cost is `rays × 4,968` triangle tests by definition, so its cost grows quadratically in the ray-grid edge with nothing to tune.

## 3. Bucket table (every entrant, including the exclusions)

The bucket has **6 slots over 5 distinct structures** (`totalMemoryBytes = 518,112`):

| slot | label | entrant id | kind |
|---:|---|---:|---|
| 0 | `bruteforce` | 0 | linear scan (oracle / cost ceiling) |
| 1 | `flatbvh-sah-leaf4` | 3 | binned-SAH BVH, leaf 4 |
| 2 | `flatbvh-sah-leaf8` | 3 | binned-SAH BVH, leaf 8 |
| 3 | `flatbvh-sah-leaf16` | 3 | binned-SAH BVH, leaf 16 |
| 4 | `pca-oriented` | 8 | **principal-axis** split tree |
| 5 | `pca-oriented` | 8 | idem (distinct slot, identical tree — see the note below) |

Excluded — listed with the reason, **never substituted, never scored**:

| label | id | status | reason |
|---|---:|---|---|
| `bvh-index` | 1 | uncounted | vendored node set has no read-only accessor yet (plan Stage 1 Item 3) |
| `tinybvh` | 2 | uncounted | as above |
| `octree` | 4 | uncounted | as above |
| `uniform-grid` | 5 | uncounted | as above |
| `rtree` | 7 | uncounted | as above |
| `kdtree` | 6 | uncounted | node regions are built by cutting at primitive **centres** from a full-float-range default, so node regions are not primitive bounds — an exported tree could not answer rays correctly. **Permanent: not merely unwired.** |
| `octree` | 4 | uncounted | OrthoTree keeps "stucked" boxes on **internal** nodes, which `CountedTree` cannot express (a node is a leaf iff `childCount == 0`); representing it would mean inventing leaf children the library does not have |
| `uniform-grid` | 5 | uncounted | the sparse hash stores no cell box (it is derived, and the adapter pads it at query time) and has no root |
| `nosp-oracle` | 9 | uncounted | view-dependent: built per pose, never cacheable, so never a label (reference row only) |
| `quadtree` | 10 | not applicable | 2-D structure; neither workload is 2-D |

`bvh-index`, `tinybvh` and `rtree` are `uncounted` for the remaining reason: their node set sits behind a private `shared_ptr<detail::…State>` whose type is defined only in the adapter `.cpp`, so one read-only accessor plus the adapter translation unit must be added first. Of those, `tinybvh` is the cheapest genuine candidate (its `BVHNode` exposes `aabbMin`/`aabbMax`/`leftFirst`/`count` with `is_leaf() == count > 0`, mapping 1:1 onto `CountedNode`).

**A caveat that must travel with any future vendored export**, recorded in `StructureExporters.hpp` so the next implementer cannot miss it: none of the vendored BVH / kd / R-tree stores the split axis in a built node, so `CountedNode::axis` can only default to 0 and the counted kernel's sign-based near-child rule **cannot** reproduce that library's own traversal order. For such an entrant the box-test count is legitimately "that structure, traversed by the one common kernel" — which is the fairness property this whole design exists to guarantee — but it must **not** be described as reproducing the library's native traversal cost. `FlatBvhSah` and `PcaOriented` do carry the axis, so they are the two entrants whose counted cost tracks their own traversal.

### The `pca-oriented` entrant, and a plan premise that turned out to be false

The parent plan (Stage 1 Item 4) states that `PCAOrientedIndex` "stores boxes in a rotated frame" and that its export would have to carry that frame. **That is not what the implementation does.** `PCAOrientedIndex::Node::box` is documented and implemented as a *world-space* conservative `BoundingBox` — "conservative union of every primitive in this subtree" — and the backend's own `Query` tests it with the shared `Frustum::Intersects`, exactly like every other backend. The principal-axis orientation decides only *which direction each split is made along*; it never changes how a box is represented. I verified this in `PCAOrientedIndex.hpp:60-65` and `PCAOrientedIndex.cpp:437,449` before acting on it.

Consequence: `ExportPcaOriented` is **faithful**, needs **no new accessor** (`Nodes()` and `PrimIndices()` were already public), and is a real third structure — a genuinely different split rule rather than another leaf size of the same builder. The slot table carries it twice because `PartitionerBucket::DefaultSpecs()` holds `pca-oriented` twice while `BuildCountedEntrant` ignores the leaf-size field for it; the duplicate is a **known cosmetic defect**, not two structures, and it changes no reported metric because it is a duplicate with identical cost. Fixing it is a one-line dedupe in the spec table.

### Mean per-pose cost by slot (512-direction run, 6 slots)

| slot | `W_ray` (relative) | `W_cull` (relative) |
|---|---:|---:|
| `bruteforce` | ×175.107 | ×1.000 |
| `flatbvh-sah-leaf4` | **×1.000** | ×1.587 |
| `flatbvh-sah-leaf8` | ×1.059 | ×1.306 |
| `flatbvh-sah-leaf16` | ×1.250 | ×1.145 |
| `pca-oriented` | ×1.517 | ×1.366 |

This is the whole result in one table. The PCA-oriented tree is a **worse** ray traverser than any SAH variant (×1.52) and a worse culler than `bruteforce` (×1.37). Adding a genuinely different structure changed **not one reported gain** — `W_ray` pooled 0.000166 %, `W_cull` pooled 0.838139 %, level-0 5.028835 %, all identical to the 4-slot run byte for byte. That is the strongest available evidence that the "nothing to learn for ray traversal" verdict on the bunny is a property of the *problem*, not an artefact of a thin bucket.


## 4. Gate 1 — tournament (the user's question, answered by computation)

Global best = the single structure with the lowest total cost over the whole dataset, per workload: the status quo every variant must beat. Net gain = `1 − C_oracle(with overhead) / C_globalBest`.

**Primary run — the idea's own flow `full` mode: 6,144 poses (6 shells × 1,024 directions) × 64² rays = 100,663,296 ray traces × 4 slots, 3,182.8 s.**

| workload | depth | poses | oracle cost | global-best cost | net gain % | view-dep index | flat share | global-best slot |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `W_ray` | **pooled** | 6144 | 335,679,268.0 | 335,679,268.0 | **0.000000** | 0.000000 | 1.000000 | 1 |
| `W_ray` | 0–5 | 1024 ea. | — | — | **0.000000** | 0.000000 | 1.000000 | 1 |
| `W_cull` | **pooled** | 6144 | 30,274,246.0 | 30,529,536.0 | **0.836207** | 0.104329 | 0.899089 | 0 |
| `W_cull` | 0 | 1024 | 4,832,966.0 | 5,088,256.0 | **5.017240** | 0.625977 | 0.394531 | 0 |
| `W_cull` | 1–5 | 1024 ea. | 5,088,256.0 | 5,088,256.0 | 0.000000 | 0.000000 | 1.000000 | 0 |

**Cross-check — the 512-direction × 32² runs** (`.ignore/benchmark_results/partitioner_gradient/A2` with 4 slots, `A3` with 6 slots): `W_cull` pooled 0.838139 %, level 0 5.028835 %, view-dependence 0.104492, flat share 0.898438; `W_ray` pooled 0.000166 %. The two densities agree to within a few hundredths of a percent on every pooled figure, and **adding the `pca-oriented` entrant changed no reported gain at all**, so the verdict depends on neither the sampling density nor the bucket's breadth.

Gross gain equals net gain on every row, because variant A charges **zero** layout overhead. That is not a coincidence to be papered over: it is the definition of this variant, and it is why B and C — which do add chunk-box tests and per-slice restarts — must beat A on *net*, not on gross.

### Computed outcomes

| pair | pooled net gain | rule 1 (≥ 1 % on any depth level) | rule 2 (drop worst) | outcome |
|---|---:|---|---|---|
| A / `W_ray` | 0.000000 % | fails on **every** level | not fired (one variant) | **NOTHING TO LEARN** |
| A / `W_cull` | 0.836207 % | satisfied (5.017 % at level 0) | not fired (one variant) | **KEPT** |

**Workload recommendation: `W_cull`.** Variant A survives Gate 1 for `W_cull` and is **not** trained for `W_ray`. The idea's flow returns **PASS, exit 0** (`playground/_output/10_partitioner_gradient_whole_view/full/verdict.json`), and its own independent recomputation of the Gate 1 rules agrees with the C++ tournament on all 32 compared pairs (max |difference| 4.6e-07, i.e. print precision).

Rule 2 needs at least two variants to compare; with one variant present it has nothing to drop, so a lone variant is kept or dropped by rule 1 alone. Stated explicitly because the rule read literally ("the worst variant is dropped") would drop the only variant and report an empty tournament. When variants B and C land, rule 2 starts firing and this paragraph stops applying.

### Two results worth stating plainly

**1. Whole-view switching buys EXACTLY nothing for ray traversal.** At the plan's own scale the gain is **0.000000 % on every one of the six depth levels**, the view-dependence index is **0.000000**, and the flat share is **1.000000**: all 6,144 poses on the entire sphere, at every distance, choose the same structure (`flatbvh-sah-leaf4`). The gradient-map table `gradient_W_ray_d0.txt` shows this as a wall of `x_01`. This independently reproduces the verdict `per-view-structure-selection` anticipated for its own view-dependence index: **with these structures, on this mesh, one cached structure for every view is exactly as good as the per-view optimum.** The 512-direction run's 0.000166 % (a single level preferring a different leaf size at 6.6 % of cells) is sampling noise around zero, not a signal.

**2. For culling, the oracle is a linear scan at five of six depth levels.** `bruteforce` (slot 0) has the lowest total culling cost at levels 1–5, exactly `poses × (1 node test + 4,968 object tests)`. This is not a bug: when the frustum contains the whole mesh, *every* structure tests every object anyway, so a hierarchy only adds node tests on top of the same object tests. The BVH wins only at the closest shell — level 0: 5.017 % net gain, 62.6 % of cells disagreeing with the global best — which is precisely where part of the mesh falls outside the view and a hierarchy can reject whole subtrees.

Consequence for the family: variant A's *entire* culling gain comes from one depth level out of six. A variant that decomposes the view (C) or the mesh (B) has an obvious place to earn its overhead — level 0 — and the tournament is structured to charge the overhead there.

**A subtlety worth not misreading.** `bruteforce` is the *pooled* culling winner (×1.000 in §3) while `flatbvh-sah-leaf16` wins 62.7 % of the *level-0 cells*. Both are true and the difference is the entry's whole point: treated as a single global choice, the flat scan wins on total because its dominance at levels 1–5 outweighs its level-0 loss; treated per view, the level-0 optimum is worth 5 %. A whole-view labeler cannot have both — it must commit to one structure for the entire run — which is exactly the limitation variants B and C exist to test.


## 5. Verification (all green)

| suite | result |
|---|---|
| `test_layout_whole_view.cpp` — variant A's own gate suite | **288 checks, 0 failures** |
| — `trivial_layout` | 1 cell, 1 domain, one full segment, full frustum, zero overhead |
| — `ray_hit_parity` | **0 mismatches / 49,152** hit comparisons across the slots |
| — `equals_structure_selector` | **0 mismatches / 48 poses × 2 shared entrants**, exact equality of `boxTests`, `triTests` and composite against `StructureSelector::Evaluate` |
| — `equals_plain_query` | **0 count and 0 visible-set mismatches / 192** slot-queries against a direct `QueryCountedTree` + `BruteForceIndex` |
| — `separability_trivial` | **0 mismatches / 96** — per-cell argmin equals the enumerated joint optimum |
| — `no_alloc_per_pose` | passes |
| `test_counted_tree.cpp` | 106 checks, 0 failures; **0 mismatches / 196,608 rays** bit-equal to the existing `TraverseRay<true>` label kernel |
| `test_counted_frustum_query.cpp` | 2,447 checks, exit 0; **0 mismatches / 576** comparisons vs the brute-force oracle; hand counts exact |
| `test_structure_selector.cpp` | **178 checks, 0 failures**; **0 mismatches / 393,216** comparisons vs a 4,968-triangle scan |
| build | clean under `-Wall -Wextra -Werror` |
| `records.bin` determinism | byte-identical across three independent runs |
| CTest `layout_whole_view \| counted_tree \| counted_frustum_query \| structure_selector` | **100 % passed, 4/4** |

Two of the selector suite's assertions were **tightened, not loosened**, when `pca-oriented` joined the bucket: the exact two-entrant tie-mask pin now checks its precondition (`okCount == 2`) before pinning the exact mask, and the `marginPct` runner-up is *derived* from the Ok rows instead of being assumed to be `bruteforce`. Neither check was deleted; both still assert the same contract, on a wider bucket.

### A rule deviation, stated rather than hidden

The parent plan's prose says the BruteForce entrant counts **0 node tests**. The implemented kernel charges **one node test for every popped node, the root included** — one uniform rule applied to every structure, which is exactly what the existing `TraverseRay` does. BruteForce is therefore `rays × 1` node tests + `rays × 4,968` triangle tests, not 0. The uniform rule is the fair one (a bespoke exemption for the oracle would make it incomparable), it costs BruteForce ~1 unit per ray out of ~4,969, and the real rule is what the tests assert.

## 6. Defects found and fixed during this work

These are recorded because each was a *silent* wrong answer, not a crash:

1. **`bucket_table.json` / `manifest.json` were invalid JSON.** A Windows path written verbatim produced `"C:\Users\..."`, where `\U` is not a legal escape. Fixed with an explicit JSON escaper (backslashes → forward slashes, quotes and control characters escaped); both files now parse.
2. **Per-level tournament rows repeated the pooled shares.** `viewDependenceIndex` and `flatShare` were copied from the pooled row into every depth row, which hid the one genuinely view-dependent level. Now computed per level — and the correction is what exposes the level-0 culling result in §4.
3. **An under-reserved traversal scratch silently undercounted.** `equals_plain_query` caught this: the guard descends the near child only instead of overflowing, so the run completes and reports a plausible but *wrong* cost. Added `CountedScratch::IsReservedFor` / `CullScratch::IsReservedFor` and a bucket-wide `MaxNodeCount()` / `MaxChildCount()` so a shared scratch is provably adequate and a caller can assert it.
4. **`FrustumExtractor.hpp` documented the opposite of its behaviour.** It claimed a degenerate camera makes `Intersects` *reject* every box; with a zero normal `SignedDistance` is exactly `0.0f` and the predicate rejects only on `< 0.0f`, so it **accepts** every box. The behaviour is kept (an accept-everything frustum makes every structure look maximally expensive — a recoverable tie — whereas reject-everything would hand a fabricated near-zero cost to whichever structure was looked at first), the header now says so, and `IsDegenerateFrustum` lets a caller refuse the pose. `nosp_partitioner_gradient` does exactly that.
5. **`run_all.bat` could never return a non-zero exit code.** `%errorlevel%` inside an `if exist ( ... )` block is expanded at parse time, so it was always 0. Fixed in this idea's `run_all.bat`; **the same pattern is present in the sibling ideas' `run_all.bat` files** and should be checked there.

## 7. Gradient maps

`playground/10_partitioner_gradient_whole_view/scripts/plot_partitioner_gradient.py` writes, per workload and depth level, `gradient_<W>_d<L>.png` (equirectangular pose map coloured by winning slot), `margin_<W>_d<L>.png` (winner margin) and `gradient_<W>_d<L>.txt` (latitude × longitude majority-label table in the sketched `|x_06||x_02|…` style), plus `win_share.csv` and `gradient_summary.md`. **24 PNGs + 12 text tables** were produced at both scales.

For variant A the maps are the user's literal picture: **one winner per pose cell per level**. Two of them are the whole result in one glance:

- `gradient_W_ray_d0.txt` is a 12 × 6 table in which **every single bin reads `x_01`** (`flatbvh-sah-leaf4`), and the same is true at every depth level — the whole pose sphere at every distance picks the same structure. The ray-traversal "gradient" does not exist on this mesh.
- `win_share.csv` at `W_cull` level 0 (512-direction run): `bruteforce` 191/512 cells (37.3 %), `flatbvh-sah-leaf16` **321/512 (62.7 %)**, the other two slots 0. That 62.7 % is the level-0 view-dependence index in §4, and it is the one place in the dataset where the winner genuinely changes across the sphere.

The plot script degrades to text tables and Markdown with a printed notice when `matplotlib` is missing, rather than crashing the flow or silently writing nothing; `matplotlib` was installed into `tools/training/.venv` to produce the PNGs, and `plots_status.json` records which outputs exist.


## 8. Declared non-goals of this stage

Not implemented, and named here so their absence is visible rather than inferred from a zero:

- **Model 4 training** — Gate 1 marks A/`W_ray` NOTHING TO LEARN, so the parent plan forbids training that pair; `A`/`W_cull` survives and is eligible.
- **`StructureSwitchController`** and **`GradientSwitchIndex`** — runtime switching (parent Stage 1 Items 7–8).
- **Scripted-path oracle switch rate** — the tournament column needs the five scripted paths from `runtime-inference-replay-runner`; no number is printed rather than a proxy being invented.
- **Orientation (look-offset) ablation** and **cost-weight-ratio sweeps** — the look-offset dimension is wired (`--look-offsets`, `--look-azimuths`, and `ApplyLookOffset` keeps the eye fixed so the offset cannot change the depth level) but only the canonical `{0}` set was collected.
- **`.nospgrad` container framing** — the identical raw counts ship in `records.bin` (magic + fixed-layout POD + CRC32); the container is parent Stage 1 Item 5.
- **Gate 2** — no training happened, so there is nothing to replay.

## Variant C — frustum cells (screen tile × view-depth slice), Gate 1 rows

Source: `playground/12_partitioner_gradient_frustum_cells` full run, 2026-10-09
(`playground/_output/12_partitioner_gradient_frustum_cells/full/04_gate1_decision/gate1_summary.md`).
6144 poses (6 shells × 1024 directions), 64² rays, 6-slot bucket. Net gain is against a
**whole-view baseline over the same poses and bucket** (`--baseline`): one structure, whole
bunny, no layout overhead (parent §1.3). Restart root tests and duplicate visible-object
tests are booked as C's overhead; net cost is unchanged by the bookkeeping.

| configuration | W_ray pooled net % | W_ray best level % | W_cull pooled net % | W_cull best level % |
|---|---:|---:|---:|---:|
| T2 S2 uniform | −14.10 | −8.27 | −78.94 | −53.59 |
| T2 S2 log | −19.22 | −14.65 | **−77.16** | **−45.06** |
| T2 S3 uniform | −28.83 | −17.76 | −96.74 | −69.12 |
| T2 S3 log | −34.15 | −25.48 | −94.77 | −60.34 |
| T2 S4 uniform | −41.89 | −25.78 | −112.38 | −82.30 |
| T2 S4 log | −47.34 | −33.46 | −110.44 | −73.93 |
| T4 S2 uniform | **−14.00** | **−8.20** | −112.67 | −84.52 |
| T4 S2 log | −19.03 | −14.43 | −110.48 | −84.55 |
| T4 S3 uniform | −28.61 | −17.55 | −134.34 | −103.02 |
| T4 S3 log | −33.88 | −25.21 | −131.89 | −102.97 |
| T4 S4 uniform | −41.56 | −25.40 | −153.79 | −119.40 |
| T4 S4 log | −46.95 | −33.00 | −151.20 | −119.43 |

- **All 24 pairs NOTHING TO LEARN** (no level ≥ 1 %). Gross gain (booked overhead removed) is
  also negative everywhere, so re-querying per cell costs more than per-cell choice saves.
- Union vs full frustum: 0 missing, 0 extra objects over all 12 × 6144 poses (no W_cull flag).
- Gate 1 consequence (parent rule 1): variant C is dropped for both workloads.
