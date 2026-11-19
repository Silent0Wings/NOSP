# Graduation record: 75_root_split_bvh_index

- **Graduated:** 2026-11-10, from commit `1716a58459a1ffe523402347bc86dc7dc33b2a09`
- **Verdict:** PASS 9/9, full run finished 2026-11-09T07:33:44+00:00
- **verdict.json sha256:** `6057eb677a44b964c1b1f90a9682e1a2a1f6c4c62bde01d67025356fc4df36a7`
- **Integrity at graduation:** OK
- **Confirmed by:** `81_root_bvh_time_wider` (`winning_ideas/81_root_bvh_time_wider/`)
- **Evidence:** Per-view root split over bvh-index, limited claim (owner round 36): counted cost PASS 9/9 on idea 72's meshes; held in time by idea 80 (PASS 4/4) and idea 81 (PASS 26/26, idea 78's meshes, 64 rays). Also passed: idea 83 (an 8-tree library keeps the gain at 7-11 % of the memory, PASS 4/4) and idea 84 (idea 82's FAIL 17/20 at 32 rays came from the measurement's asymmetry, PASS 3/3). Not shown: idea 82 at other seeds failed at 32 rays; scene types do not gain more than single objects on new meshes (idea 88 FAIL 0/3, though the pick beats the default SAH on every type at the median, 0.926-0.985); idea 85 INCOMPLETE. The gain is 2-7 % at the median, small beside idea 86's view-independent 8-wide BVH (0.23-0.40 x the default SAH).
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the measured panel members on that mesh, on the same views and rays.

**Detail:** every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 9/9 pass; Gate declared before any code or run (plan_enhance_top_ideas.md section 2)

## This is a frozen record

`winning_ideas/75_root_split_bvh_index/` and `winning_ideas/_output/75_root_split_bvh_index/full/` are byte copies of `playground/75_root_split_bvh_index/` and `playground/_output/75_root_split_bvh_index/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/75_root_split_bvh_index/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
