# 141_selection_calibrated_fallback - gate summary (quick run)

gate: for every seed x split: a unit with headroom (per-view oracle cost / global-best cost on its held-out views <= 0.985) needs pooled policy cost / pooled global-best cost <= 0.985 and pooled policy cost / pooled selector-only cost <= 1.002; a unit without headroom needs pooled policy cost / pooled global-best cost <= 1.005 and pooled policy cost / pooled selector-only cost <= 1.0 (do no harm)  
gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 40's original gate is a reported reading and decides nothing.

**Verdict: PASS - 4/4 seed x split units pass**

| split | seed | policy / global best | policy / selector | selector / global best | oracle / global best | policy / best single | share network | share knn | share table | share best_single | unmeasured choices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.95949 | 0.97393 | 0.98517 | 0.94792 | 0.95949 | 0.167 | 0.694 | 0.000 | 0.139 | 0 |
| interleaved | 7 | 0.95966 | 0.95966 | 1.00000 | 0.94792 | 0.95966 | 0.000 | 0.861 | 0.000 | 0.139 | 0 |
| cap_holdout | 1337 | 1.00000 | 0.86581 | 1.15499 | 0.99889 | 1.00000 | 0.000 | 0.000 | 0.000 | 1.000 | 0 |
| cap_holdout | 7 | 1.00000 | 1.00000 | 1.00000 | 0.99889 | 1.00000 | 0.000 | 0.000 | 0.000 | 1.000 | 0 |

The first two ratios decide, each against its unit's own limit (next table but two). The four shares are the paths of the chain on the held-out views and sum to 1. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Inference counted (reported beside the gate, not gated)

(walk + decision) / (best single's walk + the constant's decision), in time. Each view's counted cost is priced at its structure's recorded time per unit (idea 55, bunny); the decision time is measured by `nosp_x141_decision_timing`. `chain` evaluates every tier per view, so its decision time is the sum of the measured network, kNN and table medians (a composed value); `baked` is one measured table lookup.

| split | seed | path | walk ratio | counted ratio | decision us / view | walk us / view | decision share |
|---|---:|---|---:|---:|---:|---:|---:|
| interleaved | 1337 | chain | 1.04042 | **1.30507** | 10.381 | 40.8 | 20.279 % |
| interleaved | 1337 | baked | 1.03623 | **1.03680** | 0.022 | 40.6 | 0.055 % |
| interleaved | 7 | chain | 1.03675 | **1.31696** | 10.994 | 40.7 | 21.283 % |
| interleaved | 7 | baked | 1.03256 | **1.03305** | 0.022 | 40.5 | 0.055 % |
| cap_holdout | 1337 | chain | 1.00000 | **1.31083** | 11.067 | 35.6 | 23.724 % |
| cap_holdout | 1337 | baked | 1.00000 | **1.00062** | 0.028 | 35.6 | 0.078 % |
| cap_holdout | 7 | chain | 1.00000 | **1.30208** | 10.756 | 35.6 | 23.212 % |
| cap_holdout | 7 | baked | 1.00000 | **1.00062** | 0.028 | 35.6 | 0.078 % |

## Decision time (ns per view, median of the rounds)

| split | seed | net 1T | net 4T | net 8T | batched 1T | batched 4T | batched 8T | threads picked (per view / batched) | kNN | table | baked table | constant | chain (composed) | network answers differing from Python |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 9878 | 10025 | 10372 | 578 | 622 | 614 | 1 / 1 | 483 | 19 | 22 | 0 | 10381 | 0 |
| interleaved | 7 | 10619 | 10925 | 10439 | 642 | 689 | 664 | 8 / 1 | 533 | 22 | 22 | 3 | 10994 | 0 |
| cap_holdout | 1337 | 10472 | 10439 | 10783 | 911 | 1111 | 1033 | 4 / 1 | 600 | 28 | 28 | 6 | 11067 | 0 |
| cap_holdout | 7 | 10122 | 10289 | 10189 | 894 | 972 | 961 | 1 / 1 | 611 | 22 | 28 | 6 | 10756 | 0 |

The thread count is picked by the measured median, per unit. Sessions are built once, shapes are fixed, the input and output buffers are allocated once, graph optimisation is ENABLE_ALL.

