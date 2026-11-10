# Plan: view-culled imposter buckets (idea 79)

**Feature:** `view-culled-imposter-buckets`

**Plan Status:** 🟠 Built and audited 2026-11-09; **never run, still open**. The tool compiles. No test, self-check, quick run or flow has been executed (owner: no running), so nothing below is verified at run time. The run is the backlog item `run-view-culled-imposter-buckets`.

**Source:** the owner's idea of 2026-11-09, owner round 19. Backlog: `view-culled-imposter-buckets`. Folder: `playground/79_view_culled_imposter_buckets/`.

**Target files**, all inside the idea folder:

| File | Purpose |
|---|---|
| `run_all.bat` | the only entry point (exists; exits 3 until the flow is written) |
| `README.md` | the idea's document |
| `configs/buckets.json` | the recipe of section 3 and the sha256 pins of imported files |
| `cpp/` | standalone CMake project, tool `nosp_x79_buckets`, built into `build-variants/x79/` |
| `scripts/run_flow.py` | the `Pipeline`, `GATE` and `GATE_SPEC` |
| `scripts/bucket_core.py` | pure rules: entry lookup, hole share, arms |
| `scripts/train_masks.py` | trains the group network, exports ONNX, writes predictions |
| `tests/` | small unit tests of the pure rules and the tool's `--self-check` |

**Architectural references:** `doc/START_HERE.md` section 6 (how an idea works), `playground/PLAYGROUND_RULES.md` rules 4, 5, 8, 9 and 10, `.ignore/owner_decisions.md` rounds 16 to 19.

## 1. Why

A camera far from a mesh sees about one side of it. The idea builds spatial partitions that leave the unseen side out. Each partition is valid only while the camera stays inside a ball around one position. When the camera leaves that ball, the runtime swaps to another partition from a prebuilt bucket. A network learns which groups of triangles each partition may leave out, including front-facing groups hidden by other parts of the mesh.

This differs from the nearest ideas:

| Idea | What it does | How this differs |
|---|---|---|
| 34 directional buckets | six full-mesh trees, one per camera face | here each tree holds fewer triangles. Idea 34's direct optimum gained only 1.05 % |
| 37 per-instance bucket | 12 full-mesh trees per mesh | same difference |
| 27 curved occlusion | field baked into one static BVH; compares with normal-cone culling | here the geometry is removed before the tree is built |
| 33 splat cutoff | one depth cutoff per view, asymmetric loss and conformal margin | borrows the safety recipe; the unit here is a triangle group per ball |
| 75 root split | picks one of 153 full-mesh trees per view | source of the arms this must beat |

**What this idea trades.** It is an imposter for far distance: the owner accepts up to 10 % of the visible mesh going missing on any far view (round 19).

## 2. Gate (declared before any code or run)

for every mesh measured, at least 8 meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below more than half of the measured panel members, pooled cost below bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of those views at most 10 % of the rays that hit the full mesh land on a removed triangle, on the same views and rays.

GateSpec: every `mesh`, minimum 8 units, `model_scored=True`. Row criteria, each the worst of 3 seeds:

| Criterion | Must be |
|---|---|
| `ratio_vs_sah` | `< 1` |
| `ci_upper` | `< 1` |
| `panel_beaten_fraction` | `> 0.5` |
| `ratio_vs_bvh_index` | `< 1` |
| `ratio_vs_best_fixed` | `< 1` |
| `ratio_vs_backface` | `< 1` |
| `worst_view_hole_share` | `<= 0.10` |

A **hole** is a ray whose closest triangle in the full mesh was removed from the tree being traced. The hole share of a view is holes / rays that hit the full mesh. A view with no such rays is left out and counted.

**Pre-check (rule 4), on training views only.** Before any training, the measured-label oracle (arm `measured`, section 4) must cost less than plain bvh-index on every measured mesh, at least 8 meshes. If not, the flow ends FAIL "NOTHING TO LEARN" (exit 4) and no model is trained. [ambigious] [need revision]

