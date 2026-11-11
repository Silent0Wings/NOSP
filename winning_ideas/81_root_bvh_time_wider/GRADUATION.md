# Graduation record: 81_root_bvh_time_wider

- **Graduated:** 2026-11-10, from commit `1716a58459a1ffe523402347bc86dc7dc33b2a09`
- **Verdict:** PASS 26/26, full run finished 2026-11-10T04:20:19+00:00
- **verdict.json sha256:** `a703118a21797a3c30231436058b25c4e5d5b4a2b61ac5fd621341d847a4f6b3`
- **Integrity at graduation:** OK
- **Confirms:** `75_root_split_bvh_index` (`winning_ideas/75_root_split_bvh_index/`)
- **Evidence:** Confirms idea 75 in time on 26 meshes (idea 78's meshes), PASS 26/26 at 64 rays, with idea 80's timer and fresh tree copies per arm. Limited claim as recorded in idea 75's graduation (owner round 36).
- **Runs with:** `playground/80_root_bvh_retime/`, `playground/78_root_bvh_wider_meshes/`, `playground/75_root_split_bvh_index/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

**Detail:** every mesh must satisfy ratio_vs_sah < 1 and ci_upper_vs_sah < 1: 26/26 pass; Gate declared before any code or run (plan_root_bvh_timing_sweep.md section 2)

## This is a frozen record

`winning_ideas/81_root_bvh_time_wider/` and `winning_ideas/_output/81_root_bvh_time_wider/full/` are byte copies of `playground/81_root_bvh_time_wider/` and `playground/_output/81_root_bvh_time_wider/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/81_root_bvh_time_wider/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
