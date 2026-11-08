# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.595354 |
| costRatio (GATE, < 1) | 0.988346 |
| oracleCostRatio | 0.980425 |
| meanEta | 0.042008 |
| medianEta | 0.520390 |
| p10Eta | -0.808951 |
| regressionCount (pred > SAH) | 238 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 600 |
| population b meanEta | 0.468223 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
