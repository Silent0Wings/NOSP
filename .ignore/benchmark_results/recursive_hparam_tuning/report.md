# Recursive predictor hyperparameter tuning

Tool: `tools/training/tune_recursive_predictor.py`. Input `playground/_output/09_recursive_node_wise_predictor/full/02_hier-datagen/trees.hier`, sha256 `474db98cc8cf0d25aea58a5d0511c6586eceeff8be013f66ba89d368de826785`.
Status: measured; not an idea verdict. Idea 09's own flow, gate and verdict are unchanged.

Views: 144 fit, 36 selection (carved from training, seed 20261104), 60 gate views, excluded from trial training and from selection. Trees measured at depth 2. Selection metric: pooled model / heuristic depth-2 cost on the selection views, trial seed 1337. A trial replaces the default only with a gain of at least 0.002.

## Trials

| lr | epochs | selection ratio | |
|---|---|---|---|
| 0.0003 | 60 | 0.98718 |  |
| 0.001 | 60 | 0.95197 | default |
| 0.003 | 60 | 0.93839 |  |
| 0.0003 | 120 | 1.04511 |  |
| 0.001 | 120 | 0.93388 | winner |
| 0.003 | 120 | 0.94004 |  |

## Default vs winner over the report seeds

Trained on all training views, then measured. Gate-view numbers are reported only and chose nothing. The carved views are part of training here, so that column is a training-set figure, not held out.

| arm | lr | epochs | carved views (in training), mean (std) | gate views, mean (std) | gate views per seed |
|---|---|---|---|---|---|
| default | 0.001 | 60 | 0.96478 (0.01807) | 0.96240 (0.01869) | 1337: 0.96015, 7: 0.94494, 42: 0.98211 |
| winner | 0.001 | 120 | 0.93814 (0.00400) | 0.93443 (0.00228) | 1337: 0.93673, 7: 0.93216, 42: 0.93441 |

Reproduction check: 3 of 3 default-arm models are byte-identical to `playground/_output/09_recursive_node_wise_predictor/full/04_train`.

Wall time 389 s.
