# 21_axis_split_model1_hdc_3bands_8seeds

Idea 19 (3 Fourier bands) with 8 seeds ([1337, 2024, 7, 11, 23, 42, 99, 314]).

The gate is unchanged and was declared before the run: for EVERY seed, the interleaved run must pass `nosp_eval` (mean eta >= 0.85) and the cap_holdout pooled eta must be > 0.514.

Why: with 3 seeds the per-seed spread was as large as the effect of the band count.
