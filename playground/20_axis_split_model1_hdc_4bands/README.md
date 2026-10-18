# 20_axis_split_model1_hdc_4bands

Idea 18 with ONE change: the pose's Fourier encoding uses 4 bands instead of 6. That sits between idea 18 (6 bands: interleaved passes, cap_holdout 0.514) and idea 19 (3 bands: cap_holdout 0.715, but seed 2024 lost its interleaved pass).

The gate is unchanged from idea 19 and was declared before the run: for every seed, the interleaved run must pass `nosp_eval` (mean eta >= 0.85) and the cap_holdout pooled eta must be > 0.514. Ideas 18 and 19 are untouched.
