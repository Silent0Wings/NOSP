# Ensemble vs its members (diagnostic; the verdict is decided by the summary stage)

| ensemble | split | ensemble pooled eta | member pooled eta (seed: eta) | members passing |
|---|---|---:|---|---:|
| E1 | interleaved | -0.5687 | 2001: 0.0176, 2002: -0.3925, 2003: -0.4617, 2004: -0.8090 | 0/4 |
| E1 | cap_holdout | -0.7583 | 2001: -0.8555, 2002: -0.5671, 2003: -1.2070, 2004: -1.4385 | 0/4 |

Single members: interleaved passes 0/4, cap_holdout > 0.514 on 0/4.
