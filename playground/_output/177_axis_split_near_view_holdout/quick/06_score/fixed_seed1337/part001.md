# nosp_pred_eval (root) -- fixed_seed1337 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 210 |
| etaPooled (GATE) | -0.254632 |
| costRatio (GATE, < 1) | 1.003421 |
| oracleCostRatio | 0.986565 |
| meanEta | 0.148016 |
| medianEta | 0.416667 |
| p10Eta | -1.000000 |
| regressionCount (pred > SAH) | 63 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 120 |
| population b meanEta | -0.315972 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
