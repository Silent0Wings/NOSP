# Plan: idea 21's Model 1 offset on hdc with a train-chosen constant and kNN / boosted-tree offset arms (idea 129)

**Plan Status:** PLANNED 2026-11-15 from the verified architecture audit `.ignore/audit/audit_2026-11-15_060923.md` (claims D and M, PLAUSIBLE; finding CODE-01). Gate PROPOSED: the hdc Model 1 cap-holdout gate of ideas 18-23, unchanged; the owner confirms before any run. Folder: `playground/129_hdc_offset_nonparametric/`. Backlog: `hdc-offset-nonparametric`. Lineage: a variant of idea 21; it builds on ideas 18, 19, 23 and 63 (the same data and gate).

## 1. Idea

On the hdc mesh the Model 1 axis head has nothing to learn (kNN and a constant both reach axis accuracy 1.0, `playground/_output/18_axis_split_model1_hdc/.../08_knn_baseline/knn_baseline.md:7-12`). What fails is the offset on unseen cap views: seed-1337 cap eta 0.389 in ideas 19 and 21, ensembles too (idea 64: 0.3959), seed 1606 -0.365 in idea 63. A neural regressor extrapolates badly outside its training directions; a non-parametric learner (kNN, gradient-boosted trees) does not extrapolate and falls back to known values, and removes the seed lottery.

Also (CODE-01): the "best const" column of every Model 1 summary is picked on the evaluated views (`src/tools/HeadroomEvaluator.cpp:505-507`), so it cannot be deployed and overstates the constant. This idea computes the constant on the training views only, inside its own flow (no engine edit).

## 2. Gate (PROPOSED: the ideas 18-23 gate verbatim)

The declared hdc Model 1 gate (cap holdout, its seeds and eta thresholds, as in idea 21's plan section 2), applied to each new arm; the ResMLP of idea 21 is a reported arm. Arms: `const_train` (the best constant plane chosen on the training views), `knn_offset` (k from 1 to 16 chosen on a training split, axis constant), `gbdt_offset` (LightGBM-style boosted trees on the same pose features, axis constant), `resmlp` (idea 21, reported). A PASS where `const_train` is at least as good is recorded unearned.

## 3. Design

Reuse idea 21's data loading, splits, features, cost evaluation and summary by path; add the three arms in this idea's own core. Gradient-boosted trees: use the repo's existing Python stack if a boosted-tree library is available in `tools/training/.venv`; otherwise sklearn's HistGradientBoostingRegressor. If neither is installed, the arm is skipped and reported (installing a package is the owner's decision).

## 4. Cost

Minutes per seed (counted cost, CPU). Eight seeds as idea 23.

## 5. Execution log

2026-11-15: planned; not coded.
- 2026-11-18 (tools/runq/record_verdict.py): full run FAIL 0/2: knn_offset_cap_holdout_eta_min_seed 0.4148, knn_offset_interleaved_pass_all_seeds 1, gbdt_offset_cap_holdout_eta_min_seed nan, gbdt_offset_interleaved_pass_all_seeds 0, const_train_cap_holdout_eta_min_seed -0.4136, const_train_interleaved_pass_all_seeds 0. Hardware record VALID. owner_decisions item 127.
