# nosp_pred_eval (tree) -- dragon_res4_seed42_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.555418 |
| costRatio (GATE, < 1) | 1.048169 |
| oracleCostRatio | 0.913275 |
| meanEta | -0.944142 |
| medianEta | -0.940118 |
| p10Eta | -1.995507 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.944142 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
