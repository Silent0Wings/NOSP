# nosp_pred_eval (tree) -- interleaved fixed tree of view 133 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -1.064043 |
| costRatio (GATE, < 1) | 1.023088 |
| oracleCostRatio | 0.978301 |
| meanEta | -1.737704 |
| medianEta | -0.954197 |
| p10Eta | -3.431121 |
| regressionCount (pred > SAH) | 614 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -1.068233 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
