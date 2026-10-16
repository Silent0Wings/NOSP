# nosp_pred_eval (tree) -- interleaved fixed tree of view 16 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.941986 |
| costRatio (GATE, < 1) | 1.074601 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.931174 |
| medianEta | -0.954686 |
| p10Eta | -2.025624 |
| regressionCount (pred > SAH) | 27 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -1.241494 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
