# nosp_pred_eval (root) -- bunny_cap_holdout_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 972 |
| etaPooled (GATE) | 0.264389 |
| costRatio (GATE, < 1) | 0.996414 |
| oracleCostRatio | 0.986438 |
| meanEta | -0.134562 |
| medianEta | 0.201926 |
| p10Eta | -0.950295 |
| regressionCount (pred > SAH) | 352 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 577 |
| population b meanEta | 0.280937 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
