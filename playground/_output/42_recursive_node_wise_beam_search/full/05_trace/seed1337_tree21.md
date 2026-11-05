# nosp_pred_eval (tree) -- seed1337_tree21

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -2.535857 |
| costRatio (GATE, < 1) | 1.047442 |
| oracleCostRatio | 0.981292 |
| meanEta | -4.819710 |
| medianEta | -2.551570 |
| p10Eta | -8.887082 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -2.562081 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
