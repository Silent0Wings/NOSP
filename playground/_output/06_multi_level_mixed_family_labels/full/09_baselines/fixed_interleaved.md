# nosp_pred_eval (tree) -- interleaved best fixed tree

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 100 |
| etaPooled (GATE) | 0.075260 |
| costRatio (GATE, < 1) | 0.998448 |
| oracleCostRatio | 0.979380 |
| meanEta | 0.017205 |
| medianEta | 0.143454 |
| p10Eta | -0.875437 |
| regressionCount (pred > SAH) | 39 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 84 |
| population b meanEta | 0.116231 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
