# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 2.991088 |
| costRatio (GATE, < 1) | 1.057268 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.518026 |
| medianEta | 0.000000 |
| p10Eta | -0.597861 |
| regressionCount (pred > SAH) | 94 |
| degenerateCount | 91 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.409512 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
