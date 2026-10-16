# nosp_pred_eval (tree) -- interleaved fixed tree of view 666 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.552444 |
| costRatio (GATE, < 1) | 1.011987 |
| oracleCostRatio | 0.978301 |
| meanEta | -0.889066 |
| medianEta | -0.659335 |
| p10Eta | -1.852628 |
| regressionCount (pred > SAH) | 646 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -0.579184 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
