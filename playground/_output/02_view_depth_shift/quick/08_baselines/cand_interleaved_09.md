# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.560698 |
| costRatio (GATE, < 1) | 1.068173 |
| oracleCostRatio | 1.019146 |
| meanEta | -4.252702 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 72 |
| degenerateCount | 109 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.357448 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