## The deciding limits per unit

A unit has headroom when oracle / global best <= 0.985 on its held-out views.

| unit | headroom | policy / global best | must be <= | policy / selector | must be <= | unit passes |
|---|---|---:|---:|---:|---:|---|
| interleaved/1337 | yes | 0.95949 | 0.985 | 0.97393 | 1.002 | yes |
| interleaved/7 | yes | 0.95966 | 0.985 | 0.95966 | 1.002 | yes |
| cap_holdout/1337 | no | 1.00000 | 1.005 | 0.86581 | 1 | yes |
| cap_holdout/7 | no | 1.00000 | 1.005 | 1.00000 | 1 | yes |

## Original gate reading (idea 40's, not the verdict)

> for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0

2/4 units would pass idea 40's gate (policy / global best <= 0.985 and policy / selector <= 1 for every unit). Reported only.

| unit | policy / global best | policy / selector | would pass |
|---|---:|---:|---|
| interleaved/1337 | 0.95949 | 0.97393 | yes |
| interleaved/7 | 0.95966 | 0.95966 | yes |
| cap_holdout/1337 | 1.00000 | 0.86581 | no |
| cap_holdout/7 | 1.00000 | 1.00000 | no |

## Calibration and thresholds

One temperature per unit, fitted on the calibration fold. Each tier's threshold is the grid value with the lowest pooled measured cost on the calibration fold; 'never' is always a candidate, so every tier has a threshold (idea 40's precision target left 5 of 6 units with none).

| split | seed | best single | T | NLL (T = 1 -> fitted) | ECE calibration (raw -> T) | ECE held-out (raw -> T) | Brier held-out raw / T / isotonic | thresholds | calibration cost, chain / best single |
|---|---:|---|---:|---|---|---|---|---|---:|
| interleaved | 1337 | `tinybvh` | 0.111 | 1.2831 -> 0.9942 | 0.4603 -> 0.2376 | 0.1782 -> 0.1483 | 0.2756 / 0.2322 / 0.3394 | table never; kNN margin >= 0.2, dist <= 1.5; network gain >= 0.02 | 0.88377 |
| interleaved | 7 | `tinybvh` | 0.260 | 1.2915 -> 1.1777 | 0.2268 -> 0.2132 | 0.2228 -> 0.1625 | 0.2987 / 0.2517 / 0.3415 | table never; kNN margin >= 0.2, dist <= 1.5; network never | 0.88417 |
| cap_holdout | 1337 | `tinybvh` | 0.741 | 1.3540 -> 1.3516 | 0.2423 -> 0.2653 | 0.2579 -> 0.2807 | 0.1204 / 0.1332 / 0.0532 | table never; kNN never; network gain >= 0.002 | 0.99594 |
| cap_holdout | 7 | `tinybvh` | 0.183 | 1.2979 -> 1.1222 | 0.3201 -> 0.2226 | 0.3593 -> 0.5005 | 0.3691 / 0.3452 / 0.3002 | table never; kNN never; network gain >= 0.01 | 0.99515 |

## Baked table (reported, not gated)

The chain evaluated once per key centre at build time and served by one lookup per view.

| split | seed | keys | baked / global best | baked / chain | baked / best single | same pick as the chain | unmeasured choices |
|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 2304 | 0.95934 | 0.99985 | 0.95934 | 0.972 | 0 |
| interleaved | 7 | 2304 | 0.95952 | 0.99985 | 0.95952 | 0.972 | 0 |
| cap_holdout | 1337 | 2304 | 1.00000 | 1.00000 | 1.00000 | 1.000 | 0 |
| cap_holdout | 7 | 2304 | 1.00000 | 1.00000 | 1.00000 | 1.000 | 0 |

## Per shell

