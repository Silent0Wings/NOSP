# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 270 |
| etaPooled (GATE) | -0.695008 |
| costRatio (GATE, < 1) | 1.017583 |
| oracleCostRatio | 0.974702 |
| meanEta | -1.173083 |
| medianEta | 0.019041 |
| p10Eta | -2.795337 |
| regressionCount (pred > SAH) | 118 |
| degenerateCount | 18 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 171 |
| population b meanEta | -0.554284 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
