# nosp_pred_eval (root) -- interleaved_oracle

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 648 |
| etaPooled (GATE) | 1.000000 |
| costRatio (GATE, < 1) | 0.985248 |
| oracleCostRatio | 0.985248 |
| meanEta | 0.907407 |
| medianEta | 1.000000 |
| p10Eta | 1.000000 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 330 |
| population b meanEta | 1.000000 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
