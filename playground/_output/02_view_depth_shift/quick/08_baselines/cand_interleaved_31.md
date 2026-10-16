# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.048730 |
| costRatio (GATE, < 1) | 1.058371 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.483784 |
| medianEta | 0.000000 |
| p10Eta | -0.479474 |
| regressionCount (pred > SAH) | 87 |
| degenerateCount | 100 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.518355 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
