# nosp_pred_eval (tree) -- dragon_res4_seed42_cal7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.847678 |
| costRatio (GATE, < 1) | 1.073515 |
| oracleCostRatio | 0.913275 |
| meanEta | -1.122930 |
| medianEta | -0.940118 |
| p10Eta | -1.995507 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -1.122930 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
