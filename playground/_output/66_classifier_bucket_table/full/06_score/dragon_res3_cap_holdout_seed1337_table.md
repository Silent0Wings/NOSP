# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.628170 |
| costRatio (GATE, < 1) | 0.987704 |
| oracleCostRatio | 0.980425 |
| meanEta | 0.057944 |
| medianEta | 0.512708 |
| p10Eta | -0.824697 |
| regressionCount (pred > SAH) | 233 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 600 |
| population b meanEta | 0.494525 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
