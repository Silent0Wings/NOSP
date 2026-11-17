# 142_selection_regret_vs_single - gate summary (full run)

sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\142_selection_regret_vs_single\full\02_select\structures.nospstruct`  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60  
shipped: the `regret` network under the `abstain_local_single` policy  
global best (idea 14's definition, whole sidecar): `tinybvh`  
gate: for every seed x split: pooled shipped-policy cost / pooled cost of the best single structure of the training views, on the held-out views, <= 0.985 on interleaved and <= 1.0 on cap_holdout  
gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 46's original gate is a reported reading and decides nothing.

**Verdict: PASS - 6/6 seed x split units pass**

**Original gate reading (idea 46's, not the verdict):** FAIL, 3/6 units (for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0).

| split | seed | shipped policy / best single (gated) | limit | gate | regret / global best (original) | regret / CE (original, reported) | original | per-view ceiling / best single | best single / global best | unmeasured regret / CE |
|---|---:|---:|---:|---|---:|---:|---|---:|---:|---:|
| interleaved | 1337 | 0.94379 | 0.985 | pass | 0.94379 | 1.00000 | ok | 0.94294 | 1.00000 | 0 / 0 |
| interleaved | 7 | 0.94379 | 0.985 | pass | 0.94379 | 1.00000 | ok | 0.94294 | 1.00000 | 0 / 0 |
| interleaved | 42 | 0.94379 | 0.985 | pass | 0.94379 | 1.00000 | ok | 0.94294 | 1.00000 | 0 / 0 |
| cap_holdout | 1337 | 0.85921 | 1 | pass | 1.00045 | 1.00000 | no | 0.85879 | 1.16439 | 0 / 0 |
| cap_holdout | 7 | 0.85921 | 1 | pass | 1.00045 | 1.00000 | no | 0.85879 | 1.16439 | 0 / 0 |
| cap_holdout | 42 | 0.85921 | 1 | pass | 1.00045 | 1.00000 | no | 0.85879 | 1.16439 | 0 / 0 |

Only the first ratio decides, against its split's limit. Both networks run under the same policy, so regret / CE compares the losses; it is reported. The best single is chosen on the training views; the global best reads the whole sidecar.

## Counted beside the gate: walk + decision per view against the best single (no decision)

Walk times use idea 55's recorded ms per composite unit per structure (measured on the bunny). The decision time is the tool's median ns per view. The network lines count the inference only: the angle test of the exact policy is not timed, so they are a lower bound. The baked table is the shipped runtime path and its line is complete. These lines do not decide.

| split | seed | path | arm picked by measurement | decision us per view | walk ratio | counted ratio | decision share |
|---|---:|---|---|---:|---:|---:|---:|
| interleaved | 1337 | network_per_view | `net_t1` | 9.979 | 1.16187 | 1.17778 | 0.0135 |
| interleaved | 1337 | network_batched | `netbatch_t1` | 0.281 | 1.16187 | 1.16232 | 0.0004 |
| interleaved | 1337 | baked_table | `table` | 0.023 | 1.17288 | 1.17292 | 0.0000 |
| interleaved | 7 | network_per_view | `net_t1` | 9.908 | 1.16187 | 1.17767 | 0.0134 |
| interleaved | 7 | network_batched | `netbatch_t1` | 0.278 | 1.16187 | 1.16232 | 0.0004 |
| interleaved | 7 | baked_table | `table` | 0.024 | 1.17288 | 1.17292 | 0.0000 |
| interleaved | 42 | network_per_view | `net_t1` | 10.561 | 1.16187 | 1.17871 | 0.0143 |
| interleaved | 42 | network_batched | `netbatch_t1` | 0.279 | 1.16187 | 1.16232 | 0.0004 |
| interleaved | 42 | baked_table | `table` | 0.025 | 1.17288 | 1.17292 | 0.0000 |
| cap_holdout | 1337 | network_per_view | `net_t1` | 9.852 | 0.55103 | 0.56012 | 0.0162 |
| cap_holdout | 1337 | network_batched | `netbatch_t1` | 0.280 | 0.55103 | 0.55128 | 0.0005 |
| cap_holdout | 1337 | baked_table | `table` | 0.023 | 0.55123 | 0.55125 | 0.0000 |
| cap_holdout | 7 | network_per_view | `net_t1` | 9.952 | 0.55103 | 0.56021 | 0.0164 |
| cap_holdout | 7 | network_batched | `netbatch_t1` | 0.285 | 0.55103 | 0.55129 | 0.0005 |
| cap_holdout | 7 | baked_table | `table` | 0.024 | 0.55123 | 0.55125 | 0.0000 |
| cap_holdout | 42 | network_per_view | `net_t1` | 9.946 | 0.55103 | 0.56020 | 0.0164 |
| cap_holdout | 42 | network_batched | `netbatch_t1` | 0.285 | 0.55103 | 0.55129 | 0.0005 |
| cap_holdout | 42 | baked_table | `table` | 0.024 | 0.55123 | 0.55125 | 0.0000 |

## Baked table (reported): the shipped policy looked up in O(1)

8 cells per side x 6 bands. Each entry is the shipped policy at the key's centre, from one batched call.

| split | seed | table / best single | table / global best | keys with an answer | share served by the table | share best single | bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.94403 | 0.94403 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| interleaved | 7 | 0.94403 | 0.94403 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| interleaved | 42 | 0.94403 | 0.94403 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| cap_holdout | 1337 | 0.85936 | 1.00063 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| cap_holdout | 7 | 0.85936 | 1.00063 | 2304 of 2304 | 1.000 | 0.000 | 9248 |
| cap_holdout | 42 | 0.85936 | 1.00063 | 2304 of 2304 | 1.000 | 0.000 | 9248 |

## Policies (reported): ratio to the best single / to the global best

| split | seed | network | network_only | abstain_best_single | abstain_local_single |
|---|---:|---|---:|---:|---:|
| interleaved | 1337 | ce | 0.94374 / 0.94374 | 1.00000 / 1.00000 | 0.94379 / 0.94379 |
| interleaved | 1337 | regret | 0.94514 / 0.94514 | 1.00000 / 1.00000 | 0.94379 / 0.94379 |
| interleaved | 7 | ce | 0.94364 / 0.94364 | 1.00000 / 1.00000 | 0.94379 / 0.94379 |
| interleaved | 7 | regret | 0.94588 / 0.94588 | 1.00000 / 1.00000 | 0.94379 / 0.94379 |
| interleaved | 42 | ce | 0.94374 / 0.94374 | 1.00000 / 1.00000 | 0.94379 / 0.94379 |
| interleaved | 42 | regret | 0.94538 / 0.94538 | 1.00000 / 1.00000 | 0.94379 / 0.94379 |
| cap_holdout | 1337 | ce | 0.85882 / 1.00000 | 1.00000 / 1.16439 | 0.85921 / 1.00045 |
| cap_holdout | 1337 | regret | 0.85882 / 1.00000 | 1.00000 / 1.16439 | 0.85921 / 1.00045 |
| cap_holdout | 7 | ce | 0.85882 / 1.00000 | 1.00000 / 1.16439 | 0.85921 / 1.00045 |
| cap_holdout | 7 | regret | 0.85882 / 1.00000 | 1.00000 / 1.16439 | 0.85921 / 1.00045 |
| cap_holdout | 42 | ce | 0.85882 / 1.00000 | 1.00000 / 1.16439 | 0.85921 / 1.00045 |
| cap_holdout | 42 | regret | 0.85882 / 1.00000 | 1.00000 / 1.16439 | 0.85921 / 1.00045 |

## Share of each path under the shipped policy

| split | seed | network | local_single | best_single |
|---|---:|---:|---:|---:|
| interleaved | 1337 | 0.000 | 1.000 | 0.000 |
| interleaved | 7 | 0.000 | 1.000 | 0.000 |
| interleaved | 42 | 0.000 | 1.000 | 0.000 |
| cap_holdout | 1337 | 0.000 | 1.000 | 0.000 |
| cap_holdout | 7 | 0.000 | 1.000 | 0.000 |
| cap_holdout | 42 | 0.000 | 1.000 | 0.000 |

## Folds and the abstain rule

The threshold is a factor x the median spacing of the training directions. No held-out cost enters it.

| split | train views | held-out views | best single (training) | abstain threshold deg | held-out median angle to training deg | held-out share that abstains |
|---|---:|---:|---|---:|---:|---:|
| interleaved | 4800 | 1200 | `tinybvh` | 0.00 | 6.33 | 1.000 |
| cap_holdout | 5100 | 900 | `uniform-grid` | 0.00 | 16.25 | 1.000 |

## What this does not say

- The memory and one-time build of keeping every entrant resident are not counted.
- Counted costs flatter the uniform grid: its time per unit is higher (idea 55). Read the walk ratio.
- On cap_holdout the best single of the training views can be a poor structure for the unseen cap, so its limit of 1.0 is a do-no-harm test, not a claim of a gain there.
- Idea 46's original gate is a reading here. It does not decide (owner_decisions item 64).
