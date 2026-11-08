# nosp_pred_eval (tree) -- dragon_res4_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | 0.137070 |
| costRatio (GATE, < 1) | 0.994319 |
| oracleCostRatio | 0.958555 |
| meanEta | 0.085716 |
| medianEta | 0.217121 |
| p10Eta | -0.657034 |
| regressionCount (pred > SAH) | 87 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 256 |
| population b meanEta | 0.085716 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
