# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 57 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -1.285013 |
| costRatio (GATE, < 1) | 1.027527 |
| oracleCostRatio | 0.978579 |
| meanEta | -2.379716 |
| medianEta | -1.535090 |
| p10Eta | -3.885041 |
| regressionCount (pred > SAH) | 555 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -1.324045 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
