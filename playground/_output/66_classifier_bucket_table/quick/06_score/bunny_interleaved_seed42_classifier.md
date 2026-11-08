# nosp_pred_eval (root) -- bunny_interleaved_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.053116 |
| costRatio (GATE, < 1) | 1.036915 |
| oracleCostRatio | 0.964947 |
| meanEta | -1.628344 |
| medianEta | 0.000000 |
| p10Eta | -2.767213 |
| regressionCount (pred > SAH) | 9 |
| degenerateCount | 4 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.588716 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
