# 09_recursive_node_wise_predictor — recursive gate summary (full run)

hier trees: `C:\Users\silent\Github\NOSP-\playground\_output\09_recursive_node_wise_predictor\full\02_hier-datagen\trees.hier`  
dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v48_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337]  levels: 2 (baseline 1)  held-out views: 12

**Verdict: PASS — mean cost ratio 0.6138 (must be < 1.0)**

- views improved over the single-split root model: 12/12
- held-out axis accuracy: 0.5714
- D=4 inference P99: 988.9000 us (onnx runtime; budget 200 us)

## Per-view measurement (written by the evaluator)

# Recursive node-wise predictor — depth gate report

Gate: **depth-2 recursive cost < depth-1 single-split root cost on held-out views** (mean ratio < 1.0 required).

- hierarchical dataset: `C:\Users\silent\Github\NOSP-\playground\_output\09_recursive_node_wise_predictor\full\02_hier-datagen\trees.hier`
- mesh: `C:\Users\silent\Github\NOSP-\external\3d\bunny.obj.txt`
- run dirs: `C:\Users\silent\Github\NOSP-\playground\_output\09_recursive_node_wise_predictor\full\04_train\seed1337`
- measurer: `build/bin/nosp_recursive_eval.exe` (the cost is measured by the C++ `RecursiveTreeCost` on autoregressively predicted trees; this report only aggregates)

## Per-view measured costs

| run | view | cost_depth2 | cost_depth1 | ratio | improved | heuristic d2 (ref) | label d2 (ref) |
|---|---|---|---|---|---|---|---|
| `seed1337` | 2 | 2822735.750000 | 5509431.000000 | 0.512346 | yes | 3027510.000000 | 2852432.000000 |
| `seed1337` | 5 | 3231315.000000 | 5260313.500000 | 0.614282 | yes | 3426733.500000 | 3679183.000000 |
| `seed1337` | 10 | 2772486.000000 | 5081114.000000 | 0.545645 | yes | 2973864.000000 | 3213141.250000 |
| `seed1337` | 12 | 3045579.250000 | 4829409.500000 | 0.630632 | yes | 3523057.750000 | 3125545.000000 |
| `seed1337` | 20 | 2236687.500000 | 4314374.000000 | 0.518427 | yes | 3126255.750000 | 3032284.250000 |
| `seed1337` | 28 | 2520668.500000 | 4374330.500000 | 0.576241 | yes | 2732958.000000 | 2542326.000000 |
| `seed1337` | 36 | 2883036.000000 | 4672764.000000 | 0.616987 | yes | 2668353.000000 | 2372141.500000 |
| `seed1337` | 37 | 3242189.750000 | 5420792.500000 | 0.598103 | yes | 3213001.750000 | 2970769.750000 |
| `seed1337` | 38 | 3399508.500000 | 4766453.000000 | 0.713216 | yes | 3344598.500000 | 3513493.500000 |
| `seed1337` | 41 | 3494525.000000 | 5158034.000000 | 0.677492 | yes | 3179472.750000 | 3474102.250000 |
| `seed1337` | 43 | 3496077.750000 | 4989417.500000 | 0.700699 | yes | 3193264.000000 | 3586725.000000 |
| `seed1337` | 47 | 2978360.000000 | 4504441.500000 | 0.661205 | yes | 2833806.000000 | 2372887.500000 |

## Gate columns

- `cost_depth2` (sum): 36123169.000000
- `cost_depth1` (sum): 58880875.000000
- mean of the per-view ratios: 0.613773
- `ratioOfSums` (depth-2 sum / depth-1 sum): 0.613496
- views improved over the baseline: 12
- views compared: 12
- per-view ratio range: 0.512346 .. 0.713216

## Reference comparisons (not part of the gate)

A depth-2 tree beats a depth-1 tree for almost any non-degenerate split, so the gate alone cannot tell a learned model from a trivial rule. These ratios put the model's depth-2 cost against two references measured the same way:

- model / heuristic (longest axis, t = 0.5), mean per-view ratio: 0.971729
- model / label tree (the labeler's own splits), mean per-view ratio: 0.995358

## Held-out accuracy

- held-out axis accuracy: 0.571429

## Depth-latency budget

- runtime: onnx (reported by nosp_recursive_eval)
- D=4 inference P99: 988.900000 us (mean 616.674000 us; four Runs, one per level)
- latency samples: 200

Budget reference: `P99 < 0.2 ms` (`200 us`) for `levels = 4` is the measured target of the `depth-latency-budget` sub-task; the measurement is taken at depth 4 regardless of the gate's depth.

## Verdict

```
GATE: PASS — mean ratio 0.6138 (< 1.0 required)
```

<!-- machine-readable; these six spellings appear nowhere else in this file, and the order is leak-proof for a newline-spanning numeric scan -->
latencyP99_us_D4: 988.9000
meanRatio: 0.6138
viewsImproved: 12
viewsTotal: 12
axisAccuracy_holdout: 0.5714
latencyRuntime: onnx

