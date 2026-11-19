# nosp_pred_eval (root) -- bunny_cap_holdout_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | 0.090064 |
| costRatio (GATE, < 1) | 0.997396 |
| oracleCostRatio | 0.971083 |
| meanEta | 0.214112 |
| medianEta | 0.113300 |
| p10Eta | -0.061270 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | 0.113982 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
