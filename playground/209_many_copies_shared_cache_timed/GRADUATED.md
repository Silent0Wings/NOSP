# Graduated: 209_many_copies_shared_cache_timed

This idea graduated to the winning ideas on 2026-11-26 (commit `7e051c25c864501b621412b767aa31737f0d752e`).

- **Frozen copy:** [`winning_ideas/209_many_copies_shared_cache_timed/`](../../winning_ideas/209_many_copies_shared_cache_timed/GRADUATION.md), with its full-run data in `winning_ideas/_output/209_many_copies_shared_cache_timed/full/`
- **Verdict:** PASS 2/2; integrity REVIEW
- **Evidence:** Run 2, 2026-11-26, 27 new camera paths, Turbo, alone, A/A control 1.00001: whole frame time of the shared hide-mask cache over drawing every copy whole 0.19 (CI upper 0.24) at 160 copies and 0.13 (0.16) at 640; over live frustum culling 0.48 (0.62) and 0.35 (0.46); over live culling with the depth pyramid 0.33 (0.55) and 0.32 (0.45); over winner 168's stored tables 0.62 (0.84) and 0.45 (0.60); not faster than a cache per copy (1.003 and 1.010). Wrongly hidden pixels weighted by screen size 0.50 % and 0.83 %, reported, not gated. Uniform scale only.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
