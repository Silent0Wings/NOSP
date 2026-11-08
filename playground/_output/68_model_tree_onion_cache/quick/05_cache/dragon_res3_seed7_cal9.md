# nosp_pred_eval (tree) -- dragon_res3_seed7_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.606365 |
| costRatio (GATE, < 1) | 1.053227 |
| oracleCostRatio | 0.912219 |
| meanEta | -0.906194 |
| medianEta | 0.011764 |
| p10Eta | -2.211507 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.906194 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
