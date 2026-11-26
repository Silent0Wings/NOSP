# nosp_pred_eval (root) -- early_seed23 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.863449 |
| costRatio (GATE, < 1) | 0.970092 |
| oracleCostRatio | 0.965362 |
| meanEta | -1.016616 |
| medianEta | 1.000000 |
| p10Eta | -0.440861 |
| regressionCount (pred > SAH) | 127 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.842507 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
