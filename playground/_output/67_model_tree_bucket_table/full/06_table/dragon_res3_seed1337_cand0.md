# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -0.231957 |
| costRatio (GATE, < 1) | 1.007300 |
| oracleCostRatio | 0.968527 |
| meanEta | -0.353734 |
| medianEta | -0.259985 |
| p10Eta | -1.098194 |
| regressionCount (pred > SAH) | 527 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 759 |
| population b meanEta | -0.326898 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
