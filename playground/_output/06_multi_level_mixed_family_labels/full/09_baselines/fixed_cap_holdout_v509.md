# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 509 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.236252 |
| costRatio (GATE, < 1) | 1.005061 |
| oracleCostRatio | 0.978579 |
| meanEta | -0.482838 |
| medianEta | -0.334981 |
| p10Eta | -1.556382 |
| regressionCount (pred > SAH) | 434 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.251009 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
