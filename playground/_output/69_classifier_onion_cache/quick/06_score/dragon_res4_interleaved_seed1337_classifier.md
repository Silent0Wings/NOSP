# nosp_pred_eval (root) -- dragon_res4_interleaved_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.264696 |
| costRatio (GATE, < 1) | 1.016093 |
| oracleCostRatio | 0.939202 |
| meanEta | -0.127632 |
| medianEta | -0.027241 |
| p10Eta | -0.577466 |
| regressionCount (pred > SAH) | 10 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.286491 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
