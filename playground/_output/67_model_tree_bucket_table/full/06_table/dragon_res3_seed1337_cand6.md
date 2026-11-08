# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 609 |
| etaPooled (GATE) | -0.226229 |
| costRatio (GATE, < 1) | 1.007299 |
| oracleCostRatio | 0.967737 |
| meanEta | -0.355598 |
| medianEta | -0.246790 |
| p10Eta | -1.098167 |
| regressionCount (pred > SAH) | 408 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 601 |
| population b meanEta | -0.320480 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
