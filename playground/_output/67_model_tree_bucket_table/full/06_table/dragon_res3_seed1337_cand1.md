# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -0.220885 |
| costRatio (GATE, < 1) | 1.006952 |
| oracleCostRatio | 0.968527 |
| meanEta | -0.337600 |
| medianEta | -0.248393 |
| p10Eta | -1.141453 |
| regressionCount (pred > SAH) | 529 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 759 |
| population b meanEta | -0.309803 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
