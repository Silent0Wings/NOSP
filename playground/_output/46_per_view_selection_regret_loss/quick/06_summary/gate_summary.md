# 46_per_view_selection_regret_loss - gate summary (quick run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\46_per_view_selection_regret_loss\quick\02_select\structures.nospstruct`  
seeds: [1337, 7], splits: ['interleaved', 'cap_holdout'], epochs: 2  
global best (idea 14's definition, whole sidecar): `uniform-grid`  
gate: for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 1/4 seed x split units pass**

| split | seed | regret / global best | regret / CE | CE / global best | oracle / global best | winner accuracy regret / CE | mean relative regret regret / CE | unmeasured choices regret / CE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.99926 | 0.99953 | 0.99973 | 0.96891 | 0.472 / 0.472 | 0.0274 / 0.0316 | 0 / 0 |
| interleaved | 7 | 1.04730 | 1.05980 | 0.98821 | 0.96891 | 0.500 / 0.528 | 0.0494 / 0.0287 | 0 / 0 |
| cap_holdout | 1337 | 1.00000 | 1.00002 | 0.99998 | 0.91094 | 0.167 / 0.222 | 0.0818 / 0.0816 | 0 / 0 |
| cap_holdout | 7 | 0.92880 | 0.93716 | 0.99108 | 0.91094 | 0.556 / 0.222 | 0.0148 / 0.1432 | 0 / 0 |

Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Folds

Pooled measured cost of constant choices on the held-out views. Reported, not gated.

| split | train views | held-out views | best on training views | global best | per-view oracle | each entrant |
|---|---:|---:|---|---:|---:|---|
| interleaved | 144 | 36 | `uniform-grid` | 3462.3 | 3354.6 | `flatbvh-sah` 3626.1, `uniform-grid` 3462.3, `tinybvh` 5120.3, `bvh-index` 4621.7 |
| cap_holdout | 162 | 18 | `uniform-grid` | 3570.7 | 3252.7 | `flatbvh-sah` 3316.5, `uniform-grid` 3570.7, `tinybvh` 4355.0, `bvh-index` 4701.7 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | regret / global best | CE / global best | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 6 | 1.00000 | 1.00000 | 0.97397 |
| interleaved | 1337 | 0.2248 | 6 | 1.00000 | 1.00000 | 0.96170 |
| interleaved | 1337 | 0.3747 | 6 | 1.00000 | 1.00000 | 0.97286 |
| interleaved | 1337 | 0.7494 | 6 | 1.00000 | 1.00518 | 0.97175 |
| interleaved | 1337 | 1.4988 | 6 | 0.97312 | 0.98465 | 0.94063 |
| interleaved | 1337 | 2.9976 | 6 | 0.98383 | 0.98632 | 0.97761 |
| interleaved | 7 | 0.1499 | 6 | 1.10512 | 1.00119 | 0.97397 |
| interleaved | 7 | 0.2248 | 6 | 0.99713 | 0.96221 | 0.96170 |
| interleaved | 7 | 0.3747 | 6 | 1.00668 | 1.00668 | 0.97286 |
| interleaved | 7 | 0.7494 | 6 | 1.00518 | 1.00518 | 0.97175 |
| interleaved | 7 | 1.4988 | 6 | 0.94550 | 0.99602 | 0.94063 |
| interleaved | 7 | 2.9976 | 6 | 0.98010 | 0.98010 | 0.97761 |
| cap_holdout | 1337 | 0.1499 | 3 | 1.00000 | 1.00000 | 0.95069 |
| cap_holdout | 1337 | 0.2248 | 3 | 1.00000 | 1.00000 | 0.85730 |
| cap_holdout | 1337 | 0.3747 | 3 | 1.00000 | 1.00000 | 0.87824 |
| cap_holdout | 1337 | 0.7494 | 3 | 1.00000 | 1.00000 | 0.91935 |
| cap_holdout | 1337 | 1.4988 | 3 | 1.00000 | 1.00000 | 0.96274 |
| cap_holdout | 1337 | 2.9976 | 3 | 1.00000 | 0.99871 | 0.99871 |
| cap_holdout | 7 | 0.1499 | 3 | 0.97284 | 1.00000 | 0.95069 |
| cap_holdout | 7 | 0.2248 | 3 | 0.86878 | 0.95910 | 0.85730 |
| cap_holdout | 7 | 0.3747 | 3 | 0.90261 | 0.92897 | 0.87824 |
| cap_holdout | 7 | 0.7494 | 3 | 0.92229 | 1.23314 | 0.91935 |
| cap_holdout | 7 | 1.4988 | 3 | 0.97985 | 1.23251 | 0.96274 |
| cap_holdout | 7 | 2.9976 | 3 | 0.99871 | 1.00129 | 0.99871 |

## What a selector costs

- Inference: median 19.3 us for one pose on the CPU, ONNX Runtime, over every graph.
- Selector size: 20187 bytes of ONNX.
- Memory and build time of keeping the entrants resident: **not measured**. nosp_structsel records neither, and no number stands in for them (rule 9). Neither is in the composite.
