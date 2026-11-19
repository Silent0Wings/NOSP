# Graduated: 162_shadow_caster_table_tuned_baseline

This idea graduated to the winning ideas on 2026-11-19 (commit `7d9d919feb864ab6fd3600ae5094f71a6b8362df`).

- **Frozen copy:** [`winning_ideas/162_shadow_caster_table_tuned_baseline/`](../../winning_ideas/162_shadow_caster_table_tuned_baseline/GRADUATION.md), with its full-run data in `winning_ideas/_output/162_shadow_caster_table_tuned_baseline/full/`
- **Verdict:** PASS 3/3; integrity OK
- **Evidence:** Full run 2026-11-19 PASS 3/3 under the standard gate (hardware record VALID, quiet machine, integrity OK, A/A within 0.06 %): winner 146's light-pose table is 32.7 % / 38.7 % / 46.3 % faster than a TUNED flat light-frustum test (structure-of-arrays, AVX2; frame cost ratio 0.6726 / 0.6132 / 0.5368, CI upper 0.7066 / 0.6414 / 0.5536) and 45.8 % / 50.6 % / 58.3 % faster than the plain whole-mesh draw (ratio 0.5419 / 0.4936 / 0.4167, CI upper 0.5681 / 0.5235 / 0.4387) at T100k / T250k / T500k; 9 meshes, 3 seeds, held-out light poses, frame cost = GPU pass + CPU decision + hand-off. Reported: idea 146's scalar flat loop is 37 % to 40 % slower than the tuned flat test, and the tuned flat test itself is 14 % to 22 % faster than the whole-mesh draw; the box tree is 130 % to 226 % slower than the tuned flat test; the per-pose best case (not a method) is 48 % to 60 % cheaper than the tuned flat test. No real reported arm is faster than the table. Gate declared under the owner's standard-gate authorisation (owner_decisions items 138, 140, 143, 146); built after the read-only audit that found idea 146's baseline moderately weak. Clean pass graduated at once (PLAYGROUND_RULES sections 11 and 17).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
