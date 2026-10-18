# 22_axis_split_model1_hdc_4bands_8seeds -- both-splits gate (full run)

**Verdict: FAIL** -- every seed: interleaved passes nosp_eval (eta >= 0.85) AND cap_holdout pooled eta > 0.514

| seed | interleaved pooled eta | interleaved passes | cap_holdout pooled eta | needed |
|---:|---:|---|---:|---|
| 1337 | 0.8638 | yes | 0.2889 | > 0.514 |
| 2024 | 0.8902 | yes | 0.6467 | > 0.514 |
| 7 | 0.8909 | yes | -0.0277 | > 0.514 |
| 11 | 0.8898 | yes | 0.5589 | > 0.514 |
| 23 | 0.8732 | yes | 0.5021 | > 0.514 |
| 42 | 0.8998 | yes | 0.6419 | > 0.514 |
| 99 | -inf | no | 0.5383 | > 0.514 |
| 314 | 0.8759 | yes | 0.7342 | > 0.514 |

