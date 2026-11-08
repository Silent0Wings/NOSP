# nosp_pred_eval (tree) -- dragon_res3_seed42_cal3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.159687 |
| costRatio (GATE, < 1) | 1.014018 |
| oracleCostRatio | 0.912219 |
| meanEta | -0.348133 |
| medianEta | 0.205788 |
| p10Eta | -1.160822 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -0.348133 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
