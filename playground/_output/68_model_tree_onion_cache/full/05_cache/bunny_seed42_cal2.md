# nosp_pred_eval (tree) -- bunny_seed42_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.234943 |
| costRatio (GATE, < 1) | 1.021690 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.931628 |
| medianEta | -1.351353 |
| p10Eta | -4.043497 |
| regressionCount (pred > SAH) | 113 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.132057 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
