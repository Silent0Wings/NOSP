# nosp_pred_eval (root) -- fixed_seed1337 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.425258 |
| costRatio (GATE, < 1) | 1.024334 |
| oracleCostRatio | 0.942778 |
| meanEta | -3.284495 |
| medianEta | 0.000000 |
| p10Eta | -5.877621 |
| regressionCount (pred > SAH) | 379 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 365 |
| population b meanEta | -0.573000 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
