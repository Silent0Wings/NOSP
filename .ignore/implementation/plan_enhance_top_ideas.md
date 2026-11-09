# Plan: enhance the top leads (ideas 73-76)

**Plan Status:** Done 2026-11-09: idea 75 **PASS 9/9**; ideas 73, 74 and 76 **FAIL 8/9**, each failing curved_torus only.

**Source:** the owner's goal of 2026-11-09, audit `.ignore/audit/audit_2026-11-09_013620.md`, owner rounds 14 and 15. Backlog: `enhance-top-ideas`.

## 1. From the audit to the ideas

| Item | Outcome | Idea |
|---|---|---|
| 1. Direction table with distance and ties | kept | `73_direction_distance_table` |
| 2. Averaged labels, soft targets, no cache | kept, gains the prior-residual head | `74_averaged_soft_classifier` |
| 3. Root split over bvh-index | kept, feasible with no engine edit | `75_root_split_bvh_index` |
| 4. Listwise loss in the classifier | **dropped as a separate idea**: it equals the classifier's existing loss ([F-01]). Its content is the soft-target arm of idea 74 | none |
| 5. Plain lookups against the classifier | kept, as a fair cost-averaged kNN | `76_fair_knn_lookup` |

The goal said to call idea 62's ray tool for averaged labels. It refuses every mesh but the bunny ([F-11]), so idea 74 adds its own tool and idea 62 stays unedited.

No item is dropped for its ceiling, because the measured cap oracle (audit table) is below 1 on every mesh. **Expected outcome, stated before any run:** the "every mesh" rule makes FAIL likely. curved_torus's oracle is 0.9959 and elongated_diagonal's 0.9928, and selectors capture 17-40 % of the oracle on the cap. This changes no gate.

## 2. Gate (declared before any code or run; the same sentence for all four ideas)

for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

GateSpec: every `mesh`, at least 8 units. Row criteria: `ratio_vs_sah < 1`, `ci_upper < 1`, `panel_beaten_fraction > 0.5`. Interleaved is reported, not gated.

Reported beside the gate in every summary, never gated: best constant, oracle, rank against every panel member on the same cap views, the result against the best panel member, per-shell ratios, and a "not charged" row (inference, rebuild or lookup, memory).

## 3. Common recipe (fixed before any run)

