# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 2.705073 |
| costRatio (GATE, < 1) | 1.051791 |
| oracleCostRatio | 1.019146 |
| meanEta | 0.276945 |
| medianEta | 0.195838 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 50 |
| degenerateCount | 139 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.502941 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
