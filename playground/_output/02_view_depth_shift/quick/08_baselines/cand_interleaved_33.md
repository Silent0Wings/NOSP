# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 2.969794 |
| costRatio (GATE, < 1) | 1.056860 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.872399 |
| medianEta | 0.000000 |
| p10Eta | -0.767966 |
| regressionCount (pred > SAH) | 85 |
| degenerateCount | 104 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.613595 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