| Item | Value |
|---|---|
| Meshes, cheapest first | high_depth_complexity, elongated_diagonal, ellipsoid_cluster, curved_torus, suzane_lvl_1, bunny, dragon_res4, dragon_res3, crytek_sponza |
| Datasets | idea 72's cached `<mesh>[_<sha8>]_v240_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`, read through the path recorded in `playground/_output/72_baseline_panel/full/state.json` |
| Split | `make_splits(records, "cap_holdout", stats=compute_norm_stats(records))`, as idea 56 does for split geometry only; `shared_directions` must be empty |
| Training rows | all non-cap views (train plus val); `parts.val` is not discarded |
| Inner cap | the top 15 % of training directions by height (idea 69's `inner_cap_directions`), for every tuned value. No cap view is read when tuning or fitting |
| Pose key | unit direction and log radius from the rig target (the orbit target in the poses CSV), never from a training mean |
| Rejected cells | masked in fitting and picking; a rejected pick scores as the default SAH, as idea 69's `scored_cost` does |
| CI | idea 56's `split_bootstrap_draws` and `ratio_ci`, whole directions, 10000 resamples, seed 20261109, level 0.95 |
| Panel on the cap | `playground/_output/72_baseline_panel/full/02_measure/<mesh>/costs.npz`, masked by the cap rows, for the eight members `default-sah, flatbvh-sah, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh`. A member is beaten when the method's pooled cost is strictly lower |
| Skip rule | a mesh projected over 2 hours, by linear scaling in triangles from the previous mesh's measured seconds, is recorded as skipped with the evidence. Disk stop below 5 GB (`min_free_gb`) |

## 4. Frozen interfaces (all four workers code against these)

`playground/73_direction_distance_table/scripts/bar_core.py`, imported by path by ideas 74, 75 and 76:

- `MESHES: tuple[str, ...]`: the nine names, cheapest first.
- `load_mesh(mesh: str) -> MeshData`, with fields `records`, `cost` (views x 153, +inf where rejected), `sah` (views), `direction_id` (views), `shell_id` (views), `key_direction` (views x 3, from the rig target), `key_log_radius` (views), `train_rows`, `cap_rows`, `dataset_path`.
- `inner_cap_rows(data: MeshData, fraction: float = 0.15) -> tuple[np.ndarray, np.ndarray]`: (fit rows, inner-cap rows), both inside `train_rows`, direction-disjoint.
- `panel_on(mesh: str, rows: np.ndarray) -> dict[str, np.ndarray]`: member to per-row cost.
- `scored_cost(data, rows, picks) -> np.ndarray`: per-row cost of a pick, SAH on a rejected cell.
- `bar_row(mesh, cost, data, rows, panel) -> dict`: `ratio_vs_sah`, `ci_upper`, `panel_beaten`, `panel_members`, `panel_beaten_fraction`, `best_member`, `ratio_vs_best_member`.
- `GATE: str`, the sentence of section 2, and `make_gate_spec() -> GateSpec`.

`playground/76_fair_knn_lookup/scripts/knn_core.py`, imported by idea 75:

- `fit_predict(data, fit_rows, query_rows, cost_matrix, k, beta, lam) -> np.ndarray`: picks for the query rows; `beta` is a float or `"same_shell"`.
- `tune(data, cost_matrix, grid) -> dict`: `{k, beta, lam}` chosen on the inner cap by pooled cost; ties to the smallest k, then smallest lam.

Each new flow pins imported files of other ideas by sha256 and appends those folders to `sys.path` last.

## 5. The four ideas (recipes fixed before any run)

### 73_direction_distance_table (no seeds; Python only)

Table keyed by (cube cell, band): 6 x 4 x 4 cells, bands shell 0, shell 1, shells 2-5. Each entry is the plane with the lowest pooled cost over the training views in that key. An empty key is filled either by the nearest filled cell in the same band or by the best training constant, whichever gives the lower pooled cost on the inner cap; the table is then refitted on all training views. Reported: direction-only table (idea 57's form), six-band table, best constant, oracle, per-shell ratios, table size and distinct trees.

### 74_averaged_soft_classifier (3 seeds; C++ tool plus training)

- **Tool** `nosp_x74_avgcost` in `cpp/`, standalone, into `build-variants/x74`, linking `build/nosp_core.lib`: `--mesh`, `--poses`, `--jitters`, threads. Each of the 153 candidate trees is built once per mesh and traced on every view and jitter. Parity: at jitter 0, a sample of views must equal `costVector`.
- **Labels:** jitters 5, 6, 7, 8. A cell rejected in the dataset stays masked. Costs are averaged over the four grids.
- **Gated recipe:** target-centred pose features, soft cross-entropy with `p proportional to exp(-log(c_bar / min c_bar) / tau)`, tau chosen from {0.003, 0.01, 0.03} on the inner cap, view weight `sah / mean_train(sah)`, a prior-residual head `log p_constant + f(x)` with weight decay 1e-4, 8000 Adam steps, hidden width 40 as idea 56, seeds 1337, 7, 42. Exported to ONNX and scored by `nosp_pred_eval` root mode (`model_scored=True`, prediction provenance recorded).
- **Reported arms, same views:** the unchanged idea 69 recipe (idea 56's hard-label classifier plus idea 69's cache, by calling them) as idea 69's confirmation; hard cross-entropy with the new features; soft labels on the single jitter-0 grid; best constant; oracle.

### 75_root_split_bvh_index (no seeds; C++ tool)

- **Tool** `nosp_x75_root_bvh` in `cpp/`, standalone, into `build-variants/x75`: for each of the 153 axis planes, partition with `MeshSplitter::ClassifyTriangles` and `ValidateSplit`, build both sides with `BuildCountedBvhIndex`, remap primitive ids, join under a root whose axis is the plane's axis with the low side first, and validate. Trees are built once per mesh, plane-outer, one tree per worker, and counted on all views at jitter 0 with 64 x 64 rays, Ct 1.0, Ci 1.2, bucket 4. Also writes the plain bvh-index cost per view. Parity: the plain bvh-index column must equal idea 72's within 1e-6 of pooled cost.
- **Gated arm:** a per-view root picked by idea 76's kNN (`knn_core.tune` and `fit_predict`) on the joined-tree cost matrix. A rejected plane costs plain bvh-index.
- **Reported arms:** plain bvh-index, one best static root, oracle over joined trees, and the ratio to plain bvh-index per mesh.
- **Tests:** closest-hit parity against the default SAH tree, each primitive once, near-first holds at the root for +/- rays. The first mesh run is high_depth_complexity, the cheapest kill test.

### 76_fair_knn_lookup (no seeds on the gated arm; Python only)

- **Gated arm:** key is unit direction plus `beta * log r`, chord distance. Neighbours' `cost / sah` vectors are averaged with inverse-distance weights, shrunk to the pooled constant as `(sum w c + lam c_bar) / (sum w + lam)`, then argmin. Grids: k in {1, 3, 5, 9, 15}, beta in {0.5, 1, 2, same_shell}, lam in {0, 0.5, 2, 8}, chosen on the inner cap.
- **Reported arms, same views:** winner vote with 5 neighbours (idea 70's form), classifier (idea 56's hard-label recipe on the same training rows, 3 seeds, worst seed reported), best constant, oracle. Head-to-head lookup against classifier per mesh, on the same bootstrap draws.

## 6. Run order

Cheapest first, one at a time, each quick then full: 76, 73, 75, 74.

## 7. Worker allocation

| Lane | Allow-list | Model |
|---|---|---|
| W73 | `playground/73_direction_distance_table/**`, `doc/repport/diagrams/73_direction_distance_table.puml` | haiku 5.5 |
| W76 | `playground/76_fair_knn_lookup/**`, `doc/repport/diagrams/76_fair_knn_lookup.puml` | haiku 5.5 |
| W75 | `playground/75_root_split_bvh_index/**`, `doc/repport/diagrams/75_root_split_bvh_index.puml` | sonnet 5.5 (C++ tool) |
| W74 | `playground/74_averaged_soft_classifier/**`, `doc/repport/diagrams/74_averaged_soft_classifier.puml` | sonnet 5.5 (C++ tool) |

## 8. Limits

Counted cost only; nothing is timed. Sponza views are exterior only. Panel comparison is on jitter 0. The idea 57 replay metric is not reproduced. Duplicate-partition dedupe (GFX-09) is left out. [ambigious] [need revision]

## 9. Execution log

Old verdicts: none. Costs are counted, on the cap (216 views, 36 directions per mesh), ratio to the default SAH. Final: not to be re-run for a different result.

| mesh | 73 table | 74 classifier (worst seed) | 75 root over bvh-index | 76 kNN | plain bvh-index | oracle over SAH trees |
|---|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 0.9550 | 0.9105 | 0.9443 | 0.9694 | 1.0172 | 0.8464 |
| elongated_diagonal | 0.9942 | 0.9945 | 0.9853 | 0.9950 | 0.9879 | 0.9928 |
| ellipsoid_cluster | 0.9614 | 0.9518 | 0.9811 | 0.9547 | 0.9967 | 0.9511 |
| curved_torus | **1.0045 fail** | **1.0037 fail** | 0.9530 | **1.0020 fail** | 0.9547 | 0.9959 |
| suzane_lvl_1 | 0.9550 | 0.9465 | 0.9439 | 0.9477 | 0.9616 | 0.9406 |
| bunny | 0.9959 | 0.9951 | 0.9743 | 0.9949 | 0.9936 | 0.9866 |
| dragon_res4 | 0.9731 | 0.9733 | 0.9672 | 0.9722 | 0.9872 | 0.9686 |
| dragon_res3 | 0.9873 | 0.9853 | 0.9761 | 0.9868 | 0.9878 | 0.9801 |
| crytek_sponza | 0.9187 | 0.9192 | 0.8452 | 0.9179 | 0.8833 | 0.9174 |

Verdicts: 73 FAIL 8/9, 74 FAIL 8/9, 75 PASS 9/9, 76 FAIL 8/9. Each `verdict.json` is at `playground/_output/<idea>/full/`. No mesh was skipped.

Reading it: idea 75's joined trees are measured against plain bvh-index as well (0.928-0.998), so the per-view root adds a real but mostly small gain on top of bvh-index; a large part of the margin over SAH is bvh-index itself. No idea was timed. Idea 75 needs up to 153 prebuilt trees per mesh, which is not charged. Soft labels averaged over four ray grids changed the cap result little on most meshes, as the audit predicted ([F-03]). [ambigious] [need revision]
