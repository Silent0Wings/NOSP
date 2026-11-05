# 46_per_view_selection_regret_loss - gate summary (full run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\46_per_view_selection_regret_loss\full\02_select\structures.nospstruct`  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60  
global best (idea 14's definition, whole sidecar): `uniform-grid`  
gate: for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/6 seed x split units pass**

| split | seed | regret / global best | regret / CE | CE / global best | oracle / global best | winner accuracy regret / CE | mean relative regret regret / CE | unmeasured choices regret / CE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.96606 | 1.00892 | 0.95752 | 0.95648 | 0.714 / 0.882 | 0.0078 / 0.0011 | 0 / 0 |
| interleaved | 7 | 0.96603 | 1.00860 | 0.95779 | 0.95648 | 0.717 / 0.882 | 0.0077 / 0.0011 | 0 / 0 |
| interleaved | 42 | 0.96606 | 1.00840 | 0.95801 | 0.95648 | 0.713 / 0.872 | 0.0078 / 0.0013 | 0 / 0 |
| cap_holdout | 1337 | 0.91916 | 1.00541 | 0.91422 | 0.90736 | 0.602 / 0.761 | 0.0116 / 0.0058 | 0 / 0 |
| cap_holdout | 7 | 0.91910 | 1.00626 | 0.91339 | 0.90736 | 0.603 / 0.742 | 0.0116 / 0.0058 | 0 / 0 |
| cap_holdout | 42 | 0.91901 | 1.00651 | 0.91307 | 0.90736 | 0.607 / 0.764 | 0.0115 / 0.0050 | 0 / 0 |

Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Folds

Pooled measured cost of constant choices on the held-out views. Reported, not gated.

| split | train views | held-out views | best on training views | global best | per-view oracle | each entrant |
|---|---:|---:|---|---:|---:|---|
| interleaved | 4800 | 1200 | `uniform-grid` | 55030.9 | 52635.8 | `flatbvh-sah` 57893.3, `uniform-grid` 55030.9, `tinybvh` 69726.6, `bvh-index` 82835.7 |
| cap_holdout | 5100 | 900 | `uniform-grid` | 60039.0 | 54477.3 | `flatbvh-sah` 55192.5, `uniform-grid` 60039.0, `tinybvh` 71296.8, `bvh-index` 77397.5 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | regret / global best | CE / global best | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 200 | 0.97401 | 0.96516 | 0.96366 |
| interleaved | 1337 | 0.2248 | 200 | 0.95119 | 0.94212 | 0.94142 |
| interleaved | 1337 | 0.3747 | 200 | 0.96551 | 0.95726 | 0.95697 |
| interleaved | 1337 | 0.7494 | 200 | 0.98132 | 0.97555 | 0.97497 |
| interleaved | 1337 | 1.4988 | 200 | 0.99306 | 0.98986 | 0.98808 |
| interleaved | 1337 | 2.9976 | 200 | 0.99774 | 0.99497 | 0.99302 |
| interleaved | 7 | 0.1499 | 200 | 0.97423 | 0.96603 | 0.96366 |
| interleaved | 7 | 0.2248 | 200 | 0.95084 | 0.94173 | 0.94142 |
| interleaved | 7 | 0.3747 | 200 | 0.96547 | 0.95742 | 0.95697 |
| interleaved | 7 | 0.7494 | 200 | 0.98134 | 0.97533 | 0.97497 |
| interleaved | 7 | 1.4988 | 200 | 0.99305 | 0.98987 | 0.98808 |
| interleaved | 7 | 2.9976 | 200 | 0.99772 | 0.99470 | 0.99302 |
| interleaved | 42 | 0.1499 | 200 | 0.97395 | 0.96629 | 0.96366 |
| interleaved | 42 | 0.2248 | 200 | 0.95124 | 0.94199 | 0.94142 |
| interleaved | 42 | 0.3747 | 200 | 0.96550 | 0.95727 | 0.95697 |
| interleaved | 42 | 0.7494 | 200 | 0.98148 | 0.97590 | 0.97497 |
| interleaved | 42 | 1.4988 | 200 | 0.99313 | 0.98995 | 0.98808 |
| interleaved | 42 | 2.9976 | 200 | 0.99784 | 0.99486 | 0.99302 |
| cap_holdout | 1337 | 0.1499 | 150 | 0.94461 | 0.94177 | 0.93169 |
| cap_holdout | 1337 | 0.2248 | 150 | 0.87598 | 0.86959 | 0.86618 |
| cap_holdout | 1337 | 0.3747 | 150 | 0.90728 | 0.89812 | 0.89368 |
| cap_holdout | 1337 | 0.7494 | 150 | 0.95012 | 0.94227 | 0.93702 |
| cap_holdout | 1337 | 1.4988 | 150 | 0.97944 | 0.97611 | 0.97207 |
| cap_holdout | 1337 | 2.9976 | 150 | 0.99542 | 0.99312 | 0.98944 |
| cap_holdout | 7 | 0.1499 | 150 | 0.94448 | 0.94035 | 0.93169 |
| cap_holdout | 7 | 0.2248 | 150 | 0.87598 | 0.86879 | 0.86618 |
| cap_holdout | 7 | 0.3747 | 150 | 0.90728 | 0.89871 | 0.89368 |
| cap_holdout | 7 | 0.7494 | 150 | 0.95012 | 0.94309 | 0.93702 |
| cap_holdout | 7 | 1.4988 | 150 | 0.97942 | 0.97667 | 0.97207 |
| cap_holdout | 7 | 2.9976 | 150 | 0.99543 | 0.99367 | 0.98944 |
| cap_holdout | 42 | 0.1499 | 150 | 0.94430 | 0.94061 | 0.93169 |
| cap_holdout | 42 | 0.2248 | 150 | 0.87598 | 0.86822 | 0.86618 |
| cap_holdout | 42 | 0.3747 | 150 | 0.90728 | 0.89717 | 0.89368 |
| cap_holdout | 42 | 0.7494 | 150 | 0.94993 | 0.94130 | 0.93702 |
| cap_holdout | 42 | 1.4988 | 150 | 0.97926 | 0.97647 | 0.97207 |
| cap_holdout | 42 | 2.9976 | 150 | 0.99547 | 0.99357 | 0.98944 |

## What a selector costs

- Inference: median 15.5 us for one pose on the CPU, ONNX Runtime, over every graph.
- Selector size: 20187 bytes of ONNX.
- Memory and build time of keeping the entrants resident: **not measured**. nosp_structsel records neither, and no number stands in for them (rule 9). Neither is in the composite.
