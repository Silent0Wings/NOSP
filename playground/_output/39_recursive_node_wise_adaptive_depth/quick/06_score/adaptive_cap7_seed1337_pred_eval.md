# nosp_pred_eval (tree) -- adaptive_cap7_seed1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.176257 |
| costRatio (GATE, < 1) | 1.014215 |
| oracleCostRatio | 0.919351 |
| meanEta | -0.152321 |
| medianEta | -0.084372 |
| p10Eta | -0.372591 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.152321 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
