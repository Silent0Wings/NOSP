# nosp_pred_eval (tree) -- seed1337_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.016106 |
| costRatio (GATE, < 1) | 1.001143 |
| oracleCostRatio | 0.929018 |
| meanEta | -0.012302 |
| medianEta | 0.000000 |
| p10Eta | -0.040860 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 15 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 18 |
| population b meanEta | -0.012302 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
