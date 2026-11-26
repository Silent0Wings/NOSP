# nosp_pred_eval (root) -- early_seed1337 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.368647 |
| costRatio (GATE, < 1) | 1.022374 |
| oracleCostRatio | 0.939308 |
| meanEta | -3.947777 |
| medianEta | 0.000000 |
| p10Eta | -7.723077 |
| regressionCount (pred > SAH) | 381 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 364 |
| population b meanEta | -0.640103 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
