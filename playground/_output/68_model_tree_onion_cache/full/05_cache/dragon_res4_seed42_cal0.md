# nosp_pred_eval (tree) -- dragon_res4_seed42_cal0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.091642 |
| costRatio (GATE, < 1) | 0.996167 |
| oracleCostRatio | 0.958176 |
| meanEta | 0.059754 |
| medianEta | 0.153846 |
| p10Eta | -0.494164 |
| regressionCount (pred > SAH) | 44 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | 0.072559 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
