# nosp_pred_eval (tree) -- cap_holdout best fixed tree

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 5 |
| etaPooled (GATE) | 0.196392 |
| costRatio (GATE, < 1) | 0.983601 |
| oracleCostRatio | 0.916498 |
| meanEta | 0.133310 |
| medianEta | 0.131868 |
| p10Eta | -0.167221 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 5 |
| population b meanEta | 0.133310 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
