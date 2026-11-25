# Graduated: 190_curved_statues_turbo_confirm

This idea graduated to the winning ideas on 2026-11-25 (commit `fb71609cdf698ff80140f5962f3a19339997e49f`).

- **Frozen copy:** [`winning_ideas/190_curved_statues_turbo_confirm/`](../../winning_ideas/190_curved_statues_turbo_confirm/GRADUATION.md), with its full-run data in `winning_ideas/_output/190_curved_statues_turbo_confirm/full/`
- **Verdict:** PASS 5/5; integrity REVIEW
- **Confirms:** `183_curved_occlusion_statues` (`winning_ideas/183_curved_occlusion_statues/`)
- **Evidence:** Full re-time 2026-11-25 in Turbo, 38 minutes, PASS 5/5 under winner 183's gate option A, unchanged: winner 183 holds in Turbo. Same tool binary, meshes, 108 held-out views, 3 seeds, trained fields and masks (read from the winner's frozen output, each checked against its manifest) and the exact commands of 183's full run; only the power mode differs (183 was recorded in Silent). Field against the whole-mesh draw, worst seed: armadillo 13.6 %, happy_buddha 21.8 %, lucy_2m5 14.0 %, thai_statue_2m5 16.8 %, dragon_res1 17.8 % faster (Silent record: 20.0, 24.4, 16.6, 19.3, 20.1 %); every CI upper end below 1 (worst 0.885); A/A within 0.014 % of 1, half-width at most 0.022 %; power plan Turbo before and after the timing. NOT A CLEAN PASS BY THE WORKFLOW'S RULE, graduated on the owner's word (2026-11-25: anything that wins graduates): a real reported arm is faster than the gated one, the widened stored mask (38 to 47 % faster than the whole mesh; the field is 35 to 47 % slower than it), as winner 183's own disclaimer states. LIMITATIONS as 183: large self-hiding meshes only; Lucy and the Thai Statue as 2.5 million triangle copies. This is a confirmation of winner 183, not a new method; nothing is trained here. Wrongly hidden pixels are reported only (field 0.23 % of covered pixels over 15 screenshots).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
