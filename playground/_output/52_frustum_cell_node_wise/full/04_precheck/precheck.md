# 52_frustum_cell_node_wise - pre-check (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v240_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
training views: 1380, depths 0..3, configurations: 24  

Gains in %, pooled over the training views. Baseline: the whole-view label tree at depth 3. `net` is the oracle per-cell depth with restarts and duplicates charged, `best shell` the same on the best single camera distance (reported, the pre-check reads the pooled column), `gross` the same as `net` without the overhead, `top only` every cell at depth 3 with them charged. `vs SAH` compares with the whole view on plain SAH (reported, not gated). Depth share: oracle picks per depth, over cells where depth changes the cost.

| configuration | workload | net | best shell | gross | top only | net vs SAH | baseline vs SAH | depth share % | flag |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| C_T2_S2_uniform_sphere | W_ray | -13.063 | -7.244 | -6.879 | -15.555 | -9.234 | 3.387 | 31 / 19 / 17 / 33 |  |
| C_T2_S2_uniform_sphere | W_cull | -36.598 | -36.147 | -27.111 | -38.333 | -37.105 | -0.371 | 43 / 19 / 18 / 20 |  |
| C_T2_S2_uniform_exact | W_ray | -12.688 | -6.778 | -6.523 | -15.190 | -8.872 | 3.387 | 31 / 19 / 17 / 33 |  |
| C_T2_S2_uniform_exact | W_cull | -36.694 | -36.246 | -27.201 | -38.416 | -37.201 | -0.371 | 43 / 19 / 19 / 19 |  |
| C_T2_S2_log_sphere | W_ray | -17.654 | -12.890 | -11.027 | -20.363 | -13.669 | 3.387 | 29 / 19 / 18 / 34 |  |
| C_T2_S2_log_sphere | W_cull | -35.495 | -33.070 | -26.283 | -37.204 | -35.998 | -0.371 | 43 / 19 / 18 / 19 |  |
| C_T2_S2_log_exact | W_ray | -15.340 | -10.075 | -9.009 | -18.043 | -11.434 | 3.387 | 31 / 19 / 17 / 33 |  |
| C_T2_S2_log_exact | W_cull | -36.271 | -36.053 | -26.880 | -38.014 | -36.776 | -0.371 | 43 / 19 / 19 / 18 |  |
| C_T2_S3_uniform_sphere | W_ray | -27.452 | -16.415 | -14.734 | -30.918 | -23.135 | 3.387 | 37 / 19 / 16 / 28 |  |
| C_T2_S3_uniform_sphere | W_cull | -46.646 | -46.013 | -34.782 | -48.940 | -47.190 | -0.371 | 43 / 21 / 18 / 18 |  |
| C_T2_S3_uniform_exact | W_ray | -27.291 | -15.848 | -14.767 | -30.956 | -22.980 | 3.387 | 37 / 20 / 16 / 27 |  |
| C_T2_S3_uniform_exact | W_cull | -49.701 | -49.103 | -37.155 | -52.065 | -50.257 | -0.371 | 41 / 21 / 19 / 18 |  |
| C_T2_S3_log_sphere | W_ray | -31.860 | -22.913 | -18.463 | -35.436 | -27.394 | 3.387 | 34 / 20 / 17 / 28 |  |
| C_T2_S3_log_sphere | W_cull | -45.509 | -43.935 | -33.968 | -47.758 | -46.049 | -0.371 | 42 / 22 / 18 / 18 |  |
| C_T2_S3_log_exact | W_ray | -30.803 | -20.465 | -18.021 | -34.706 | -26.374 | 3.387 | 35 / 20 / 17 / 28 |  |
| C_T2_S3_log_exact | W_cull | -49.396 | -49.054 | -36.937 | -51.733 | -49.950 | -0.371 | 41 / 22 / 19 / 19 |  |
| C_T2_S4_uniform_sphere | W_ray | -40.113 | -23.940 | -20.887 | -44.399 | -35.368 | 3.387 | 38 / 21 / 16 / 25 |  |
| C_T2_S4_uniform_sphere | W_cull | -55.606 | -54.980 | -41.716 | -58.338 | -56.183 | -0.371 | 41 / 22 / 18 / 18 |  |
| C_T2_S4_uniform_exact | W_ray | -41.042 | -24.074 | -22.170 | -45.804 | -36.266 | 3.387 | 39 / 20 / 16 / 25 |  |
| C_T2_S4_uniform_exact | W_cull | -62.516 | -61.784 | -46.965 | -65.485 | -63.119 | -0.371 | 41 / 21 / 19 / 19 |  |
| C_T2_S4_log_sphere | W_ray | -44.710 | -30.386 | -24.495 | -49.159 | -39.810 | 3.387 | 37 / 21 / 17 / 26 |  |
| C_T2_S4_log_sphere | W_cull | -54.391 | -53.136 | -40.789 | -57.070 | -54.963 | -0.371 | 42 / 22 / 18 / 17 |  |
| C_T2_S4_log_exact | W_ray | -46.959 | -32.512 | -27.643 | -52.037 | -41.982 | 3.387 | 38 / 20 / 16 / 25 |  |
| C_T2_S4_log_exact | W_cull | -62.056 | -61.632 | -46.620 | -65.030 | -62.657 | -0.371 | 41 / 21 / 19 / 18 |  |
| C_T4_S2_uniform_sphere | W_ray | -11.643 | -5.275 | -5.460 | -15.555 | -7.862 | 3.387 | 34 / 22 / 17 / 27 |  |
| C_T4_S2_uniform_sphere | W_cull | -55.945 | -36.438 | -42.262 | -58.688 | -56.523 | -0.371 | 40 / 22 / 19 / 19 |  |
| C_T4_S2_uniform_exact | W_ray | -11.277 | -4.852 | -5.112 | -15.190 | -7.509 | 3.387 | 35 / 21 / 17 / 27 |  |
| C_T4_S2_uniform_exact | W_cull | -56.054 | -36.537 | -42.367 | -58.788 | -56.633 | -0.371 | 40 / 22 / 19 / 19 |  |
| C_T4_S2_log_sphere | W_ray | -16.052 | -10.677 | -9.425 | -20.363 | -12.122 | 3.387 | 33 / 22 / 17 / 28 |  |
| C_T4_S2_log_sphere | W_cull | -54.541 | -36.390 | -41.150 | -57.222 | -55.114 | -0.371 | 41 / 23 / 19 / 18 |  |
| C_T4_S2_log_exact | W_ray | -13.845 | -8.033 | -7.513 | -18.043 | -9.989 | 3.387 | 34 / 21 / 17 / 28 |  |
| C_T4_S2_log_exact | W_cull | -55.580 | -36.475 | -41.998 | -58.333 | -56.157 | -0.371 | 40 / 22 / 19 / 18 |  |
| C_T4_S3_uniform_sphere | W_ray | -25.805 | -14.152 | -13.087 | -30.918 | -21.544 | 3.387 | 39 / 21 / 16 / 24 |  |
| C_T4_S3_uniform_sphere | W_cull | -68.295 | -46.449 | -51.954 | -71.920 | -68.919 | -0.371 | 42 / 23 / 18 / 17 |  |
| C_T4_S3_uniform_exact | W_ray | -25.666 | -13.652 | -13.142 | -30.956 | -21.410 | 3.387 | 39 / 22 / 16 / 24 |  |
| C_T4_S3_uniform_exact | W_cull | -72.042 | -49.538 | -54.974 | -75.790 | -72.680 | -0.371 | 40 / 24 / 18 / 18 |  |
| C_T4_S3_log_sphere | W_ray | -30.051 | -20.366 | -16.654 | -35.436 | -25.647 | 3.387 | 36 / 23 / 17 / 24 |  |
| C_T4_S3_log_sphere | W_cull | -66.822 | -46.342 | -50.840 | -70.347 | -67.441 | -0.371 | 41 / 24 / 18 / 17 |  |
| C_T4_S3_log_exact | W_ray | -29.013 | -17.991 | -16.231 | -34.706 | -24.644 | 3.387 | 37 / 22 / 17 / 24 |  |
| C_T4_S3_log_exact | W_cull | -71.776 | -49.545 | -54.798 | -75.488 | -72.413 | -0.371 | 40 / 23 / 18 / 18 |  |
| C_T4_S4_uniform_sphere | W_ray | -38.262 | -21.378 | -19.036 | -44.399 | -33.579 | 3.387 | 40 / 23 / 16 / 22 |  |
| C_T4_S4_uniform_sphere | W_cull | -79.505 | -55.561 | -60.859 | -83.859 | -80.171 | -0.371 | 42 / 24 / 18 / 16 |  |
| C_T4_S4_uniform_exact | W_ray | -39.189 | -21.575 | -20.317 | -45.804 | -34.475 | 3.387 | 41 / 22 / 16 / 22 |  |
| C_T4_S4_uniform_exact | W_cull | -87.767 | -62.365 | -67.369 | -92.475 | -88.464 | -0.371 | 41 / 23 / 18 / 17 |  |
| C_T4_S4_log_sphere | W_ray | -42.797 | -27.724 | -22.582 | -49.159 | -37.961 | 3.387 | 38 / 23 / 16 / 22 |  |
| C_T4_S4_log_sphere | W_cull | -77.861 | -55.499 | -59.542 | -82.082 | -78.521 | -0.371 | 42 / 24 / 17 / 16 |  |
| C_T4_S4_log_exact | W_ray | -44.929 | -29.728 | -25.613 | -52.037 | -40.021 | 3.387 | 39 / 22 / 16 / 22 |  |
| C_T4_S4_log_exact | W_cull | -87.407 | -62.376 | -67.115 | -92.120 | -88.102 | -0.371 | 41 / 24 / 18 / 17 |  |

**Best: C_T4_S2_uniform_exact W_ray, oracle net gain -11.277 % (required >= 1.0 % on at least one configuration). 0 of 48 ranked rows clear it.**

Configuration for the model stage, chosen on training views only: C_T4_S2_uniform_exact (W_ray).
