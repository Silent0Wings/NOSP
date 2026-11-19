# Graduated: 146_shadow_caster_table_frustum

This idea graduated to the winning ideas on 2026-11-18 (commit `a4b558acd2d568b0542c02fb18fdf2dc06928e5a`).

- **Frozen copy:** [`winning_ideas/146_shadow_caster_table_frustum/`](../../winning_ideas/146_shadow_caster_table_frustum/GRADUATION.md), with its full-run data in `winning_ideas/_output/146_shadow_caster_table_frustum/full/`
- **Verdict:** PASS 3/3; integrity REVIEW
- **Evidence:** Full run 2026-11-18 PASS 3/3 (hardware record VALID, quiet machine): the light-pose table with the light frustum is 48.7 % / 50.7 % / 54.7 % faster than flat light-frustum culling at T100k / T250k / T500k (frame cost ratio 0.5133 / 0.4931 / 0.4535, CI upper 0.5478 / 0.5195 / 0.4672) and 67.3 % / 70.8 % / 81.0 % faster than the box-tree light-frustum culling (ratio 0.3268 / 0.2919 / 0.1901, CI upper 0.3462 / 0.3069 / 0.1966); also 40.9 % / 43.8 % / 51.7 % faster than the whole mesh (reported). 9 meshes, 3 seeds, held-out light poses, frame cost = GPU pass + CPU decision + CPU hand-off, A/A control within 0.02 %. Holes 0.2 to 0.8 % of visible groups (reported only, owner rule). Gate confirmed by the owner 2026-11-18 (multiple choice); clean pass graduated at once under PLAYGROUND_RULES section 11 (owner_decisions item 136). No reported arm that is a real method is faster (the oracle is not deployable; the one-cell table is slower).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
