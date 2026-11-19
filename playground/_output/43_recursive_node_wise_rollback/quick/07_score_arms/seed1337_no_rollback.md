# nosp_pred_eval (tree) -- seed1337_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.162037 |
| costRatio (GATE, < 1) | 1.013068 |
| oracleCostRatio | 0.919351 |
| meanEta | -0.310701 |
| medianEta | -0.061514 |
| p10Eta | -0.870589 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.310701 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
