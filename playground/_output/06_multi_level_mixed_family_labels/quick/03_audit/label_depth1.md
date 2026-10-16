# nosp_pred_eval (tree) -- label tree depth <= 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 40 |
| etaPooled (GATE) | 0.545078 |
| costRatio (GATE, < 1) | 0.955806 |
| oracleCostRatio | 0.918922 |
| meanEta | 0.307603 |
| medianEta | 0.548592 |
| p10Eta | 0.101874 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 39 |
| population b meanEta | 0.536639 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
