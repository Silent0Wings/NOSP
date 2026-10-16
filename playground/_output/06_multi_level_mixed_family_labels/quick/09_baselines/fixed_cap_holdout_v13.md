# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 13 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.623029 |
| costRatio (GATE, < 1) | 1.048200 |
| oracleCostRatio | 0.922637 |
| meanEta | -2.404416 |
| medianEta | -0.588209 |
| p10Eta | -2.387578 |
| regressionCount (pred > SAH) | 26 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.812952 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
