# nosp_pred_eval (tree) -- bunny_seed7_cal8

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.116433 |
| costRatio (GATE, < 1) | 1.019608 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.791266 |
| medianEta | -1.077920 |
| p10Eta | -3.277577 |
| regressionCount (pred > SAH) | 107 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -0.991340 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
