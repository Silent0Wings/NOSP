# nosp_pred_eval (root) -- fixed_seed23 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.800947 |
| costRatio (GATE, < 1) | 0.951978 |
| oracleCostRatio | 0.940043 |
| meanEta | -1.495893 |
| medianEta | 1.000000 |
| p10Eta | -0.381950 |
| regressionCount (pred > SAH) | 89 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 312 |
| population b meanEta | 0.556268 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
