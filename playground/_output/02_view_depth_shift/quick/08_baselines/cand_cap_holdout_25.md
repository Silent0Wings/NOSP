# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.225976 |
| costRatio (GATE, < 1) | 1.066056 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.690891 |
| medianEta | 0.000000 |
| p10Eta | -1.423568 |
| regressionCount (pred > SAH) | 112 |
| degenerateCount | 42 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.697765 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
