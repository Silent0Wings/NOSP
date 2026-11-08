# nosp_pred_eval (tree) -- dragon_res4_seed42_cal3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.075342 |
| costRatio (GATE, < 1) | 0.996849 |
| oracleCostRatio | 0.958176 |
| meanEta | 0.032619 |
| medianEta | 0.141173 |
| p10Eta | -0.532360 |
| regressionCount (pred > SAH) | 48 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | 0.045186 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
