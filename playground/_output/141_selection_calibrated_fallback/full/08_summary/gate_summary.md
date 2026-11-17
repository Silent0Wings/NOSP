# 141_selection_calibrated_fallback - gate summary (full run)

gate: for every seed x split: a unit with headroom (per-view oracle cost / global-best cost on its held-out views <= 0.985) needs pooled policy cost / pooled global-best cost <= 0.985 and pooled policy cost / pooled selector-only cost <= 1.002; a unit without headroom needs pooled policy cost / pooled global-best cost <= 1.005 and pooled policy cost / pooled selector-only cost <= 1.0 (do no harm)  
gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 40's original gate is a reported reading and decides nothing.

**Verdict: FAIL - 4/6 seed x split units pass**

| split | seed | policy / global best | policy / selector | selector / global best | oracle / global best | policy / best single | share network | share knn | share table | share best_single | unmeasured choices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.94350 | 0.99994 | 0.94356 | 0.94294 | 0.94350 | 0.006 | 0.970 | 0.024 | 0.000 | 0 |
| interleaved | 7 | 0.94350 | 0.99985 | 0.94364 | 0.94294 | 0.94350 | 0.007 | 0.968 | 0.024 | 0.000 | 0 |
| interleaved | 42 | 0.94348 | 0.99933 | 0.94411 | 0.94294 | 0.94348 | 0.003 | 0.973 | 0.024 | 0.000 | 0 |
| cap_holdout | 1337 | 1.00684 | 1.00000 | 1.00684 | 0.99997 | 0.86469 | 1.000 | 0.000 | 0.000 | 0.000 | 0 |
| cap_holdout | 7 | 1.00471 | 1.00050 | 1.00421 | 0.99997 | 0.86287 | 0.200 | 0.793 | 0.000 | 0.007 | 0 |
| cap_holdout | 42 | 1.00040 | 1.00000 | 1.00040 | 0.99997 | 0.85916 | 1.000 | 0.000 | 0.000 | 0.000 | 0 |

The first two ratios decide, each against its unit's own limit (next table but two). The four shares are the paths of the chain on the held-out views and sum to 1. A choice with no measured cost makes its pooled cost NaN, and that unit fails.

## Inference counted (reported beside the gate, not gated)

(walk + decision) / (best single's walk + the constant's decision), in time. Each view's counted cost is priced at its structure's recorded time per unit (idea 55, bunny); the decision time is measured by `nosp_x141_decision_timing`. `chain` evaluates every tier per view, so its decision time is the sum of the measured network, kNN and table medians (a composed value); `baked` is one measured table lookup.

| split | seed | path | walk ratio | counted ratio | decision us / view | walk us / view | decision share |
|---|---:|---|---:|---:|---:|---:|---:|
| interleaved | 1337 | chain | 1.15745 | **1.18961** | 20.177 | 726.1 | 2.704 % |
| interleaved | 1337 | baked | 1.17042 | **1.17046** | 0.022 | 734.2 | 0.003 % |
| interleaved | 7 | chain | 1.15777 | **1.19010** | 20.278 | 726.3 | 2.716 % |
| interleaved | 7 | baked | 1.17122 | **1.17125** | 0.022 | 734.7 | 0.003 % |
| interleaved | 42 | chain | 1.15621 | **1.18862** | 20.331 | 725.3 | 2.727 % |
| interleaved | 42 | baked | 1.16661 | **1.16664** | 0.022 | 731.8 | 0.003 % |
| cap_holdout | 1337 | chain | 0.56847 | **0.58927** | 22.548 | 616.2 | 3.530 % |
| cap_holdout | 1337 | baked | 0.56699 | **0.56701** | 0.022 | 614.6 | 0.004 % |
| cap_holdout | 7 | chain | 0.56275 | **0.58357** | 22.569 | 610.0 | 3.568 % |
| cap_holdout | 7 | baked | 0.56610 | **0.56612** | 0.022 | 613.6 | 0.004 % |
| cap_holdout | 42 | chain | 0.54891 | **0.57016** | 23.038 | 595.0 | 3.728 % |
| cap_holdout | 42 | baked | 0.54748 | **0.54750** | 0.022 | 593.4 | 0.004 % |

## Decision time (ns per view, median of the rounds)

