# nosp_pred_eval (tree) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 100 |
| etaPooled (GATE) | -0.964237 |
| costRatio (GATE, < 1) | 1.019883 |
| oracleCostRatio | 0.979380 |
| meanEta | -1.485379 |
| medianEta | -0.758585 |
| p10Eta | -3.705413 |
| regressionCount (pred > SAH) | 89 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 84 |
| population b meanEta | -0.950308 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
