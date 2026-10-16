# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.613693 |
| costRatio (GATE, < 1) | 1.069188 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.012618 |
| medianEta | 0.000000 |
| p10Eta | -1.022277 |
| regressionCount (pred > SAH) | 105 |
| degenerateCount | 78 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.559682 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
