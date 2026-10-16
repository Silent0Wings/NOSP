# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.497613 |
| costRatio (GATE, < 1) | 1.066965 |
| oracleCostRatio | 1.019146 |
| meanEta | -5.012813 |
| medianEta | 0.000000 |
| p10Eta | -0.005764 |
| regressionCount (pred > SAH) | 74 |
| degenerateCount | 113 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.377987 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
