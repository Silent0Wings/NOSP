# nosp_pred_eval (root) -- PCA family best offset

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 1.000000 |
| costRatio (GATE, < 1) | 1.030956 |
| oracleCostRatio | 1.030956 |
| meanEta | 0.170000 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 498 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | 1.000000 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
