# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 2.848563 |
| costRatio (GATE, < 1) | 1.058328 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.087870 |
| medianEta | 0.000000 |
| p10Eta | -0.263227 |
| regressionCount (pred > SAH) | 75 |
| degenerateCount | 91 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.468160 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
