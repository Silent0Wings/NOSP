# Graduated: 211_shared_cache_non_blocking_batch

This idea graduated to the winning ideas on 2026-11-26 (commit `b2886cf6f2ab4ee5801f8a4c1b12ff6ad5b5dd3c`).

- **Frozen copy:** [`winning_ideas/211_shared_cache_non_blocking_batch/`](../../winning_ideas/211_shared_cache_non_blocking_batch/GRADUATION.md), with its full-run data in `winning_ideas/_output/211_shared_cache_non_blocking_batch/full/`
- **Verdict:** PASS 2/2; integrity REVIEW
- **Evidence:** Run of 2026-11-26 on idea 209's 27 camera paths, Turbo, alone, A/A control 1.00002 and 1.00005. Gate changed by the owner AFTER the run to 'faster or equal to 209' (equal = within the 1.5 % stopwatch tolerance): against idea 209's arm 0.971 (upper end 1.002) at 160 copies and 0.998 (1.001) at 640 on the median frame, a tie; against live culling 0.36 (0.40) and 0.30 (0.34); against winner 168's tables 0.46 (0.57) and 0.39 (0.44). Reported: mean frame time about 65 % below idea 209's arm, 99th percentile host time 17 times lower, no path lost to live culling on mean frames. Hide masks equal idea 209's on both gated scenes; hole counts not measured separately. Uniform scale only.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
