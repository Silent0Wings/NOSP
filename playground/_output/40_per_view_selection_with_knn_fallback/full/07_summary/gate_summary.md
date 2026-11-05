# 40_per_view_selection_with_knn_fallback - gate summary (full run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\40_per_view_selection_with_knn_fallback\full\02_select\structures.nospstruct`  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60, k: 5  
selector: idea 46's `ce` arm, trained here on the training fold  
global best (idea 14's definition, whole sidecar): `uniform-grid`  
gate: for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.  
Idea 29: idea 29's gate FAILED on 2026-11-03, so its signal is not calibrated; the thresholds here are fitted on entrant costs by this flow.

**Verdict: FAIL - 0/6 seed x split units pass**

Calibration found thresholds for the selector tier on 3/6 units and for the kNN tier on 3/6. An infeasible tier never fires.

| split | seed | policy / global best | policy / selector | selector / global best | oracle / global best | rate selector | rate kNN | rate global best | unmeasured choices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.97003 | 1.01179 | 0.95873 | 0.95648 | 0.577 | 0.005 | 0.418 | 0 |
| interleaved | 7 | 0.97003 | 1.01293 | 0.95765 | 0.95648 | 0.581 | 0.001 | 0.418 | 0 |
| interleaved | 42 | 0.97003 | 1.01250 | 0.95806 | 0.95648 | 0.581 | 0.001 | 0.418 | 0 |
| cap_holdout | 1337 | 1.00000 | 1.07411 | 0.93100 | 0.90736 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 7 | 1.00000 | 1.09227 | 0.91552 | 0.90736 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 42 | 1.00000 | 1.08656 | 0.92034 | 0.90736 | 0.000 | 0.000 | 1.000 | 0 |

Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Tiers

Pass rate: held-out views in the tier whose choice keeps the retention target. The target is 0.97 on the default entrant's headroom, with a fit precision of 0.97 at confidence 0.95. A flat view is one where that headroom is under 0.005, which includes every view the default entrant wins. The fit's precision bound counts only non-flat views, but the policy also runs on flat ones. The kNN tier is fitted on all calibration views but runs only on those the selector tier rejects. Reported, not gated.

| split | seed | tier | thresholds | calibration precision / CP lower / coverage | held-out views | of which flat | non-flat pass rate | flat pass rate | tier cost | selector-only on those views | oracle on those views |
|---|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | selector | agree >= 1.0000, margin >= 1.00, dist <= 1.198 | 0.9962 / 0.9822 / 0.4809 | 692 | 412 | 0.9857 | 0.9976 | 58788.5 | 58788.5 | 58787.9 |
| interleaved | 1337 | knn | agree >= 1.0000, margin >= 1.00, dist <= 1.198 | 0.9963 / 0.9826 / 0.4900 | 6 | 0 | 1.0000 | n/a | 144856.9 | 151570.2 | 144856.9 |
| interleaved | 1337 | global_best | always, when no tier above accepts | n/a | 502 | 231 | 0.0000 | 1.0000 | 44835.0 | 43267.8 | 43052.9 |
| interleaved | 7 | selector | agree >= 1.0000, margin >= 1.00, dist <= 1.198 | 0.9963 / 0.9826 / 0.4900 | 697 | 412 | 0.9860 | 0.9976 | 59430.1 | 59430.1 | 59429.6 |
| interleaved | 7 | knn | agree >= 1.0000, margin >= 1.00, dist <= 1.198 | 0.9963 / 0.9826 / 0.4900 | 1 | 0 | 1.0000 | n/a | 127958.4 | 129923.2 | 127958.4 |
| interleaved | 7 | global_best | always, when no tier above accepts | n/a | 502 | 231 | 0.0000 | 1.0000 | 44835.0 | 43202.7 | 43052.9 |
| interleaved | 42 | selector | agree >= 1.0000, margin >= 1.00, dist <= 1.198 | 0.9963 / 0.9826 / 0.4900 | 697 | 411 | 0.9860 | 1.0000 | 59604.6 | 59604.6 | 59604.1 |
| interleaved | 42 | knn | agree >= 1.0000, margin >= 1.00, dist <= 1.198 | 0.9963 / 0.9826 / 0.4900 | 1 | 1 | n/a | 0.0000 | 6373.6 | 6318.8 | 6318.8 |
| interleaved | 42 | global_best | always, when no tier above accepts | n/a | 502 | 231 | 0.0000 | 1.0000 | 44835.0 | 43260.0 | 43052.9 |
| cap_holdout | 1337 | selector | infeasible | 648 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 1337 | knn | infeasible | 648 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 1337 | global_best | always, when no tier above accepts | n/a | 900 | 126 | 0.0000 | 1.0000 | 60039.0 | 55896.3 | 54477.3 |
| cap_holdout | 7 | selector | infeasible | 648 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 7 | knn | infeasible | 648 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 7 | global_best | always, when no tier above accepts | n/a | 900 | 126 | 0.0000 | 1.0000 | 60039.0 | 54967.0 | 54477.3 |
| cap_holdout | 42 | selector | infeasible | 648 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 42 | knn | infeasible | 648 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 42 | global_best | always, when no tier above accepts | n/a | 900 | 126 | 0.0000 | 1.0000 | 60039.0 | 55256.2 | 54477.3 |

## Folds

Pooled measured cost of constant choices on the held-out views. The default entrant is the policy's last tier, picked on the training and calibration views. Reported, not gated.

| split | train views | calibration views | held-out views | default entrant | global best | per-view oracle | each entrant |
|---|---:|---:|---:|---|---:|---:|---|
| interleaved | 3600 | 1200 | 1200 | `uniform-grid` | 55030.9 | 52635.8 | `flatbvh-sah` 57893.3, `uniform-grid` 55030.9, `tinybvh` 69726.6, `bvh-index` 82835.7 |
| cap_holdout | 4194 | 906 | 900 | `uniform-grid` | 60039.0 | 54477.3 | `flatbvh-sah` 55192.5, `uniform-grid` 60039.0, `tinybvh` 71296.8, `bvh-index` 77397.5 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | policy / global best | policy / selector | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 200 | 0.97865 | 1.01321 | 0.96366 |
| interleaved | 1337 | 0.2248 | 200 | 0.95573 | 1.01192 | 0.94142 |
| interleaved | 1337 | 0.3747 | 200 | 0.96694 | 1.00973 | 0.95697 |
| interleaved | 1337 | 0.7494 | 200 | 0.98317 | 1.00735 | 0.97497 |
| interleaved | 1337 | 1.4988 | 200 | 0.99380 | 1.00393 | 0.98808 |
| interleaved | 1337 | 2.9976 | 200 | 0.99910 | 1.00445 | 0.99302 |
| interleaved | 7 | 0.1499 | 200 | 0.97865 | 1.01405 | 0.96366 |
| interleaved | 7 | 0.2248 | 200 | 0.95573 | 1.01402 | 0.94142 |
| interleaved | 7 | 0.3747 | 200 | 0.96694 | 1.01013 | 0.95697 |
| interleaved | 7 | 0.7494 | 200 | 0.98317 | 1.00714 | 0.97497 |
| interleaved | 7 | 1.4988 | 200 | 0.99380 | 1.00329 | 0.98808 |
| interleaved | 7 | 2.9976 | 200 | 0.99910 | 1.00485 | 0.99302 |
| interleaved | 42 | 0.1499 | 200 | 0.97865 | 1.01341 | 0.96366 |
| interleaved | 42 | 0.2248 | 200 | 0.95573 | 1.01376 | 0.94142 |
| interleaved | 42 | 0.3747 | 200 | 0.96694 | 1.00970 | 0.95697 |
| interleaved | 42 | 0.7494 | 200 | 0.98317 | 1.00749 | 0.97497 |
| interleaved | 42 | 1.4988 | 200 | 0.99380 | 1.00387 | 0.98808 |
| interleaved | 42 | 2.9976 | 200 | 0.99910 | 1.00411 | 0.99302 |
| cap_holdout | 1337 | 0.1499 | 150 | 1.00000 | 1.03767 | 0.93169 |
| cap_holdout | 1337 | 0.2248 | 150 | 1.00000 | 1.13119 | 0.86618 |
| cap_holdout | 1337 | 0.3747 | 150 | 1.00000 | 1.10288 | 0.89368 |
| cap_holdout | 1337 | 0.7494 | 150 | 1.00000 | 1.05241 | 0.93702 |
| cap_holdout | 1337 | 1.4988 | 150 | 1.00000 | 1.02047 | 0.97207 |
| cap_holdout | 1337 | 2.9976 | 150 | 1.00000 | 1.00492 | 0.98944 |
| cap_holdout | 7 | 0.1499 | 150 | 1.00000 | 1.06168 | 0.93169 |
| cap_holdout | 7 | 0.2248 | 150 | 1.00000 | 1.14858 | 0.86618 |
| cap_holdout | 7 | 0.3747 | 150 | 1.00000 | 1.10750 | 0.89368 |
| cap_holdout | 7 | 0.7494 | 150 | 1.00000 | 1.05451 | 0.93702 |
| cap_holdout | 7 | 1.4988 | 150 | 1.00000 | 1.02047 | 0.97207 |
| cap_holdout | 7 | 2.9976 | 150 | 1.00000 | 1.00471 | 0.98944 |
| cap_holdout | 42 | 0.1499 | 150 | 1.00000 | 1.05515 | 0.93169 |
| cap_holdout | 42 | 0.2248 | 150 | 1.00000 | 1.14061 | 0.86618 |
| cap_holdout | 42 | 0.3747 | 150 | 1.00000 | 1.10727 | 0.89368 |
| cap_holdout | 42 | 0.7494 | 150 | 1.00000 | 1.05542 | 0.93702 |
| cap_holdout | 42 | 1.4988 | 150 | 1.00000 | 1.02044 | 0.97207 |
| cap_holdout | 42 | 2.9976 | 150 | 1.00000 | 1.00461 | 0.98944 |

## Other meshes (reported, not gated)

The bunny's selector and thresholds. The kNN index and the default entrant are that mesh's own training views. The selector has seen no pose of these meshes, and its radius input is outside the range it trained on wherever a mesh's scale differs from the bunny's.

| mesh | split | seed | global best | default entrant | rate selector | rate kNN | rate global best | policy / global best | selector / global best | unmeasured choices |
|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| elongated_diagonal | interleaved | 1337 | `tinybvh` | `tinybvh` | 0.203 | 0.646 | 0.152 | 1.00000 | 1.24643 | 0 |
| elongated_diagonal | interleaved | 7 | `tinybvh` | `tinybvh` | 0.266 | 0.583 | 0.152 | 1.00000 | 1.22028 | 0 |
| elongated_diagonal | interleaved | 42 | `tinybvh` | `tinybvh` | 0.208 | 0.640 | 0.152 | 1.00000 | 1.23526 | 0 |
| elongated_diagonal | cap_holdout | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.07917 | 0 |
| elongated_diagonal | cap_holdout | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.07718 | 0 |
| elongated_diagonal | cap_holdout | 42 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.08263 | 0 |
| high_depth_complexity | interleaved | 1337 | `nosp-oracle` | `flatbvh-sah` | 0.279 | 0.468 | 0.253 | 1.04884 | 3.87681 | 0 |
| high_depth_complexity | interleaved | 7 | `nosp-oracle` | `flatbvh-sah` | 0.333 | 0.413 | 0.253 | 1.04884 | 3.76106 | 0 |
| high_depth_complexity | interleaved | 42 | `nosp-oracle` | `flatbvh-sah` | 0.278 | 0.468 | 0.253 | 1.04884 | 3.87888 | 0 |
| high_depth_complexity | cap_holdout | 1337 | `nosp-oracle` | `flatbvh-sah` | 0.000 | 0.000 | 1.000 | 1.17266 | 1.20583 | 0 |
| high_depth_complexity | cap_holdout | 7 | `nosp-oracle` | `flatbvh-sah` | 0.000 | 0.000 | 1.000 | 1.17266 | 1.22657 | 0 |
| high_depth_complexity | cap_holdout | 42 | `nosp-oracle` | `flatbvh-sah` | 0.000 | 0.000 | 1.000 | 1.17266 | 1.25621 | 0 |
| curved_torus | interleaved | 1337 | `uniform-grid` | `uniform-grid` | 0.462 | 0.223 | 0.316 | 0.99778 | 1.07874 | 0 |
| curved_torus | interleaved | 7 | `uniform-grid` | `uniform-grid` | 0.386 | 0.298 | 0.316 | 0.99778 | 1.07777 | 0 |
| curved_torus | interleaved | 42 | `uniform-grid` | `uniform-grid` | 0.463 | 0.221 | 0.316 | 0.99778 | 1.07645 | 0 |
| curved_torus | cap_holdout | 1337 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.25103 | 0 |
| curved_torus | cap_holdout | 7 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.24895 | 0 |
| curved_torus | cap_holdout | 42 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.25052 | 0 |
| ellipsoid_cluster | interleaved | 1337 | `nosp-oracle` | `flatbvh-sah` | 0.308 | 0.260 | 0.432 | 1.02105 | 1.05784 | 0 |
| ellipsoid_cluster | interleaved | 7 | `nosp-oracle` | `flatbvh-sah` | 0.360 | 0.208 | 0.432 | 1.02105 | 1.05711 | 0 |
| ellipsoid_cluster | interleaved | 42 | `nosp-oracle` | `flatbvh-sah` | 0.315 | 0.253 | 0.432 | 1.02105 | 1.05576 | 0 |
| ellipsoid_cluster | cap_holdout | 1337 | `nosp-oracle` | `flatbvh-sah` | 0.000 | 0.000 | 1.000 | 1.07187 | 1.07134 | 0 |
| ellipsoid_cluster | cap_holdout | 7 | `nosp-oracle` | `flatbvh-sah` | 0.000 | 0.000 | 1.000 | 1.07187 | 1.06977 | 0 |
| ellipsoid_cluster | cap_holdout | 42 | `nosp-oracle` | `flatbvh-sah` | 0.000 | 0.000 | 1.000 | 1.07187 | 1.06939 | 0 |


## Pinned imports

- `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`: `bc07c09aa1c724d2f489397cc33a105febe79c06139361b1302cf61ac87bf547`
- `playground/46_per_view_selection_regret_loss/scripts/train_selector.py`: `39b07e21812f3b1ac6d492356163883479dd81d9c1268921dd96b4f371931e65`
- `playground/29_knn_confidence_gate/scripts/fit_gate.py`: `a62fd53b670fc223a751867486c64b91cd180553aa4bfde550ca235cdfaa97cc`
- `tools/training/nosp_struct_schema.py`: `fada2af9c297b5420de155f9e8ad2db35fb0566dc9130e73fb8f52aadc38caf0`
- `tools/training/dataset_preprocessor.py`: `1da4ea898bec2118433b2dd09d20f2c0e66bd138a79e3f6fe26dff7de2ef2011`
- `tools/training/onnx_provenance.py`: `11f699af2323b1e19f5441bb0b12eea45961380bf69e7267ae930e050cb8b56a`
