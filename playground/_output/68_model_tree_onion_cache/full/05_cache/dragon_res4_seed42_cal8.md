# nosp_pred_eval (tree) -- dragon_res4_seed42_cal8

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.084364 |
| costRatio (GATE, < 1) | 0.996472 |
| oracleCostRatio | 0.958176 |
| meanEta | 0.042317 |
| medianEta | 0.098724 |
| p10Eta | -0.467412 |
| regressionCount (pred > SAH) | 47 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | 0.057737 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
