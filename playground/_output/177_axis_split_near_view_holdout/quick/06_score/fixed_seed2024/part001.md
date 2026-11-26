# nosp_pred_eval (root) -- fixed_seed2024 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 210 |
| etaPooled (GATE) | -0.547268 |
| costRatio (GATE, < 1) | 1.007352 |
| oracleCostRatio | 0.986565 |
| meanEta | -0.097817 |
| medianEta | 0.000000 |
| p10Eta | -2.000000 |
| regressionCount (pred > SAH) | 85 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 120 |
| population b meanEta | -0.612847 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
