# 24_axis_split_model1_hdc_3bands_ensemble

**What:** seed ensembles of the 3-band axis-split Model 1 on `high_depth_complexity`. There are 4 ensembles of 4 models each, trained on 16 fresh seeds (1001–1016, grouped in seed order).
- **Axis:** argmax of the mean softmax over the 4 members.
- **Offset:** the mean of the members' offsets.

**Why:** after the seeding fix, single 3-band models pass interleaved on 16/16 seeds but cap_holdout (> 0.514) on only 15/16. Only the initialization differs between those seeds, so averaging members targets that variance directly (owner decision 2026-10-18, entry `model1-hdc-next-step`).

**Gate (declared before the first run):** for every ensemble, the interleaved run passes `nosp_eval` (mean eta >= 0.85) AND the cap_holdout pooled eta is > 0.514. These are idea 21's criteria, applied to ensembles.

**Diagnostics (never change the verdict):**
- each of the 16 members is scored on its own and compared with its ensemble (`member_comparison.md`);
- the kNN baseline.

**Run:** `run_all.bat` (full) or `run_all.bat --quick` (bunny smoke, never a result).
