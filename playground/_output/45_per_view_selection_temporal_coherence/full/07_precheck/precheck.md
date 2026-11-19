# Pre-check (full run)

Limit: the raw selector switches on at least 0.05 of the frames. Pooled rate: 0.00245.
pre-check reading (implementer's choice): switches / frames over the held-out perturbed runs, pooled over paths and seeds, because the gate's raw switch counts are measured there; a rate depends on the frames per path, here idea 26's.

| path | frames per seed | raw switches, held-out, per seed | rate | raw switches, nominal, per seed | rate |
|---|---:|---|---:|---|---:|
| great_circle | 21232 | [114, 94, 106] | 0.0049 | [4, 4, 4] | 0.0056 |
| front_arc | 21232 | [37, 32, 34] | 0.0016 | [1, 1, 1] | 0.0014 |
| revisit | 42450 | [74, 64, 70] | 0.0016 | [2, 2, 2] | 0.0014 |