**Prediction (before any code):** FAIL is the likely outcome. Section 8 gives the reasons.

## 3. Recipe (fixed before any run)

| Item | Value |
|---|---|
| Meshes | idea 72's nine, by its panel configuration, cheapest first |
| Views | idea 72's recipe: 240 directions x 6 shells, seed 1337, 64 x 64 rays, jitter 0. Gated views are `cap_holdout` at shells 2, 4, 8: 36 directions x 3 = 108 views per mesh. Training uses the other directions only |
| Bucket | 32 directions x shells 2, 4, 8 = 96 entries per mesh, plus one full-mesh bvh-index fallback tree. [ambigious] [need revision] |
| Entry centres | Fibonacci lattice, independent of the recipe's views, at `shell x fitted radius` |
| Entry radius | `2 d sin(theta / 2)` with `d` the shell's distance and `theta` the lattice's covering radius, measured by the tool on a dense direction sample, plus a 1 % margin |
| Lookup | nearest centre among the balls that contain the camera. None contains it: the fallback tree |
| Groups | per mesh, view-independent: triangles binned by normal into icosahedron face bins, then cut along Morton order into runs of at most 64 |
| Tree | `BuildCountedBvhIndex`, bucket 4, over the triangles an arm keeps, so the arms differ only in what they remove. Near-first hints from the local copy (`START_HERE` section 8) |
| Counting | `TraverseCountedTree<true>`, Ct 1.0, Ci 1.2, one kernel for every arm |
| Parity | full-mesh bvh-index equals idea 72's within 1e-6, default SAH equals `sahCost` within 0.001, as idea 78 does |
| CI | idea 56's `split_bootstrap_draws` and `ratio_ci`, whole directions, 10000 resamples, seed 20261109, level 0.95 |
| Limits | stop INCOMPLETE below 5 GB free; skip a mesh, with the evidence, when its projected time exceeds 2 hours |
| Quick | bunny only, 16 directions per shell, one seed; wiring only, never a verdict. Fewer directions make the balls so large that they reach the mesh and the veto removes nothing |

## 4. The arms

Every arm is a set of triangles removed per entry. All arms share the open-part veto.

**Open-part veto (round 19).** Hits are double-sided (`RayTriangle`, `include/nosp/math/Geometry.hpp:186`, "Back faces hit"), so a back face can be the closest hit on an open surface. Per mesh, the tool finds connected components and marks one **closed** when every edge has exactly two triangles with opposite directions and the signed volume is positive. A triangle outside a closed component is never removed. For an entry, a component whose bounding box meets the ball is treated as open.

| Arm | Removes | Role |
|---|---|---|
| `net` | groups the network calls hidden, minus vetoed triangles | **gated** |
| `backface` | every triangle back-facing for the whole ball | gated control, no network |
| `measured` | groups whose hit share across the entry's training poses is within budget | pre-check oracle, reported |
| `view_exact` | back faces for the exact view, ball radius 0 | reported ceiling |
| `plain` | nothing: full-mesh bvh-index | gated baseline |
| `sah`, panel, fixed-plane arms | nothing | gated baselines, from ideas 72, 75 and 78 |

**Exact back-face test.** With unit normal `n`, vertex `v0`, centre `c` and radius `r`, a triangle faces away from every point in the ball when `dot(n, c - v0) + r < 0`.

**Why `backface` cannot make holes.** A ray from outside a closed component enters it through a front face before it can reach any back face. So a back face of a closed component is never that component's closest hit. A ray exactly on a shared silhouette edge can still report the back triangle through a floating-point tie, so a share up to `backface_hole_tolerance` (0.1 % of a view's hit rays) is allowed. Above that, a hole in this arm is a bug and ends the flow with `StepFailed`. [ambigious] [need revision]

