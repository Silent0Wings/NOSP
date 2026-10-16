# nosp_pred_eval (root) -- cap_holdout best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 1.363212 |
| costRatio (GATE, < 1) | 1.032360 |
| oracleCostRatio | 1.023738 |
| meanEta | -0.808449 |
| medianEta | 0.000000 |
| p10Eta | -0.149296 |
| regressionCount (pred > SAH) | 16 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 10 |
| population b meanEta | 0.301296 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
