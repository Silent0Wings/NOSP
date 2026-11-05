# 54_uncertainty_ensemble_vote - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_fixed.nospds`  
ensembles: {'E1': [1337, 7, 42], 'E2': [2024, 11, 23]}  
scored views: 4, calibration views: 2, predicted levels: 2  
gate: for every ensemble: pooled vote-plus-sweep cost / pooled mean member cost on the held-out views <= 0.99, pooled vote-plus-sweep cost / pooled depth-2 heuristic cost < 1.0, and exact-sweep rate <= 0.2 of nodes  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/2 ensembles pass**

| ensemble | threshold | vote+sweep / mean member (GATE) | vote+sweep / heuristic (GATE) | sweep rate (GATE) | vote+sweep / SAH | vote / mean member | vote / SAH | mean member / SAH | member / SAH, min-max | degenerate views (vote+sweep / vote) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | 1 | 0.95475 | 0.95237 | 0.4167 | 0.96735 | 0.99568 | 1.00882 | 1.01320 | 0.99537-1.02986 | 0 / 0 |
| E2 | 1 | 0.96270 | 0.95595 | 0.4167 | 0.97098 | 0.99091 | 0.99944 | 1.00861 | 1.00383-1.01233 | 0 / 0 |

Heuristic / SAH: 1.01573. **The gate does not compare against SAH**, so a PASS with vote+sweep / SAH above 1.0 means the ensemble beat its members and the heuristic and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these.

## Training noise

| ensemble | each member / mean member | member spread (max - min) | vote+sweep gain on the mean member | vote gain on the mean member |
|---|---|---:|---:|---:|
| E1 | 1.00116 / 0.98240 / 1.01644 | 0.03404 | +0.04525 | +0.00432 |
| E2 | 1.00369 / 0.99526 / 1.00104 | 0.00843 | +0.03730 | +0.00909 |

The members differ only in their seed. A gain smaller than the spread cannot be told apart from training noise in one ensemble, even where it clears the gate.

## The threshold, on the calibration fold

| ensemble | threshold | pooled cost | sweep rate |
|---|---|---:|---:|
| E1 | 0.1 | 4552.0 | 1.0000 |
| E1 | 0.2 | 4552.0 | 1.0000 |
| E1 | 0.3 | 4552.0 | 1.0000 |
| E1 | 0.5 | 4552.0 | 1.0000 |
| E1 | 1 (chosen) | 4976.8 | 0.0000 |
| E2 | 0.1 | 4728.4 | 0.5000 |
| E2 | 0.2 | 4728.4 | 0.5000 |
| E2 | 0.3 | 4728.4 | 0.5000 |
| E2 | 0.5 | 4728.4 | 0.5000 |
| E2 | 1 (chosen) | 4932.8 | 0.0000 |

The cheapest within the gate's sweep rate, a tie to the higher threshold. These views are held out from training and do not reach the gate. They are a small fold, so the choice is itself noisy.

## How often the members disagree, on the scored views

Share of the vote-only arm's decided nodes at or above each threshold:

| ensemble | 0.1 | 0.2 | 0.3 | 0.5 | 1 |
|---|---:|---:|---:|---:|---:|
| E1 | 0.9167 | 0.8333 | 0.8333 | 0.8333 | 0.4167 |
| E2 | 0.9167 | 0.9167 | 0.9167 | 0.9167 | 0.4167 |

## Latency (reported, not gated)

| ensemble | one member's graph per tree, p50 / p99 (us) | all members per tree, one after the other | one swept node | members and sweeps per tree |
|---|---:|---:|---:|---:|
| E1 | 366 / 644 | 1106 / 1647 | 219489 / 268380 | 285852 / 487385 |
| E2 | 333 / 617 | 965 / 1412 | 215146 / 226131 | 273270 / 339188 |

Wall time on this machine, whatever else it was doing: Python and ONNX Runtime for the graphs, the labeler inside uev_node_sweep for a swept node, threads sharing cores. The walk is not included, and neither number compares with the C++ engine's inference p99. A degenerate view has a refused split, or none: SAH from that node down.
