# 46_per_view_selection_regret_loss - gate summary (full run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\46_per_view_selection_regret_loss\full\02_select\structures.nospstruct`  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60  
global best (idea 14's definition, whole sidecar): `tinybvh`  
gate: for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/6 seed x split units pass**

| split | seed | regret / global best | regret / CE | CE / global best | oracle / global best | winner accuracy regret / CE | mean relative regret regret / CE | unmeasured choices regret / CE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.94514 | 1.00148 | 0.94374 | 0.94294 | 0.874 / 0.885 | 0.0015 / 0.0010 | 0 / 0 |
| interleaved | 7 | 0.94588 | 1.00237 | 0.94364 | 0.94294 | 0.867 / 0.887 | 0.0019 / 0.0010 | 0 / 0 |
| interleaved | 42 | 0.94538 | 1.00173 | 0.94374 | 0.94294 | 0.863 / 0.894 | 0.0017 / 0.0009 | 0 / 0 |
| cap_holdout | 1337 | 1.00000 | 1.00000 | 1.00000 | 0.99997 | 0.939 / 0.939 | 0.0003 / 0.0003 | 0 / 0 |
| cap_holdout | 7 | 1.00000 | 1.00000 | 1.00000 | 0.99997 | 0.939 / 0.939 | 0.0003 / 0.0003 | 0 / 0 |
| cap_holdout | 42 | 1.00000 | 1.00000 | 1.00000 | 0.99997 | 0.939 / 0.939 | 0.0003 / 0.0003 | 0 / 0 |

Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Folds

Pooled measured cost of constant choices on the held-out views. Reported, not gated.

| split | train views | held-out views | best on training views | global best | per-view oracle | each entrant |
|---|---:|---:|---|---:|---:|---|
| interleaved | 4800 | 1200 | `tinybvh` | 54505.8 | 51395.4 | `flatbvh-sah` 57893.3, `uniform-grid` 55030.9, `tinybvh` 54505.8, `bvh-index` 57107.0 |
| cap_holdout | 5100 | 900 | `uniform-grid` | 51562.6 | 51560.9 | `flatbvh-sah` 55192.5, `uniform-grid` 60039.0, `tinybvh` 51562.6, `bvh-index` 54852.9 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | regret / global best | CE / global best | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 200 | 0.91519 | 0.91205 | 0.91096 |
| interleaved | 1337 | 0.2248 | 200 | 0.96553 | 0.96584 | 0.96534 |
| interleaved | 1337 | 0.3747 | 200 | 0.97987 | 0.97987 | 0.97956 |
| interleaved | 1337 | 0.7494 | 200 | 0.98931 | 0.98927 | 0.98829 |
| interleaved | 1337 | 1.4988 | 200 | 0.99526 | 0.99540 | 0.99400 |
| interleaved | 1337 | 2.9976 | 200 | 0.99754 | 0.99755 | 0.99586 |
| interleaved | 7 | 0.1499 | 200 | 0.91661 | 0.91212 | 0.91096 |
| interleaved | 7 | 0.2248 | 200 | 0.96561 | 0.96547 | 0.96534 |
| interleaved | 7 | 0.3747 | 200 | 0.98005 | 0.97975 | 0.97956 |
| interleaved | 7 | 0.7494 | 200 | 0.98959 | 0.98918 | 0.98829 |
| interleaved | 7 | 1.4988 | 200 | 0.99526 | 0.99561 | 0.99400 |
| interleaved | 7 | 2.9976 | 200 | 0.99768 | 0.99762 | 0.99586 |
| interleaved | 42 | 0.1499 | 200 | 0.91564 | 0.91238 | 0.91096 |
| interleaved | 42 | 0.2248 | 200 | 0.96549 | 0.96541 | 0.96534 |
| interleaved | 42 | 0.3747 | 200 | 0.98001 | 0.97986 | 0.97956 |
| interleaved | 42 | 0.7494 | 200 | 0.98938 | 0.98911 | 0.98829 |
| interleaved | 42 | 1.4988 | 200 | 0.99562 | 0.99504 | 0.99400 |
| interleaved | 42 | 2.9976 | 200 | 0.99793 | 0.99762 | 0.99586 |
| cap_holdout | 1337 | 0.1499 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 0.2248 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 0.3747 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 0.7494 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 1.4988 | 150 | 1.00000 | 1.00000 | 0.99924 |
| cap_holdout | 1337 | 2.9976 | 150 | 1.00000 | 1.00000 | 0.99886 |
| cap_holdout | 7 | 0.1499 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 0.2248 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 0.3747 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 0.7494 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 1.4988 | 150 | 1.00000 | 1.00000 | 0.99924 |
| cap_holdout | 7 | 2.9976 | 150 | 1.00000 | 1.00000 | 0.99886 |
| cap_holdout | 42 | 0.1499 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 0.2248 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 0.3747 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 0.7494 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 1.4988 | 150 | 1.00000 | 1.00000 | 0.99924 |
| cap_holdout | 42 | 2.9976 | 150 | 1.00000 | 1.00000 | 0.99886 |

## What a selector costs

- Inference: median 19.0 us for one pose on the CPU, ONNX Runtime, over every graph.
- Selector size: 20187 bytes of ONNX.
- Memory and build time of keeping the entrants resident: **not measured**. nosp_structsel records neither, and no number stands in for them (rule 9). Neither is in the composite.
