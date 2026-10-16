# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.567214 |
| costRatio (GATE, < 1) | 1.073044 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.289569 |
| medianEta | 0.000000 |
| p10Eta | -0.810528 |
| regressionCount (pred > SAH) | 96 |
| degenerateCount | 60 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.725525 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
