# Graduated: 213_batched_cache_mixed_scenes

This idea graduated to the winning ideas on 2026-11-27 (commit `59986d65ab62851ab4a999bc8a7f8dcfdb940c7a`).

- **Frozen copy:** [`winning_ideas/213_batched_cache_mixed_scenes/`](../../winning_ideas/213_batched_cache_mixed_scenes/GRADUATION.md), with its full-run data in `winning_ideas/_output/213_batched_cache_mixed_scenes/full/`
- **Verdict:** PASS 2/2; integrity OK
- **Evidence:** Run of 2026-11-27, mixed scenes of nine meshes at 160 and 640 objects, 27 new camera paths per scene, Turbo, alone, A/A control within 1.5 % on mean and median, batch parity 0 differences; gate fixed before the run (owner's choice 'Your variant rule'). Mean frame time of the batched shared cache, worst of 3 seeds, median over paths (upper end of the 95 % range): against live culling 0.50 (0.52) and 0.41 (0.47); against winner 168's tables 0.67 (0.70) and 0.56 (0.66); against the fixed shared arm 0.963 (0.989) and 0.926 (0.990), limit 1.015; worst path against live culling 0.91 and 0.59. Wrongly hidden pixels (reported only) 0.80 % and 0.81 %, equal to the shared arm.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
