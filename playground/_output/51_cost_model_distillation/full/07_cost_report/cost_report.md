# 51_cost_model_distillation - measured costs (full run)

| split | seed | surrogate eta | classifier eta | surrogate / SAH | classifier / SAH | constant / SAH | oracle / SAH | surrogate eta, SAH = 0 | classifier eta, SAH = 0 | degenerate picks (surrogate / classifier) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 0.5599 | 0.7217 | 0.99201 | 0.98962 | 1.00029 | 0.98550 | 0.5510 | 0.7161 | 0 / 0 |
| interleaved | 7 | 0.5245 | 0.7614 | 0.99254 | 0.98903 | 1.00029 | 0.98550 | 0.5148 | 0.7566 | 0 / 0 |
| interleaved | 42 | 0.4980 | 0.7603 | 0.99293 | 0.98905 | 1.00029 | 0.98550 | 0.4878 | 0.7554 | 0 / 0 |
| cap_holdout | 1337 | 0.0914 | 0.1606 | 0.99843 | 0.99752 | 0.99963 | 0.98647 | 0.1161 | 0.1834 | 0 / 0 |
| cap_holdout | 7 | -0.2421 | 0.1648 | 1.00282 | 0.99746 | 0.99963 | 0.98647 | -0.2083 | 0.1875 | 0 / 0 |
| cap_holdout | 42 | 0.0988 | 0.1834 | 0.99833 | 0.99722 | 0.99963 | 0.98647 | 0.1233 | 0.2056 | 0 / 0 |

**The gate does not compare against SAH.** Eta runs from the best constant cell to the oracle, and the best constant cell can cost more than SAH, so a PASS with surrogate / SAH above 1.0 means the surrogate beat a fixed cell and still cost more than a plain SAH tree. A degenerate pick is a rejected split: its cost is the SAH tree's, flagged by the tool.
