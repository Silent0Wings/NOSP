# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand8

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 371 |
| etaPooled (GATE) | -0.229886 |
| costRatio (GATE, < 1) | 1.007780 |
| oracleCostRatio | 0.966156 |
| meanEta | -0.387267 |
| medianEta | -0.290546 |
| p10Eta | -1.048103 |
| regressionCount (pred > SAH) | 267 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 364 |
| population b meanEta | -0.332568 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
