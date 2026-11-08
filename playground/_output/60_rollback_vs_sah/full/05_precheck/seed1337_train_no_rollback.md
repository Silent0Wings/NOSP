# nosp_pred_eval (tree) -- seed1337_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -1.372228 |
| costRatio (GATE, < 1) | 1.025930 |
| oracleCostRatio | 0.981104 |
| meanEta | -3.222504 |
| medianEta | -1.315161 |
| p10Eta | -3.615199 |
| regressionCount (pred > SAH) | 753 |
| degenerateCount | 16 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 638 |
| population b meanEta | -1.337211 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
