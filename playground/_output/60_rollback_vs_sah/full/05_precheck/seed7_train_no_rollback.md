# nosp_pred_eval (tree) -- seed7_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -1.266953 |
| costRatio (GATE, < 1) | 1.023941 |
| oracleCostRatio | 0.981104 |
| meanEta | -2.891637 |
| medianEta | -1.199536 |
| p10Eta | -3.281336 |
| regressionCount (pred > SAH) | 755 |
| degenerateCount | 17 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 638 |
| population b meanEta | -1.231241 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