| split | seed | net 1T | net 4T | net 8T | batched 1T | batched 4T | batched 8T | threads picked (per view / batched) | kNN | table | baked table | constant | chain (composed) | network answers differing from Python |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 9992 | 10249 | 10192 | 306 | 310 | 322 | 1 / 1 | 10166 | 20 | 22 | 1 | 20177 | 0 |
| interleaved | 7 | 10189 | 10347 | 10152 | 308 | 17194 | 13379 | 8 / 1 | 10106 | 20 | 22 | 1 | 20278 | 0 |
| interleaved | 42 | 10068 | 10404 | 10294 | 310 | 355 | 324 | 1 / 1 | 10244 | 20 | 22 | 1 | 20331 | 0 |
| cap_holdout | 1337 | 9987 | 10251 | 10211 | 317 | 36152 | 72879 | 1 / 1 | 12541 | 20 | 22 | 1 | 22548 | 0 |
| cap_holdout | 7 | 9916 | 10295 | 10229 | 314 | 36370 | 36135 | 1 / 1 | 12633 | 20 | 22 | 1 | 22569 | 0 |
| cap_holdout | 42 | 10240 | 10512 | 10569 | 324 | 35988 | 35843 | 1 / 1 | 12778 | 21 | 22 | 1 | 23038 | 0 |

The thread count is picked by the measured median, per unit. Sessions are built once, shapes are fixed, the input and output buffers are allocated once, graph optimisation is ENABLE_ALL.

## The deciding limits per unit

A unit has headroom when oracle / global best <= 0.985 on its held-out views.

| unit | headroom | policy / global best | must be <= | policy / selector | must be <= | unit passes |
|---|---|---:|---:|---:|---:|---|
| interleaved/1337 | yes | 0.94350 | 0.985 | 0.99994 | 1.002 | yes |
| interleaved/7 | yes | 0.94350 | 0.985 | 0.99985 | 1.002 | yes |
| interleaved/42 | yes | 0.94348 | 0.985 | 0.99933 | 1.002 | yes |
| cap_holdout/1337 | no | 1.00684 | 1.005 | 1.00000 | 1 | no |
| cap_holdout/7 | no | 1.00471 | 1.005 | 1.00050 | 1 | no |
| cap_holdout/42 | no | 1.00040 | 1.005 | 1.00000 | 1 | yes |

## Original gate reading (idea 40's, not the verdict)

> for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0

3/6 units would pass idea 40's gate (policy / global best <= 0.985 and policy / selector <= 1 for every unit). Reported only.

| unit | policy / global best | policy / selector | would pass |
|---|---:|---:|---|
| interleaved/1337 | 0.94350 | 0.99994 | yes |
| interleaved/7 | 0.94350 | 0.99985 | yes |
| interleaved/42 | 0.94348 | 0.99933 | yes |
| cap_holdout/1337 | 1.00684 | 1.00000 | no |
| cap_holdout/7 | 1.00471 | 1.00050 | no |
| cap_holdout/42 | 1.00040 | 1.00000 | no |

## Calibration and thresholds

One temperature per unit, fitted on the calibration fold. Each tier's threshold is the grid value with the lowest pooled measured cost on the calibration fold; 'never' is always a candidate, so every tier has a threshold (idea 40's precision target left 5 of 6 units with none).

| split | seed | best single | T | NLL (T = 1 -> fitted) | ECE calibration (raw -> T) | ECE held-out (raw -> T) | Brier held-out raw / T / isotonic | thresholds | calibration cost, chain / best single |
|---|---:|---|---:|---|---|---|---|---|---:|
| interleaved | 1337 | `tinybvh` | 1.000 | 0.3295 -> 0.3295 | 0.0188 -> 0.0188 | 0.0088 -> 0.0088 | 0.0807 / 0.0807 / 0.0805 | table >= 3 views; kNN margin >= 0.2, dist <= 1.5; network gain >= 0.05 | 0.94311 |
| interleaved | 7 | `tinybvh` | 1.051 | 0.3316 -> 0.3311 | 0.0120 -> 0.0083 | 0.0218 -> 0.0138 | 0.0803 / 0.0805 / 0.0808 | table >= 3 views; kNN margin >= 0.2, dist <= 1.5; network gain >= 0.05 | 0.94320 |
| interleaved | 42 | `tinybvh` | 1.105 | 0.3394 -> 0.3375 | 0.0212 -> 0.0189 | 0.0200 -> 0.0164 | 0.0837 / 0.0837 / 0.0842 | table >= 3 views; kNN margin >= 0.2, dist <= 1.5; network gain >= 0.05 | 0.94315 |
| cap_holdout | 1337 | `uniform-grid` | 1.221 | 0.3672 -> 0.3596 | 0.0432 -> 0.0248 | 0.0314 -> 0.0200 | 0.0659 / 0.0655 / 0.0676 | table >= 2 views; kNN margin >= 0.2, dist <= any; network gain >= -0.02 | 0.88394 |
| cap_holdout | 7 | `uniform-grid` | 1.105 | 0.3649 -> 0.3629 | 0.0374 -> 0.0285 | 0.0280 -> 0.0241 | 0.0605 / 0.0605 / 0.0616 | table >= 2 views; kNN margin >= 0.2, dist <= any; network gain >= 0.002 | 0.88150 |
| cap_holdout | 42 | `uniform-grid` | 1.284 | 0.3856 -> 0.3704 | 0.0422 -> 0.0152 | 0.0441 -> 0.0404 | 0.0584 / 0.0580 / 0.0586 | table >= 2 views; kNN margin >= 0.2, dist <= any; network gain >= -0.02 | 0.88222 |

