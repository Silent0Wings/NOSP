# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.885867 |
| costRatio (GATE, < 1) | 0.972166 |
| oracleCostRatio | 0.968580 |
| meanEta | 0.485884 |
| medianEta | 0.796871 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 105 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 715 |
| population b meanEta | 0.723104 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
