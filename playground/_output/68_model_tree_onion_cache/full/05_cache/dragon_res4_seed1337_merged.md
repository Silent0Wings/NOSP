# nosp_pred_eval (tree) -- dragon_res4_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.109583 |
| costRatio (GATE, < 1) | 1.004542 |
| oracleCostRatio | 0.958555 |
| meanEta | -0.181904 |
| medianEta | -0.087459 |
| p10Eta | -0.885897 |
| regressionCount (pred > SAH) | 147 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 256 |
| population b meanEta | -0.181904 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
