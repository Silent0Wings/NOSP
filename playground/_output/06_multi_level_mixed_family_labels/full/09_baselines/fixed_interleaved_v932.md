# nosp_pred_eval (tree) -- interleaved fixed tree of view 932 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.563747 |
| costRatio (GATE, < 1) | 1.012233 |
| oracleCostRatio | 0.978301 |
| meanEta | -0.941304 |
| medianEta | -0.550099 |
| p10Eta | -2.476236 |
| regressionCount (pred > SAH) | 571 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -0.564564 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
