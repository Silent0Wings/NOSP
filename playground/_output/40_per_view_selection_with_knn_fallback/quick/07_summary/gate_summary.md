# 40_per_view_selection_with_knn_fallback - gate summary (quick run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\40_per_view_selection_with_knn_fallback\quick\02_select\structures.nospstruct`  
seeds: [1337, 7], splits: ['interleaved', 'cap_holdout'], epochs: 2, k: 5  
selector: idea 46's `ce` arm, trained here on the training fold  
global best (idea 14's definition, whole sidecar): `uniform-grid`  
gate: for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.  
Idea 29: idea 29's gate FAILED on 2026-11-03, so its signal is not calibrated; the thresholds here are fitted on entrant costs by this flow.

**Verdict: FAIL - 0/4 seed x split units pass**

Calibration found thresholds for the selector tier on 0/4 units and for the kNN tier on 0/4. An infeasible tier never fires.

| split | seed | policy / global best | policy / selector | selector / global best | oracle / global best | rate selector | rate kNN | rate global best | unmeasured choices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 1.00000 | 1.00065 | 0.99935 | 0.96891 | 0.000 | 0.000 | 1.000 | 0 |
| interleaved | 7 | 1.00000 | 0.95483 | 1.04730 | 0.96891 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 1337 | 1.00000 | 1.00000 | 1.00000 | 0.91094 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 7 | 1.00000 | 0.98948 | 1.01063 | 0.91094 | 0.000 | 0.000 | 1.000 | 0 |

Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Tiers

Pass rate: held-out views in the tier whose choice keeps the retention target. The target is 0.97 on the default entrant's headroom, with a fit precision of 0.97 at confidence 0.95. A flat view is one where that headroom is under 0.005, which includes every view the default entrant wins. The fit's precision bound counts only non-flat views, but the policy also runs on flat ones. The kNN tier is fitted on all calibration views but runs only on those the selector tier rejects. Reported, not gated.

| split | seed | tier | thresholds | calibration precision / CP lower / coverage | held-out views | of which flat | non-flat pass rate | flat pass rate | tier cost | selector-only on those views | oracle on those views |
|---|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | selector | infeasible | 16 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 1337 | knn | infeasible | 16 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 1337 | global_best | always, when no tier above accepts | n/a | 36 | 16 | 0.0000 | 1.0000 | 3462.3 | 3460.1 | 3354.6 |
| interleaved | 7 | selector | infeasible | 16 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 7 | knn | infeasible | 16 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| interleaved | 7 | global_best | always, when no tier above accepts | n/a | 36 | 16 | 0.0000 | 1.0000 | 3462.3 | 3626.1 | 3354.6 |
| cap_holdout | 1337 | selector | infeasible | 30 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 1337 | knn | infeasible | 30 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 1337 | global_best | always, when no tier above accepts | n/a | 18 | 6 | 0.0000 | 1.0000 | 3570.7 | 3570.7 | 3252.7 |
| cap_holdout | 7 | selector | infeasible | 30 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 7 | knn | infeasible | 30 non-flat views | 0 | 0 | n/a | n/a | n/a | n/a | n/a |
| cap_holdout | 7 | global_best | always, when no tier above accepts | n/a | 18 | 6 | 0.0000 | 1.0000 | 3570.7 | 3608.7 | 3252.7 |

## Folds

Pooled measured cost of constant choices on the held-out views. The default entrant is the policy's last tier, picked on the training and calibration views. Reported, not gated.

| split | train views | calibration views | held-out views | default entrant | global best | per-view oracle | each entrant |
|---|---:|---:|---:|---|---:|---:|---|
| interleaved | 108 | 36 | 36 | `uniform-grid` | 3462.3 | 3354.6 | `flatbvh-sah` 3626.1, `uniform-grid` 3462.3, `tinybvh` 5120.3, `bvh-index` 4621.7 |
| cap_holdout | 120 | 42 | 18 | `uniform-grid` | 3570.7 | 3252.7 | `flatbvh-sah` 3316.5, `uniform-grid` 3570.7, `tinybvh` 4355.0, `bvh-index` 4701.7 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | policy / global best | policy / selector | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 6 | 1.00000 | 1.00000 | 0.97397 |
| interleaved | 1337 | 0.2248 | 6 | 1.00000 | 1.00000 | 0.96170 |
| interleaved | 1337 | 0.3747 | 6 | 1.00000 | 1.00000 | 0.97286 |
| interleaved | 1337 | 0.7494 | 6 | 1.00000 | 0.99485 | 0.97175 |
| interleaved | 1337 | 1.4988 | 6 | 1.00000 | 1.03124 | 0.94063 |
| interleaved | 1337 | 2.9976 | 6 | 1.00000 | 1.02030 | 0.97761 |
| interleaved | 7 | 0.1499 | 6 | 1.00000 | 0.90488 | 0.97397 |
| interleaved | 7 | 0.2248 | 6 | 1.00000 | 1.00288 | 0.96170 |
| interleaved | 7 | 0.3747 | 6 | 1.00000 | 0.99337 | 0.97286 |
| interleaved | 7 | 0.7494 | 6 | 1.00000 | 0.99485 | 0.97175 |
| interleaved | 7 | 1.4988 | 6 | 1.00000 | 1.05764 | 0.94063 |
| interleaved | 7 | 2.9976 | 6 | 1.00000 | 1.02030 | 0.97761 |
| cap_holdout | 1337 | 0.1499 | 3 | 1.00000 | 1.00000 | 0.95069 |
| cap_holdout | 1337 | 0.2248 | 3 | 1.00000 | 1.00000 | 0.85730 |
| cap_holdout | 1337 | 0.3747 | 3 | 1.00000 | 1.00000 | 0.87824 |
| cap_holdout | 1337 | 0.7494 | 3 | 1.00000 | 1.00000 | 0.91935 |
| cap_holdout | 1337 | 1.4988 | 3 | 1.00000 | 1.00000 | 0.96274 |
| cap_holdout | 1337 | 2.9976 | 3 | 1.00000 | 1.00000 | 0.99871 |
| cap_holdout | 7 | 0.1499 | 3 | 1.00000 | 1.00000 | 0.95069 |
| cap_holdout | 7 | 0.2248 | 3 | 1.00000 | 1.00000 | 0.85730 |
| cap_holdout | 7 | 0.3747 | 3 | 1.00000 | 1.02107 | 0.87824 |
| cap_holdout | 7 | 0.7494 | 3 | 1.00000 | 0.81094 | 0.91935 |
| cap_holdout | 7 | 1.4988 | 3 | 1.00000 | 0.81135 | 0.96274 |
| cap_holdout | 7 | 2.9976 | 3 | 1.00000 | 0.99871 | 0.99871 |

## Other meshes (reported, not gated)

The bunny's selector and thresholds. The kNN index and the default entrant are that mesh's own training views. The selector has seen no pose of these meshes, and its radius input is outside the range it trained on wherever a mesh's scale differs from the bunny's.

| mesh | split | seed | global best | default entrant | rate selector | rate kNN | rate global best | policy / global best | selector / global best | unmeasured choices |
|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| elongated_diagonal | interleaved | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.20569 | 0 |
| elongated_diagonal | interleaved | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.08783 | 0 |
| elongated_diagonal | cap_holdout | 1337 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.30605 | 0 |
| elongated_diagonal | cap_holdout | 7 | `tinybvh` | `tinybvh` | 0.000 | 0.000 | 1.000 | 1.00000 | 1.00000 | 0 |


## Pinned imports

- `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`: `bc07c09aa1c724d2f489397cc33a105febe79c06139361b1302cf61ac87bf547`
- `playground/46_per_view_selection_regret_loss/scripts/train_selector.py`: `39b07e21812f3b1ac6d492356163883479dd81d9c1268921dd96b4f371931e65`
- `playground/29_knn_confidence_gate/scripts/fit_gate.py`: `a62fd53b670fc223a751867486c64b91cd180553aa4bfde550ca235cdfaa97cc`
- `tools/training/nosp_struct_schema.py`: `fada2af9c297b5420de155f9e8ad2db35fb0566dc9130e73fb8f52aadc38caf0`
- `tools/training/dataset_preprocessor.py`: `1da4ea898bec2118433b2dd09d20f2c0e66bd138a79e3f6fe26dff7de2ef2011`
- `tools/training/onnx_provenance.py`: `11f699af2323b1e19f5441bb0b12eea45961380bf69e7267ae930e050cb8b56a`
