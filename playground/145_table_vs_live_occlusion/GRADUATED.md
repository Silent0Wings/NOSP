# Graduated: 145_table_vs_live_occlusion

This idea graduated to the winning ideas on 2026-11-17 (commit `f0e6b945052a1f5e9ee0024589620040c98c8e3a`).

- **Frozen copy:** [`winning_ideas/145_table_vs_live_occlusion/`](../../winning_ideas/145_table_vs_live_occlusion/GRADUATION.md), with its full-run data in `winning_ideas/_output/145_table_vs_live_occlusion/full/`
- **Verdict:** PASS 3/3; integrity BROKEN
- **Evidence:** Full run 2026-11-17 PASS 3/3 (hardware record VALID): the table strip is 99 % faster than live GPU occlusion culling in every tier (frame cost ratio 0.0105 / 0.0102 / 0.0097 at T100k / T250k / T500k, CI upper 0.0111 / 0.0107 / 0.0103) and 17.9 % / 15.5 % / 28.6 % faster than the whole mesh; 9 meshes, 108 views, 3 seeds, lookup time counted. The owner accepted its holes (owner_decisions item 104; holes are not a pass/fail criterion, item 113).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
