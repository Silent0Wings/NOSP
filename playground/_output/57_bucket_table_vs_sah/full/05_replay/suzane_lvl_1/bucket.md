# Runtime replay

model: `(buckets: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\full\03_select\suzane_lvl_1\buckets.nospbkt)`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 300 | 0 | 0.0000 | 300 | 1.000 | 0 | 0.00 | 0 | 0.99562 | 0.000 / 0.000 | 0.000 / 0.000 |
| slow_orbit | 300 | 300 | 0 | 0.0000 | 300 | 1.000 | 0 | 0.00 | 0 | 0.99288 | 0.000 / 0.000 | 0.000 / 0.000 |
| fast_orbit | 300 | 300 | 0 | 0.0000 | 300 | 1.000 | 0 | 0.00 | 0 | 0.98583 | 0.000 / 0.000 | 0.000 / 0.000 |
| jitter | 300 | 300 | 0 | 0.0000 | 300 | 1.000 | 0 | 0.00 | 0 | 0.99544 | 0.000 / 0.000 | 0.000 / 0.000 |
| revisit | 300 | 300 | 0 | 0.0000 | 300 | 1.000 | 0 | 0.00 | 0 | 0.98970 | 0.000 / 0.000 | 0.000 / 0.000 |
| teleport | 300 | 300 | 0 | 0.0000 | 300 | 1.000 | 0 | 0.00 | 0 | 0.97984 | 0.000 / 0.000 | 0.000 / 0.000 |

## Cached partition buckets

buckets: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\full\03_select\suzane_lvl_1\buckets.nospbkt`  
8 buckets, 802880 bytes of trees + cube map, hysteresis K=3 + one-cell margin  
Each frame's camera direction picks a bucket from the cube map; the active tree flips after K consecutive frames (or at once one cell inside the new region). No inference and no tree build run, so the `inferences` and `rebuilds` columns above are 0 by construction; a flip is an index swap. The inference ms column is the lookup + hysteresis time.

| path | frames | flips | flips/s | held frames | margin flips | buckets used | mean C/C_SAH |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 300 | 0 | 0.000 | 0 | 0 | 1 | 0.99562 |
| slow_orbit | 300 | 17 | 3.400 | 36 | 0 | 5 | 0.99288 |
| fast_orbit | 300 | 39 | 7.800 | 71 | 31 | 7 | 0.98583 |
| jitter | 300 | 0 | 0.000 | 0 | 0 | 1 | 0.99544 |
| revisit | 300 | 28 | 5.600 | 80 | 7 | 5 | 0.98970 |
| teleport | 300 | 14 | 2.800 | 14 | 7 | 6 | 0.97984 |
