# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.420428 |
| costRatio (GATE, < 1) | 1.065488 |
| oracleCostRatio | 1.019146 |
| meanEta | -0.909843 |
| medianEta | 0.000000 |
| p10Eta | -1.692699 |
| regressionCount (pred > SAH) | 126 |
| degenerateCount | 46 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.684012 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
