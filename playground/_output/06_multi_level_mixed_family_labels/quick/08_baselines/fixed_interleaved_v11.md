# nosp_pred_eval (tree) -- interleaved fixed tree of view 11 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.406801 |
| costRatio (GATE, < 1) | 1.032217 |
| oracleCostRatio | 0.920804 |
| meanEta | -1.831625 |
| medianEta | -0.411969 |
| p10Eta | -1.109202 |
| regressionCount (pred > SAH) | 25 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.457275 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
