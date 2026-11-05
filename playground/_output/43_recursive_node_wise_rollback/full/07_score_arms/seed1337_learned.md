# nosp_pred_eval (tree) -- seed1337_learned

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | 0.037725 |
| costRatio (GATE, < 1) | 0.999294 |
| oracleCostRatio | 0.981292 |
| meanEta | 0.033914 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 51 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | 0.039898 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
