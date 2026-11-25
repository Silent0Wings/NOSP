# Graduation record: 190_curved_statues_turbo_confirm

- **Graduated:** 2026-11-25, from commit `fb71609cdf698ff80140f5962f3a19339997e49f`
- **Verdict:** PASS 5/5, full run finished 2026-11-25T19:16:37+00:00
- **verdict.json sha256:** `214c6115dbb243124e4b18c725fbb5cabaf9a2e8278d7a349819005e4bb50c6d`
- **Integrity at graduation:** REVIEW: stage-dirs-match-flow: 6 stage folder(s) match no stage of the current flow (full/logs, full/pictures, full/timing, quick/logs, quick/pictures, quick/timing); stale output of an older flow, delete by hand
- **Confirms:** `183_curved_occlusion_statues` (`winning_ideas/183_curved_occlusion_statues/`)
- **Evidence:** Full re-time 2026-11-25 in Turbo, 38 minutes, PASS 5/5 under winner 183's gate option A, unchanged: winner 183 holds in Turbo. Same tool binary, meshes, 108 held-out views, 3 seeds, trained fields and masks (read from the winner's frozen output, each checked against its manifest) and the exact commands of 183's full run; only the power mode differs (183 was recorded in Silent). Field against the whole-mesh draw, worst seed: armadillo 13.6 %, happy_buddha 21.8 %, lucy_2m5 14.0 %, thai_statue_2m5 16.8 %, dragon_res1 17.8 % faster (Silent record: 20.0, 24.4, 16.6, 19.3, 20.1 %); every CI upper end below 1 (worst 0.885); A/A within 0.014 % of 1, half-width at most 0.022 %; power plan Turbo before and after the timing. NOT A CLEAN PASS BY THE WORKFLOW'S RULE, graduated on the owner's word (2026-11-25: anything that wins graduates): a real reported arm is faster than the gated one, the widened stored mask (38 to 47 % faster than the whole mesh; the field is 35 to 47 % slower than it), as winner 183's own disclaimer states. LIMITATIONS as 183: large self-hiding meshes only; Lucy and the Thai Statue as 2.5 million triangle copies. This is a confirmation of winner 183, not a new method; nothing is trained here. Wrongly hidden pixels are reported only (field 0.23 % of covered pixels over 15 screenshots).
- **Runs with:** `playground/183_curved_occlusion_statues/`, `playground/179_curved_occlusion_large_meshes/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** idea 190: winner 183's gate option A in Turbo: field faster than the whole-mesh draw on at least 4 of 5 large self-hiding meshes

**Detail:** field faster than the whole mesh on 5 of 5 large meshes

## This is a frozen record

`winning_ideas/190_curved_statues_turbo_confirm/` and `winning_ideas/_output/190_curved_statues_turbo_confirm/full/` are byte copies of `playground/190_curved_statues_turbo_confirm/` and `playground/_output/190_curved_statues_turbo_confirm/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/190_curved_statues_turbo_confirm/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
