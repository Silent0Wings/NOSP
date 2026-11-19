# nosp_pred_eval (tree) -- dragon_res4_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.016306 |
| costRatio (GATE, < 1) | 1.000676 |
| oracleCostRatio | 0.958555 |
| meanEta | -0.058273 |
| medianEta | 0.047287 |
| p10Eta | -0.742828 |
| regressionCount (pred > SAH) | 120 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 256 |
| population b meanEta | -0.058273 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
