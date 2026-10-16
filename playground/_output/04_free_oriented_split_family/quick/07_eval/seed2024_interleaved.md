# nosp_pred_eval (root) -- interleaved seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -0.386838 |
| costRatio (GATE, < 1) | 1.011130 |
| oracleCostRatio | 0.971229 |
| meanEta | -0.266358 |
| medianEta | 0.107876 |
| p10Eta | -1.730403 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 19 |
| population b meanEta | -0.388873 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
