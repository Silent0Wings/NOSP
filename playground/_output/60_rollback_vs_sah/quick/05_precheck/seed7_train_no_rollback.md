# nosp_pred_eval (tree) -- seed7_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.572220 |
| costRatio (GATE, < 1) | 1.040618 |
| oracleCostRatio | 0.929018 |
| meanEta | -0.848809 |
| medianEta | -0.219202 |
| p10Eta | -2.605268 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 4 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 18 |
| population b meanEta | -0.848809 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
