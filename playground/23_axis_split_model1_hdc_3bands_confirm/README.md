# 23_axis_split_model1_hdc_3bands_confirm

**What:** idea 21 (3 Fourier bands, both-splits gate on every seed) re-run on 8 fresh seeds: 101, 202, 303, 404, 505, 606, 808, 909. The seed list is the only change.

**Why:** idea 21 passed 8/8 only on its re-run after the seeding fix, and changing the initialization alone moved per-seed numbers by up to 0.3 eta. Fresh seeds, declared before the run, rule out that the re-run was a lucky draw (owner decision 2026-10-18, entry `model1-3bands-confirmation`).

**Gate (declared before the first run):** identical to idea 21. For every seed, the interleaved run passes `nosp_eval` (mean eta >= 0.85) AND the cap_holdout pooled eta is > 0.514.
