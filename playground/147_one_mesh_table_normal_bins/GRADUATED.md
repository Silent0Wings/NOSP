# Graduated: 147_one_mesh_table_normal_bins

This idea graduated to the winning ideas on 2026-11-18 (commit `cd3a886c850c3feb48681b15b79e3d09c0dab213`).

- **Frozen copy:** [`winning_ideas/147_one_mesh_table_normal_bins/`](../../winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md), with its full-run data in `winning_ideas/_output/147_one_mesh_table_normal_bins/full/`
- **Verdict:** PASS 3/3; integrity REVIEW
- **Evidence:** Full run 2026-11-18 PASS 3/3 (hardware record VALID, quiet machine, A/A half-width at most 0.03 %): winner 145's table lookup plus per-group normal-bin ranges is 18.2 % / 22.4 % / 33.4 % faster than the plain whole-mesh draw at T100k / T250k / T500k under winner 145's frame rule (frame = the longer of GPU time and host submit, plus the lookup), CI slow ends 16.8 % / 21.2 % / 32.9 %; 9 meshes, 108 views per mesh, 3 seeds, worst seed. Read-only audit of 2026-11-18 (.ignore/audit/audit_147_2026-11-18.md) recomputed the gated numbers from the stored rows and found no fake data and no nested baseline. Reported beside the gate, not blocking by the owner's decision: with GPU and host time ADDED it is 51.8 % / 47.9 % / 29.3 % SLOWER than the whole mesh; winner 145's plain table is 0.5 % faster at T100k and 7.4 % / 4.3 % slower at T250k / T500k (a sibling winner, so the pass graduates by the rule of 2026-11-18). Integrity REVIEW only (the flow writes no view count; 108 views per mesh, as winner 145). Owner decisions items 128, 138, 140: audit first, then graduate; 145's frame rule decides.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
