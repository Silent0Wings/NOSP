# 44_per_view_selection_top_k_rerank - gate summary (full run)

full-ray sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\44_per_view_selection_top_k_rerank\full\02_select\structures.nospstruct` (64 x 64 rays)  
low-ray sidecar: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\44_per_view_selection_top_k_rerank\full\03_estimate\structures.nospstruct` (16 x 16 rays)  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60  
selector: idea 46's `ce` arm, trained here on the training fold  
global best (idea 14's definition, whole sidecar): `uniform-grid`  
gate: for every seed x split: pooled net rerank cost (estimate rays charged) / pooled global-best cost on the held-out views <= 0.985, and pooled net rerank cost / pooled top-1 selector cost <= 1.0  
PROVISIONAL: the gate's thresholds await owner confirmation.  
Estimate: the estimate is 16 x 16 rays, not the plan's 8 x 8: GenerateRayGrid clamps to 16, so nosp_structsel --rays 8 traces 256 rays and its header's 64 is wrong.  
Pre-check: pre-check reading (implementer's choice): the best declared arm, each charged only on the views it fires on; charging every view would rule out the margin-gated arms the plan exists to try, so that figure is reported, not used. See `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\44_per_view_selection_top_k_rerank\full\06_precheck\precheck.md`.  
No-rerank units: a unit that reranked no held-out view has measured no rerank, so its net_ratio_vs_top1 is NaN and it fails, rather than passing at exactly 1.0. This run: none.

**Verdict: FAIL - 0/6 seed x split units pass**

| split | seed | tuned arm | net / global best | net / top-1 | before the charge / top-1 | top-1 / global best | oracle / global best | charged oracle / global best | rerank rate | charge / top-1 | choices changed | estimate picked the cheapest candidate | unmeasured choices / charges |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | k=2, lowest 1% margins | 0.95937 | 1.00067 | 1.00001 | 0.95873 | 0.95648 | 0.95936 | 0.009 | 0.0007 | 3 | 6/11 | 0 / 0 |
| interleaved | 7 | k=2, lowest 1% margins | 0.95916 | 1.00157 | 0.99997 | 0.95765 | 0.95648 | 0.95912 | 0.019 | 0.0016 | 13 | 15/23 | 0 / 0 |
| interleaved | 42 | k=2, lowest 1% margins | 0.95893 | 1.00091 | 0.99983 | 0.95806 | 0.95648 | 0.95892 | 0.012 | 0.0011 | 5 | 8/14 | 0 / 0 |
| cap_holdout | 1337 | k=2, lowest 1% margins | 0.93186 | 1.00092 | 0.99961 | 0.93100 | 0.90736 | 0.93186 | 0.006 | 0.0013 | 2 | 5/5 | 0 / 0 |
| cap_holdout | 7 | k=2, lowest 1% margins | 0.91597 | 1.00049 | 0.99999 | 0.91552 | 0.90736 | 0.91597 | 0.004 | 0.0005 | 3 | 4/4 | 0 / 0 |
| cap_holdout | 42 | k=2, lowest 1% margins | 0.92213 | 1.00195 | 0.99949 | 0.92034 | 0.90736 | 0.92213 | 0.009 | 0.0025 | 5 | 7/8 | 0 / 0 |

Only the first two ratios decide. A view with no measured cost or charge makes its pooled cost NaN, and that unit fails.

## Every arm on the held-out views, mean over seeds (reported, not gated)

Tuning read the calibration fold only, so this table cannot change the tuned arm. A fraction was turned into a threshold on the calibration fold, so the held-out rate differs from it. `1 view in N` thins the charge and the gain alike: the orbit has no frame order, and a rerank carries over to no other view.

| split | arm | net / global best | net / top-1 | before the charge / top-1 | rerank rate |
|---|---|---:|---:|---:|---:|
| interleaved | k=2, lowest 1% margins | 0.95915 | 1.00105 | 0.99994 | 0.013 |
| interleaved | k=2, lowest 2% margins | 0.96046 | 1.00242 | 0.99975 | 0.025 |
| interleaved | k=2, lowest 5% margins | 0.96316 | 1.00524 | 0.99966 | 0.049 |
| interleaved | k=2, lowest 10% margins | 0.96807 | 1.01036 | 0.99943 | 0.096 |
| interleaved | k=2, lowest 20% margins | 0.97804 | 1.02076 | 0.99913 | 0.192 |
| interleaved | k=2, lowest 35% margins | 0.99244 | 1.03579 | 0.99903 | 0.352 |
| interleaved | k=2, lowest 50% margins | 1.00839 | 1.05244 | 0.99927 | 0.499 |
| interleaved | k=2, lowest 75% margins | 1.04080 | 1.08626 | 0.99968 | 0.759 |
| interleaved | k=2, lowest 100% margins | 1.08455 | 1.13192 | 0.99974 | 1.000 |
| interleaved | k=2, 1 view in 2 | 1.02132 | 1.06594 | 0.99979 | 0.500 |
| interleaved | k=2, 1 view in 4 | 0.98978 | 1.03301 | 0.99989 | 0.250 |
| interleaved | k=2, 1 view in 8 | 0.97391 | 1.01646 | 0.99991 | 0.125 |
| interleaved | k=2, 1 view in 16 | 0.96603 | 1.00823 | 0.99987 | 0.062 |
| interleaved | k=3, lowest 1% margins | 0.95980 | 1.00172 | 0.99996 | 0.013 |
| interleaved | k=3, lowest 2% margins | 0.96199 | 1.00401 | 0.99978 | 0.025 |
| interleaved | k=3, lowest 5% margins | 0.96644 | 1.00866 | 0.99972 | 0.049 |
| interleaved | k=3, lowest 10% margins | 0.97439 | 1.01696 | 0.99950 | 0.096 |
| interleaved | k=3, lowest 20% margins | 0.99056 | 1.03383 | 0.99923 | 0.192 |
| interleaved | k=3, lowest 35% margins | 1.01390 | 1.05819 | 0.99924 | 0.352 |
| interleaved | k=3, lowest 50% margins | 1.03934 | 1.08475 | 0.99955 | 0.499 |
| interleaved | k=3, lowest 75% margins | 1.09111 | 1.13878 | 1.00008 | 0.759 |
| interleaved | k=3, lowest 100% margins | 1.16360 | 1.21443 | 1.00018 | 1.000 |
| interleaved | k=3, 1 view in 2 | 1.06093 | 1.10728 | 1.00004 | 0.500 |
| interleaved | k=3, 1 view in 4 | 1.00970 | 1.05381 | 1.00000 | 0.250 |
| interleaved | k=3, 1 view in 8 | 0.98394 | 1.02693 | 0.99997 | 0.125 |
| interleaved | k=3, 1 view in 16 | 0.97114 | 1.01356 | 0.99990 | 0.062 |
| cap_holdout | k=2, lowest 1% margins | 0.92332 | 1.00112 | 0.99970 | 0.006 |
| cap_holdout | k=2, lowest 2% margins | 0.92412 | 1.00199 | 0.99917 | 0.012 |
| cap_holdout | k=2, lowest 5% margins | 0.92703 | 1.00514 | 0.99825 | 0.033 |
| cap_holdout | k=2, lowest 10% margins | 0.93205 | 1.01057 | 0.99658 | 0.061 |
| cap_holdout | k=2, lowest 20% margins | 0.94726 | 1.02708 | 0.99420 | 0.140 |
| cap_holdout | k=2, lowest 35% margins | 0.96666 | 1.04812 | 0.99130 | 0.253 |
| cap_holdout | k=2, lowest 50% margins | 0.98153 | 1.06424 | 0.98996 | 0.367 |
| cap_holdout | k=2, lowest 75% margins | 1.00064 | 1.08493 | 0.98861 | 0.601 |
| cap_holdout | k=2, lowest 100% margins | 1.03071 | 1.11760 | 0.98871 | 1.000 |
| cap_holdout | k=2, 1 view in 2 | 0.97673 | 1.05904 | 0.99457 | 0.500 |
| cap_holdout | k=2, 1 view in 4 | 0.94957 | 1.02959 | 0.99730 | 0.250 |
| cap_holdout | k=2, 1 view in 8 | 0.93593 | 1.01479 | 0.99847 | 0.126 |
| cap_holdout | k=2, 1 view in 16 | 0.92900 | 1.00728 | 0.99900 | 0.063 |
| cap_holdout | k=3, lowest 1% margins | 0.92416 | 1.00203 | 0.99968 | 0.006 |
| cap_holdout | k=3, lowest 2% margins | 0.92556 | 1.00354 | 0.99897 | 0.012 |
| cap_holdout | k=3, lowest 5% margins | 0.93052 | 1.00892 | 0.99786 | 0.033 |
| cap_holdout | k=3, lowest 10% margins | 0.93957 | 1.01872 | 0.99604 | 0.061 |
| cap_holdout | k=3, lowest 20% margins | 0.96616 | 1.04758 | 0.99318 | 0.140 |
| cap_holdout | k=3, lowest 35% margins | 0.99930 | 1.08352 | 0.98944 | 0.253 |
| cap_holdout | k=3, lowest 50% margins | 1.02349 | 1.10974 | 0.98752 | 0.367 |
| cap_holdout | k=3, lowest 75% margins | 1.05452 | 1.14333 | 0.98545 | 0.601 |
| cap_holdout | k=3, lowest 100% margins | 1.10241 | 1.19536 | 0.98507 | 1.000 |
| cap_holdout | k=3, 1 view in 2 | 1.01275 | 1.09811 | 0.99280 | 0.500 |
| cap_holdout | k=3, 1 view in 4 | 0.96769 | 1.04925 | 0.99647 | 0.250 |
| cap_holdout | k=3, 1 view in 8 | 0.94476 | 1.02438 | 0.99792 | 0.126 |
| cap_holdout | k=3, 1 view in 16 | 0.93356 | 1.01223 | 0.99878 | 0.063 |

## Folds

Pooled measured cost of constant choices on the held-out views. Reported, not gated.

| split | train views | calibration views | held-out views | global best | per-view oracle | each entrant |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 3600 | 1200 | 1200 | 55030.9 | 52635.8 | `flatbvh-sah` 57893.3, `uniform-grid` 55030.9, `tinybvh` 69726.6, `bvh-index` 82835.7 |
| cap_holdout | 4194 | 906 | 900 | 60039.0 | 54477.3 | `flatbvh-sah` 55192.5, `uniform-grid` 60039.0, `tinybvh` 71296.8, `bvh-index` 77397.5 |

## Per shell

Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.

| split | seed | radius | held-out views | reranked | net / global best | net / top-1 | top-1 / global best | oracle / global best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.1499 | 200 | 1 | 0.96650 | 1.00064 | 0.96589 | 0.96366 |
| interleaved | 1337 | 0.2248 | 200 | 1 | 0.94506 | 1.00063 | 0.94447 | 0.94142 |
| interleaved | 1337 | 0.3747 | 200 | 1 | 0.95825 | 1.00065 | 0.95762 | 0.95697 |
| interleaved | 1337 | 0.7494 | 200 | 0 | 0.97599 | 1.00000 | 0.97599 | 0.97497 |
| interleaved | 1337 | 1.4988 | 200 | 4 | 0.99245 | 1.00257 | 0.98991 | 0.98808 |
| interleaved | 1337 | 2.9976 | 200 | 4 | 0.99689 | 1.00223 | 0.99467 | 0.99302 |
| interleaved | 7 | 0.1499 | 200 | 1 | 0.96574 | 1.00068 | 0.96508 | 0.96366 |
| interleaved | 7 | 0.2248 | 200 | 4 | 0.94512 | 1.00277 | 0.94251 | 0.94142 |
| interleaved | 7 | 0.3747 | 200 | 1 | 0.95791 | 1.00069 | 0.95725 | 0.95697 |
| interleaved | 7 | 0.7494 | 200 | 5 | 0.97894 | 1.00281 | 0.97620 | 0.97497 |
| interleaved | 7 | 1.4988 | 200 | 7 | 0.99471 | 1.00421 | 0.99054 | 0.98808 |
| interleaved | 7 | 2.9976 | 200 | 5 | 0.99707 | 1.00280 | 0.99428 | 0.99302 |
| interleaved | 42 | 0.1499 | 200 | 2 | 0.96661 | 1.00094 | 0.96570 | 0.96366 |
| interleaved | 42 | 0.2248 | 200 | 1 | 0.94347 | 1.00076 | 0.94276 | 0.94142 |
| interleaved | 42 | 0.3747 | 200 | 1 | 0.95828 | 1.00065 | 0.95766 | 0.95697 |
| interleaved | 42 | 0.7494 | 200 | 2 | 0.97729 | 1.00147 | 0.97586 | 0.97497 |
| interleaved | 42 | 1.4988 | 200 | 3 | 0.99197 | 1.00202 | 0.98997 | 0.98808 |
| interleaved | 42 | 2.9976 | 200 | 5 | 0.99783 | 1.00283 | 0.99501 | 0.99302 |
| cap_holdout | 1337 | 0.1499 | 150 | 1 | 0.96402 | 1.00033 | 0.96370 | 0.93169 |
| cap_holdout | 1337 | 0.2248 | 150 | 3 | 0.88613 | 1.00239 | 0.88402 | 0.86618 |
| cap_holdout | 1337 | 0.3747 | 150 | 0 | 0.90672 | 1.00000 | 0.90672 | 0.89368 |
| cap_holdout | 1337 | 0.7494 | 150 | 0 | 0.95020 | 1.00000 | 0.95020 | 0.93702 |
| cap_holdout | 1337 | 1.4988 | 150 | 1 | 0.98071 | 1.00079 | 0.97994 | 0.97207 |
| cap_holdout | 1337 | 2.9976 | 150 | 0 | 0.99510 | 1.00000 | 0.99510 | 0.98944 |
| cap_holdout | 7 | 0.1499 | 150 | 1 | 0.94276 | 1.00091 | 0.94190 | 0.93169 |
| cap_holdout | 7 | 0.2248 | 150 | 0 | 0.87064 | 1.00000 | 0.87064 | 0.86618 |
| cap_holdout | 7 | 0.3747 | 150 | 0 | 0.90293 | 1.00000 | 0.90293 | 0.89368 |
| cap_holdout | 7 | 0.7494 | 150 | 1 | 0.94880 | 1.00051 | 0.94831 | 0.93702 |
| cap_holdout | 7 | 1.4988 | 150 | 1 | 0.98065 | 1.00072 | 0.97994 | 0.97207 |
| cap_holdout | 7 | 2.9976 | 150 | 1 | 0.99598 | 1.00068 | 0.99531 | 0.98944 |
| cap_holdout | 42 | 0.1499 | 150 | 4 | 0.95063 | 1.00305 | 0.94774 | 0.93169 |
| cap_holdout | 42 | 0.2248 | 150 | 3 | 0.87788 | 1.00132 | 0.87673 | 0.86618 |
| cap_holdout | 42 | 0.3747 | 150 | 0 | 0.90312 | 1.00000 | 0.90312 | 0.89368 |
| cap_holdout | 42 | 0.7494 | 150 | 0 | 0.94749 | 1.00000 | 0.94749 | 0.93702 |
| cap_holdout | 42 | 1.4988 | 150 | 0 | 0.97997 | 1.00000 | 0.97997 | 0.97207 |
| cap_holdout | 42 | 2.9976 | 150 | 1 | 0.99622 | 1.00081 | 0.99541 | 0.98944 |

## Not measured

Memory and build time of keeping the candidates resident: nosp_structsel records neither, and no number stands in for them (rule 9). Neither is in the net cost, and neither is the selector's inference time.

## Pinned imports

- `playground/46_per_view_selection_regret_loss/scripts/selector_core.py`: `bc07c09aa1c724d2f489397cc33a105febe79c06139361b1302cf61ac87bf547`
- `playground/46_per_view_selection_regret_loss/scripts/train_selector.py`: `39b07e21812f3b1ac6d492356163883479dd81d9c1268921dd96b4f371931e65`
- `tools/training/nosp_struct_schema.py`: `fada2af9c297b5420de155f9e8ad2db35fb0566dc9130e73fb8f52aadc38caf0`
- `tools/training/dataset_preprocessor.py`: `1da4ea898bec2118433b2dd09d20f2c0e66bd138a79e3f6fe26dff7de2ef2011`
- `tools/training/onnx_provenance.py`: `11f699af2323b1e19f5441bb0b12eea45961380bf69e7267ae930e050cb8b56a`
