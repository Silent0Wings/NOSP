# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 360 |
| etaPooled (GATE) | -0.255466 |
| costRatio (GATE, < 1) | 1.005151 |
| oracleCostRatio | 0.979836 |
| meanEta | -1.470975 |
| medianEta | -0.062231 |
| p10Eta | -2.393482 |
| regressionCount (pred > SAH) | 223 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 196 |
| population b meanEta | 0.024580 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
