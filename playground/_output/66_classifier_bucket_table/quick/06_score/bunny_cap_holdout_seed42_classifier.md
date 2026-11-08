# nosp_pred_eval (root) -- bunny_cap_holdout_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.860499 |
| costRatio (GATE, < 1) | 1.053800 |
| oracleCostRatio | 0.971083 |
| meanEta | -3.859482 |
| medianEta | -1.058566 |
| p10Eta | -11.595090 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | -0.880013 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
