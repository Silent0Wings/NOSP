# nosp_pred_eval (tree) -- dragon_res4_seed42_cal1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.093579 |
| costRatio (GATE, < 1) | 0.996086 |
| oracleCostRatio | 0.958176 |
| meanEta | 0.059713 |
| medianEta | 0.153846 |
| p10Eta | -0.517340 |
| regressionCount (pred > SAH) | 42 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | 0.072517 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
