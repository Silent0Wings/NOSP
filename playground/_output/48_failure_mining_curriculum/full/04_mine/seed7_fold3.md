# nosp_pred_eval (tree) -- seed7_fold3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -1.031792 |
| costRatio (GATE, < 1) | 1.019011 |
| oracleCostRatio | 0.981574 |
| meanEta | -1.365812 |
| medianEta | -1.034295 |
| p10Eta | -2.461359 |
| regressionCount (pred > SAH) | 31 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | -1.082875 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
