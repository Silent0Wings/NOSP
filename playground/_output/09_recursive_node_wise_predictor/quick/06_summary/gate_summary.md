# 09_recursive_node_wise_predictor — recursive gate summary (quick run)

hier trees: `C:\Users\silent\Github\NOSP-\playground\_output\09_recursive_node_wise_predictor\quick\02_hier-datagen\trees.hier`  
dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v6_r8_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337]  levels: 2 (baseline 1)  held-out views: 2

**Verdict: FAIL — mean cost ratio 1.0000 (must be < 1.0)**

- views improved over the single-split root model: 0/2
- held-out axis accuracy: 0.5000
- D=4 inference P99: 325.2000 us (onnx runtime; budget 200 us)

## Per-view measurement (written by the evaluator)

# Recursive node-wise predictor — depth gate report

Gate: **depth-2 recursive cost < depth-1 single-split root cost on held-out views** (mean ratio < 1.0 required).

- hierarchical dataset: `C:\Users\silent\Github\NOSP-\playground\_output\09_recursive_node_wise_predictor\quick\02_hier-datagen\trees.hier`
- mesh: `C:\Users\silent\Github\NOSP-\external\3d\bunny.obj.txt`
- run dirs: `C:\Users\silent\Github\NOSP-\playground\_output\09_recursive_node_wise_predictor\quick\04_train\seed1337`
- measurer: `build/bin/nosp_recursive_eval.exe` (the cost is measured by the C++ `RecursiveTreeCost` on autoregressively predicted trees; this report only aggregates)

## Per-view measured costs

| run | view | cost_depth2 | cost_depth1 | ratio | improved | heuristic d2 (ref) | label d2 (ref) |
|---|---|---|---|---|---|---|---|
| `seed1337` | 2 | 495068.812500 | 495068.812500 | 1.000000 | no | 162958.812500 | 144776.796875 |
| `seed1337` | 3 | 495068.812500 | 495068.812500 | 1.000000 | no | 177333.203125 | 203458.000000 |

## Gate columns

- `cost_depth2` (sum): 990137.625000
- `cost_depth1` (sum): 990137.625000
- mean of the per-view ratios: 1.000000
- `ratioOfSums` (depth-2 sum / depth-1 sum): 1.000000
- views improved over the baseline: 0
- views compared: 2
- per-view ratio range: 1.000000 .. 1.000000

## Reference comparisons (not part of the gate)

A depth-2 tree beats a depth-1 tree for almost any non-degenerate split, so the gate alone cannot tell a learned model from a trivial rule. These ratios put the model's depth-2 cost against two references measured the same way:

- model / heuristic (longest axis, t = 0.5), mean per-view ratio: 2.914872
- model / label tree (the labeler's own splits), mean per-view ratio: 2.926402

## Held-out accuracy

- held-out axis accuracy: 0.500000

## Depth-latency budget

- runtime: onnx (reported by nosp_recursive_eval)
- D=4 inference P99: 325.200000 us (mean 254.930000 us; four Runs, one per level)
- latency samples: 20

Budget reference: `P99 < 0.2 ms` (`200 us`) for `levels = 4` is the measured target of the `depth-latency-budget` sub-task; the measurement is taken at depth 4 regardless of the gate's depth.

## Verdict

```
GATE: FAIL — mean ratio 1.0000 (< 1.0 required)
```

<!-- machine-readable; these six spellings appear nowhere else in this file, and the order is leak-proof for a newline-spanning numeric scan -->
latencyP99_us_D4: 325.2000
meanRatio: 1.0000
viewsImproved: 0
viewsTotal: 2
axisAccuracy_holdout: 0.5000
latencyRuntime: onnx

