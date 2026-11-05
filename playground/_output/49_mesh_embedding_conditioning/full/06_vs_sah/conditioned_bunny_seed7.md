# nosp_pred_eval (tree) -- conditioned_bunny_seed7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 240 |
| etaPooled (GATE) | -6.404423 |
| costRatio (GATE, < 1) | 1.124155 |
| oracleCostRatio | 0.980614 |
| meanEta | -9.814086 |
| medianEta | -6.316019 |
| p10Eta | -17.547782 |
| regressionCount (pred > SAH) | 240 |
| degenerateCount | 17 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 205 |
| population b meanEta | -6.223541 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
