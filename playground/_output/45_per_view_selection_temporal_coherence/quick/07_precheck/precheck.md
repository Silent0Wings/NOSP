# Pre-check (quick run)

Limit: the raw selector switches on at least 0.05 of the frames. Pooled rate: 0.01416.
pre-check reading (implementer's choice): switches / frames over the held-out perturbed runs, pooled over paths and seeds, because the gate's raw switch counts are measured there; a rate depends on the frames per path, here idea 26's.

| path | frames per seed | raw switches, held-out, per seed | rate | raw switches, nominal, per seed | rate |
|---|---:|---|---:|---|---:|
| great_circle | 86 | [0, 4] | 0.0233 | [0, 2] | 0.0208 |
| front_arc | 86 | [0, 2] | 0.0116 | [0, 1] | 0.0104 |
| revisit | 181 | [0, 4] | 0.0110 | [0, 2] | 0.0105 |
