# 52_frustum_cell_node_wise - pre-check (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v24_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
training views: 138, depths 0..3, configurations: 2  

Gains in %, pooled over the training views. Baseline: the whole-view label tree at depth 3. `net` is the oracle per-cell depth with restarts and duplicates charged, `best shell` the same on the best single camera distance (reported, the pre-check reads the pooled column), `gross` the same as `net` without the overhead, `top only` every cell at depth 3 with them charged. `vs SAH` compares with the whole view on plain SAH (reported, not gated). Depth share: oracle picks per depth, over cells where depth changes the cost.

| configuration | workload | net | best shell | gross | top only | net vs SAH | baseline vs SAH | depth share % | flag |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| C_T2_S2_uniform_sphere | W_ray | -13.561 | -7.813 | -7.060 | -16.593 | -7.267 | 5.543 | 31 / 22 / 18 / 28 |  |
| C_T2_S2_uniform_sphere | W_cull | -37.120 | -36.448 | -27.472 | -38.881 | -37.636 | -0.376 | 47 / 20 / 19 / 13 |  |
| C_T2_S3_log_exact | W_ray | -30.973 | -20.351 | -17.594 | -35.922 | -23.714 | 5.543 | 35 / 22 / 18 / 25 |  |
| C_T2_S3_log_exact | W_cull | -49.684 | -48.853 | -37.213 | -51.997 | -50.248 | -0.376 | 45 / 23 / 17 / 15 |  |

**Best: C_T2_S2_uniform_sphere W_ray, oracle net gain -13.561 % (required >= 1.0 % on at least one configuration). 0 of 4 ranked rows clear it.**

Configuration for the model stage, chosen on training views only: C_T2_S2_uniform_sphere (W_ray).
