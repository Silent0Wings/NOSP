# NOSP Model 1 Parametric Ablation Study Matrix

> MEASURED: each value comes from a completed training run (`nosp_train.train` + `model1.evaluate` on the TEST split, best-validation checkpoint). Cells are mean +- sample std over seeds; a single seed shows `std n/a`.

### Dataset Density Scaling (Viewpoint Count)

| Experiment ID | Variation Name | Seeds | Axis Acc (%) | Tie-aware Acc (%) | Offset MAE | E[C]/C_best | Oracle E[C]/C_best | C/C_SAH | Regret vs Best Constant |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `EXP-SIZE-256` | N = 256 Viewpoints | 3 | 60.29 +- 5.98 | 90.98 +- 3.43 | 0.1355 +- 0.0056 | 1.02552 +- 0.00085 | 1.01604 +- 0.00047 | 1.01464 +- 0.00128 | +0.01446 +- +0.00128 |
| `EXP-SIZE-1024` | N = 1024 Viewpoints | 3 | 63.79 +- 11.46 | 92.73 +- 5.51 | 0.1049 +- 0.0074 | 1.01720 +- 0.00153 | 1.01315 +- 0.00088 | 1.00994 +- 0.00183 | +0.00975 +- +0.00183 |
| `EXP-SIZE-4096` | N = 4096 Viewpoints | 3 | 81.27 +- 2.11 | 99.71 +- 0.22 | 0.0891 +- 0.0040 | 1.01356 +- 0.00054 | 1.01155 +- 0.00024 | 1.00634 +- 0.00076 | +0.00615 +- +0.00076 |
| `EXP-SIZE-FULL` | Full training split of the 16k dataset | 3 | 83.96 +- 0.85 | 99.92 +- 0.04 | 0.0832 +- 0.0021 | 1.01196 +- 0.00036 | 1.01084 +- 0.00023 | 1.00497 +- 0.00035 | +0.00478 +- +0.00035 |

### Provenance (every row regenerates from its run directory)

| Experiment ID | Seed | Train N | Test N | Best Epoch | Epochs | Config SHA-256 | Dataset SHA-256 | Run Directory |
|---|:---:|:---:|:---:|:---:|:---:|---|---|---|
| `EXP-SIZE-256` | 1337 | 256 | 1600 | 3 | 23 | `624858d04294625f736b60ba2f2d597c677a22dd94beef8745ba16abd7b9bb5b` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-256_s1337_20261104-035310` |
| `EXP-SIZE-256` | 2024 | 256 | 1600 | 2 | 22 | `2059dd5f9d4c24e12f981d9fce8b18fa83d37bf8fefea5e679ec82878a8f02d6` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-256_s2024_20261104-035314` |
| `EXP-SIZE-256` | 7 | 256 | 1600 | 2 | 22 | `038ce525f9226b1da8ab3e436d3dfe311d73d233dca62d815865a49273415690` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-256_s7_20261104-035318` |
| `EXP-SIZE-1024` | 1337 | 1024 | 1600 | 2 | 22 | `0c3e9fd81b9d3899eb294932ab4f25d70b209d150bf755deada964bd44253105` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-1024_s1337_20261104-035322` |
| `EXP-SIZE-1024` | 2024 | 1024 | 1600 | 3 | 23 | `bd7a509791ca208d68efa4d257f2c60633c7122f5ffe4a20e6317ca3641ed97e` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-1024_s2024_20261104-035329` |
| `EXP-SIZE-1024` | 7 | 1024 | 1600 | 3 | 23 | `008cab35d1165236e1ac604b72f52ec04d507d0754c7d7c5bf2f38bf29770124` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-1024_s7_20261104-035336` |
| `EXP-SIZE-4096` | 1337 | 4096 | 1600 | 5 | 25 | `43d20cf112074ad119034d7799e0280a9b4d9e80de2bb8e316c24212ec5243d2` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-4096_s1337_20261104-035343` |
| `EXP-SIZE-4096` | 2024 | 4096 | 1600 | 3 | 23 | `fc4f419cc463ec16da310709967dae3c26fca21dbf1dd388540d4059a5045549` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-4096_s2024_20261104-035401` |
| `EXP-SIZE-4096` | 7 | 4096 | 1600 | 3 | 23 | `9d766fe2a3603dd3f46a5bcb91ad6f06f71bba755d5b088806b5a22c07c6049d` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-4096_s7_20261104-035417` |
| `EXP-SIZE-FULL` | 1337 | 12800 | 1600 | 5 | 25 | `3738af58bd559f792bc496d3f67c58c1cc822be7158f04db0a73bc7dfd388a5a` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-full_s1337_20261104-035433` |
| `EXP-SIZE-FULL` | 2024 | 12800 | 1600 | 3 | 23 | `acbc9972be9cc30dcde088f4891798189298dd88731abb439c606a6d0addc1ba` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-full_s2024_20261104-035523` |
| `EXP-SIZE-FULL` | 7 | 12800 | 1600 | 3 | 23 | `9a34e47c6dac1c853df6252608c847b6609ac47bbfbe5bacf1c79315b697263b` | `480dbf2d88da0ea1348ed6489a9efa4f9109596f97c7233738b5b76fedcbd53d` | `C:\Users\Gica\Github_Clones\NOSP-\.ignore\benchmark_results\dataset_size_curve\runs\model1_generalizer_exp-size-full_s7_20261104-035609` |
