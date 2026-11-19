# idea 129 -- hdc offset, non-parametric arms (full run)

**Verdict: FAIL** -- every arm must satisfy interleaved_pass_all_seeds >= 1 and cap_holdout_eta_min_seed > 0.514: 0/2 pass

Gate (declared, owner 2026-11-15 (plan_hdc_offset_nonparametric.md section 2, as answered: gated arms knn_offset and gbdt_offset; const_train reported as the ablation)):

> The declared hdc Model 1 gate (cap holdout, its seeds and eta thresholds, as in idea 21's plan section 2), applied to each gated arm (`knn_offset` and `gbdt_offset`); `const_train` is the reported ablation and the ResMLP of idea 21 is a reported arm. A gated arm whose worst-seed cap_holdout eta is at or below `const_train`'s is recorded unearned.

Thresholds of idea 21's gate, per gated arm and per seed: the interleaved split passes nosp_eval (mean eta >= 0.85), and the cap_holdout pooled eta is > 0.514. The arm's worst seed decides the cap criterion.

| gated arm | interleaved passes on every seed | worst-seed cap_holdout pooled eta | seeds | note |
|---|---:|---:|---:|---|
| knn_offset | yes | 0.4148 | 8 |  |
| gbdt_offset | no | nan | 8 |  |

Ablation, reported only (not gated): `const_train` interleaved passes on every seed: no; worst-seed cap_holdout pooled eta -0.4136.

Cell usage (reported only): distinct cells used, and share of test views whose cell differs from the constant cell.

| arm | seed | split | distinct cells | share differing from constant |
|---|---:|---|---:|---:|
| const_train | 1337 | interleaved | 1 | 0.0000 |
| knn_offset | 1337 | interleaved | 16 | 0.7333 |
| gbdt_offset | 1337 | interleaved | 50 | 0.8517 |
| const_train | 1337 | cap_holdout | 1 | 0.0000 |
| knn_offset | 1337 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 1337 | cap_holdout | 28 | 1.0000 |
| const_train | 2024 | interleaved | 1 | 0.0000 |
| knn_offset | 2024 | interleaved | 16 | 0.7333 |
| gbdt_offset | 2024 | interleaved | 50 | 0.8517 |
| const_train | 2024 | cap_holdout | 1 | 0.0000 |
| knn_offset | 2024 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 2024 | cap_holdout | 28 | 1.0000 |
| const_train | 7 | interleaved | 1 | 0.0000 |
| knn_offset | 7 | interleaved | 16 | 0.7333 |
| gbdt_offset | 7 | interleaved | 50 | 0.8517 |
| const_train | 7 | cap_holdout | 1 | 0.0000 |
| knn_offset | 7 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 7 | cap_holdout | 28 | 1.0000 |
| const_train | 11 | interleaved | 1 | 0.0000 |
| knn_offset | 11 | interleaved | 16 | 0.7333 |
| gbdt_offset | 11 | interleaved | 50 | 0.8517 |
| const_train | 11 | cap_holdout | 1 | 0.0000 |
| knn_offset | 11 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 11 | cap_holdout | 28 | 1.0000 |
| const_train | 23 | interleaved | 1 | 0.0000 |
| knn_offset | 23 | interleaved | 16 | 0.7333 |
| gbdt_offset | 23 | interleaved | 50 | 0.8517 |
| const_train | 23 | cap_holdout | 1 | 0.0000 |
| knn_offset | 23 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 23 | cap_holdout | 28 | 1.0000 |
| const_train | 42 | interleaved | 1 | 0.0000 |
| knn_offset | 42 | interleaved | 16 | 0.7333 |
| gbdt_offset | 42 | interleaved | 50 | 0.8517 |
| const_train | 42 | cap_holdout | 1 | 0.0000 |
| knn_offset | 42 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 42 | cap_holdout | 28 | 1.0000 |
| const_train | 99 | interleaved | 1 | 0.0000 |
| knn_offset | 99 | interleaved | 16 | 0.7333 |
| gbdt_offset | 99 | interleaved | 50 | 0.8517 |
| const_train | 99 | cap_holdout | 1 | 0.0000 |
| knn_offset | 99 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 99 | cap_holdout | 28 | 1.0000 |
| const_train | 314 | interleaved | 1 | 0.0000 |
| knn_offset | 314 | interleaved | 16 | 0.7333 |
| gbdt_offset | 314 | interleaved | 50 | 0.8517 |
| const_train | 314 | cap_holdout | 1 | 0.0000 |
| knn_offset | 314 | cap_holdout | 4 | 1.0000 |
| gbdt_offset | 314 | cap_holdout | 28 | 1.0000 |
