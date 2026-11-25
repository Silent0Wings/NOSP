# Graduation record: 191_root_bvh_time_wider_turbo_confirm

- **Graduated:** 2026-11-25, from commit `4ce39d6d33b32d59fd9649954f5545a6b2d8d4f9`
- **Verdict:** PASS 26/26, full run finished 2026-11-25T21:39:28+00:00
- **verdict.json sha256:** `a405d879ba4b245c82ad990920a2753ab8c06898562601cd5977b41bed5bf446`
- **Integrity at graduation:** REVIEW: verdict-is-not-trivial: 216 views < 256
- **Confirms:** `81_root_bvh_time_wider` (`winning_ideas/81_root_bvh_time_wider/`)
- **Evidence:** Full re-time 2026-11-25 in Turbo, about 20 minutes, PASS 26/26 under winner 81's gate, unchanged: winner 81 holds in Turbo. Same tool binary (sha256 equal to 81's verdict), 26 meshes, 216 held-out views, picks and arms (read from the winner's frozen output, each checked against its manifest); the 26 commands were rebuilt from 81's code and checked against the frozen timing headers, and the counted columns equal the record exactly. Only the power mode differs (81 was recorded in Performance). Pick against the default SAH tree: 1.4 to 87.4 % faster in Turbo, each mesh within 1 point of the record; worst CI upper end 0.9905. A/A within 0.23 % (limit 0.25 %), half-width at most 0.28 % (limit 0.5 %). 81 recorded no hash of its poses files: today's hashes are pinned and the counted parity stands in, accepted by the owner. A confirmation, not a new method; graduated on the owner's word that anything that wins graduates.
- **Runs with:** `playground/81_root_bvh_time_wider/`, `playground/80_root_bvh_retime/`, `playground/78_root_bvh_wider_meshes/`, `playground/72_baseline_panel/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

**Detail:** every mesh must satisfy ratio_vs_sah < 1 and ci_upper_vs_sah < 1: 26/26 pass

## This is a frozen record

`winning_ideas/191_root_bvh_time_wider_turbo_confirm/` and `winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/` are byte copies of `playground/191_root_bvh_time_wider_turbo_confirm/` and `playground/_output/191_root_bvh_time_wider_turbo_confirm/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/191_root_bvh_time_wider_turbo_confirm/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
