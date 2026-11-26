# Graduated: 192_mip_residency_timed_retry

This idea graduated to the winning ideas on 2026-11-26 (commit `ef19a7d7658390a63538f47727e428f3948c9bdd`).

- **Frozen copy:** [`winning_ideas/192_mip_residency_timed_retry/`](../../winning_ideas/192_mip_residency_timed_retry/GRADUATION.md), with its full-run data in `winning_ideas/_output/192_mip_residency_timed_retry/full/`
- **Verdict:** PASS 3/3; integrity REVIEW
- **Evidence:** Third timed pass 2026-11-26 in Turbo (60 timed rounds, 9 meshes x 3 model seeds x 3 fresh texture seeds, coarse path), PASS 3 of 3 tiers under gate A without the upload cap (the owner's choice 2026-11-25): the learned residency decision plus its stall uploads takes 11 % less time than previous-frame feedback at T100k (CI upper 0.916), 13 % less at T250k (0.880), 19 % less at T500k (0.815). Passes 1 and 2 (20 rounds) read the same: 0.88, 0.87 to 0.89, 0.80 to 0.81. A/A control: worst run 0.37 % from 1 in this pass (0.78 % over all three passes); the limits are 1.5 % on the owner's word of 2026-11-26 (first written as 0.25 % and 0.5 %, under which each pass read INCOMPLETE). What the win is: fewer stalls (stall time 1.7 against 3.1, 2.4 against 6.6, 4.6 against 16.2 microseconds per view) and a cheaper plan step. What it is not: less total work. Reported only, never gated: the learned arm prefetches 4 to 5 times feedback's bytes; with prefetch upload time added it is 35 %, 42 % and 26 % slower. Network forward in native float32 on the CPU: 6.4, 14.3, 30.2 microseconds per view. The fine path was skipped by the flow. Graduated on the owner's word that anything that wins graduates.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