## Baked table (reported, not gated)

The chain evaluated once per key centre at build time and served by one lookup per view.

| split | seed | keys | baked / global best | baked / chain | baked / best single | same pick as the chain | unmeasured choices |
|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 2304 | 0.94387 | 1.00039 | 0.94387 | 0.947 | 0 |
| interleaved | 7 | 2304 | 0.94384 | 1.00037 | 0.94384 | 0.950 | 0 |
| interleaved | 42 | 2304 | 0.94385 | 1.00039 | 0.94385 | 0.947 | 0 |
| cap_holdout | 1337 | 2304 | 1.00630 | 0.99946 | 0.86422 | 0.997 | 0 |
| cap_holdout | 7 | 2304 | 1.00613 | 1.00141 | 0.86409 | 0.991 | 0 |
| cap_holdout | 42 | 2304 | 1.00000 | 0.99960 | 0.85882 | 0.999 | 0 |

## Per shell

| split | seed | shell | held-out views | policy / global best | policy / selector | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0 | 200 | 0.91149 | 0.99989 | 0.91096 |
| interleaved | 1337 | 1 | 200 | 0.96583 | 0.99999 | 0.96534 |
| interleaved | 1337 | 2 | 200 | 0.98008 | 1.00002 | 0.97956 |
| interleaved | 1337 | 3 | 200 | 0.98911 | 0.99978 | 0.98829 |
| interleaved | 1337 | 4 | 200 | 0.99549 | 1.00001 | 0.99400 |
| interleaved | 1337 | 5 | 200 | 0.99758 | 0.99987 | 0.99586 |
| interleaved | 7 | 0 | 200 | 0.91149 | 0.99970 | 0.91096 |
| interleaved | 7 | 1 | 200 | 0.96583 | 0.99991 | 0.96534 |
| interleaved | 7 | 2 | 200 | 0.98008 | 1.00029 | 0.97956 |
| interleaved | 7 | 3 | 200 | 0.98918 | 0.99984 | 0.98829 |
| interleaved | 7 | 4 | 200 | 0.99540 | 0.99995 | 0.99400 |
| interleaved | 7 | 5 | 200 | 0.99761 | 0.99944 | 0.99586 |
| interleaved | 42 | 0 | 200 | 0.91149 | 0.99894 | 0.91096 |
| interleaved | 42 | 1 | 200 | 0.96577 | 0.99949 | 0.96534 |
| interleaved | 42 | 2 | 200 | 0.98008 | 0.99995 | 0.97956 |
| interleaved | 42 | 3 | 200 | 0.98919 | 0.99985 | 0.98829 |
| interleaved | 42 | 4 | 200 | 0.99557 | 1.00036 | 0.99400 |
| interleaved | 42 | 5 | 200 | 0.99758 | 0.99982 | 0.99586 |
| cap_holdout | 1337 | 0 | 150 | 1.01378 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 1 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 2 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 3 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 1337 | 4 | 150 | 1.00000 | 1.00000 | 0.99924 |
| cap_holdout | 1337 | 5 | 150 | 1.00000 | 1.00000 | 0.99886 |
| cap_holdout | 7 | 0 | 150 | 1.00947 | 1.00099 | 1.00000 |
| cap_holdout | 7 | 1 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 2 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 3 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 7 | 4 | 150 | 1.00000 | 1.00000 | 0.99924 |
| cap_holdout | 7 | 5 | 150 | 1.00070 | 1.00036 | 0.99886 |
| cap_holdout | 42 | 0 | 150 | 1.00081 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 1 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 2 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 3 | 150 | 1.00000 | 1.00000 | 1.00000 |
| cap_holdout | 42 | 4 | 150 | 1.00000 | 1.00000 | 0.99924 |
| cap_holdout | 42 | 5 | 150 | 1.00000 | 1.00000 | 0.99886 |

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
