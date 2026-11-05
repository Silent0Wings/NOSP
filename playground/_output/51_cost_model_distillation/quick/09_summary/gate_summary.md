# 51_cost_model_distillation - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v30_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 7], splits: ['interleaved', 'cap_holdout'], epochs: 2  
parameters: surrogate 8401, classifier 8353  
gate: for every seed x split: pooled eta of the surrogate's measured picks on the held-out views >= 0.5, and surrogate scoring is at least 100 times faster per candidate than build-and-trace  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 0/4 seed x split units pass**

## Measured costs on the held-out views

The surrogate's eta is the gate's. Its best constant is 0 and its oracle is 1. The classifier is reported and decides nothing.

| split | seed | surrogate eta | classifier eta | surrogate / SAH | classifier / SAH | constant / SAH | oracle / SAH | surrogate eta, SAH = 0 | classifier eta, SAH = 0 | degenerate picks (surrogate / classifier) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | -0.7346 | 0.0155 | 1.03323 | 1.00370 | 1.00431 | 0.96495 | -0.9480 | -0.1057 | 0 / 12 |
| interleaved | 7 | -0.1996 | -1.2941 | 1.01217 | 1.05526 | 1.00431 | 0.96495 | -0.3472 | -1.5764 | 0 / 0 |
| cap_holdout | 1337 | -1.9995 | -0.1409 | 1.05001 | 1.00110 | 0.99740 | 0.97108 | -1.7293 | -0.0382 | 0 / 10 |
| cap_holdout | 7 | -1.0309 | -2.1902 | 1.02452 | 1.05502 | 0.99740 | 0.97108 | -0.8480 | -1.9028 | 0 / 0 |

**The gate does not compare against SAH.** Eta runs from the best constant cell to the oracle, and the best constant cell can cost more than SAH, so a PASS with surrogate / SAH above 1.0 means the surrogate beat a fixed cell and still cost more than a plain SAH tree. A degenerate pick is a rejected split: its cost is the SAH tree's, flagged by the tool.

## Speedup (gated), on a machine that passed the preflight

| split | seed | speedup (GATE) | build and trace, us per candidate | surrogate, us per candidate | surrogate, us per view (all candidates) | classifier, us per view | views timed |
|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 5264 | 2243 | 0.426 | 52 | 16 | 4 |
| interleaved | 7 | 4538 | 1932 | 0.426 | 51 | 16 | 4 |
| cap_holdout | 1337 | 5549 | 2442 | 0.440 | 53 | 16 | 4 |
| cap_holdout | 7 | 4465 | 1926 | 0.431 | 52 | 16 | 4 |

One thread each. Build and trace is the difference between two nosp_pred_eval runs, with and without the planes, so it holds one candidate's build and trace and none of the tool's load time. The surrogate's side is one view's pick() in Python and ONNX Runtime, divided by the candidates. The speedup says scoring is cheaper; it says nothing about whether the scores are good. That is the eta.
