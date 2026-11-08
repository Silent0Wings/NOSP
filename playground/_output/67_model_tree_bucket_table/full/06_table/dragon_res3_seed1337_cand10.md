# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand10

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 287 |
| etaPooled (GATE) | -0.289268 |
| costRatio (GATE, < 1) | 1.009988 |
| oracleCostRatio | 0.965470 |
| meanEta | -0.434685 |
| medianEta | -0.382991 |
| p10Eta | -1.209629 |
| regressionCount (pred > SAH) | 210 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 283 |
| population b meanEta | -0.399358 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
