# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 679 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.425091 |
| costRatio (GATE, < 1) | 1.009106 |
| oracleCostRatio | 0.978579 |
| meanEta | -0.771889 |
| medianEta | -0.451241 |
| p10Eta | -1.812205 |
| regressionCount (pred > SAH) | 512 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.431222 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
