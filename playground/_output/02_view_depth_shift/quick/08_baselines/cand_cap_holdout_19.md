# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.400182 |
| costRatio (GATE, < 1) | 1.069624 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.542331 |
| medianEta | 0.000000 |
| p10Eta | -1.252470 |
| regressionCount (pred > SAH) | 119 |
| degenerateCount | 34 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.640284 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
