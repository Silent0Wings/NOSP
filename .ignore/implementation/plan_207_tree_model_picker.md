# Plan: idea 207, random forest and boosted trees as the per-view tree picker (the arm ideas 188 and 201 never ran)

Status: PLAN, 2026-11-26. Folder `playground/207_tree_model_picker/`. Owner, in chat: "tabular data can easily be
defeated by tabular optimised models like random forest and boosted trees, trying to beat a table with a mlp is like
showing up to a gun fight with a sandal". Owner's multiple choice the same day: a SEPARATE Python environment for tree
models (`tools/tabular/.venv`: scikit-learn 1.6.1, LightGBM 4.6.0, numpy 2.0.2; the training environment is untouched).
Nothing built, nothing run.

**Model family (nn-models skill and the ml-inference-speed skill): tree ensembles. Random forest and gradient-boosted
trees. Used so far for this task: #2 multilayer perceptron (188) and #4 radial basis network (201).**

## 1. What went wrong before

- The input is four numbers (unit view direction, log distance) and the answer is one of up to 153 planes, constant over a
  patch of directions and then jumping: tabular, piecewise constant. 188 and 201 used smooth networks.
- Both were trained to regress the cost of every plane and then take the cheapest; neither was trained on the pick.
- 188's flow has a boosted-trees arm that never ran ("boosted not run (no scikit-learn)"); it was left as a log line.
- So "a learned picker cannot beat the table" was never tested with the right family. 188 and 201 stand as measured; that
  conclusion does not.

## 2. Arms (per mesh; trees fitted on the CPU, which is allowed: they are not networks)

Features for every tree arm: unit direction x, y, z; log distance; azimuth and elevation (trees split on axes, so the
angles are given directly); sin and cos of the azimuth.

- `rf_pick`: random forest CLASSIFIER on the pick (label = the cheapest kept plane of the training view).
- `rf_cost`: random forest REGRESSOR, multi-output on cost / default SAH of the kept planes; pick = argmin.
- `gbt_pick`: gradient-boosted trees (LightGBM), multiclass on the pick, classes = the planes that are cheapest for at
  least one training view.
- `gbt_rerank`: the table's own candidates re-ranked: candidates = the picks of the 8 nearest stored views; a boosted
  regressor predicts cost / SAH of a candidate from (view features, the candidate plane's axis and offset, the angle and
  log-distance gap to the stored view that proposed it); pick = the candidate with the lowest prediction. It starts from
  the table's quality and can only choose among what the table would consider.
- References, on the same views: idea 75's frozen kNN, the kNN refit, the kNN refit on all rows (the gate's reference is
  the lowest of the three), the oracle, the linear model, 188's stored network, 201's stored radial basis network.

Hyperparameters (number of trees, depth or leaves, minimum leaf size, learning rate) from a small grid, chosen on the
inner validation rows only; 3 seeds each. The ONE tree arm that goes to the gate is the one with the lowest mean inner
validation ratio over meshes and seeds (chosen before the held-out views are scored); the other arms are reported.

## 3. Held-out views

New fresh views in the held-out cap, their own seed, at least the guard angle from every training and dense view, at
least 2 degrees from 188's cap views and from the fresh views idea 201 read. 36 directions x 6 shells per mesh, counted by
188's tool exactly as 201 did.

## 4. Gate

188's gate A, as the owner chose for idea 201 (multiple choice 2026-11-26), unchanged: on high_depth_complexity every
seed of the gated arm below the lowest kNN, the paired bootstrap upper end over directions below 0, at least 30 % of the
kNN-to-oracle gap closed; on each of the other eight meshes every seed at most 0.2 points above the reference; for every
mesh. My additions, named: the fresh views; the rule that picks which tree arm is gated (validation only).

## 5. Time by part

Native C++ evaluation of the fitted forest and boosted model from a flat node array (float32, no allocation in the timed
loop, blocks of 256 calls as 188's tool does): feature build, model evaluation, pick; against the kNN's native time on the
same queries; model size on disk against the table's. No GPU: tree ensembles of this size are a CPU method; the report
says so (the owner's rule: inference where the answer is used).

## 6. What a result means

PASS: a learned picker beats the table; it graduates and winners 75 and 81 get a note. FAIL: the right family was
tested; the per-arm table shows how close each got and which of the two training targets (pick or cost) did better.
