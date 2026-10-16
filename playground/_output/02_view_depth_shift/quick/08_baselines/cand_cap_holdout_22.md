# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.266664 |
| costRatio (GATE, < 1) | 1.066890 |
| oracleCostRatio | 1.020476 |
| meanEta | -1.830966 |
| medianEta | 0.000000 |
| p10Eta | -1.541585 |
| regressionCount (pred > SAH) | 131 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.749433 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