| split | seed | shell | held-out views | policy / global best | policy / selector | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0 | 6 | 0.93363 | 0.96745 | 0.91344 |
| interleaved | 1337 | 1 | 6 | 0.97372 | 0.97652 | 0.97372 |
| interleaved | 1337 | 2 | 6 | 0.99522 | 0.98437 | 0.99470 |
| interleaved | 1337 | 3 | 6 | 1.02894 | 0.98509 | 0.99770 |
| interleaved | 1337 | 4 | 6 | 0.99744 | 0.99017 | 0.97421 |
| interleaved | 1337 | 5 | 6 | 0.99873 | 0.99242 | 0.99873 |
| interleaved | 7 | 0 | 6 | 0.93363 | 0.93363 | 0.91344 |
| interleaved | 7 | 1 | 6 | 0.97372 | 0.97372 | 0.97372 |
| interleaved | 7 | 2 | 6 | 0.99522 | 0.99522 | 0.99470 |
| interleaved | 7 | 3 | 6 | 1.02894 | 1.02894 | 0.99770 |
| interleaved | 7 | 4 | 6 | 1.00581 | 1.00581 | 0.97421 |
| interleaved | 7 | 5 | 6 | 1.00000 | 1.00000 | 0.99873 |
| cap_holdout | 1337 | 0 | 3 | 1.00000 | 0.90285 | 1.00000 |
| cap_holdout | 1337 | 1 | 3 | 1.00000 | 0.81685 | 1.00000 |
| cap_holdout | 1337 | 2 | 3 | 1.00000 | 0.81691 | 1.00000 |
| cap_holdout | 1337 | 3 | 3 | 1.00000 | 0.86266 | 1.00000 |
| cap_holdout | 1337 | 4 | 3 | 1.00000 | 1.00796 | 0.94993 |
| cap_holdout | 1337 | 5 | 3 | 1.00000 | 1.00129 | 0.99742 |
| cap_holdout | 7 | 0 | 3 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 1 | 3 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 2 | 3 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 3 | 3 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 4 | 3 | 1.00000 | 1.00000 | 0.94993 |
| cap_holdout | 7 | 5 | 3 | 1.00000 | 1.00000 | 0.99742 |

## What this does not say

- The memory and the one-time build of the four structures are not counted.
- The global best is idea 14's, computed over the whole sidecar; the policy never reads it.
- The counted ratio uses time per unit recorded on the bunny by idea 55, not a new timed walk.
- The chain's accept tests (a few comparisons per view) are not timed; the network, the kNN scan and the table lookup are.

## Pinned files

- `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`: `bc07c09aa1c724d2f489397cc33a105febe79c06139361b1302cf61ac87bf547`
- `playground/46_per_view_selection_regret_loss/scripts/train_selector.py`: `39b07e21812f3b1ac6d492356163883479dd81d9c1268921dd96b4f371931e65`
- `playground/29_knn_confidence_gate/scripts/fit_gate.py`: `a62fd53b670fc223a751867486c64b91cd180553aa4bfde550ca235cdfaa97cc`
- `tools/training/nosp_struct_schema.py`: `60438a5397e825548e35bdbadd2d17f0cda05c7f449b9199a36ad1b5a6e75c52`
- `tools/training/dataset_preprocessor.py`: `fe55f231b7f8a926474c8538d699dd5cb0fbb9666230116afecabc2f589ab6f0`
- `tools/training/onnx_provenance.py`: `11f699af2323b1e19f5441bb0b12eea45961380bf69e7267ae930e050cb8b56a`
- `playground/40_per_view_selection_with_knn_fallback/scripts/run_flow.py`: `9bc7a933c0b10ad91e6aeb04423e9a2b61da6bf78298e3ed5d4c72753beb81ea`
- `playground/40_per_view_selection_with_knn_fallback/scripts/fallback_policy.py`: `17ac2021f7dc3842edaf7008a37f268b54eaa32ce16b993690162ee805a680ff`
- `playground/40_per_view_selection_with_knn_fallback/configs/fallback.json`: `7bfe7caf2a5412b8a05a3b01202a3a5d4c35b0081062bccc4c5276c7b3f32b59`
- `playground/65_structure_bucket_table/scripts/table_core.py`: `6306269539ce0491d8fadb0e6b747bf62f1acd8c7a9112b100377e9cbaa21f92`
- `build-variants/x141/bin/nosp_x141_decision_timing.exe`: `fdda5dd985575fe3f6c96dca0c991e9084f8ca08480ba530085e70fa4cc9fc5c`
