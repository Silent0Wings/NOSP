# nosp_pred_eval (tree) -- seed7_oracle

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.223545 |
| costRatio (GATE, < 1) | 0.981971 |
| oracleCostRatio | 0.919351 |
| meanEta | 0.127595 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 0 |
| degenerateCount | 5 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | 0.127595 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
