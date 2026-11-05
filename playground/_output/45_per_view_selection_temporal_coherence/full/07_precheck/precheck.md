# Pre-check (full run)

Limit: the raw selector switches on at least 0.05 of the frames. Pooled rate: 0.00516.
pre-check reading (implementer's choice): switches / frames over the held-out perturbed runs, pooled over paths and seeds, because the gate's raw switch counts are measured there; a rate depends on the frames per path, here idea 26's.

| path | frames per seed | raw switches, held-out, per seed | rate | raw switches, nominal, per seed | rate |
|---|---:|---|---:|---|---:|
| great_circle | 21232 | [192, 192, 185] | 0.0089 | [5, 5, 5] | 0.0069 |
| front_arc | 21232 | [126, 128, 97] | 0.0055 | [1, 1, 1] | 0.0014 |
| revisit | 42450 | [142, 132, 120] | 0.0031 | [2, 2, 2] | 0.0014 |
