# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.395985 |
| costRatio (GATE, < 1) | 1.015159 |
| oracleCostRatio | 0.961717 |
| meanEta | -0.335362 |
| medianEta | 0.022427 |
| p10Eta | -1.850641 |
| regressionCount (pred > SAH) | 9 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.348763 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
