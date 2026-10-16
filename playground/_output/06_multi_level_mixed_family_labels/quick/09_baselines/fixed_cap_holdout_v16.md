# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 16 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.945558 |
| costRatio (GATE, < 1) | 1.073151 |
| oracleCostRatio | 0.922637 |
| meanEta | -3.205471 |
| medianEta | -1.005205 |
| p10Eta | -2.779803 |
| regressionCount (pred > SAH) | 23 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -1.275627 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
