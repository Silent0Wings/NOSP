# Plan: five merge ideas, 66 to 70

**Plan Status:** Done 2026-11-08: all six ideas ran in full (see the execution log).

**Source:** round 11 of `.ignore/owner_decisions.md`. Process: `.agents/parallel_prompt.md`. Each idea is built by one worker in its own folder, audited, then run by the main session one at a time.

## 0. Rules for every idea

- **Folder:** `playground/<idea>/` with `run_all.bat`, `README.md`, `configs/`, `scripts/run_flow.py`, its own core module, `tests/`, and `doc/repport/diagrams/<idea>.puml`.
- **Launcher:** copy `playground/65_structure_bucket_table/run_all.bat`, changing only the comment lines.
- **Flow:** a `Pipeline` on `playground/_shared/pipeline.py`, using `ctx.decide_gate(GATE_SPEC.evaluate(rows, expected=N), report=..., note=...)` exactly as `playground/65_structure_bucket_table/scripts/run_flow.py`. That file is the model for imports, `Params`, `Stage`, `GATE`, `GATE_SPEC`, `--quick`.
- **Gate text:** `GATE` is the gate sentence below, verbatim, and `quantifier_phrase` must be a verbatim substring of `GATE` that names the unit (integrity check).
- **Meshes:** `bunny` (no `--mesh`, the tools' SHA-checked default), `dragon_res4`, `dragon_res3`, with paths and sha256 copied from `playground/65_structure_bucket_table/configs/table.json`.
- **Reuse:** import from other ideas by appending their `scripts/` folder to `sys.path` (see 65's flow) and launch tools from `build/bin` (or `build/tests/nosp_bucket_select.exe`). Never edit another idea, `_shared`, `tools` or `src`. No new C++.
- **Rule 9:** never invent a number. No random draws except in a function named `split_*` or an imported one. Absent means refuse or report absent.
- **Costs:** counted cost. A rejected plane scores as the SAH tree.
- **Bootstrap:** 10000 resamples full, 200 quick, 95 %, a fixed seed in the config. Whole directions: `classifier_core.split_bootstrap_draws` and `ratio_ci` from `playground/56_classifier_vs_sah/scripts/classifier_core.py`.
- **Quick mode:** `views=30`, few rays and epochs, wiring only.
- **Tests:** small fixtures only; test the pure functions, the gate spec (PASS at the bound, FAIL just beyond it, FAIL with a missing unit), and that scripts hold no random draw of their own.
- **Cached datasets** (`playground/_cache/datasets/`): `{bunny,dragon_res4,dragon_res3}_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`, 6000 records each; `bunny_v1080_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`, idea 56's. Reader: `tools/training/nosp_schema.py` `load_nosp_dataset`.
- **Folds:** cap_holdout and interleaved as in idea 56's `make_splits` or idea 46's `selector_core.split_views`. Held-out data never enters a fit.

## 66_classifier_bucket_table (56 + table)

**Gate:** for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled table cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

GateSpec: every `mesh`, min 3 units, `ratio_vs_sah < 1`, `ratio_vs_sah_ci_upper < 1`, `model_scored=True`, `min_seeds_full=3`, `baseline_nested=True`.

**Recipe.** Datasets: bunny v1080 (idea 56's), dragons v1000. Per mesh, split and seed (1337, 7, 42): prepare as `playground/56_classifier_vs_sah/scripts/run_flow.py:188-230`, without its idea-51 lattice check on the dragons; train with idea 51's `train_classifier` as 56 `:243` (60 epochs, 56's `classifier.json`). Run the classifier on the **training views only** (`rank_candidates` `pick_direct`). Table: idea 65's `table_core.cell_index`, 96 cells. Each cell keeps the candidate with the largest total of `sahCost` over the training views in that cell whose classifier pick is that candidate. An empty cell takes the nearest filled cell. Each held-out view looks up its direction and gets its cell's candidate. Score with `nosp_pred_eval` root mode as 56's `_score`, adding `--mesh` for the dragons: `pred_cost` / `sah_cost_rebuilt`. Reported, not gated: interleaved, best constant / SAH, and classifier-per-view / SAH. No replay and no parity stage.

## 67_model_tree_bucket_table (09 + table)

**Gate:** for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1

GateSpec: every `mesh`, min 3 units, `ratio_vs_sah < 1`, `ratio_vs_sah_ci_upper < 1`, `model_scored=True`, `min_seeds_full=3`, `min_views_full=256`.

**Recipe** (the design follows `playground/60_rollback_vs_sah/scripts/run_flow.py` closely; read it first). 1024 views, 64 rays, seed 1337: dataset with `fc.ensure_dataset(..., extra_args=["--mesh", path])` and a per-mesh tag (bunny: `bunny_v1024_r64_seed1337_fixed`, as 59 and 60). Labels: `nosp_hier_datagen --mesh M --dataset DS --views 1024 --rays 64 --seed 1337 --max-depth 3`. Train: `tools/training/train_recursive_predictor.py --hier H --mesh M --out-dir seedS --seed S --epochs 120 --views-holdout 256 --device cpu`, seeds 1337, 7, 42; read `train_view_indices` and `holdout_view_indices` from `run.json`. Rollouts on training views only: idea 60's `train_rollback.StepSession` and `rollout(views, session, levels=2, walk, tag)`. Candidates: the distinct depth-2 trees of the training views in each of idea 65's 96 cells, no empty trees. Cross-score each cell's candidates on that cell's training views with `nosp_pred_eval` tree mode (one call per candidate rank), keep the lowest pooled `pred_cost`, ties to the lower index; empty cell takes the nearest filled cell. Held-out views copy their cell's rows; score with `nosp_pred_eval` tree mode: `pred_cost` / `sah_cost_rebuilt`. The mesh row pools the three seeds. CI: bootstrap over direction cells with `split_cell_draws`. Report per-seed ratios, the model's own per-view tree, and the degenerate count. Import idea 60's modules only from its folder (43 has the same names).

## 68_model_tree_onion_cache (09 + onion)

**Gate:** for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1

GateSpec as 67, with `baseline_nested=False`.

**Recipe.** Data, labels, training and the rollout tooling exactly as 67. Roll out the model on all views. Key: unit direction from the mesh centre plus log radius. The cache stores each training view's depth-2 tree. A held-out view takes its 5 nearest cached keys: a **hit** when the nearest's distance is at most `d_max` and all 5 trees have the same root axis; the tree used is the nearest's. A **miss** uses the model's own tree for that view. `d_max`: chosen on a calibration slice of 15 % of the training directions, with the cache built from the remaining ones: the value minimising pooled merged cost, scored with `nosp_pred_eval` tree mode, over 10 quantiles of the calibration distances. Score held-out views with `nosp_pred_eval` tree mode. Report the hit rate and the model-only ratio. The CI is the same cell-cluster bootstrap as 67 (import it from 67's module or repeat the small function).

## 69_classifier_onion_cache (56 + onion)

**Gate:** for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen directions (cap_holdout), pooled merged cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

GateSpec as 66.

**Recipe.** Data, folds and classifier training as 66. The cache stores each training view's classifier pick, keyed by pose encoding with the training-only normalisation stats. A held-out view takes its 5 nearest cached views of other directions: a **hit** when all 5 picks agree and the 5th distance is at most `d_max`, returning that pick. A **miss** runs the classifier. `d_max`: fitted on an inner cap, the top 15 % of training directions by y, with the cache built from the rest: the largest value whose paired direction-bootstrap upper bound of stored-pick cost / classifier-pick cost, over the inner-cap hits, is at most 1 (costs from `costVector`). If none qualifies, no hits, and the merge equals the classifier. Score with `nosp_pred_eval` root mode as 66. Report the hit rate, classifier-only / SAH, merged / classifier, best constant / SAH.

## 70_onion_kmeans_fallback (the owner's combo)

**Gate:** for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled combo cost / pooled SAH cost <= 0.99

GateSpec: every `mesh`, min 3 units, `ratio_vs_sah <= 0.99`.

**Recipe** (no tool, no model, recorded cost vectors only). Datasets: the three v1000 files. Costs: `costVector`; non-finite entries score as that view's `sahCost`. Key: unit direction from the mean shell-0 position plus log radius. Folds: cap_holdout gated, interleaved reported, via `selector_core.split_views` on poses built from the dataset, where a view is `shell * 1000 + direction`. From the non-held-out views: a calibration slice of 15 % of the directions, the rest is `fit`. Onion: 5 nearest `fit` views by key; pick = the plane with the most votes among their winners, ties to the nearest voter; signals: agreement share and nearest distance. K-means: 64 clusters on the `fit` keys, 25 iterations, seeded initial centres via a `split_*` function, seeds 1, 2, 3; each cluster keeps its lowest pooled-cost plane. Hit rule: agreement >= a and nearest distance <= d, with a in {0.4, 0.6, 0.8, 1.0} and d in 10 quantiles of the calibration distances, chosen to minimise pooled cost on the calibration slice. A hit uses the onion's plane; otherwise the k-means plane. Report, for each mesh, split and seed: combo / SAH with its CI over whole directions, onion alone, k-means alone, best single plane, the per-view oracle, the hit rate.

## Execution log

| idea | old verdict | new verdict | path |
|---|---|---|---|
| 66_classifier_bucket_table | none | **FAIL 2/3** on cap_holdout, worst-seed table / SAH: bunny 0.99894 (CI upper 1.00007, fail), dragon_res4 0.97217, dragon_res3 0.98995. | `playground/_output/66_classifier_bucket_table/full/verdict.json` |
| 67_model_tree_bucket_table | none | **FAIL 1/3**, pooled merged / SAH: bunny 1.01287 (fail), dragon_res4 0.99007 (pass), dragon_res3 0.99876 (CI upper 1.00057, fail). The stored-tree table beat the model's own per-view tree by 0.6-1.1 % on every mesh. | `playground/_output/67_model_tree_bucket_table/full/verdict.json` |
| 69_classifier_onion_cache | none | **PASS 3/3** on cap_holdout, worst-seed merged / SAH: bunny 0.99773, dragon_res4 0.97320, dragon_res3 0.98930. The cache hit on 0-14 % of views and merged / classifier is 1.000, so this is idea 56's classifier confirmed on the dragons, not a cache win. A fixed plane reaches 0.98529 on dragon_res3, better than the classifier there; the gate has no fixed-plane criterion. | `playground/_output/69_classifier_onion_cache/full/verdict.json` |
| 70_onion_kmeans_fallback | none | **FAIL 2/3** on cap_holdout, worst-seed combo / SAH (gate <= 0.99): bunny 1.00054 (fail), dragon_res4 0.97382, dragon_res3 0.98753. K-means alone was worse than the onion alone on every mesh of this unseen region, and the hit rate is about 15 %. | `playground/_output/70_onion_kmeans_fallback/full/verdict.json` |

Added after the first group:

| idea | old verdict | new verdict | path |
|---|---|---|---|
| 68_model_tree_onion_cache | none | **FAIL 0/3**, pooled merged / SAH: bunny 1.02000, dragon_res4 1.00069 (CI upper 1.00345), dragon_res3 1.00689. The cache hit on 58-82 % of views at the same cost as running the model (model only: 1.02021, 1.00054, 1.00699), but the model's trees lose to SAH. | `playground/_output/68_model_tree_onion_cache/full/verdict.json` |
| 71_structure_kmeans_swap | none | **FAIL 1/3** on cap_holdout, worst-seed k-means / best single: bunny 0.88587 (CI upper 0.89751, pass), dragon_res4 1.03266 (fail), dragon_res3 1.00000 (fail). The bunny pass is against uniform-grid, itself 1.15 x the default SAH; k-means / default SAH there is 1.004-1.020. | `playground/_output/71_structure_kmeans_swap/full/verdict.json` |

## 71_structure_kmeans_swap (the owner's idea: k-means picks one prebuilt structure, then swap)

Round 12 of `.ignore/owner_decisions.md`. Section 0's rules apply. No tool is launched and no model is trained: it reads recorded per-view costs.

**Gate:** for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled k-means-pick cost / pooled best-single-structure cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

GateSpec: every `mesh`, min 3 units, `ratio_vs_best_single < 1`, `ratio_vs_best_single_ci_upper < 1`, `baseline_nested=True`.

**Inputs.** Idea 65's recorded outputs: `playground/_output/65_structure_bucket_table/full/01_poses/<mesh>_poses.csv` and `02_select/<mesh>/structures.nospstruct`, read through `selector_core.read_poses` and `read_cost_table` with the seven entrants of idea 65's `configs/table.json`; and `sahCost` from the cached `<mesh>_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`. A view's row must be the same in both: refuse unless the record count matches. Refuse with `Incomplete` if any input is missing. Record each input's sha256 in the flow's metrics or `scores.json`.

**Recipe.** The cost table has 8 columns: default SAH first, then the seven entrants. Folds: `selector_core.split_views`, cap_holdout gated, interleaved reported. Key: unit direction plus log radius, from the poses. K-means on the training views' keys only: 64 clusters, 25 iterations, seeded initial centres in a `split_*` function, seeds 1, 2, 3. Each cluster stores the structure with the lowest pooled cost over its training views; an empty cluster uses the best single. Best single: the lowest pooled cost over the same training views. A held-out view goes to its nearest centre and pays that structure's cost. CI over whole directions: `classifier_core`. Reported per mesh, split and seed: k-means / best single with its CI, k-means / default SAH, best single / default SAH, the per-view ceiling, the structures picked and their shares. On the bunny, a time-priced ratio from idea 55's `ms_per_composite_unit_<entrant>`, with the default SAH priced at flatbvh-sah's time per unit (say so in the report). Quick mode: every 5th direction and 8 clusters, wiring only.

**Idea 68 integrity (2026-11-08):** BROKEN. Integrity says BROKEN (verdict-is-legitimate): the gate is model-scored, but `_score_tree` in `scripts/run_flow.py` drops the provenance that `po.write_predictions_csv` returns, so `verdict.json` has no `predictions` block. The trained models were evaluated: every prediction CSV carries its `model_sha256`. The FAIL is flow-written, but the docs do not count it until the provenance is recorded. Fix: return `prov.__dict__` from `_score_tree` and pass `prediction_provenance` out of the `cache` stage, as idea 67 does. Any change to the flow invalidates every stage, so the fix means a full re-run with retraining, about 85 minutes. That replaces a verdict ruled final, so it was left to the owner: not re-run, no code changed, verdict not edited. Backlog: `idea-68-record-model-provenance`. [ambigious] [need revision]

**Idea 68 before the record re-run (kept for comparison; run finished 2026-11-08T23:21:24+00:00, verdict FAIL 0/3):** `{"ci_high_bunny": 1.021961, "ci_high_dragon_res3": 1.00892, "ci_high_dragon_res4": 1.003448, "hit_rate_pooled_bunny": 0.817708, "hit_rate_pooled_dragon_res3": 0.665365, "hit_rate_pooled_dragon_res4": 0.583333, "model_vs_sah_pooled_bunny": 1.020207, "model_vs_sah_pooled_dragon_res3": 1.006993, "model_vs_sah_pooled_dragon_res4": 1.000541, "ratio_vs_sah_bunny": 1.020003, "ratio_vs_sah_dragon_res3": 1.006886, "ratio_vs_sah_dragon_res4": 1.000694}`

**Idea 68 after the record re-run (2026-11-09):** One authorised re-run (owner round 13) recorded the model provenance: new verdict FAIL 0/3, finished 2026-11-09T03:54:48Z, 108 prediction records, each with its model hash. All 30 key metrics match the earlier run exactly, so training and scoring reproduced. Integrity is now REVIEW (the shared grandfathered no-fake-data note), no longer BROKEN. Path: `playground/_output/68_model_tree_onion_cache/full/verdict.json`.
