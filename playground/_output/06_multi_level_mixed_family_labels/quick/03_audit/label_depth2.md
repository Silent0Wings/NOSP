# nosp_pred_eval (tree) -- label tree depth <= 2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 40 |
| etaPooled (GATE) | 0.801477 |
| costRatio (GATE, < 1) | 0.935018 |
| oracleCostRatio | 0.918922 |
| meanEta | 0.722735 |
| medianEta | 0.840109 |
| p10Eta | 0.566000 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 39 |
| population b meanEta | 0.805368 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
