# 142_selection_regret_vs_single - gate summary (quick run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\142_selection_regret_vs_single\quick\02_select\structures.nospstruct`  
seeds: [1337, 7], splits: ['interleaved', 'cap_holdout'], epochs: 2  
shipped: the `regret` network under the `abstain_local_single` policy  
global best (idea 14's definition, whole sidecar): `tinybvh`  
gate: for every seed x split: pooled shipped-policy cost / pooled cost of the best single structure of the training views, on the held-out views, <= 0.985 on interleaved and <= 1.0 on cap_holdout  
gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 46's original gate is a reported reading and decides nothing.

**Verdict: FAIL - 2/4 seed x split units pass**

**Original gate reading (idea 46's, not the verdict):** FAIL, 2/4 units (for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0).

| split | seed | shipped policy / best single (gated) | limit | gate | regret / global best (original) | regret / CE (original, reported) | original | per-view ceiling / best single | best single / global best | unmeasured regret / CE |
|---|---:|---:|---:|---|---:|---:|---|---:|---:|---:|
| interleaved | 1337 | 0.98127 | 0.985 | pass | 0.98127 | 1.00000 | ok | 0.94792 | 1.00000 | 0 / 0 |
| interleaved | 7 | 0.98127 | 0.985 | pass | 0.98127 | 1.00000 | ok | 0.94792 | 1.00000 | 0 / 0 |
| cap_holdout | 1337 | 1.05410 | 1 | fail | 1.05410 | 1.00000 | no | 0.99889 | 1.00000 | 0 / 0 |
| cap_holdout | 7 | 1.05410 | 1 | fail | 1.05410 | 1.00000 | no | 0.99889 | 1.00000 | 0 / 0 |

Only the first ratio decides, against its split's limit. Both networks run under the same policy, so regret / CE compares the losses; it is reported. The best single is chosen on the training views; the global best reads the whole sidecar.

## Counted beside the gate: walk + decision per view against the best single (no decision)

Walk times use idea 55's recorded ms per composite unit per structure (measured on the bunny). The decision time is the tool's median ns per view. The network lines count the inference only: the angle test of the exact policy is not timed, so they are a lower bound. The baked table is the shipped runtime path and its line is complete. These lines do not decide.

| split | seed | path | arm picked by measurement | decision us per view | walk ratio | counted ratio | decision share |
|---|---:|---|---|---:|---:|---:|---:|
| interleaved | 1337 | network_per_view | `net_t1` | 10.125 | 1.24900 | 1.50713 | 0.1713 |
| interleaved | 1337 | network_batched | `netbatch_t1` | 0.686 | 1.24900 | 1.26649 | 0.0138 |
| interleaved | 1337 | baked_table | `table` | 0.033 | 1.24900 | 1.24985 | 0.0007 |
| interleaved | 7 | network_per_view | `net_t1` | 10.250 | 1.24900 | 1.51032 | 0.1730 |
| interleaved | 7 | network_batched | `netbatch_t1` | 0.581 | 1.24900 | 1.26380 | 0.0117 |
| interleaved | 7 | baked_table | `table` | 0.025 | 1.24900 | 1.24963 | 0.0005 |
| cap_holdout | 1337 | network_per_view | `net_t1` | 10.161 | 1.37078 | 1.65636 | 0.1724 |
| cap_holdout | 1337 | network_batched | `netbatch_t1` | 0.861 | 1.37078 | 1.39498 | 0.0173 |
| cap_holdout | 1337 | baked_table | `table` | 0.028 | 1.37078 | 1.37156 | 0.0006 |
| cap_holdout | 7 | network_per_view | `net_t4` | 10.389 | 1.37078 | 1.66276 | 0.1756 |
| cap_holdout | 7 | network_batched | `netbatch_t1` | 0.878 | 1.37078 | 1.39545 | 0.0177 |
| cap_holdout | 7 | baked_table | `table` | 0.028 | 1.37078 | 1.37156 | 0.0006 |

## Baked table (reported): the shipped policy looked up in O(1)

8 cells per side x 6 bands. Each entry is the shipped policy at the key's centre, from one batched call.

| split | seed | table / best single | table / global best | keys with an answer | share served by the table | share best single | bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.98127 | 0.98127 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| interleaved | 7 | 0.98127 | 0.98127 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| cap_holdout | 1337 | 1.05410 | 1.05410 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| cap_holdout | 7 | 1.05410 | 1.05410 | 2304 of 2304 | 1.000 | 0.000 | 9248 |

## Policies (reported): ratio to the best single / to the global best

| split | seed | network | network_only | abstain_best_single | abstain_local_single |
|---|---:|---|---:|---:|---:|
| interleaved | 1337 | ce | 0.98413 / 0.98413 | 1.00000 / 1.00000 | 0.98127 / 0.98127 |
| interleaved | 1337 | regret | 0.98238 / 0.98238 | 1.00000 / 1.00000 | 0.98127 / 0.98127 |
| interleaved | 7 | ce | 1.00000 / 1.00000 | 1.00000 / 1.00000 | 0.98127 / 0.98127 |
| interleaved | 7 | regret | 1.00000 / 1.00000 | 1.00000 / 1.00000 | 0.98127 / 0.98127 |
| cap_holdout | 1337 | ce | 1.00000 / 1.00000 | 1.00000 / 1.00000 | 1.05410 / 1.05410 |
| cap_holdout | 1337 | regret | 1.00000 / 1.00000 | 1.00000 / 1.00000 | 1.05410 / 1.05410 |
| cap_holdout | 7 | ce | 1.00000 / 1.00000 | 1.00000 / 1.00000 | 1.05410 / 1.05410 |
| cap_holdout | 7 | regret | 1.00000 / 1.00000 | 1.00000 / 1.00000 | 1.05410 / 1.05410 |

## Share of each path under the shipped policy

| split | seed | network | local_single | best_single |
|---|---:|---:|---:|---:|
| interleaved | 1337 | 0.000 | 1.000 | 0.000 |
| interleaved | 7 | 0.000 | 1.000 | 0.000 |
| cap_holdout | 1337 | 0.000 | 1.000 | 0.000 |
| cap_holdout | 7 | 0.000 | 1.000 | 0.000 |

## Folds and the abstain rule

The threshold is a factor x the median spacing of the training directions. No held-out cost enters it.

| split | train views | held-out views | best single (training) | abstain threshold deg | held-out median angle to training deg | held-out share that abstains |
|---|---:|---:|---|---:|---:|---:|
| interleaved | 144 | 36 | `tinybvh` | 0.00 | 37.71 | 1.000 |
| cap_holdout | 162 | 18 | `tinybvh` | 0.00 | 37.66 | 1.000 |

## What this does not say

- The memory and one-time build of keeping every entrant resident are not counted.
- Counted costs flatter the uniform grid: its time per unit is higher (idea 55). Read the walk ratio.
- On cap_holdout the best single of the training views can be a poor structure for the unseen cap, so its limit of 1.0 is a do-no-harm test, not a claim of a gain there.
- Idea 46's original gate is a reading here. It does not decide (owner_decisions item 64).