**Why it needs a control.** The network must earn its place: a formula already gives the back-face set. Rule 9 forbids training on formula labels, so the labels are measured.

## 5. The network

| Item | Value |
|---|---|
| Input | entry centre and radius (Fourier lift of position), group descriptor (centroid, mean normal, normal-cone half-angle, area, triangle count) |
| Output | per (entry, group): probability that the group is hit from the ball |
| Model | small ResMLP per mesh, 3 seeds, in the training venv |
| Labels | **measured**. For each entry: 64 poses inside the ball on a fresh seed, 64 x 64 rays each, traced on the full mesh with the closest triangle recorded. The label is the group's share of hit rays. Poses in cap directions (y > 0.7) are never traced |
| Loss | asymmetric binary cross-entropy that charges a wrong removal more, as idea 33 does |
| Margin | a conformal threshold on an inner holdout of training directions, so the worst calibration view is within the 10 % budget |
| Deployment | masks are predicted once per entry through the exported ONNX, then trees are built. **No inference per frame**: the runtime only tests balls |
| Scored | the trees built from the exported model's masks (`model_scored=True`, predictions recorded) |

Cap entries are predicted from directions no label ever came from, which is the real test of generalisation.

## 6. Flow

1. `build`: `cpp/` into `build-variants/x79/`, then `--self-check`: every kept triangle appears once, parent boxes contain child boxes, closest-hit `t` and `prim` match a default-SAH tree when nothing is removed, the ball test agrees with brute force over sampled points, and the closure test is right on a built-in cube and an open quad. Imported files are pinned by sha256; an empty pin ends the flow INCOMPLETE.
2. `prepare`: per mesh, the closure audit (components, closed share of triangles), the groups, the bucket and its covering radius.
3. `labels`: the measured labels of section 5.
4. `precheck`: section 2's pre-check on training views.
5. `train`: three seeds per mesh; export ONNX.
6. `measure`: predict masks; build and count every arm on the far views, with hole counts per view.
7. `score`: pooled ratios and CIs, all columns of section 7.
8. `summary`: the gate through `GateSpec`, and `gate_summary.md`.

Tool arguments follow idea 75's. It is never added to the root `CMakeLists.txt` and never writes to `build/bin`. Other ideas are called, never copied: `baseline_panel.py` (72), `bar_core.py` (73), `root_core.py` (75), `knn_core.py` (76) and the CI code (56).

## 7. Reported, not gated

- Per mesh: share of triangles in closed components, triangles removed per arm, mean and worst hole share, how many gated views used the fallback.
- **Culling workload:** triangles submitted and nodes visited with the same trees, against per-view normal-cone cluster culling (`ComputeNormalCone`, `NormalConeBackfacing`).
- **Swaps:** on scripted orbit paths, keep the entry until the camera leaves its ball, then swap. Swap count, fallback frames and held-frame cost.
- **Stress:** poses at 0.9 x ball radius, to test the ball rather than the recipe's views.
- **Not charged in the gate:** bytes of all 97 trees, build time, break-even rays against default SAH, the masks.
- Interleaved split, oracle ceilings, near shells 0.4, 0.6 and 1 served by the fallback, the rank against each panel member.

## 8. Risks

1. **Traversal already skips much of the hidden side.** Near-first closest-hit traversal prunes far subtrees once it has a hit. Removing the back half does not halve ray cost, and the gain is likely to be much smaller. The pre-check and `view_exact` measure this.
2. **The ball shrinks what can be removed.** For an ideal sphere seen from far away, a triangle is removable when it faces away over the whole view cone, a share of `(1 - sin(a)) / 2` for cone half-angle `a`. Thirty-two directions give a covering radius of roughly 25 degrees, so about 29 %, not half. This is arithmetic on an ideal shape, not a measurement.
3. **Open meshes.** The veto keeps them free of false removals by back-face logic and leaves them with little to remove. They will then tie bvh-index, which fails the gate under "every mesh". How many of the nine are closed is unknown until `prepare` runs.
4. **Primary rays only.** A shadow or reflection ray does not start in the ball, so an incomplete mesh is wrong for it. The claim covers camera rays alone.
5. **Memory.** 97 trees per mesh. Idea 75 carries 153 and is not charged either; both are reported.
6. **Budget use can raise cost.** A ray through a removed group travels further, and the counted cost includes that.

