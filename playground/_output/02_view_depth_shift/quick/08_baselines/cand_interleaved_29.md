# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.124578 |
| costRatio (GATE, < 1) | 1.059823 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.902072 |
| medianEta | 0.000000 |
| p10Eta | -1.176710 |
| regressionCount (pred > SAH) | 105 |
| degenerateCount | 81 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.646818 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
