# 40_per_view_selection_with_knn_fallback - gate summary (full run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\40_per_view_selection_with_knn_fallback\full\02_select\structures.nospstruct`  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60, k: 5  
selector: idea 46's `ce` arm, trained here on the training fold  
global best (idea 14's definition, whole sidecar): `tinybvh`  
gate: for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.  
Idea 29: idea 29's gate FAILED on 2026-11-03, so its signal is not calibrated; the thresholds here are fitted on entrant costs by this flow.

**Verdict: FAIL - 0/6 seed x split units pass**

Calibration found thresholds for the selector tier on 1/6 units and for the kNN tier on 0/6. An infeasible tier never fires.

| split | seed | policy / global best | policy / selector | selector / global best | oracle / global best | rate selector | rate kNN | rate global best | unmeasured choices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 1.00000 | 1.05982 | 0.94356 | 0.94294 | 0.000 | 0.000 | 1.000 | 0 |
| interleaved | 7 | 1.00000 | 1.05973 | 0.94364 | 0.94294 | 0.000 | 0.000 | 1.000 | 0 |
| interleaved | 42 | 1.00000 | 1.05919 | 0.94411 | 0.94294 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 1337 | 1.16439 | 1.15648 | 1.00684 | 0.99997 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 7 | 1.16439 | 1.15951 | 1.00421 | 0.99997 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 42 | 1.16439 | 1.16392 | 1.00040 | 0.99997 | 0.000 | 0.000 | 1.000 | 0 |

Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Tiers

Pass rate: held-out views in the tier whose choice keeps the retention target. The target is 0.97 on the default entrant's headroom, with a fit precision of 0.97 at confidence 0.95. A flat view is one where that headroom is under 0.005, which includes every view the default entrant wins. The fit's precision bound counts only non-flat views, but the policy also runs on flat ones. The kNN tier is fitted on all calibration views but runs only on those the selector tier rejects. Reported, not gated.

| split | seed | tier | thresholds | calibration precision / CP lower / coverage | held-out views | of which flat | non-flat pass rate | flat pass rate | tier cost | selector-only on those views | oracle on those views |
|---|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | selector | infeasible | 401 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 1337 | knn | infeasible | 401 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 1337 | global_best | always, when no tier above accepts | n/a | 1200 | 800 | 0.0000 | 1.0000 | 54505.8 | 51429.2 | 51395.4 |
| interleaved | 7 | selector | infeasible | 401 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 7 | knn | infeasible | 401 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 7 | global_best | always, when no tier above accepts | n/a | 1200 | 800 | 0.0000 | 1.0000 | 54505.8 | 51433.7 | 51395.4 |
| interleaved | 42 | selector | infeasible | 401 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 42 | knn | infeasible | 401 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 42 | global_best | always, when no tier above accepts | n/a | 1200 | 800 | 0.0000 | 1.0000 | 54505.8 | 51459.7 | 51395.4 |
| cap_holdout | 1337 | selector | infeasible | 795 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 1337 | knn | infeasible | 795 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 1337 | global_best | always, when no tier above accepts | n/a | 900 | 29 | 0.0000 | 1.0000 | 60039.0 | 51915.3 | 51560.9 |
| cap_holdout | 7 | selector | agree >= 0.0000, margin >= 1.00, dist <= 3.470 | 0.9866 / 0.9749 / 0.6553 | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 7 | knn | infeasible | 795 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 7 | global_best | always, when no tier above accepts | n/a | 900 | 29 | 0.0000 | 1.0000 | 60039.0 | 51779.7 | 51560.9 |
| cap_holdout | 42 | selector | infeasible | 795 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 42 | knn | infeasible | 795 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 42 | global_best | always, when no tier above accepts | n/a | 900 | 29 | 0.0000 | 1.0000 | 60039.0 | 51583.4 | 51560.9 |

## Folds

Pooled measured cost of constant choices on the held-out views. The default entrant is the policy's last tier, picked on the training and calibration views. Reported, not gated.

| split | train views | calibration views | held-out views | default entrant | global best | per-view oracle | each entrant |
|---|---:|---:|---:|---|---:|---:|---|
| interleaved | 3600 | 1200 | 1200 | `tinybvh` | 54505.8 | 51395.4 | `flatbvh-sah` 57893.3, `uniform-grid` 55030.9, `tinybvh` 54505.8, `bvh-index` 57107.0 |
| cap_holdout | 4194 | 906 | 900 | `uniform-grid` | 51562.6 | 51560.9 | `flatbvh-sah` 55192.5, `uniform-grid` 60039.0, `tinybvh` 51562.6, `bvh-index` 54852.9 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | policy / global best | policy / selector | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 200 | 1.00000 | 1.09698 | 0.91096 |
| interleaved | 1337 | 0.2248 | 200 | 1.00000 | 1.03537 | 0.96534 |
| interleaved | 1337 | 0.3747 | 200 | 1.00000 | 1.02034 | 0.97956 |
| interleaved | 1337 | 0.7494 | 200 | 1.00000 | 1.01079 | 0.98829 |
| interleaved | 1337 | 1.4988 | 200 | 1.00000 | 1.00454 | 0.99400 |
| interleaved | 1337 | 2.9976 | 200 | 1.00000 | 1.00229 | 0.99586 |
| interleaved | 7 | 0.1499 | 200 | 1.00000 | 1.09676 | 0.91096 |
| interleaved | 7 | 0.2248 | 200 | 1.00000 | 1.03529 | 0.96534 |
| interleaved | 7 | 0.3747 | 200 | 1.00000 | 1.02062 | 0.97956 |
| interleaved | 7 | 0.7494 | 200 | 1.00000 | 1.01077 | 0.98829 |
| interleaved | 7 | 1.4988 | 200 | 1.00000 | 1.00457 | 0.99400 |
| interleaved | 7 | 2.9976 | 200 | 1.00000 | 1.00184 | 0.99586 |
| interleaved | 42 | 0.1499 | 200 | 1.00000 | 1.09594 | 0.91096 |
| interleaved | 42 | 0.2248 | 200 | 1.00000 | 1.03491 | 0.96534 |
| interleaved | 42 | 0.3747 | 200 | 1.00000 | 1.02027 | 0.97956 |
| interleaved | 42 | 0.7494 | 200 | 1.00000 | 1.01078 | 0.98829 |
| interleaved | 42 | 1.4988 | 200 | 1.00000 | 1.00481 | 0.99400 |
| interleaved | 42 | 2.9976 | 200 | 1.00000 | 1.00224 | 0.99586 |
| cap_holdout | 1337 | 0.1499 | 150 | 1.13843 | 1.12295 | 1.00000 |
| cap_holdout | 1337 | 0.2248 | 150 | 1.22297 | 1.22297 | 1.00000 |
| cap_holdout | 1337 | 0.3747 | 150 | 1.17717 | 1.17717 | 1.00000 |
| cap_holdout | 1337 | 0.7494 | 150 | 1.10618 | 1.10618 | 1.00000 |
| cap_holdout | 1337 | 1.4988 | 150 | 1.04361 | 1.04361 | 0.99924 |
| cap_holdout | 1337 | 2.9976 | 150 | 1.01517 | 1.01517 | 0.99886 |
| cap_holdout | 7 | 0.1499 | 150 | 1.13843 | 1.12886 | 1.00000 |
| cap_holdout | 7 | 0.2248 | 150 | 1.22297 | 1.22297 | 1.00000 |
| cap_holdout | 7 | 0.3747 | 150 | 1.17717 | 1.17717 | 1.00000 |
| cap_holdout | 7 | 0.7494 | 150 | 1.10618 | 1.10618 | 1.00000 |
| cap_holdout | 7 | 1.4988 | 150 | 1.04361 | 1.04361 | 0.99924 |
| cap_holdout | 7 | 2.9976 | 150 | 1.01517 | 1.01483 | 0.99886 |
| cap_holdout | 42 | 0.1499 | 150 | 1.13843 | 1.13750 | 1.00000 |
| cap_holdout | 42 | 0.2248 | 150 | 1.22297 | 1.22297 | 1.00000 |
| cap_holdout | 42 | 0.3747 | 150 | 1.17717 | 1.17717 | 1.00000 |
| cap_holdout | 42 | 0.7494 | 150 | 1.10618 | 1.10618 | 1.00000 |
| cap_holdout | 42 | 1.4988 | 150 | 1.04361 | 1.04361 | 0.99924 |
| cap_holdout | 42 | 2.9976 | 150 | 1.01517 | 1.01517 | 0.99886 |

## Other meshes (reported, not gated)

The bunny's selector and thresholds. The kNN index and the default entrant are that mesh's own training views. The selector has seen no pose of these meshes, and its radius input is outside the range it trained on wherever a mesh's scale differs from the bunny's.

| mesh | split | seed | global best | default entrant | rate selector | rate kNN | rate global best | policy / global best | selector / global best | unmeasured choices |
|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| elongated_diagonal | interleaved | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.12414 | 0 |
| elongated_diagonal | interleaved | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.14974 | 0 |
| elongated_diagonal | interleaved | 42 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.10742 | 0 |
| elongated_diagonal | cap_holdout | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00000 | 0 |
| elongated_diagonal | cap_holdout | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00245 | 0 |
| elongated_diagonal | cap_holdout | 42 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00000 | 0 |
| high_depth_complexity | interleaved | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 2.74490 | 0 |
| high_depth_complexity | interleaved | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 2.97872 | 0 |
| high_depth_complexity | interleaved | 42 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 2.62004 | 0 |
| high_depth_complexity | cap_holdout | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00000 | 0 |
| high_depth_complexity | cap_holdout | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.02754 | 0 |
| high_depth_complexity | cap_holdout | 42 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00000 | 0 |
| curved_torus | interleaved | 1337 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.06790 | 0 |
| curved_torus | interleaved | 7 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.06342 | 0 |
| curved_torus | interleaved | 42 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.07040 | 0 |
| curved_torus | cap_holdout | 1337 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.17311 | 0 |
| curved_torus | cap_holdout | 7 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.17106 | 0 |
| curved_torus | cap_holdout | 42 | `uniform-grid` | `uniform-grid` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.17311 | 0 |
| ellipsoid_cluster | interleaved | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.03929 | 0 |
| ellipsoid_cluster | interleaved | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.04552 | 0 |
| ellipsoid_cluster | interleaved | 42 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.03707 | 0 |
| ellipsoid_cluster | cap_holdout | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00000 | 0 |
| ellipsoid_cluster | cap_holdout | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00095 | 0 |
| ellipsoid_cluster | cap_holdout | 42 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00000 | 0 |


## Pinned imports

- `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`: `bc07c09aa1c724d2f489397cc33a105febe79c06139361b1302cf61ac87bf547`
- `playground/46_per_view_selection_regret_loss/scripts/train_selector.py`: `39b07e21812f3b1ac6d492356163883479dd81d9c1268921dd96b4f371931e65`
- `playground/29_knn_confidence_gate/scripts/fit_gate.py`: `a62fd53b670fc223a751867486c64b91cd180553aa4bfde550ca235cdfaa97cc`
- `tools/training/nosp_struct_schema.py`: `60438a5397e825548e35bdbadd2d17f0cda05c7f449b9199a36ad1b5a6e75c52`
- `tools/training/dataset_preprocessor.py`: `fe55f231b7f8a926474c8538d699dd5cb0fbb9666230116afecabc2f589ab6f0`
- `tools/training/onnx_provenance.py`: `11f699af2323b1e19f5441bb0b12eea45961380bf69e7267ae930e050cb8b56a`
