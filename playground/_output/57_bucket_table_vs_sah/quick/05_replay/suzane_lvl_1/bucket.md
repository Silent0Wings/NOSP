# Runtime replay

model: `(buckets: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\quick\03_select\suzane_lvl_1\buckets.nospbkt)`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 1.00168 | 0.000 / 0.000 | 0.000 / 0.000 |
| slow_orbit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 1.00587 | 0.000 / 0.000 | 0.000 / 0.000 |
| fast_orbit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.99669 | 0.000 / 0.000 | 0.000 / 0.000 |
| jitter | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 1.00532 | 0.000 / 0.000 | 0.000 / 0.000 |
| revisit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 1.01050 | 0.000 / 0.000 | 0.000 / 0.000 |
| teleport | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 1.02598 | 0.000 / 0.000 | 0.000 / 0.000 |

## Cached partition buckets

buckets: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\quick\03_select\suzane_lvl_1\buckets.nospbkt`  
20 buckets, 1974976 bytes of trees + cube map, hysteresis K=3 + one-cell margin  
Each frame's camera direction picks a bucket from the cube map; the active tree flips after K consecutive frames (or at once one cell inside the new region). No inference and no tree build run, so the `inferences` and `rebuilds` columns above are 0 by construction; a flip is an index swap. The inference ms column is the lookup + hysteresis time.

| path | frames | flips | flips/s | held frames | margin flips | buckets used | mean C/C_SAH |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 60 | 0 | 0.000 | 0 | 0 | 1 | 1.00168 |
| slow_orbit | 60 | 5 | 5.000 | 10 | 0 | 3 | 1.00587 |
| fast_orbit | 60 | 3 | 3.000 | 5 | 2 | 4 | 0.99669 |
| jitter | 60 | 0 | 0.000 | 0 | 0 | 1 | 1.00532 |
| revisit | 60 | 5 | 5.000 | 6 | 4 | 4 | 1.01050 |
| teleport | 60 | 2 | 2.000 | 4 | 0 | 3 | 1.02598 |
