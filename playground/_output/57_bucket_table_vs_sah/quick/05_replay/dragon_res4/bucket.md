# Runtime replay

model: `(buckets: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\quick\03_select\dragon_res4\buckets.nospbkt)`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.98546 | 0.000 / 0.000 | 0.000 / 0.000 |
| slow_orbit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 1.00089 | 0.000 / 0.000 | 0.000 / 0.000 |
| fast_orbit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.96543 | 0.000 / 0.000 | 0.000 / 0.000 |
| jitter | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.98914 | 0.000 / 0.000 | 0.000 / 0.000 |
| revisit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.97100 | 0.000 / 0.000 | 0.000 / 0.000 |
| teleport | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 1.01198 | 0.000 / 0.000 | 0.000 / 0.000 |

## Cached partition buckets

buckets: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\quick\03_select\dragon_res4\buckets.nospbkt`  
9 buckets, 2539352 bytes of trees + cube map, hysteresis K=3 + one-cell margin  
Each frame's camera direction picks a bucket from the cube map; the active tree flips after K consecutive frames (or at once one cell inside the new region). No inference and no tree build run, so the `inferences` and `rebuilds` columns above are 0 by construction; a flip is an index swap. The inference ms column is the lookup + hysteresis time.

| path | frames | flips | flips/s | held frames | margin flips | buckets used | mean C/C_SAH |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.98546 |
| slow_orbit | 60 | 1 | 1.000 | 2 | 0 | 2 | 1.00089 |
| fast_orbit | 60 | 2 | 2.000 | 4 | 2 | 3 | 0.96543 |
| jitter | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.98914 |
| revisit | 60 | 4 | 4.000 | 2 | 4 | 3 | 0.97100 |
| teleport | 60 | 2 | 2.000 | 2 | 1 | 3 | 1.01198 |
