# Runtime replay

model: `(buckets: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\quick\04_single_tree\dragon_res4_single.nospbkt)`  
gating order: refit gate -> cache -> inference -> stabilizer -> rebuild. Costs: the live tree and SAH on the same rays each frame. Timing columns are wall clock (not compared across runs).

| path | frames | gate open | inferences | inferences/frame | cache hits | hit rate | rebuilds | rebuilds/s | suppressed | mean C/C_SAH | inference ms p50 / p99 | rebuild ms p50 / p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| static | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.99434 | 0.000 / 0.000 | 0.000 / 0.000 |
| slow_orbit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.98894 | 0.000 / 0.000 | 0.000 / 0.000 |
| fast_orbit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.96016 | 0.000 / 0.000 | 0.000 / 0.000 |
| jitter | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.99999 | 0.000 / 0.000 | 0.000 / 0.000 |
| revisit | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.96088 | 0.000 / 0.000 | 0.000 / 0.000 |
| teleport | 60 | 60 | 0 | 0.0000 | 60 | 1.000 | 0 | 0.00 | 0 | 0.99989 | 0.000 / 0.000 | 0.000 / 0.000 |

## Cached partition buckets

buckets: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\57_bucket_table_vs_sah\quick\04_single_tree\dragon_res4_single.nospbkt`  
1 buckets, 302808 bytes of trees + cube map, hysteresis K=3 + one-cell margin  
Each frame's camera direction picks a bucket from the cube map; the active tree flips after K consecutive frames (or at once one cell inside the new region). No inference and no tree build run, so the `inferences` and `rebuilds` columns above are 0 by construction; a flip is an index swap. The inference ms column is the lookup + hysteresis time.

| path | frames | flips | flips/s | held frames | margin flips | buckets used | mean C/C_SAH |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.99434 |
| slow_orbit | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.98894 |
| fast_orbit | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.96016 |
| jitter | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.99999 |
| revisit | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.96088 |
| teleport | 60 | 0 | 0.000 | 0 | 0 | 1 | 0.99989 |
