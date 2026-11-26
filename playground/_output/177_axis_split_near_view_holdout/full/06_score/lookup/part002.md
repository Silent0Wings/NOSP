# nosp_pred_eval (root) -- lookup part 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.939854 |
| costRatio (GATE, < 1) | 0.956938 |
| oracleCostRatio | 0.954182 |
| meanEta | 0.841832 |
| medianEta | 1.000000 |
| p10Eta | 0.274352 |
| regressionCount (pred > SAH) | 29 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 261 |
| population b meanEta | 0.841183 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
