# nosp_pred_eval (tree) -- interleaved fixed tree of view 33 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.241801 |
| costRatio (GATE, < 1) | 1.019150 |
| oracleCostRatio | 0.920804 |
| meanEta | -0.886447 |
| medianEta | -0.261550 |
| p10Eta | -1.072522 |
| regressionCount (pred > SAH) | 24 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.441263 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
