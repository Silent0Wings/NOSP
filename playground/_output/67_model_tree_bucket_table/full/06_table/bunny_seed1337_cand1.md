# nosp_pred_eval (tree) -- bunny_seed1337_cand1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 768 |
| etaPooled (GATE) | -1.121108 |
| costRatio (GATE, < 1) | 1.021185 |
| oracleCostRatio | 0.981104 |
| meanEta | -2.967254 |
| medianEta | -1.065742 |
| p10Eta | -3.259582 |
| regressionCount (pred > SAH) | 739 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 638 |
| population b meanEta | -1.097507 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
