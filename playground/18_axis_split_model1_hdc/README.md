# 18_axis_split_model1_hdc

**What:** idea 01 (axis-split Model 1, gate M2: mean eta >= 0.85 on every seed x split) run on the `high_depth_complexity` mesh instead of the bunny.

**Why:** the per-view root axis split is the one measured opportunity left. It is worth 3.349 % over the best constant on this mesh, against the fixed project SAH, which equals tinybvh here (`.ignore/benchmark_results/hdc_g1_20261017_fixed/`). On the bunny it is 1.28 %.

**Input:** `playground/_cache/datasets/hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` (1000 directions x 6 shells, 64^2 rays, seed 1337, fixed builder), passed as `--dataset` by default.

**Run:** `run_all.bat` (full) or `run_all.bat --quick` (bunny smoke, never a result).

**Gate:** identical to idea 01 (declared before this run; rule 4).
