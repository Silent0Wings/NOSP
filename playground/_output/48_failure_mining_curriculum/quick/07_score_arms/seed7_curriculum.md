# nosp_pred_eval (tree) -- seed7_curriculum

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.017196 |
| costRatio (GATE, < 1) | 0.998613 |
| oracleCostRatio | 0.919351 |
| meanEta | -0.207732 |
| medianEta | 0.000000 |
| p10Eta | -0.917647 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 4 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.207732 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
