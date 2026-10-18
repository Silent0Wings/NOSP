# 19_axis_split_model1_hdc_lowfreq

**What:** idea 18 with ONE change: the pose's Fourier encoding uses 3 bands instead of 6, in both split configs.

**Why:** idea 18 learns the per-view root axis split on `high_depth_complexity` for interleaved views (pooled eta 0.887 / 0.881 / 0.887, which passes) but not for unseen view regions (cap_holdout 0.645 / 0.440 / 0.457). High-frequency bands are a common cause of that kind of extrapolation failure.

**Gate (declared before the first run; owner decision 2026-10-17):** for every seed,
- the interleaved run must pass `nosp_eval` (mean eta >= 0.85), and
- the cap_holdout pooled eta must be > 0.514 (idea 18's mean across seeds).

A variant that improves cap_holdout by losing the interleaved result FAILs. Idea 18 is untouched.
