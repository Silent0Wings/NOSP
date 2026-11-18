# Graduated: 125_occlusion_live_cache_rebuilt

This idea graduated to the winning ideas on 2026-11-17 (commit `f0e6b945052a1f5e9ee0024589620040c98c8e3a`).

- **Frozen copy:** [`winning_ideas/125_occlusion_live_cache_rebuilt/`](../../winning_ideas/125_occlusion_live_cache_rebuilt/GRADUATION.md), with its full-run data in `winning_ideas/_output/125_occlusion_live_cache_rebuilt/full/`
- **Verdict:** PASS 3/3; integrity BROKEN
- **Evidence:** Full run 2026-11-17 PASS 3/3 (hardware record VALID): the rebuilt live mask cache is 15.7 % / 12.9 % / 25.3 % faster than the whole mesh at T100k / T250k / T500k (frame cost ratio 0.8431 / 0.8708 / 0.7471, CI upper 0.8588 / 0.8843 / 0.7580), every cost counted: native C++ inference (INT8 / FP16) on a miss, cache hit rate 99.4 %. Holes were not measured (not a pass/fail criterion, owner_decisions item 113); the fixed mask is faster still (reported). A speed win by the owner's reading (items 101-102, 115).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
