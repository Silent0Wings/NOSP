# 59_recursive_node_wise_confirm — recursive gate summary (quick run)

hier trees: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\59_recursive_node_wise_confirm\quick\02_hier-datagen\trees.hier`  
dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v6_r8_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 7, 42]  levels: 2 (baseline 1)  held-out views: 6

**Verdict: FAIL — every seed's pooled model / heuristic depth-2 cost must be < 1.0**

- seed 1337: model / heuristic 2.9097, model / label tree 2.8433
- seed 42: model / heuristic 1.1511, model / label tree 1.1249
- seed 7: model / heuristic 2.0077, model / label tree 1.9619

- (reported, not gated) mean depth-2 / depth-1 ratio 0.8432; views improved over the single-split root model: 3/6
- held-out axis accuracy: 0.4762
- D=4 inference P99: 238.2000 us (onnx runtime; budget 200 us)

## Per-view measurement (written by the evaluator)

# Recursive node-wise predictor — depth gate report

Gate: **depth-2 recursive cost < depth-1 single-split root cost on held-out views** (mean ratio < 1.0 required).

- hierarchical dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\59_recursive_node_wise_confirm\quick\02_hier-datagen\trees.hier`
- mesh: `C:\Users\Gica\Github_Clones\NOSP-\external\3d\bunny.obj.txt`
- run dirs: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\59_recursive_node_wise_confirm\quick\04_train\seed1337`, `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\59_recursive_node_wise_confirm\quick\04_train\seed7`, `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\59_recursive_node_wise_confirm\quick\04_train\seed42`
- measurer: `build/bin/nosp_recursive_eval.exe` (the cost is measured by the C++ `RecursiveTreeCost` on autoregressively predicted trees; this report only aggregates)

## Per-view measured costs

| run | view | cost_depth2 | cost_depth1 | ratio | improved | heuristic d2 (ref) | label d2 (ref) |
|---|---|---|---|---|---|---|---|
| `seed1337` | 2 | 495068.812500 | 495068.812500 | 1.000000 | no | 162958.812500 | 144776.796875 |
| `seed1337` | 3 | 495068.812500 | 495068.812500 | 1.000000 | no | 177333.203125 | 203458.000000 |
| `seed7` | 2 | 495068.812500 | 495068.812500 | 1.000000 | no | 162958.812500 | 144776.796875 |
| `seed7` | 3 | 188129.218750 | 304240.406250 | 0.618357 | yes | 177333.203125 | 203458.000000 |
| `seed42` | 2 | 224876.812500 | 267311.625000 | 0.841253 | yes | 162958.812500 | 144776.796875 |
| `seed42` | 3 | 166846.406250 | 278156.031250 | 0.599830 | yes | 177333.203125 | 203458.000000 |

## Gate columns

- `cost_depth2` (sum): 2065058.875000
- `cost_depth1` (sum): 2334914.500000
- mean of the per-view ratios: 0.843240
- `ratioOfSums` (depth-2 sum / depth-1 sum): 0.884426
- views improved over the baseline: 3
- views compared: 6
- per-view ratio range: 0.599830 .. 1.000000

## Reference comparisons (not part of the gate)

A depth-2 tree beats a depth-1 tree for almost any non-degenerate split, so the gate alone cannot tell a learned model from a trivial rule. These ratios put the model's depth-2 cost against two references measured the same way:

- model / heuristic (longest axis, t = 0.5), mean per-view ratio: 2.041575
- model / label tree (the labeler's own splits), mean per-view ratio: 2.095052

## Held-out accuracy

- held-out axis accuracy: 0.476190

## Depth-latency budget

- runtime: onnx (reported by nosp_recursive_eval)
- D=4 inference P99: 238.200000 us (mean 226.165000 us; four Runs, one per level)
- latency samples: 20

Budget reference: `P99 < 0.2 ms` (`200 us`) for `levels = 4` is the measured target of the `depth-latency-budget` sub-task; the measurement is taken at depth 4 regardless of the gate's depth.

## Verdict

```
GATE: PASS — mean ratio 0.8432 (< 1.0 required)
```

<!-- machine-readable; these six spellings appear nowhere else in this file, and the order is leak-proof for a newline-spanning numeric scan -->
latencyP99_us_D4: 238.2000
meanRatio: 0.8432
viewsImproved: 3
viewsTotal: 6
axisAccuracy_holdout: 0.4762
latencyRuntime: onnx

