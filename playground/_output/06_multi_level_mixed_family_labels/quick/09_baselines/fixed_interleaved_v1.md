# nosp_pred_eval (tree) -- interleaved fixed tree of view 1 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.374769 |
| costRatio (GATE, < 1) | 1.029680 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.129662 |
| medianEta | -0.319001 |
| p10Eta | -1.706162 |
| regressionCount (pred > SAH) | 24 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.549205 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
