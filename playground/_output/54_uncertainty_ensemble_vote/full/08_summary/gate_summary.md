# 54_uncertainty_ensemble_vote - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_fixed.nospds`  
ensembles: {'E1': [1337, 7, 42], 'E2': [2024, 11, 23], 'E3': [99, 314, 1001]}  
scored views: 40, calibration views: 20, predicted levels: 2  
gate: for every ensemble: pooled vote-plus-sweep cost / pooled mean member cost on the held-out views <= 0.99, pooled vote-plus-sweep cost / pooled depth-2 heuristic cost < 1.0, and exact-sweep rate <= 0.2 of nodes  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/3 ensembles pass**

| ensemble | threshold | vote+sweep / mean member (GATE) | vote+sweep / heuristic (GATE) | sweep rate (GATE) | vote+sweep / SAH | vote / mean member | vote / SAH | mean member / SAH | member / SAH, min-max | degenerate views (vote+sweep / vote) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | 0.2 | 0.99290 | 0.98728 | 0.1583 | 1.01391 | 0.99885 | 1.01999 | 1.02117 | 1.01938-1.02313 | 0 / 0 |
| E2 | 0.5 | 0.99082 | 0.98833 | 0.1667 | 1.01499 | 1.00056 | 1.02497 | 1.02439 | 1.02159-1.02884 | 0 / 0 |
| E3 | 0.5 | 0.99691 | 0.99353 | 0.0667 | 1.02034 | 1.00057 | 1.02408 | 1.02350 | 1.02221-1.02452 | 0 / 0 |

Heuristic / SAH: 1.02698. **The gate does not compare against SAH**, so a PASS with vote+sweep / SAH above 1.0 means the ensemble beat its members and the heuristic and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these.

## Training noise

| ensemble | each member / mean member | member spread (max - min) | vote+sweep gain on the mean member | vote gain on the mean member |
|---|---|---:|---:|---:|
| E1 | 0.99983 / 0.99825 / 1.00192 | 0.00367 | +0.00710 | +0.00115 |
| E2 | 1.00435 / 0.99838 / 0.99727 | 0.00708 | +0.00918 | -0.00056 |
| E3 | 1.00026 / 0.99874 / 1.00100 | 0.00226 | +0.00309 | -0.00057 |

The members differ only in their seed. A gain smaller than the spread cannot be told apart from training noise in one ensemble, even where it clears the gate.

## The threshold, on the calibration fold

| ensemble | threshold | pooled cost | sweep rate |
|---|---|---:|---:|
| E1 | 0.1 | 782231.2 | 0.7333 |
| E1 | 0.2 (chosen) | 799418.0 | 0.0667 |
| E1 | 0.3 | 800318.8 | 0.0500 |
| E1 | 0.5 | 800318.8 | 0.0500 |
| E1 | 1 | 801764.0 | 0.0000 |
| E2 | 0.1 | 792075.2 | 0.5000 |
| E2 | 0.2 | 799282.0 | 0.2167 |
| E2 | 0.3 | 800579.2 | 0.1833 |
| E2 | 0.5 (chosen) | 800579.2 | 0.1833 |
| E2 | 1 | 807657.2 | 0.0000 |
| E3 | 0.1 | 791966.0 | 0.2167 |
| E3 | 0.2 | 794202.8 | 0.1500 |
| E3 | 0.3 | 794202.8 | 0.1500 |
| E3 | 0.5 (chosen) | 794202.8 | 0.1500 |
| E3 | 1 | 800924.8 | 0.0000 |

The cheapest within the gate's sweep rate, a tie to the higher threshold. These views are held out from training and do not reach the gate. They are a small fold, so the choice is itself noisy.

## How often the members disagree, on the scored views

Share of the vote-only arm's decided nodes at or above each threshold:

| ensemble | 0.1 | 0.2 | 0.3 | 0.5 | 1 |
|---|---:|---:|---:|---:|---:|
| E1 | 0.6583 | 0.1500 | 0.1500 | 0.1500 | 0.0000 |
| E2 | 0.5417 | 0.2250 | 0.1833 | 0.1833 | 0.0000 |
| E3 | 0.1750 | 0.0750 | 0.0750 | 0.0750 | 0.0000 |

## Latency (reported, not gated)

| ensemble | one member's graph per tree, p50 / p99 (us) | all members per tree, one after the other | one swept node | members and sweeps per tree |
|---|---:|---:|---:|---:|
| E1 | 175 / 288 | 538 / 858 | 257366 / 330530 | 553 / 652126 |
| E2 | 175 / 306 | 527 / 851 | 437176 / 460326 | 546 / 598980 |
| E3 | 173 / 264 | 518 / 828 | 111798 / 279098 | 523 / 305536 |

Wall time on this machine, whatever else it was doing: Python and ONNX Runtime for the graphs, the labeler inside uev_node_sweep for a swept node, threads sharing cores. The walk is not included, and neither number compares with the C++ engine's inference p99. A degenerate view has a refused split, or none: SAH from that node down.
