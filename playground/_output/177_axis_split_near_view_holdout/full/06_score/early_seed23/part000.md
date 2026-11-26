# nosp_pred_eval (root) -- early_seed23 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.279953 |
| costRatio (GATE, < 1) | 0.993610 |
| oracleCostRatio | 0.977177 |
| meanEta | -8.852246 |
| medianEta | 0.608994 |
| p10Eta | -1.560451 |
| regressionCount (pred > SAH) | 123 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | 0.098502 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
