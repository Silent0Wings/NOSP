# nosp_pred_eval (tree) -- dragon_res4_seed1337_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.113532 |
| costRatio (GATE, < 1) | 1.004705 |
| oracleCostRatio | 0.958555 |
| meanEta | -0.189595 |
| medianEta | -0.089402 |
| p10Eta | -0.856968 |
| regressionCount (pred > SAH) | 146 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 256 |
| population b meanEta | -0.189595 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
