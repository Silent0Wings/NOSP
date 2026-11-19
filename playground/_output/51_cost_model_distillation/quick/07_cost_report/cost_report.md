# 51_cost_model_distillation - measured costs (quick run)

| split | seed | surrogate eta | classifier eta | surrogate / SAH | classifier / SAH | constant / SAH | oracle / SAH | surrogate eta, SAH = 0 | classifier eta, SAH = 0 | degenerate picks (surrogate / classifier) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | -0.7346 | 0.0155 | 1.03323 | 1.00370 | 1.00431 | 0.96495 | -0.9480 | -0.1057 | 0 / 12 |
| interleaved | 7 | -0.1996 | -1.2941 | 1.01217 | 1.05526 | 1.00431 | 0.96495 | -0.3472 | -1.5764 | 0 / 0 |
| cap_holdout | 1337 | -1.9995 | -0.1409 | 1.05001 | 1.00110 | 0.99740 | 0.97108 | -1.7293 | -0.0382 | 0 / 10 |
| cap_holdout | 7 | -1.0309 | -2.1902 | 1.02452 | 1.05502 | 0.99740 | 0.97108 | -0.8480 | -1.9028 | 0 / 0 |

**The gate does not compare against SAH.** Eta runs from the best constant cell to the oracle, and the best constant cell can cost more than SAH, so a PASS with surrogate / SAH above 1.0 means the surrogate beat a fixed cell and still cost more than a plain SAH tree. A degenerate pick is a rejected split: its cost is the SAH tree's, flagged by the tool.
