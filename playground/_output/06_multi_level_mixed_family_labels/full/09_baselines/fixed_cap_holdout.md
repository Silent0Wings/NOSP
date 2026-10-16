# nosp_pred_eval (tree) -- cap_holdout best fixed tree

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 150 |
| etaPooled (GATE) | -0.386765 |
| costRatio (GATE, < 1) | 1.008956 |
| oracleCostRatio | 0.976845 |
| meanEta | -0.490678 |
| medianEta | -0.360531 |
| p10Eta | -1.043980 |
| regressionCount (pred > SAH) | 134 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 138 |
| population b meanEta | -0.417839 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
