# nosp_pred_eval (tree) -- interleaved fixed tree of view 1 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -2.440892 |
| costRatio (GATE, < 1) | 1.052964 |
| oracleCostRatio | 0.978301 |
| meanEta | -4.154626 |
| medianEta | -2.407101 |
| p10Eta | -6.387054 |
| regressionCount (pred > SAH) | 787 |
| degenerateCount | 704 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -2.473129 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
