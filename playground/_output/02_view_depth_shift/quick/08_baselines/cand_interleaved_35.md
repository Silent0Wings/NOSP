# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 2.825609 |
| costRatio (GATE, < 1) | 1.054099 |
| oracleCostRatio | 1.019146 |
| meanEta | -1.855843 |
| medianEta | 0.000000 |
| p10Eta | -0.792080 |
| regressionCount (pred > SAH) | 78 |
| degenerateCount | 113 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.621449 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
