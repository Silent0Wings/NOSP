# Graduated: 212_batched_cache_mean_frame

This idea graduated to the winning ideas on 2026-11-26 (commit `f767776db392367a520c328971b7ef441c5c2c71`).

- **Frozen copy:** [`winning_ideas/212_batched_cache_mean_frame/`](../../winning_ideas/212_batched_cache_mean_frame/GRADUATION.md), with its full-run data in `winning_ideas/_output/212_batched_cache_mean_frame/full/`
- **Verdict:** PASS 2/2; integrity OK
- **Evidence:** Run of 2026-11-26, 27 NEW camera paths per scene (never timed by ideas 209 or 211), Turbo, alone, A/A control within 1.5 % on mean and median at both sizes; gate fixed before the run (owner's choice: mean frame time and the worst path). Mean frame time of the batched shared cache, worst of 3 model seeds, at 160 and 640 copies: 69 % and 67 % below idea 209's arm (ratio 0.31 and 0.33, upper ends 0.49); 61 % and 67 % below live culling (0.40 and 0.33, upper ends 0.42 and 0.35); 46 % and 56 % below winner 168's tables (0.54 and 0.45, upper ends 0.56 and 0.48); slowest path against live culling 0.52 and 0.43. Median frame against 209's arm: 0.94 and 0.995 (a tie at 640). Wrongly hidden pixels equal idea 209's arm. Uniform scale only.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
