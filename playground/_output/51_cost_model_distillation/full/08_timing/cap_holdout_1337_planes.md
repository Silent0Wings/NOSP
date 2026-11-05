# nosp_pred_eval (root) -- cap_holdout_1337_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | 0.394878 |
| costRatio (GATE, < 1) | 0.994242 |
| oracleCostRatio | 0.985417 |
| meanEta | -0.052502 |
| medianEta | 0.247178 |
| p10Eta | -1.545617 |
| regressionCount (pred > SAH) | 11 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 20 |
| population b meanEta | 0.240392 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
