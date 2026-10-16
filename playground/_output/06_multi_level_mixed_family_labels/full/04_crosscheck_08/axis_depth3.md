# nosp_pred_eval (tree) -- axis-only label tree depth <= 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 1000 |
| etaPooled (GATE) | 0.877396 |
| costRatio (GATE, < 1) | 0.981101 |
| oracleCostRatio | 0.978461 |
| meanEta | 0.907173 |
| medianEta | 0.919588 |
| p10Eta | 0.524150 |
| regressionCount (pred > SAH) | 18 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 884 |
| population b meanEta | 0.878391 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
