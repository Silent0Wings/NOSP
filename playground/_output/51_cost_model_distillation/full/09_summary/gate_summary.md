# 51_cost_model_distillation - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 7, 42], splits: ['interleaved', 'cap_holdout'], epochs: 60  
parameters: surrogate 8401, classifier 8353  
gate: for every seed x split: pooled eta of the surrogate's measured picks on the held-out views >= 0.5, and surrogate scoring is at least 100 times faster per candidate than build-and-trace  
PROVISIONAL: the gate's thresholds await owner confirmation.

**Verdict: FAIL - 2/6 seed x split units pass**

## Measured costs on the held-out views

The surrogate's eta is the gate's. Its best constant is 0 and its oracle is 1. The classifier is reported and decides nothing.

| split | seed | surrogate eta | classifier eta | surrogate / SAH | classifier / SAH | constant / SAH | oracle / SAH | surrogate eta, SAH = 0 | classifier eta, SAH = 0 | degenerate picks (surrogate / classifier) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.5599 | 0.7217 | 0.99201 | 0.98962 | 1.00029 | 0.98550 | 0.5510 | 0.7161 | 0 / 0 |
| interleaved | 7 | 0.5245 | 0.7614 | 0.99254 | 0.98903 | 1.00029 | 0.98550 | 0.5148 | 0.7566 | 0 / 0 |
| interleaved | 42 | 0.4980 | 0.7603 | 0.99293 | 0.98905 | 1.00029 | 0.98550 | 0.4878 | 0.7554 | 0 / 0 |
| cap_holdout | 1337 | 0.0914 | 0.1606 | 0.99843 | 0.99752 | 0.99963 | 0.98647 | 0.1161 | 0.1834 | 0 / 0 |
| cap_holdout | 7 | -0.2421 | 0.1648 | 1.00282 | 0.99746 | 0.99963 | 0.98647 | -0.2083 | 0.1875 | 0 / 0 |
| cap_holdout | 42 | 0.0988 | 0.1834 | 0.99833 | 0.99722 | 0.99963 | 0.98647 | 0.1233 | 0.2056 | 0 / 0 |

**The gate does not compare against SAH.** Eta runs from the best constant cell to the oracle, and the best constant cell can cost more than SAH, so a PASS with surrogate / SAH above 1.0 means the surrogate beat a fixed cell and still cost more than a plain SAH tree. A degenerate pick is a rejected split: its cost is the SAH tree's, flagged by the tool.

## Speedup (gated), on a machine that passed the preflight

| split | seed | speedup (GATE) | build and trace, us per candidate | surrogate, us per candidate | surrogate, us per view (all candidates) | classifier, us per view | views timed |
|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 5906 | 2450 | 0.415 | 50 | 16 | 32 |
| interleaved | 7 | 5817 | 2432 | 0.418 | 51 | 16 | 32 |
| interleaved | 42 | 6253 | 2599 | 0.416 | 50 | 16 | 32 |
| cap_holdout | 1337 | 5296 | 2226 | 0.420 | 51 | 16 | 32 |
| cap_holdout | 7 | 5644 | 2381 | 0.422 | 51 | 16 | 32 |
| cap_holdout | 42 | 5551 | 2312 | 0.417 | 50 | 15 | 32 |

One thread each. Build and trace is the difference between two nosp_pred_eval runs, with and without the planes, so it holds one candidate's build and trace and none of the tool's load time. The surrogate's side is one view's pick() in Python and ONNX Runtime, divided by the candidates. The speedup says scoring is cheaper; it says nothing about whether the scores are good. That is the eta.
