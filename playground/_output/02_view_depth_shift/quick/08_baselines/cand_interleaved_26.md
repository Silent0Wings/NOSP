# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.316347 |
| costRatio (GATE, < 1) | 1.063495 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.575970 |
| medianEta | 0.000000 |
| p10Eta | -1.254934 |
| regressionCount (pred > SAH) | 119 |
| degenerateCount | 62 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.750502 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
