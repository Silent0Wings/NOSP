# Graduation record: 223_shadow_rays_small_statues

- **Graduated:** 2026-11-28, from commit `7c6e282eda591d3edc0752a684aa65998c7988a0`
- **Verdict:** PASS 5/5, full run finished 2026-11-28T22:57:15+00:00
- **verdict.json sha256:** `e947a68e0120cff3770b68f40975197729f690f066f9cfc30abf03b53e47420c`
- **Integrity at graduation:** REVIEW: stage-dirs-match-flow: 2 stage folder(s) match no stage of the current flow (full/trees, quick/trees); stale output of an older flow, delete by hand
- **Not copied:** `02_train_new/`, `04_views/`, `05_truth/`, `trees/` of the full run (266 files); they stay in `playground/_output/223_shadow_rays_small_statues/full/` on the machine that ran it, their sha256 are in `SKIPPED.sha256`
- **Evidence:** Full run 2026-11-28, PASS 5 of 5 statues on the owner's gate (decision 363), all up to 1.1 million triangles: surface / any_hit per frame of 3 moving lights, largest median over 3 seeds 0.9480, 0.8704, 0.8731, 0.9339, 0.9695 (armadillo, dragon, happy_buddha, lucy_1m, thai_statue_1m), largest 95 % upper ends 0.9645, 0.8921, 0.9145, 0.9548, 0.9873; controls clean; scoring on the GPU inside the timed frame. Stated: shadow maps at 4096 are 49 to 63 % faster than plain shadow rays in the same test (with wrong answers of 0.25 to 1.19 %); nothing above 1.1 million triangles is claimed (idea 216 failed at 2.5 million). The zoom cap was raised from 2.0 to 2.5 after an untimed stop, before anything was timed.
- **Runs with:** `playground/216_shadow_ray_surface_timed/`, `playground/183_curved_occlusion_statues/`, `playground/179_curved_occlusion_large_meshes/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** Faster than plain any-hit shadow rays on at least 4 of 5 statues up to 1.1 million triangles (owner's picks, decision 363): per frame of 3 moving lights, the surface scored once per frame, worst of 3 seeds; wrongly shadowed lit points reported only.

**Detail:** at least 4 statue must satisfy surface_median_ratio_worst_seed < 1 and surface_upper_ratio_worst_seed < 1: 5/5 pass; owner's picks, decision 363: per statue up to 1.1 million triangles, the largest median and the largest upper end over 3 model seeds; wrong shadows reported only

## This is a frozen record

`winning_ideas/223_shadow_rays_small_statues/` and `winning_ideas/_output/223_shadow_rays_small_statues/full/` are byte copies of `playground/223_shadow_rays_small_statues/` and `playground/_output/223_shadow_rays_small_statues/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/223_shadow_rays_small_statues/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
