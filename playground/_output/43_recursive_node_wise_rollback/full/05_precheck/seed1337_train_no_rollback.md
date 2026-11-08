# nosp_pred_eval (tree) -- seed1337_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 180 |
| etaPooled (GATE) | -1.355757 |
| costRatio (GATE, < 1) | 1.026587 |
| oracleCostRatio | 0.980389 |
| meanEta | -1.921713 |
| medianEta | -1.323354 |
| p10Eta | -3.159246 |
| regressionCount (pred > SAH) | 175 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 154 |
| population b meanEta | -1.286834 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
