# nosp_pred_eval (tree) -- seed7_fold1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -0.942282 |
| costRatio (GATE, < 1) | 1.019381 |
| oracleCostRatio | 0.979431 |
| meanEta | -1.306075 |
| medianEta | -0.842790 |
| p10Eta | -2.623529 |
| regressionCount (pred > SAH) | 34 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | -0.939843 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
