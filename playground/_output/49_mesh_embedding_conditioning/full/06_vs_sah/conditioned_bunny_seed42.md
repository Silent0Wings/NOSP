# nosp_pred_eval (tree) -- conditioned_bunny_seed42

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 240 |
| etaPooled (GATE) | -2.689426 |
| costRatio (GATE, < 1) | 1.052137 |
| oracleCostRatio | 0.980614 |
| meanEta | -4.432588 |
| medianEta | -2.645838 |
| p10Eta | -9.041183 |
| regressionCount (pred > SAH) | 233 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 205 |
| population b meanEta | -2.688113 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
