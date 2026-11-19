# nosp_pred_eval (root) -- dragon_res3_cap_holdout_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | 0.624563 |
| costRatio (GATE, < 1) | 0.982128 |
| oracleCostRatio | 0.971385 |
| meanEta | 0.207000 |
| medianEta | 0.514024 |
| p10Eta | -0.995829 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | 0.315067 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
