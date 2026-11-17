# nosp_pred_eval (root) -- grid_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.166460 |
| costRatio (GATE, < 1) | 1.001901 |
| oracleCostRatio | 0.988581 |
| meanEta | -1.669066 |
| medianEta | 0.000000 |
| p10Eta | -3.583244 |
| regressionCount (pred > SAH) | 374 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 237 |
| population b meanEta | 0.190681 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
