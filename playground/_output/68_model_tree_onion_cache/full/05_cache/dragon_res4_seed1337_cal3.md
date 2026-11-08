# nosp_pred_eval (tree) -- dragon_res4_seed1337_cal3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.066383 |
| costRatio (GATE, < 1) | 1.002776 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.160091 |
| medianEta | -0.077618 |
| p10Eta | -0.747373 |
| regressionCount (pred > SAH) | 69 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.137706 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
