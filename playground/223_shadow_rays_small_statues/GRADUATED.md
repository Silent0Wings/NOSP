# Graduated: 223_shadow_rays_small_statues

This idea graduated to the winning ideas on 2026-11-28 (commit `7c6e282eda591d3edc0752a684aa65998c7988a0`).

- **Frozen copy:** [`winning_ideas/223_shadow_rays_small_statues/`](../../winning_ideas/223_shadow_rays_small_statues/GRADUATION.md), with its full-run data in `winning_ideas/_output/223_shadow_rays_small_statues/full/`
- **Verdict:** PASS 5/5; integrity REVIEW
- **Evidence:** Full run 2026-11-28, PASS 5 of 5 statues on the owner's gate (decision 363), all up to 1.1 million triangles: surface / any_hit per frame of 3 moving lights, largest median over 3 seeds 0.9480, 0.8704, 0.8731, 0.9339, 0.9695 (armadillo, dragon, happy_buddha, lucy_1m, thai_statue_1m), largest 95 % upper ends 0.9645, 0.8921, 0.9145, 0.9548, 0.9873; controls clean; scoring on the GPU inside the timed frame. Stated: shadow maps at 4096 are 49 to 63 % faster than plain shadow rays in the same test (with wrong answers of 0.25 to 1.19 %); nothing above 1.1 million triangles is claimed (idea 216 failed at 2.5 million). The zoom cap was raised from 2.0 to 2.5 after an untimed stop, before anything was timed.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
