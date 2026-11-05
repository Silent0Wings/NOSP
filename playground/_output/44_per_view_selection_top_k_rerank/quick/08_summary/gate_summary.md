# 44_per_view_selection_top_k_rerank - gate summary (quick run)

full-ray sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\44_per_view_selection_top_k_rerank\quick\02_select\structures.nospstruct` (32 x 32 rays)  
low-ray sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\44_per_view_selection_top_k_rerank\quick\03_estimate\structures.nospstruct` (16 x 16 rays)  
seeds: [1337, 7], splits: ['interleaved', 'cap_holdout'], epochs: 2  
selector: idea 46's `ce` arm, trained here on the training fold  
global best (idea 14's definition, whole sidecar): `uniform-grid`  
gate: for every seed x split: pooled net rerank cost (estimate rays charged) / pooled global-best cost on the held-out views <= 0.985, and pooled net rerank cost / pooled top-1 selector cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.  
Estimate: the estimate is 16 x 16 rays, not the plan's 8 x 8: GenerateRayGrid clamps to 16, so nosp_structsel --rays 8 traces 256 rays and its header's 64 is wrong.  
Pre-check: pre-check reading (implementer's choice): the best declared arm, each charged only on the views it fires on; charging every view would rule out the margin-gated arms the plan exists to try, so that figure is reported, not used. See `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\44_per_view_selection_top_k_rerank\quick\06_precheck\precheck.md`.  
No-rerank units: a unit that reranked no held-out view has measured no rerank, so its net_ratio_vs_top1 is NaN and it fails, rather than passing at exactly 1.0. This run: ['interleaved/7', 'cap_holdout/1337', 'cap_holdout/7'].

**Verdict: FAIL - 0/4 seed x split units pass**

| split | seed | tuned arm | net / global best | net / top-1 | before the charge / top-1 | top-1 / global best | oracle / global best | charged oracle / global best | rerank rate | charge / top-1 | choices changed | estimate picked the cheapest candidate | unmeasured choices / charges |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | k=2, lowest 1% margins | 1.07157 | 1.07157 | 1.00124 | 1.00000 | 0.97275 | 1.07019 | 0.306 | 0.0703 | 4 | 5/11 | 0 / 0 |
| interleaved | 7 | k=2, lowest 1% margins | 1.05378 | 1.00000 | 1.00000 | 1.05378 | 0.97275 | 1.05378 | 0.000 | 0.0000 | 0 | 0/0 | 0 / 0 |
| cap_holdout | 1337 | k=2, lowest 1% margins | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 0.91349 | 1.00000 | 0.000 | 0.0000 | 0 | 0/0 | 0 / 0 |
| cap_holdout | 7 | k=2, lowest 1% margins | 1.00691 | 1.00000 | 1.00000 | 1.00691 | 0.91349 | 1.00691 | 0.000 | 0.0000 | 0 | 0/0 | 0 / 0 |

Only the first two ratios decide. A view with no measured cost or charge makes its pooled cost NaN, and that unit fails.

## Every arm on the held-out views, mean over seeds (reported, not gated)

Tuning read the calibration fold only, so this table cannot change the tuned arm. A fraction was turned into a threshold on the calibration fold, so the held-out rate differs from it. `1 view in N` thins the charge and the gain alike: the orbit has no frame order, and a rerank carries over to no other view.

| split | arm | net / global best | net / top-1 | before the charge / top-1 | rerank rate |
|---|---|---:|---:|---:|---:|
| interleaved | k=2, lowest 1% margins | 1.06267 | 1.03578 | 1.00062 | 0.153 |
| interleaved | k=2, lowest 5% margins | 1.06267 | 1.03578 | 1.00062 | 0.153 |
| interleaved | k=2, lowest 10% margins | 1.07989 | 1.05297 | 1.00043 | 0.208 |
| interleaved | k=2, lowest 20% margins | 1.11500 | 1.08805 | 1.00043 | 0.278 |
| interleaved | k=2, lowest 35% margins | 1.19130 | 1.16428 | 0.98282 | 0.403 |
| interleaved | k=2, lowest 50% margins | 1.23473 | 1.20650 | 0.98236 | 0.486 |
| interleaved | k=2, lowest 75% margins | 1.29779 | 1.26816 | 0.97176 | 0.639 |
| interleaved | k=2, lowest 100% margins | 1.55808 | 1.51994 | 0.96431 | 1.000 |
| interleaved | k=2, 1 view in 2 | 1.28313 | 1.25128 | 0.96991 | 0.500 |
| interleaved | k=2, 1 view in 4 | 1.16203 | 1.13264 | 0.97991 | 0.250 |
| interleaved | k=2, 1 view in 8 | 1.10144 | 1.07341 | 0.98248 | 0.139 |
| interleaved | k=2, 1 view in 16 | 1.06624 | 1.03903 | 0.98255 | 0.083 |
| interleaved | k=3, lowest 1% margins | 1.07383 | 1.04694 | 0.99604 | 0.153 |
| interleaved | k=3, lowest 5% margins | 1.07383 | 1.04694 | 0.99604 | 0.153 |
| interleaved | k=3, lowest 10% margins | 1.10052 | 1.07358 | 0.99713 | 0.208 |
| interleaved | k=3, lowest 20% margins | 1.14991 | 1.12291 | 0.99649 | 0.278 |
| interleaved | k=3, lowest 35% margins | 1.27662 | 1.24853 | 0.97750 | 0.403 |
| interleaved | k=3, lowest 50% margins | 1.34804 | 1.31773 | 0.97700 | 0.486 |
| interleaved | k=3, lowest 75% margins | 1.45638 | 1.42314 | 0.96633 | 0.639 |
| interleaved | k=3, lowest 100% margins | 1.86079 | 1.81330 | 0.95196 | 1.000 |
| interleaved | k=3, 1 view in 2 | 1.44314 | 1.40634 | 0.96538 | 0.500 |
| interleaved | k=3, 1 view in 4 | 1.25159 | 1.21948 | 0.97896 | 0.250 |
| interleaved | k=3, 1 view in 8 | 1.15680 | 1.12704 | 0.98166 | 0.139 |
| interleaved | k=3, 1 view in 16 | 1.10260 | 1.07423 | 0.98177 | 0.083 |
| cap_holdout | k=2, lowest 1% margins | 1.00345 | 1.00000 | 1.00000 | 0.000 |
| cap_holdout | k=2, lowest 5% margins | 1.00345 | 1.00000 | 1.00000 | 0.000 |
| cap_holdout | k=2, lowest 10% margins | 1.02616 | 1.02266 | 0.99816 | 0.083 |
| cap_holdout | k=2, lowest 20% margins | 1.03211 | 1.02858 | 0.99816 | 0.139 |
| cap_holdout | k=2, lowest 35% margins | 1.09998 | 1.09624 | 0.98560 | 0.306 |
| cap_holdout | k=2, lowest 50% margins | 1.23066 | 1.22680 | 0.96622 | 0.528 |
| cap_holdout | k=2, lowest 75% margins | 1.41454 | 1.40999 | 0.93971 | 0.778 |
| cap_holdout | k=2, lowest 100% margins | 1.46214 | 1.45728 | 0.93928 | 1.000 |
| cap_holdout | k=2, 1 view in 2 | 1.25288 | 1.24866 | 0.96973 | 0.500 |
| cap_holdout | k=2, 1 view in 4 | 1.16085 | 1.15693 | 0.98731 | 0.278 |
| cap_holdout | k=2, 1 view in 8 | 1.11008 | 1.10629 | 0.99429 | 0.167 |
| cap_holdout | k=2, 1 view in 16 | 1.09596 | 1.09222 | 1.00000 | 0.111 |
| cap_holdout | k=3, lowest 1% margins | 1.00345 | 1.00000 | 1.00000 | 0.000 |
| cap_holdout | k=3, lowest 5% margins | 1.00345 | 1.00000 | 1.00000 | 0.000 |
| cap_holdout | k=3, lowest 10% margins | 1.03669 | 1.03314 | 0.99615 | 0.083 |
| cap_holdout | k=3, lowest 20% margins | 1.04480 | 1.04121 | 0.99599 | 0.139 |
| cap_holdout | k=3, lowest 35% margins | 1.14548 | 1.14154 | 0.97630 | 0.306 |
| cap_holdout | k=3, lowest 50% margins | 1.32361 | 1.31949 | 0.94254 | 0.528 |
| cap_holdout | k=3, lowest 75% margins | 1.61721 | 1.61193 | 0.91199 | 0.778 |
| cap_holdout | k=3, lowest 100% margins | 1.70026 | 1.69443 | 0.91146 | 1.000 |
| cap_holdout | k=3, 1 view in 2 | 1.38369 | 1.37894 | 0.95625 | 0.500 |
| cap_holdout | k=3, 1 view in 4 | 1.24476 | 1.24049 | 0.98018 | 0.278 |
| cap_holdout | k=3, 1 view in 8 | 1.17054 | 1.16652 | 0.99329 | 0.167 |
| cap_holdout | k=3, 1 view in 16 | 1.14849 | 1.14454 | 1.00000 | 0.111 |

## Folds

Pooled measured cost of constant choices on the held-out views. Reported, not gated.

| split | train views | calibration views | held-out views | global best | per-view oracle | each entrant |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 108 | 36 | 36 | 13812.3 | 13435.9 | `flatbvh-sah` 14540.9, `uniform-grid` 13812.3, `tinybvh` 20447.8, `bvh-index` 18456.3 |
| cap_holdout | 120 | 42 | 18 | 14309.1 | 13071.3 | `flatbvh-sah` 13382.9, `uniform-grid` 14309.1, `tinybvh` 17553.4, `bvh-index` 18885.3 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | reranked | net / global best | net / top-1 | top-1 / global best | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 6 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.97809 |
| interleaved | 1337 | 0.2248 | 6 | 1 | 1.09863 | 1.09863 | 1.00000 | 0.96387 |
| interleaved | 1337 | 0.3747 | 6 | 2 | 1.17482 | 1.17482 | 1.00000 | 0.97179 |
| interleaved | 1337 | 0.7494 | 6 | 2 | 1.17700 | 1.17700 | 1.00000 | 0.98368 |
| interleaved | 1337 | 1.4988 | 6 | 3 | 1.30028 | 1.30028 | 1.00000 | 0.98361 |
| interleaved | 1337 | 2.9976 | 6 | 3 | 1.23491 | 1.23491 | 1.00000 | 0.97890 |
| interleaved | 7 | 0.1499 | 6 | 0 | 1.11113 | 1.00000 | 1.11113 | 0.97809 |
| interleaved | 7 | 0.2248 | 6 | 0 | 1.00465 | 1.00000 | 1.00465 | 0.96387 |
| interleaved | 7 | 0.3747 | 6 | 0 | 0.99533 | 1.00000 | 0.99533 | 0.97179 |
| interleaved | 7 | 0.7494 | 6 | 0 | 1.02369 | 1.00000 | 1.02369 | 0.98368 |
| interleaved | 7 | 1.4988 | 6 | 0 | 1.03740 | 1.00000 | 1.03740 | 0.98361 |
| interleaved | 7 | 2.9976 | 6 | 0 | 1.00280 | 1.00000 | 1.00280 | 0.97890 |
| cap_holdout | 1337 | 0.1499 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.95239 |
| cap_holdout | 1337 | 0.2248 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.86025 |
| cap_holdout | 1337 | 0.3747 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.87787 |
| cap_holdout | 1337 | 0.7494 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.94352 |
| cap_holdout | 1337 | 1.4988 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.95677 |
| cap_holdout | 1337 | 2.9976 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.98883 |
| cap_holdout | 7 | 0.1499 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.95239 |
| cap_holdout | 7 | 0.2248 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.86025 |
| cap_holdout | 7 | 0.3747 | 3 | 0 | 1.00000 | 1.00000 | 1.00000 | 0.87787 |
| cap_holdout | 7 | 0.7494 | 3 | 0 | 1.08913 | 1.00000 | 1.08913 | 0.94352 |
| cap_holdout | 7 | 1.4988 | 3 | 0 | 1.13446 | 1.00000 | 1.13446 | 0.95677 |
| cap_holdout | 7 | 2.9976 | 3 | 0 | 1.07544 | 1.00000 | 1.07544 | 0.98883 |

## Not measured

Memory and build time of keeping the candidates resident: nosp_structsel records neither, and no number stands in for them (rule 9). Neither is in the net cost, and neither is the selector's inference time.

## Pinned imports

- `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`: `bc07c09aa1c724d2f489397cc33a105febe79c06139361b1302cf61ac87bf547`
- `playground/46_per_view_selection_regret_loss/scripts/train_selector.py`: `39b07e21812f3b1ac6d492356163883479dd81d9c1268921dd96b4f371931e65`
- `tools/training/nosp_struct_schema.py`: `fada2af9c297b5420de155f9e8ad2db35fb0566dc9130e73fb8f52aadc38caf0`
- `tools/training/dataset_preprocessor.py`: `1da4ea898bec2118433b2dd09d20f2c0e66bd138a79e3f6fe26dff7de2ef2011`
- `tools/training/onnx_provenance.py`: `11f699af2323b1e19f5441bb0b12eea45961380bf69e7267ae930e050cb8b56a`