## 9. Prior art

- Normal cones: Shirman and Abi-Ezzi, [patent 5,357,600](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/5357600). Spatialized normal cone hierarchy: [Johnson and Cohen, I3D 2001](https://www2.cs.utah.edu/gdc/publications/papers/johnsonI3D2001.pdf).
- Learned from-region visibility: [NeuralPVS](https://arxiv.org/abs/2509.24677). It reports an omission rate below 1 % and no conservative guarantee, which is why the hole share is measured here.
- A search on 2026-11-09 found no paper with this exact combination (per-region triangle removal, BVH swapping, closest-hit rays). That is weak evidence of novelty, not proof.

## 10. Acceptance

1. Before implementation, this gate is unchanged and quoted identically in `scripts/run_flow.py` and the README.
2. `--self-check`, the unit tests and `run_all.bat --quick` work. Quick is never a result.
3. `playground/_shared/integrity.py --json` reports no BROKEN idea.
4. Isolation: `git status` shows changes only in the idea folder, plus the catalog, generated docs, plan and backlog. No other idea's integrity line changes.
5. Full-run outputs are under `playground/_output/79_view_culled_imposter_buckets/full/`.
6. Build only: implementation does not collect, train or run the flow. The backlog's run item covers that.

## 11. Execution log

2026-11-09: plan, README, launcher stub and catalog entry written. No code, no run.

2026-11-09: built by 10 parallel workers against the frozen contract, then audited by the main session, which read every file. The tool compiles under MSVC with `/W4`, with no warnings. Nothing was run: no `--self-check`, no unit test, no quick run, no labels, no training. Audit fixes made after harvest: three missing namespace qualifiers (compile errors); the tool refused `--path-frames 0`, which the pre-check passes; the flow did not report the culling workload, stress poses or swaps of section 7, which owner round 19 requires; a single float tie would have ended a long run as a "bug", so the back-face check now has a tolerance; the per-view tree object is reset before each build.

**Known before the run:** the pre-check is "every measured mesh", and a mesh with nothing removable ties plain bvh-index. So one mostly open mesh ends the full flow as FAIL "NOTHING TO LEARN" before any training. How many of the nine meshes are closed is unknown until `prepare` runs.

## 12. Frozen interfaces (build)

The C++ contract is `cpp/src/x79_contract.hpp`. The recipe is `configs/buckets.json`.

### Tool command line

`nosp_x79_buckets --self-check` runs the built-in checks. Otherwise every mode takes the geometry arguments `[--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N --margin X --bucket N --bins N --ct X --ci X`, all required but `--mesh`. With no `--mesh`, the tool uses the canonical bunny, SHA-256 verified, as idea 75's tool does. Bucket and groups are deterministic, so each mode rebuilds them from these arguments.

| Mode | Extra arguments | Writes |
|---|---|---|
| `--mode prepare` | `--out-dir D` | `D/bucket.csv` `entry,cx,cy,cz,radius,shell,direction`; `D/groups.csv` `group,removable,cx,cy,cz,nx,ny,nz,cone,area,triangles`; `D/topology.json` with keys `triangles, components, closed_components, closed_triangles, boundary_edges, non_manifold_edges, misoriented_edges, degenerate_triangles, negative_volume_components, covering_radius_rad, entries, groups` |
| `--mode labels` | `--out-dir D --poses-per-entry N --rays M --seed S --cap-min-y Y --fovy F --budget B --threads T` | `D/labels_mean.bin`, `D/labels_max.bin` (float32, entries x groups, row-major), `D/measured_remove.bin` (uint8, same shape), `D/label_poses.csv` `entry,traced,rejected` |
| `--mode measure` | `--poses CSV --view-rows FILE --out PREFIX --rays M --fovy F --threads T --stress-poses N --stress-seed S --path-frames N` and repeatable `--arm NAME=backface`, `--arm NAME=view_exact`, `--arm NAME=mask:PATH` | `PREFIX_views.csv` `arm,view,entry,cost,box_tests,tri_tests,hit_rays,holes,cull_node_tests,cull_object_tests,cull_visible`; `PREFIX_entries.csv` `arm,entry,nodes,prims,bytes,removed_triangles,build_seconds`; `PREFIX_stress.csv` `arm,entry,poses,cost,hit_rays,holes,worst_hole_share`; `PREFIX_paths.csv` `arm,shell,frames,swaps,fallback_frames,cost,worst_hole_share`; `PREFIX_normal_cone.csv` `view,triangles_submitted,groups_culled` |

`--view-rows` is a text file of pose row numbers, one per line, no header. `plain` is always measured, as the first arm. Floating values are written with `%.17g`. Exit codes: 0 ok, 1 usage, 2 failure.

### Stress poses and paths (`MeasureArm`)

- **Stress:** for entry e and pose k, a `std::mt19937` seeded with `stressSeed + e * 65537 + k` draws a point in the unit ball as `ComputeLabels` does. The eye is `centre + 0.9 * radius * unit(point)`. The camera is built as in `ComputeLabels`. The entry's own tree is traced. Holes come from a full-tree trace of the same rays.
- **Paths:** per shell s, with distance `d = |entries[s * directions].centre - rigTarget|`, frame f of `pathFrames`: `a = 2 pi f / pathFrames`, direction `(cos a, sin a * sin 20deg, sin a * cos 20deg)`, eye `rigTarget + d * direction`. The current entry is kept while `EntryContains` holds, otherwise `FindEntry` picks a new one. A swap is counted when the previous entry was not -1 and the new one differs. A frame with no entry traces the full tree and counts as a fallback frame.

### `scripts/bucket_core.py` (numpy only, no torch)

Column names must never be called `target` where a radius or distance is nearby, because the rule 9 lint reads such a name as a formula label. The rig's look-at point is `rig_centre`.

| Function | Meaning |
|---|---|
| `FEATURE_DIM = 33` | length of a feature row |
| `@dataclass BucketTable`: `centre (E,3), radius (E,), shell (E,), direction (E,)` | from `bucket.csv` |
| `@dataclass GroupTable`: `removable (G,) bool, centroid (G,3), normal (G,3), cone (G,), area (G,), triangles (G,)` | from `groups.csv` |
| `@dataclass ArmViews`: `view, entry, cost, box_tests, tri_tests, hit_rays, holes, cull_node_tests, cull_object_tests, cull_visible`, each an array sorted by `view` | one arm of `_views.csv` |
| `read_bucket_csv(path) -> BucketTable`; `read_groups_csv(path) -> GroupTable` | raise `ValueError` on a wrong header |
| `read_float_matrix(path, entries, groups) -> np.ndarray` | float32, shape (E, G); `ValueError` on a wrong size |
| `read_mask(path, entries, groups) -> np.ndarray`; `write_mask(path, mask) -> None` | bool (E, G) from and to uint8, row-major |
| `read_label_poses_csv(path) -> np.ndarray` | the `traced` column as int64, in entry order |
| `read_views_csv(path) -> Dict[str, ArmViews]` | |
| `arm_cost(arm, rows) -> np.ndarray` | float64 cost per row in `rows` order; `ValueError` when a row is absent |
| `hole_share(holes, hit_rays) -> np.ndarray` | float64, NaN where `hit_rays == 0` |
| `worst_hole_share(arm, rows) -> Tuple[float, int]` | the largest finite share over `rows`, and how many views were left out for having no hit ray. NaN when all are left out |
| `pose_frame(poses_csv) -> Tuple[np.ndarray, np.ndarray, float]` | `(rig_centre (3,), radius_by_shell (6,), fovy)`. `ValueError` when rows do not number 1440 or the centre or a shell's radius or fovy varies (relative tolerance 1e-5) |
| `far_rows(rows, shell_id, far_shells) -> np.ndarray` | the rows whose shell is in `far_shells`, sorted |
| `cap_min_y(key_direction, cap_rows) -> float` | the smallest y of the cap rows' directions |
| `features(bucket, groups, rig_centre, unit_radius) -> np.ndarray` | float32 (E * G, 33), row-major. Row: d (3), log(dist / unit_radius) (1), radius / dist (1), (centroid - rig_centre) / unit_radius (3), normal (3), cone (1), log1p(area / mean area) (1), triangles / 64 (1), dot(d, normal) (1), then for k in 0, 1, 2 and each of d's 3 components: sin(2^k pi d_i), cos(2^k pi d_i) (18). d = unit(centre - rig_centre), dist = norm(centre - rig_centre) |
| `visible_labels(share_max) -> np.ndarray` | float32, 1.0 where `share_max > 0`, 0.0 otherwise; NaN stays NaN |
| `trainable_mask(share_max, removable) -> np.ndarray` | bool (E, G): finite `share_max` and removable group |
| `inner_entries(bucket, traced, fraction) -> Tuple[np.ndarray, np.ndarray]` | `(fit_entries, calibration_entries)` over entries with `traced > 0`. Calibration is the top `fraction` by centre y, at least 1 and leaving at least 1, ties by lower index first in calibration |
| `calibrate_threshold(probs, share_max, removable, budget) -> float` | over (E, G) arrays of the calibration entries. For each entry, sort removable finite groups by ascending prob (ties by group id). Walk them, accumulating `share_max`. The entry's limit is the prob of the first group that takes the sum above `budget`, or `math.inf` if none does. Returns the smallest limit over entries |
| `mask_from_probs(probs, tau, removable) -> np.ndarray` | bool (E, G): `probs < tau` and removable |
| `worst_of_seeds(rows, lower_is_better, higher_is_better) -> Dict[str, float]` | `rows` is a list of dicts. Per key in `lower_is_better` the max over rows, per key in `higher_is_better` the min. NaN in any row gives NaN |

### `scripts/train_masks.py` (imports torch and onnxruntime inside functions only)

| Function | Meaning |
|---|---|
| `make_weights(visible, false_removal_weight) -> np.ndarray` | float32: `false_removal_weight` where visible, else 1 |
| `train_visibility(features, visible, weights, *, seed, cfg, out_dir) -> Dict[str, Any]` | residual MLP (`hidden`, `blocks`), Adam, `steps` minibatches of `batch` rows, weighted BCE on logits, `torch.manual_seed(seed)`, batch order from `np.random.default_rng(seed)`. Exports to `out_dir/visibility_seed{seed}.onnx` with `torch.onnx.export(..., dynamo=False, opset_version=17)`, input name `features`, output name `visible_prob` (a sigmoid), batch dimension dynamic. Returns `{"onnx", "first_loss", "final_loss", "parameters"}` |
| `predict_visible(onnx_path, features, batch=65536) -> np.ndarray` | float32 (N,) from onnxruntime, CPU provider, in input order |

`train_visibility` must keep "train" in its name: the rule 9 lint allows a seeded generator only in training or split functions.

### Flow stages

`pins`, `tool` (the tool exists, then `--self-check`), `prepare`, `labels`, `precheck`, `train`, `measure`, `score`, `summary`. Details are in the docstring of `scripts/run_flow.py`.
