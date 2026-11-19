# nosp_pred_eval (tree) -- cap_holdout seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 150 |
| etaPooled (GATE) | -2.228629 |
| costRatio (GATE, < 1) | 1.051604 |
| oracleCostRatio | 0.976845 |
| meanEta | -2.947754 |
| medianEta | -2.128365 |
| p10Eta | -5.497480 |
| regressionCount (pred > SAH) | 147 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 138 |
| population b meanEta | -2.434537 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
